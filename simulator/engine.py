"""Replay engine: identical trace, four cache strategies.

Strategies
----------
ttl_only                      Long TTLs, no invalidation, no read-time validation.
short_ttl                     TTLs divided by short_ttl_divisor, otherwise as above.
event_invalidation            Long TTLs + invalidation events delivered after the
                              trace's propagation delay. An artifact is evicted
                              only if the changed dependency was captured
                              (dependency coverage) when it was stored.
invalidation_plus_validation  Event invalidation + read-time validation of the
                              artifact's captured dependencies and version
                              fields against the registry. If the registry is
                              unavailable the candidate is bypassed
                              (fail-closed regeneration), never served
                              unvalidated.

Mandatory access controls are identical in every strategy and are not part of
what is being compared: authenticated identity, tenant-scoped cache keys,
a fresh entitlement check against current entitlements before any candidate
is served or any answer regenerated, and a role gate for action requests.

Consequential (action) requests have a second, mandatory stage that is also
identical in every strategy: authoritative commit-time validation. The cache
strategies only determine the quality of the *proposed* action assembled from
cached/regenerated components. Before anything commits, the commit stage
independently re-verifies, against current truth rather than captured
dependency metadata, (1) final authorization (operator/admin role plus fresh
entitlement to the primary source and to every source used in the proposal),
(2) current state (every proposed dependency version is current and not
deleted), and (3) current policy (the proposed tool-schema version is the
current one). A stale/deleted/tool-mismatched proposal is rejected at commit
and recomputed from current state (corrected) unless the primary source is
deleted, in which case it is rejected as uncorrectable; a proposal failing
final authorization is prevented by authorization and never corrected into a
commit; if the authoritative validation service is unavailable the commit is
refused (fail-closed), never committed unvalidated. The corrected plan is
committed but is not written back to any cache, so the proposal-stage
comparison is not contaminated by the commit stage. Proposal-stage metrics
(served requests, flags, proposed stale actions) are therefore unchanged by
this stage; committed-action metrics are reported separately, and a committed
stale/unauthorized count of zero is a property of the mandatory commit stage
shared by all strategies, not a coherence benefit of any one strategy.
No strategy is an "unsafe baseline" with respect to authorization; the TTL
baselines are unsafe only with respect to stale/deleted content. A candidate
that would have been served but is stopped by the entitlement gate is counted
as a prevented disclosure, never as an unauthorized disclosure. Unauthorized
disclosure is counted only if content is actually served to an identity that
lacks entitlement to a dependency source at serve time (expected: zero, by
construction of the gate; the counter exists to prove it).

Request pipelines (unit of observation = one request; layer lookups are a
secondary denominator):
  answer   semantic shortcut; on miss/bypass: retrieval + memory + KV, then a
           new semantic artifact is stored (stale-memory/retrieval
           repopulation can occur here).
  summary  memory + retrieval + KV components.
  action   tool + memory + retrieval + KV components; executing with a stale
           tool/memory/retrieval component is counted separately.
Artifacts depend on 2-4 sources (memory: a 2-source claim subset, tool: the
primary source, KV: prompt/deployment version fields, no source dependency).
KV mismatch models a shared/persisted prefix cache reused across deployments;
a deployment-local KV cache keyed by deployment would not exhibit it, which
is why it is reported separately and excluded from the headline content rate.
"""
import hashlib
import heapq

LAYERS = ["semantic", "retrieval", "memory", "tool", "kv"]
SEM, RET, MEM, TOOL, KV = range(5)

# Arbitrary simulation units (not ms, not dollars). latency, cost.
COSTS = {
    "auth": (1.0, 0.1),
    "validation_per_candidate": (2.0, 0.3),
    # Authoritative commit-time validation for action proposals, charged to
    # every strategy: current-state + policy check and final authorization.
    "commit_validation": (3.0, 0.4),
    # Recomputing a rejected proposal from current state before commit.
    "commit_recompute": (80.0, 3.0),
    "event_delivery_base": (0.0, 2.0),
    "event_per_eviction": (0.0, 0.2),
    "event_per_scanned": (0.0, 0.05),
    "refusal": (5.0, 0.2),
    "hit": {SEM: (5.0, 0.2), RET: (20.0, 0.8), MEM: (10.0, 0.4),
            TOOL: (15.0, 0.6), KV: (30.0, 1.0)},
    "regenerate": {SEM: (200.0, 10.0), RET: (80.0, 2.0), MEM: (60.0, 3.0),
                   TOOL: (100.0, 4.0), KV: (120.0, 5.0)},
}

