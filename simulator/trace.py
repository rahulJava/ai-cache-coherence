"""Workload trace generation, persistence, and hashing.

A trace is generated once per seed, saved to disk, and only then replayed
under every strategy. The trace contains everything that must be identical
across strategies: identities, tenants, roles, initial entitlements, topics
and their multi-source dependencies, every request, every truth change
(source update/delete/restore, entitlement revoke/grant, model/prompt/tool/
KV-deployment change), and the base propagation delay of each change.

Dependency-coverage, delay-multiplier, and registry-availability are system
configuration, not workload: they are applied deterministically at replay
time (nested hash assignment, see engine.py) so sensitivity sweeps reuse the
exact same saved traces.
"""
import gzip
import hashlib
import json
import random

ROLES = ["viewer", "editor", "operator", "admin"]
ROLE_WEIGHTS = [45, 30, 20, 5]
# Entitlement groups held initially, by role (of groups_per_tenant).
ROLE_GROUP_COUNT = {"viewer": 3, "editor": 4, "operator": 4, "admin": 6}


def generate_trace(seed, cfg):
    rng = random.Random(seed)
    tenants = cfg["tenants"]
    upt = cfg["users_per_tenant"]
    groups = cfg["entitlement_groups_per_tenant"]
    spt = cfg["sources_per_tenant"]
    tpt = cfg["topics_per_tenant"]
    n_req = cfg["requests_per_seed"]

    users = []  # [tenant, role, [global group ids]]
    for t in range(tenants):
        for _ in range(upt):
            role = rng.choices(ROLES, weights=ROLE_WEIGHTS)[0]
            k = min(ROLE_GROUP_COUNT[role], groups)
            held = sorted(rng.sample(range(groups), k))
            users.append([t, role, [t * groups + g for g in held]])

    sources = []  # [tenant, global group id]
    for t in range(tenants):
        for _ in range(spt):
            sources.append([t, t * groups + rng.randrange(groups)])

    # Sources grouped by (tenant, entitlement group): a topic's secondary
    # dependencies usually sit in the same entitlement domain as its primary.
    sources_by_group = {}
    for idx, (t, g) in enumerate(sources):
        sources_by_group.setdefault((t, g), []).append(idx)

    topics = []  # [tenant, primary source, [dependency sources incl. primary]]
    topic_weights = []
    for t in range(tenants):
        base = t * spt
        for i in range(tpt):
            primary = base + rng.randrange(spt)
            n_dep = rng.choice([2, 2, 3, 3, 4])  # multi-dependency artifacts
            deps = [primary]
            while len(deps) < n_dep:
                if rng.random() < cfg.get("same_group_dependency_probability", 0.8):
                    pool = sources_by_group[(t, sources[primary][1])]
                    s = pool[rng.randrange(len(pool))]
                else:
                    s = base + rng.randrange(spt)
                if s not in deps:
                    deps.append(s)
            topics.append([t, primary, deps])
            topic_weights.append(1.0 / (1.0 + i * 0.35))  # skewed popularity

    # Per-tenant topic choice tables.
    tenant_topics = [[t * tpt + i for i in range(tpt)] for t in range(tenants)]
    tenant_topic_weights = [
        [topic_weights[t * tpt + i] for i in range(tpt)] for t in range(tenants)
    ]
    # Users mostly request topics whose primary source they are entitled to
    # (initial entitlements; later revocations create the blocked cases) and
    # action requests mostly come from operator/admin roles. Without this,
    # most requests would be refusals and the cache comparison would be
    # measuring the access gate, not coherence.
    entitled_topics = []
    for tenant, _role, held in users:
        held_set = set(held)
        entitled_topics.append(
            [tp for tp in tenant_topics[tenant]
             if sources[topics[tp][1]][1] in held_set])
    action_users = [i for i, u in enumerate(users)
                    if u[1] in ("operator", "admin")]

    probs = cfg["change_probabilities_per_tick"]
    delay_choices = cfg["propagation_delay_ticks_choices"]
    delay_weights = cfg["propagation_delay_weights"]
    sched = cfg["scheduled_changes"]
    model_ticks = {tick: ("model_deploy" if i % 2 == 0 else "prompt_deploy")
                   for i, tick in enumerate(sched["model_or_prompt_deploy_ticks"])}
    tool_ticks = set(sched["tool_schema_change_ticks"])
    kv_ticks = set(sched["kv_deployment_change_ticks"])
    type_names = list(cfg["request_type_weights"].keys())
    type_weights = list(cfg["request_type_weights"].values())

    def delay():
        return rng.choices(delay_choices, weights=delay_weights)[0]

    timeline = []
    for tick in range(n_req):
        # Truth changes take effect for the request at the same tick;
        # invalidation delivery is delayed by the change's propagation delay.
        if rng.random() < probs["source_update"]:
            timeline.append(["change", tick, "source_update",
                             rng.randrange(len(sources)), delay()])
        if rng.random() < probs["source_delete"]:
            timeline.append(["change", tick, "source_delete",
                             rng.randrange(len(sources)), delay()])
        if rng.random() < probs["source_restore"]:
            timeline.append(["change", tick, "source_restore",
                             rng.randrange(len(sources)), delay()])
        if rng.random() < probs["entitlement_revoke"]:
            u = rng.randrange(len(users))
            g = users[u][0] * groups + rng.randrange(groups)
            timeline.append(["change", tick, "entitlement_revoke", [u, g], delay()])
        if rng.random() < probs["entitlement_grant"]:
            u = rng.randrange(len(users))
            g = users[u][0] * groups + rng.randrange(groups)
            timeline.append(["change", tick, "entitlement_grant", [u, g], delay()])
        if tick in model_ticks:
            timeline.append(["change", tick, model_ticks[tick], None, delay()])
        if tick in tool_ticks:
            timeline.append(["change", tick, "tool_schema_change", None, delay()])
        if tick in kv_ticks:
            timeline.append(["change", tick, "kv_deployment_change", None, delay()])

        rtype = rng.choices(type_names, weights=type_weights)[0]
        if rtype == "action" and rng.random() < cfg.get("action_from_operator_probability", 0.9):
            user = action_users[rng.randrange(len(action_users))]
        else:
            user = rng.randrange(len(users))
        tenant = users[user][0]
        pool = entitled_topics[user]
        if pool and rng.random() < cfg.get("entitled_topic_probability", 0.92):
            weights = [topic_weights[tp] for tp in pool]
            topic = rng.choices(pool, weights=weights)[0]
        else:
            topic = rng.choices(tenant_topics[tenant],
                                weights=tenant_topic_weights[tenant])[0]
        timeline.append(["request", tick, user, topic, rtype])

    header = {
        "seed": seed,
        "requests": n_req,
        "tenants": tenants,
        "groups_per_tenant": groups,
        "users": users,
        "sources": sources,
        "topics": topics,
    }
    return {"header": header, "timeline": timeline}


def canonical_bytes(trace):
    lines = [json.dumps(trace["header"], separators=(",", ":"), sort_keys=True)]
    for event in trace["timeline"]:
        lines.append(json.dumps(event, separators=(",", ":")))
    return ("\n".join(lines) + "\n").encode("utf-8")


def trace_hash(trace):
    return hashlib.sha256(canonical_bytes(trace)).hexdigest()


def save_trace(trace, path):
    """Save as gzipped JSONL; return SHA-256 of the uncompressed canonical form."""
    raw = canonical_bytes(trace)
    with gzip.open(path, "wb", compresslevel=6) as fh:
        fh.write(raw)
    return hashlib.sha256(raw).hexdigest()


def load_trace(path):
    with gzip.open(path, "rb") as fh:
        raw = fh.read()
    lines = raw.decode("utf-8").splitlines()
    header = json.loads(lines[0])
    timeline = [json.loads(line) for line in lines[1:] if line]
    digest = hashlib.sha256(raw).hexdigest()
    return {"header": header, "timeline": timeline}, digest
