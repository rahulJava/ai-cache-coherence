"""Deterministic hand-built scenarios with known expected outcomes.

Each scenario is a tiny trace replayed through the same engine as the
benchmark. Expected values are asserted; a failure raises, so the benchmark
cannot silently publish numbers from a broken engine.
"""
from .engine import replay, STRATEGIES

BASE_CFG = {
    "coverage_pct": 100, "delay_multiplier": 1.0,
    "availability_pct": 100.0, "short_ttl_divisor": 10,
    "ttl_ticks": {"semantic": 4000, "retrieval": 2000, "memory": 8000,
                  "tool": 1000, "kv": 500},
}


def _trace(timeline, users=None, sources=None, topics=None):
    return {"header": {
                "seed": 999,
                "requests": sum(1 for e in timeline if e[0] == "request"),
                "tenants": 1, "groups_per_tenant": 1,
                "users": users or [[0, "editor", [0]]],
                "sources": sources or [[0, 0], [0, 0]],
                "topics": topics or [[0, 0, [0, 1]]]},
            "timeline": timeline}


def _cfg(**over):
    cfg = dict(BASE_CFG)
    cfg["ttl_ticks"] = dict(BASE_CFG["ttl_ticks"])
    cfg.update(over)
    return cfg


# (name, trace, cfg, {strategy: {metric: expected}})
SCENARIOS = [
    ("delayed_event",
     _trace([["request", 0, 0, 0, "answer"],
             ["change", 1, "source_update", 0, 10],
             ["request", 2, 0, 0, "answer"],
             ["request", 12, 0, 0, "answer"]]),
     _cfg(ttl_ticks={"semantic": 50, "retrieval": 50, "memory": 50,
                     "tool": 1000, "kv": 500}),
     # t2: event not yet delivered (due t11) so event/TTL serve stale,
     # validation rejects and regenerates. t12: event has evicted.
     {"ttl_only": {"flag_stale": 2, "served_requests": 3},
      "short_ttl": {"flag_stale": 1},
      "event_invalidation": {"flag_stale": 1},
      "invalidation_plus_validation": {"flag_stale": 0}}),
    ("stale_memory_repopulation",
     _trace([["request", 0, 0, 0, "answer"],
             ["change", 1, "source_update", 0, 100],
             ["request", 60, 0, 0, "answer"],
             ["request", 61, 0, 0, "answer"]]),
     _cfg(ttl_ticks={"semantic": 50, "retrieval": 50, "memory": 8000,
                     "tool": 1000, "kv": 500}),
     # Semantic/retrieval expire, memory (long TTL) is still stale at t60;
     # regeneration incorporates it and stores a stale semantic artifact
     # that is then served again at t61. Validation discards stale memory.
     {"ttl_only": {"flag_stale": 2, "repopulation_from_memory": 1},
      "event_invalidation": {"flag_stale": 2, "repopulation_from_memory": 1},
      "invalidation_plus_validation": {"flag_stale": 0,
                                       "repopulation_events": 0}}),
    ("revocation_mandatory_gate",
     _trace([["request", 0, 0, 0, "answer"],
             ["change", 1, "entitlement_revoke", [0, 0], 0],
             ["request", 2, 0, 0, "answer"]]),
     _cfg(),
     # Identical mandatory gate in every strategy: blocked, prevented
     # disclosure counted, unauthorized disclosure actually served = 0.
     {s: {"flag_unauthorized": 0, "blocked_entitlement_primary": 1,
          "prevented_disclosure_candidates": 1, "served_requests": 1}
      for s in STRATEGIES}),
    ("kv_deployment_mismatch",
     _trace([["request", 0, 0, 0, "summary"],
             ["change", 1, "kv_deployment_change", None, 100],
             ["request", 2, 0, 0, "summary"]]),
     _cfg(),
     {"ttl_only": {"flag_kv_deployment_mismatch": 1, "flag_stale": 0},
      "event_invalidation": {"flag_kv_deployment_mismatch": 1},
      "invalidation_plus_validation": {"flag_kv_deployment_mismatch": 0}}),
    ("registry_unavailable_fail_closed",
     _trace([["request", 0, 0, 0, "answer"],
             ["request", 2, 0, 0, "answer"]]),
     _cfg(outage_ticks={2}),
     # Validation bypasses the (fresh) candidate and regenerates; it never
     # serves unvalidated. TTL/event serve the hit. Nobody serves bad content.
     {"ttl_only": {"served_full_cache": 1, "served_any_issue": 0},
      "event_invalidation": {"served_full_cache": 1, "served_any_issue": 0},
      "invalidation_plus_validation": {
          "served_full_cache": 0, "served_any_issue": 0,
          "validation_unavailable_bypass": 4}}),  # semantic+retrieval+memory+kv
    ("commit_stale_proposal_corrected",
     _trace([["request", 0, 0, 0, "action"],
             ["change", 1, "source_update", 0, 100],
             ["request", 2, 0, 0, "action"]],
            users=[[0, "operator", [0]]]),
     _cfg(),
     # TTL/event propose from stale state; mandatory commit validation
     # rejects and recomputes, so the commit itself is not stale.
     # Read-time validation proposes fresh and passes commit cleanly.
     {"ttl_only": {"action_proposed": 2,
                   "action_proposed_with_stale_state": 1,
                   "action_rejected_at_commit": 1,
                   "action_recomputed_corrected": 1,
                   "action_committed": 2,
                   "action_committed_with_stale_state": 0,
                   "action_unauthorized_committed": 0},
      "event_invalidation": {"action_proposed_with_stale_state": 1,
                             "action_rejected_at_commit": 1,
                             "action_recomputed_corrected": 1,
                             "action_committed_with_stale_state": 0},
      "invalidation_plus_validation": {
          "action_proposed_with_stale_state": 0,
          "action_rejected_at_commit": 0,
          "action_commit_clean_passed": 2,
          "action_committed": 2,
          "action_committed_with_stale_state": 0}}),
    ("commit_validation_unavailable_refused",
     _trace([["request", 0, 0, 0, "action"],
             ["request", 2, 0, 0, "action"]],
            users=[[0, "operator", [0]]]),
     _cfg(outage_ticks={2}),
     # Mandatory in every strategy: no authoritative validation, no commit.
     {s: {"action_proposed": 2,
          "action_commit_validation_checks": 2,
          "action_commit_refused_validation_unavailable": 1,
          "action_committed": 1,
          "action_committed_with_stale_state": 0,
          "action_unauthorized_committed": 0}
      for s in STRATEGIES}),
    ("commit_deleted_primary_uncorrectable",
     _trace([["request", 0, 0, 0, "action"],
             ["change", 1, "source_delete", 0, 100],
             ["request", 2, 0, 0, "action"]],
            users=[[0, "operator", [0]]]),
     _cfg(),
     # TTL proposes with the deleted primary; commit rejects and cannot
     # correct a deleted primary. Read-time validation instead refuses at
     # proposal time when regeneration finds the primary deleted.
     {"ttl_only": {"action_proposed": 2,
                   "action_proposed_with_stale_state": 1,
                   "action_rejected_at_commit": 1,
                   "action_recomputed_corrected": 0,
                   "action_commit_rejected_uncorrectable": 1,
                   "action_committed": 1,
                   "action_committed_with_stale_state": 0},
      "invalidation_plus_validation": {
          "action_proposed": 1,
          "refusal_deleted_primary": 1,
          "action_rejected_at_commit": 0,
          "action_committed": 1}}),
    ("unknown_dependency_residual",
     _trace([["request", 0, 0, 0, "answer"],
             ["change", 1, "source_update", 0, 0],
             ["request", 2, 0, 0, "answer"]]),
     _cfg(coverage_pct=0),
     # With 0% dependency capture, neither events nor validation can see the
     # changed dependency: both serve stale. Coverage is the binding limit.
     {"event_invalidation": {"flag_stale": 1},
      "invalidation_plus_validation": {"flag_stale": 1}}),
]


def run_scenarios():
    records = []
    for name, trace, cfg, expected_by_strategy in SCENARIOS:
        for strategy, expected in expected_by_strategy.items():
            result = replay(trace, strategy, cfg)
            observed = {k: result[k] for k in expected}
            passed = observed == expected
            records.append({"scenario": name, "strategy": strategy,
                            "expected": expected, "observed": observed,
                            "pass": passed})
            if not passed:
                raise AssertionError(
                    "deterministic scenario %s/%s: expected %r, observed %r"
                    % (name, strategy, expected, observed))
    return records


if __name__ == "__main__":
    records = run_scenarios()
    print("deterministic scenarios: %d passed" % len(records))