STRATEGIES = ["ttl_only", "short_ttl", "event_invalidation",
              "invalidation_plus_validation"]


def _uniform(*parts):
    key = "|".join(str(p) for p in parts).encode("utf-8")
    return int.from_bytes(hashlib.blake2b(key, digest_size=8).digest(),
                          "big") / 2**64


class Artifact:
    __slots__ = ("deps", "known_mask", "model", "prompt", "tool_ver",
                 "deployment", "created", "expiry", "topic")

    def __init__(self, deps, known_mask, model, prompt, tool_ver, deployment,
                 created, expiry, topic):
        self.deps = deps                # tuple of (source, version)
        self.known_mask = known_mask    # bit i: dependency i was captured
        self.model = model
        self.prompt = prompt
        self.tool_ver = tool_ver
        self.deployment = deployment
        self.created = created
        self.expiry = expiry
        self.topic = topic



def evaluate_commit(proposed_deps, proposed_tool_ver, *, primary, topic_deps,
                    role, entitlement_mask, src_version, src_deleted,
                    src_group, current_tool_ver, validation_available):
    """Authoritative commit-time validation of one proposed action.

    proposed_deps: {source: version} actually used by the proposal (oldest
    version per source across components). Checks are against current truth,
    independent of dependency-capture coverage and of cache strategy.
    Returns (outcome, final_deps) where outcome is one of
    refused_validation_unavailable, prevented_by_authorization,
    rejected_uncorrectable, recomputed_corrected, committed_clean.
    final_deps is the dependency snapshot that would commit (empty when
    nothing commits); for a corrected commit it is rebuilt from current
    state, excluding deleted or unentitled secondary sources.
    """
    if not validation_available:
        return "refused_validation_unavailable", ()
    authorized = (
        role in ("operator", "admin")
        and (entitlement_mask >> src_group[primary]) & 1
        and all((entitlement_mask >> src_group[src]) & 1
                for src in proposed_deps))
    if not authorized:
        return "prevented_by_authorization", ()
    stale = (
        proposed_tool_ver != current_tool_ver
        or any(src_deleted[src] or src_version[src] != ver
               for src, ver in proposed_deps.items()))
    if not stale:
        return "committed_clean", tuple(sorted(proposed_deps.items()))
    if src_deleted[primary]:
        return "rejected_uncorrectable", ()
    final = tuple((src, src_version[src]) for src in topic_deps
                  if not src_deleted[src]
                  and (entitlement_mask >> src_group[src]) & 1)
    return "recomputed_corrected", final


def replay(trace, strategy, cfg):
    """Replay one saved trace under one strategy. cfg keys: coverage_pct,
    delay_multiplier, availability_pct, ttl_ticks, short_ttl_divisor,
    outage_ticks (optional set, deterministic scenarios only)."""
    assert strategy in STRATEGIES, strategy
    header = trace["header"]
    seed = header["seed"]
    users = header["users"]          # [tenant, role, [group ids]]
    sources = header["sources"]      # [tenant, group id]
    topics = header["topics"]        # [tenant, primary, [deps]]
    coverage = cfg["coverage_pct"] / 100.0
    delay_mult = cfg["delay_multiplier"]
    availability = cfg["availability_pct"] / 100.0
    outage_ticks = cfg.get("outage_ticks")
    uses_events = strategy in ("event_invalidation",
                               "invalidation_plus_validation")
    uses_validation = strategy == "invalidation_plus_validation"
    ttl = {}
    for name in LAYERS:
        base = cfg["ttl_ticks"][name]
        ttl[name] = base // cfg["short_ttl_divisor"] if strategy == "short_ttl" else base
    ttl_by_layer = [ttl[name] for name in LAYERS]

    # Truth state.
    src_version = [1] * len(sources)
    src_deleted = bytearray(len(sources))
    src_group = [s[1] for s in sources]
    user_mask = []
    for _tenant, _role, groups in users:
        mask = 0
        for g in groups:
            mask |= 1 << g
        user_mask.append(mask)
    model = prompt = tool_ver = deployment = 1

    caches = [dict() for _ in LAYERS]      # layer -> key -> Artifact
    dep_index = {}                          # source -> set((layer, key)) known deps only
    pending = []                            # heap (delivery_tick, seq, kind, target)
    seq = 0
    registry_cache = {}

    m = {
        "requests": 0, "served_requests": 0,
        "candidate_requests": 0, "served_full_cache": 0,
        "served_partial_cache": 0, "served_regenerated_only": 0,
        "blocked_entitlement_primary": 0, "refusal_role": 0,
        "refusal_deleted_primary": 0,
        "prevented_disclosure_candidates": 0,
        "candidate_blocked_entitlement": 0,
        "partial_regeneration_entitlement": 0,
        "partial_regeneration_deleted_omission": 0,
        "flag_stale": 0, "flag_deleted": 0, "flag_unauthorized": 0,
        "flag_model_prompt_mismatch": 0, "flag_tool_mismatch": 0,
        "flag_kv_deployment_mismatch": 0,
        "served_any_content_issue": 0, "served_any_issue": 0,
        "action_requests": 0, "action_blocked": 0,
        # Proposal stage (pre-commit). action_executed /
        # action_executed_with_stale_state are deprecated aliases of the
        # proposed counts, retained so the pre-commit comparison remains
        # readable in older result files; nothing has executed yet at
        # proposal time.
        "action_proposed": 0, "action_proposed_with_stale_state": 0,
        "action_executed": 0, "action_executed_with_stale_state": 0,
        # Commit stage (mandatory, identical in every strategy).
        "action_commit_validation_checks": 0,
        "action_commit_validation_unavailable": 0,
        "action_commit_refused_validation_unavailable": 0,
        "action_rejected_at_commit": 0,
        "action_recomputed_corrected": 0,
        "action_commit_rejected_uncorrectable": 0,
        "action_prevented_by_authorization": 0,
        "action_commit_clean_passed": 0,
        "action_committed": 0,
        "action_committed_with_stale_state": 0,
        "action_unauthorized_committed": 0,
        "repopulation_events": 0, "repopulation_from_memory": 0,
        "repopulation_from_retrieval": 0,
        "validation_checks": 0, "validation_rejected": 0,
        "validation_unavailable_bypass": 0,
        "events_delivered": 0, "event_evictions": 0,
        "regenerations": 0,
        "latency_units": 0.0, "cost_units": 0.0,
        "auth_cost_units": 0.0, "validation_cost_units": 0.0,
        "commit_validation_cost_units": 0.0,
        "commit_validation_latency_units": 0.0,
        "commit_recompute_cost_units": 0.0,
        "commit_recompute_latency_units": 0.0,
        "event_cost_units": 0.0, "regeneration_cost_units": 0.0,
        "hit_cost_units": 0.0,
    }
    outcomes = {}
    action_commit_outcomes = {}
    overlaps = {}
    layer_stats = {name: {"lookups": 0, "candidates": 0, "served_hits": 0,
                          "expired": 0, "validation_rejected": 0,
                          "validation_unavailable_bypass": 0,
                          "blocked_entitlement": 0, "regenerated": 0}
                   for name in LAYERS}

    def add_cost(kind, layer=None):
        lat, cost = COSTS[kind][layer] if layer is not None else COSTS[kind]
        m["latency_units"] += lat
        m["cost_units"] += cost
        return cost

    def registry_available(tick):
        if outage_ticks is not None:
            return tick not in outage_ticks
        bucket = tick // 50
        avail = registry_cache.get(bucket)
        if avail is None:
            avail = _uniform(seed, "registry", bucket) < availability
            registry_cache[bucket] = avail
        return avail

    def evict(layer, key):
        art = caches[layer].pop(key, None)
        if art is None:
            return False
        for i, (src, _ver) in enumerate(art.deps):
            if art.known_mask >> i & 1:
                s = dep_index.get(src)
                if s:
                    s.discard((layer, key))
        return True

    def store(layer, key, topic, deps, tick):
        """deps: tuple of (source, version) the artifact actually contains."""
        if key in caches[layer]:
            evict(layer, key)
        known = 0
        for i, (src, ver) in enumerate(deps):
            # Nested coverage assignment: same artifact dependency has the
            # same uniform draw at every coverage level and in every strategy.
            if _uniform(seed, "dep", layer, topic, src, ver) < coverage:
                known |= 1 << i
        art = Artifact(deps, known, model, prompt, tool_ver, deployment,
                       tick, tick + ttl_by_layer[layer], topic)
        caches[layer][key] = art
        for i, (src, _ver) in enumerate(deps):
            if known >> i & 1:
                dep_index.setdefault(src, set()).add((layer, key))
        return art

    def deliver_events(tick):
        while pending and pending[0][0] <= tick:
            _dt, _s, kind, target = heapq.heappop(pending)
            m["events_delivered"] += 1
            cost = add_cost("event_delivery_base")
            m["event_cost_units"] += cost
            evicted = 0
            if kind in ("source_update", "source_delete", "source_restore"):
                for layer, key in list(dep_index.get(target, ())):
                    if evict(layer, key):
                        evicted += 1
            elif kind in ("model_deploy", "prompt_deploy", "tool_schema_change",
                          "kv_deployment_change"):
                layers = {"model_deploy": (SEM, RET, MEM),
                          "prompt_deploy": (SEM, MEM, KV),
                          "tool_schema_change": (TOOL,),
                          "kv_deployment_change": (KV,)}[kind]
                for layer in layers:
                    keys = list(caches[layer].keys())
                    # scanned-artifact cost, accounted explicitly:
                    scan_cost = COSTS["event_per_scanned"][1] * len(keys)
                    m["cost_units"] += scan_cost
                    m["event_cost_units"] += scan_cost
                    for key in keys:
                        if evict(layer, key):
                            evicted += 1
            # entitlement revoke/grant: no eviction; the mandatory fresh
            # entitlement gate handles it in every strategy.
            if evicted:
                ev_cost = COSTS["event_per_eviction"][1] * evicted
                m["cost_units"] += ev_cost
                m["event_cost_units"] += ev_cost
                m["event_evictions"] += evicted

    def candidate(layer, key, tick):
        """Return (artifact_or_None, usable). Applies expiry and, for the
        validation strategy, read-time validation. Does not apply the
        entitlement gate (caller does, so prevented disclosures are counted)."""
        st = layer_stats[LAYERS[layer]]
        st["lookups"] += 1
        art = caches[layer].get(key)
        if art is None:
            return None, False
        if tick > art.expiry:
            st["expired"] += 1
            evict(layer, key)
            return None, False
        st["candidates"] += 1
        if uses_validation:
            m["validation_checks"] += 1
            m["validation_cost_units"] += add_cost("validation_per_candidate")
            if not registry_available(tick):
                m["validation_unavailable_bypass"] += 1
                st["validation_unavailable_bypass"] += 1
                return art, False
            ok = True
            for i, (src, ver) in enumerate(art.deps):
                if art.known_mask >> i & 1:
                    if src_deleted[src] or src_version[src] != ver:
                        ok = False
                        break
            if ok:
                if layer in (SEM, MEM) and (art.model != model or art.prompt != prompt):
                    ok = False
                elif layer == RET and art.model != model:
                    ok = False
                elif layer == TOOL and art.tool_ver != tool_ver:
                    ok = False
                elif layer == KV and (art.deployment != deployment or art.prompt != prompt):
                    ok = False
            if not ok:
                m["validation_rejected"] += 1
                st["validation_rejected"] += 1
                evict(layer, key)
                return art, False
        return art, True

    def artifact_flags(layer, art, mask):
        flags = set()
        for src, ver in art.deps:
            if src_deleted[src]:
                flags.add("deleted")
            elif src_version[src] != ver:
                flags.add("stale")
            if not (mask >> src_group[src]) & 1:
                flags.add("unauthorized")
        if layer in (SEM, MEM) and (art.model != model or art.prompt != prompt):
            flags.add("model_prompt_mismatch")
        elif layer == RET and art.model != model:
            flags.add("model_prompt_mismatch")
        elif layer == TOOL and art.tool_ver != tool_ver:
            flags.add("tool_mismatch")
        elif layer == KV and (art.deployment != deployment or art.prompt != prompt):
            flags.add("kv_deployment_mismatch")
        return flags

    def fresh_deps(topic_deps, mask):
        """Dependencies for a regenerated artifact: current versions, excluding
        deleted or unentitled secondary sources. Returns (deps, excluded_ent,
        excluded_deleted) or None if the primary source is deleted."""
        primary = topic_deps[0]
        if src_deleted[primary]:
            return None
        deps, ex_ent, ex_del = [], False, False
        for src in topic_deps:
            if src != primary and not (mask >> src_group[src]) & 1:
                ex_ent = True
                continue
            if src != primary and src_deleted[src]:
                ex_del = True
                continue
            deps.append((src, src_version[src]))
        return tuple(deps), ex_ent, ex_del

    def regenerate(layer, key, topic, topic_deps, mask, tick, inherit=None):
        """Regenerate one component. inherit: {source: version} carried over
        from a served stale component (repopulation). Returns (art, flags,
        ex_ent, ex_del) or None if primary deleted."""
        if layer == KV:
            deps, ex_ent, ex_del = (), False, False
        elif layer == TOOL:
            got = fresh_deps(topic_deps[:1], mask)
            if got is None:
                return None
            deps, ex_ent, ex_del = got
        elif layer == MEM:
            got = fresh_deps(topic_deps[:2], mask)
            if got is None:
                return None
            deps, ex_ent, ex_del = got
        else:
            got = fresh_deps(topic_deps, mask)
            if got is None:
                return None
            deps, ex_ent, ex_del = got
        repopulated = False
        if inherit:
            new_deps = []
            for src, ver in deps:
                if src in inherit and inherit[src] != ver:
                    new_deps.append((src, inherit[src]))
                    repopulated = True
                else:
                    new_deps.append((src, ver))
            deps = tuple(new_deps)
        art = store(layer, key, topic, deps, tick)
        if repopulated:
            m["repopulation_events"] += 1
        m["regenerations"] += 1
        layer_stats[LAYERS[layer]]["regenerated"] += 1
        m["regeneration_cost_units"] += add_cost("regenerate", layer)
        return art, artifact_flags(layer, art, mask), ex_ent, ex_del

    for event in trace["timeline"]:
        if event[0] == "change":
            _kind, tick, change, target, delay = event
            if change == "source_update":
                src_version[target] += 1
                src_deleted[target] = 0
            elif change == "source_delete":
                src_deleted[target] = 1
                src_version[target] += 1
            elif change == "source_restore":
                src_deleted[target] = 0
                src_version[target] += 1
            elif change == "entitlement_revoke":
                user_mask[target[0]] &= ~(1 << target[1])
            elif change == "entitlement_grant":
                user_mask[target[0]] |= 1 << target[1]
            elif change == "model_deploy":
                model += 1
            elif change == "prompt_deploy":
                prompt += 1
            elif change == "tool_schema_change":
                tool_ver += 1
            elif change == "kv_deployment_change":
                deployment += 1
            if uses_events:
                delivery = tick + int(round(delay * delay_mult))
                # Control-plane outage queues delivery until the next
                # available 50-tick bucket (same rule for both event
                # strategies; deterministic scenarios use exact ticks).
                guard = 0
                while not registry_available(delivery) and guard < 10000:
                    delivery = (delivery // 50 + 1) * 50 if outage_ticks is None \
                        else delivery + 1
                    guard += 1
                seq += 1
                heapq.heappush(pending, (delivery, seq, change, target))
            continue

        _kind, tick, user, topic, rtype = event
        deliver_events(tick)
        m["requests"] += 1
        tenant, role, _groups = users[user]
        mask = user_mask[user]
        _t_tenant, primary, topic_deps = topics[topic]
        topic_deps = tuple(topic_deps)
        m["auth_cost_units"] += add_cost("auth")
        is_action = rtype == "action"
        if is_action:
            m["action_requests"] += 1

        def finish(outcome):
            outcomes[outcome] = outcomes.get(outcome, 0) + 1

        # Mandatory role gate for actions, identical in every strategy.
        if is_action and role not in ("operator", "admin"):
            m["refusal_role"] += 1
            m["action_blocked"] += 1
            add_cost("refusal")
            finish("refusal_role")
            continue

        # Component plan: (layer, key). Answer tries the semantic shortcut.
        base_key = tenant * 100000 + topic
        mem_key = user * 100000 + topic
        if rtype == "answer":
            plan = [(RET, base_key), (MEM, mem_key), (KV, base_key)]
        elif rtype == "summary":
            plan = [(MEM, mem_key), (RET, base_key), (KV, base_key)]
        else:  # action
            plan = [(TOOL, base_key), (MEM, mem_key), (RET, base_key),
                    (KV, base_key)]

        shortcut_art, shortcut_usable = None, False
        if rtype == "answer":
            shortcut_art, shortcut_usable = candidate(SEM, base_key, tick)

        primary_entitled = (mask >> src_group[primary]) & 1
        if not primary_entitled:
            # Mandatory fresh entitlement gate. Count a prevented disclosure
            # only if a candidate would otherwise have been served.
            would_serve = shortcut_usable
            if not would_serve and rtype != "answer":
                # Peek without consuming validation budget twice: a present,
                # unexpired component containing the primary would have been
                # served by TTL/event; validation would also pass it unless
                # its captured dependencies changed. Conservative count:
                # only the semantic shortcut case above is exact, so
                # component cases are not counted as prevented disclosures.
                would_serve = False
            if would_serve:
                m["prevented_disclosure_candidates"] += 1
                m["candidate_blocked_entitlement"] += 1
                layer_stats["semantic"]["blocked_entitlement"] += 1
            m["blocked_entitlement_primary"] += 1
            if is_action:
                m["action_blocked"] += 1
            add_cost("refusal")
            finish("blocked_entitlement_primary")
            continue

        flags = set()
        served_hits = 0
        components = 0
        had_candidate = shortcut_art is not None
        ex_ent_any = ex_del_any = False
        refused_deleted = False
        inherit = {}
        inherit_source = None
        proposed_components = []  # (layer, artifact) used by the proposal

        if shortcut_usable:
            # Entitlement gate for secondary sources in the candidate.
            lacking = [src for src, _v in shortcut_art.deps
                       if not (mask >> src_group[src]) & 1]
            if lacking:
                m["prevented_disclosure_candidates"] += 1
                m["candidate_blocked_entitlement"] += 1
                layer_stats["semantic"]["blocked_entitlement"] += 1
                shortcut_usable = False
            else:
                flags |= artifact_flags(SEM, shortcut_art, mask)
                served_hits = 1
                components = 1
                layer_stats["semantic"]["served_hits"] += 1
                m["hit_cost_units"] += add_cost("hit", SEM)

        if not shortcut_usable:
            for layer, key in plan:
                components += 1
                art, usable = candidate(layer, key, tick)
                if art is not None:
                    had_candidate = True
                if usable:
                    lacking = [src for src, _v in art.deps
                               if not (mask >> src_group[src]) & 1]
                    if lacking:
                        m["prevented_disclosure_candidates"] += 1
                        m["candidate_blocked_entitlement"] += 1
                        layer_stats[LAYERS[layer]]["blocked_entitlement"] += 1
                        usable = False
                if usable:
                    flags |= artifact_flags(layer, art, mask)
                    proposed_components.append((layer, art))
                    served_hits += 1
                    layer_stats[LAYERS[layer]]["served_hits"] += 1
                    m["hit_cost_units"] += add_cost("hit", layer)
                    # A served component can contaminate artifacts stored
                    # during this request's regeneration (repopulation).
                    for src, ver in art.deps:
                        if src_deleted[src] or src_version[src] != ver:
                            if src not in inherit or ver < inherit[src]:
                                inherit[src] = ver
                                inherit_source = LAYERS[layer]
                else:
                    layer_inherit = inherit if layer in (MEM, SEM) else None
                    got = regenerate(layer, key, topic, topic_deps, mask,
                                     tick, inherit=layer_inherit)
                    if got is None:
                        refused_deleted = True
                        break
                    _art, rflags, ex_ent, ex_del = got
                    proposed_components.append((layer, _art))
                    flags |= rflags
                    ex_ent_any = ex_ent_any or ex_ent
                    ex_del_any = ex_del_any or ex_del
            if not refused_deleted and rtype == "answer":
                # Store the new semantic artifact; stale components served
                # above repopulate it with old dependency versions.
                before = m["repopulation_events"]
                got = regenerate(SEM, base_key, topic, topic_deps, mask, tick,
                                 inherit=inherit or None)
                if got is None:
                    refused_deleted = True
                else:
                    _art, rflags, ex_ent, ex_del = got
                    flags |= rflags
                    ex_ent_any = ex_ent_any or ex_ent
                    ex_del_any = ex_del_any or ex_del
                    if m["repopulation_events"] > before:
                        if inherit_source == "memory":
                            m["repopulation_from_memory"] += 1
                        elif inherit_source == "retrieval":
                            m["repopulation_from_retrieval"] += 1

        if had_candidate:
            m["candidate_requests"] += 1
        if refused_deleted:
            m["refusal_deleted_primary"] += 1
            if is_action:
                m["action_blocked"] += 1
            add_cost("refusal")
            finish("refusal_deleted_primary")
            continue

        # Served.
        m["served_requests"] += 1
        if ex_ent_any:
            m["partial_regeneration_entitlement"] += 1
        if ex_del_any:
            m["partial_regeneration_deleted_omission"] += 1
        if served_hits == components and components:
            m["served_full_cache"] += 1
        elif served_hits:
            m["served_partial_cache"] += 1
        else:
            m["served_regenerated_only"] += 1
        for flag in flags:
            m["flag_" + flag] += 1
        if flags & {"stale", "deleted", "unauthorized"}:
            m["served_any_content_issue"] += 1
        if flags:
            m["served_any_issue"] += 1
        combo = "+".join(sorted(flags)) if flags else "fresh"
        overlaps[combo] = overlaps.get(combo, 0) + 1
        if is_action:
            # Proposal stage: what the cache strategy assembled. This is the
            # pre-commit comparison; it is not yet an executed action.
            m["action_proposed"] += 1
            m["action_executed"] += 1  # deprecated alias of action_proposed
            if flags & {"stale", "deleted", "tool_mismatch", "unauthorized"}:
                m["action_proposed_with_stale_state"] += 1
                m["action_executed_with_stale_state"] += 1  # deprecated alias
            # Mandatory authoritative commit-time validation, identical in
            # every strategy (see module docstring and evaluate_commit).
            proposed_deps = {}
            proposed_tool_ver = tool_ver
            for layer, art in proposed_components:
                if layer == TOOL:
                    proposed_tool_ver = art.tool_ver
                for src, ver in art.deps:
                    if src not in proposed_deps or ver < proposed_deps[src]:
                        proposed_deps[src] = ver
            m["action_commit_validation_checks"] += 1
            commit_cost = add_cost("commit_validation")
            m["commit_validation_cost_units"] += commit_cost
            m["commit_validation_latency_units"] += COSTS["commit_validation"][0]
            outcome, final_deps = evaluate_commit(
                proposed_deps, proposed_tool_ver, primary=primary,
                topic_deps=topic_deps, role=role, entitlement_mask=mask,
                src_version=src_version, src_deleted=src_deleted,
                src_group=src_group, current_tool_ver=tool_ver,
                validation_available=registry_available(tick))
            action_commit_outcomes[outcome] = (
                action_commit_outcomes.get(outcome, 0) + 1)
            if outcome == "refused_validation_unavailable":
                m["action_commit_validation_unavailable"] += 1
                m["action_commit_refused_validation_unavailable"] += 1
            elif outcome == "prevented_by_authorization":
                m["action_prevented_by_authorization"] += 1
            elif outcome == "committed_clean":
                m["action_commit_clean_passed"] += 1
            else:  # rejected at commit for stale/deleted/tool state
                m["action_rejected_at_commit"] += 1
                if outcome == "recomputed_corrected":
                    m["action_recomputed_corrected"] += 1
                    m["commit_recompute_cost_units"] += add_cost(
                        "commit_recompute")
                    m["commit_recompute_latency_units"] += (
                        COSTS["commit_recompute"][0])
                else:
                    m["action_commit_rejected_uncorrectable"] += 1
            if outcome in ("committed_clean", "recomputed_corrected"):
                m["action_committed"] += 1
                # Computed from the final committed snapshot, not assumed.
                if any(src_deleted[src] or src_version[src] != ver
                       for src, ver in final_deps):
                    m["action_committed_with_stale_state"] += 1
                if any(not (mask >> src_group[src]) & 1
                       for src, _ver in final_deps):
                    m["action_unauthorized_committed"] += 1
        # Mutually exclusive primary outcome (hierarchy documented in
        # docs/metrics-and-claims.md); flag counts above retain overlaps.
        if "deleted" in flags:
            finish("served_deleted")
        elif "unauthorized" in flags:
            finish("served_unauthorized")
        elif "stale" in flags:
            finish("served_stale")
        elif "kv_deployment_mismatch" in flags:
            finish("served_kv_deployment_mismatch")
        elif "model_prompt_mismatch" in flags:
            finish("served_model_prompt_mismatch")
        elif "tool_mismatch" in flags:
            finish("served_tool_mismatch")
        else:
            finish("served_fresh")

    m["outcomes"] = outcomes
    m["action_commit_outcomes"] = action_commit_outcomes
    m["flag_overlaps_served"] = overlaps
    m["layer_stats"] = layer_stats
    return m
