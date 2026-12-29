"""Flattening, rates, aggregation, and paired differences.

Unit of observation is one request unless a metric name says otherwise
(layer_* metrics use layer lookups). Every rate is reported with its
numerator and denominator in the aggregate tables; pooled rates
(total numerator / total denominator across seeds) and per-seed mean rates
are both reported and are not interchangeable.

Action metrics are two-stage. Proposal-stage rates (action_proposed_*)
measure what each cache strategy assembled before commit; commit-stage
rates measure the mandatory authoritative commit-time validation shared by
all strategies. Denominators: proposed-stale and refused-unavailable and
committed rates use proposed actions; rejected-at-commit, corrected, and
prevented-by-authorization rates use proposals that reached a validation
decision (proposed minus refused-unavailable), except corrected-of-rejected
which uses rejected proposals; committed-stale and unauthorized-committed
rates use committed actions.
"""
import math
import statistics

# rate name -> (numerator key, denominator key)
RATES = {
    "stale_rate_of_served": ("flag_stale", "served_requests"),
    "deleted_rate_of_served": ("flag_deleted", "served_requests"),
    "unauthorized_rate_of_served": ("flag_unauthorized", "served_requests"),
    "model_prompt_mismatch_rate_of_served": (
        "flag_model_prompt_mismatch", "served_requests"),
    "tool_mismatch_rate_of_served": ("flag_tool_mismatch", "served_requests"),
    "kv_deployment_mismatch_rate_of_served": (
        "flag_kv_deployment_mismatch", "served_requests"),
    "any_content_issue_rate_of_served": (
        "served_any_content_issue", "served_requests"),
    "any_issue_rate_of_served": ("served_any_issue", "served_requests"),
    "candidate_request_rate": ("candidate_requests", "requests"),
    "served_full_cache_rate_of_requests": ("served_full_cache", "requests"),
    "served_any_cache_rate_of_requests": (None, "requests"),  # full+partial
    "blocked_or_refused_rate": (None, "requests"),
    # Deprecated pre-commit alias rate (proposal stage, not execution).
    "action_stale_state_rate_of_executed": (
        "action_proposed_with_stale_state", "action_proposed"),
    "action_proposed_stale_rate_of_proposed": (
        "action_proposed_with_stale_state", "action_proposed"),
    "action_rejected_at_commit_rate_of_checked": (
        "action_rejected_at_commit", "action_commit_checked"),
    "action_recomputed_corrected_rate_of_rejected": (
        "action_recomputed_corrected", "action_rejected_at_commit"),
    "action_prevented_by_authorization_rate_of_checked": (
        "action_prevented_by_authorization", "action_commit_checked"),
    "action_refused_unavailable_rate_of_proposed": (
        "action_commit_refused_validation_unavailable", "action_proposed"),
    "action_committed_rate_of_proposed": (
        "action_committed", "action_proposed"),
    "action_committed_stale_rate_of_committed": (
        "action_committed_with_stale_state", "action_committed"),
    "action_unauthorized_committed_rate_of_committed": (
        "action_unauthorized_committed", "action_committed"),
}


def flatten(run):
    """One flat dict per run for CSV; nested detail stays in the raw JSON."""
    flat = {k: v for k, v in run.items()
            if isinstance(v, (int, float, str)) and k not in ("outcomes",)}
    flat["served_any_cache"] = run["served_full_cache"] + run["served_partial_cache"]
    flat["blocked_or_refused"] = (run["blocked_entitlement_primary"]
                                  + run["refusal_role"]
                                  + run["refusal_deleted_primary"])
    # Proposals that reached a commit-validation decision.
    flat["action_commit_checked"] = (
        run["action_proposed"]
        - run["action_commit_refused_validation_unavailable"])
    for name, (num, den) in RATES.items():
        if name == "served_any_cache_rate_of_requests":
            numerator = flat["served_any_cache"]
        elif name == "blocked_or_refused_rate":
            numerator = flat["blocked_or_refused"]
        else:
            numerator = run[num]
        denominator = flat[den] if den in flat else run[den]
        flat[name + "_pct"] = (100.0 * numerator / denominator) if denominator else 0.0
    flat["mean_latency_units_per_request"] = run["latency_units"] / run["requests"]
    flat["mean_cost_units_per_request"] = run["cost_units"] / run["requests"]
    # Overhead = coherence machinery (read validation + events) plus the
    # mandatory commit-validation stage charged to every strategy.
    # Commit recompute (correction work) is reported separately below.
    flat["overhead_cost_share_pct"] = (
        100.0 * (run["validation_cost_units"] + run["event_cost_units"]
                 + run["commit_validation_cost_units"])
        / run["cost_units"]) if run["cost_units"] else 0.0
    flat["commit_cost_share_pct"] = (
        100.0 * (run["commit_validation_cost_units"]
                 + run["commit_recompute_cost_units"])
        / run["cost_units"]) if run["cost_units"] else 0.0
    proposed = run["action_proposed"]
    flat["mean_commit_validation_latency_units_per_proposed"] = (
        run["commit_validation_latency_units"] / proposed) if proposed else 0.0
    flat["mean_commit_validation_cost_units_per_proposed"] = (
        run["commit_validation_cost_units"] / proposed) if proposed else 0.0
    flat["mean_commit_recompute_latency_units_per_proposed"] = (
        run["commit_recompute_latency_units"] / proposed) if proposed else 0.0
    flat["mean_commit_recompute_cost_units_per_proposed"] = (
        run["commit_recompute_cost_units"] / proposed) if proposed else 0.0
    for layer, st in run["layer_stats"].items():
        for k, v in st.items():
            flat["layer_%s_%s" % (layer, k)] = v
        flat["layer_%s_candidate_rate_pct" % layer] = (
            100.0 * st["candidates"] / st["lookups"]) if st["lookups"] else 0.0
        flat["layer_%s_served_hit_rate_pct" % layer] = (
            100.0 * st["served_hits"] / st["lookups"]) if st["lookups"] else 0.0
    for outcome, count in run["outcomes"].items():
        flat["outcome_" + outcome] = count
    for outcome, count in run.get("action_commit_outcomes", {}).items():
        flat["action_commit_outcome_" + outcome] = count
    return flat


def _summary(values):
    n = len(values)
    mean = statistics.fmean(values)
    sd = statistics.stdev(values) if n > 1 else 0.0
    half = 1.96 * sd / math.sqrt(n) if n > 1 else 0.0  # normal approx, labelled as such
    return {"n_seeds": n, "mean": mean, "sd": sd, "min": min(values),
            "max": max(values), "ci95_low": mean - half, "ci95_high": mean + half}


AGGREGATE_KEYS = [
    "requests", "served_requests", "candidate_requests",
    "flag_stale", "flag_deleted", "flag_unauthorized",
    "flag_model_prompt_mismatch", "flag_tool_mismatch",
    "flag_kv_deployment_mismatch", "served_any_content_issue",
    "served_any_issue", "prevented_disclosure_candidates",
    "blocked_entitlement_primary", "refusal_role", "refusal_deleted_primary",
    "partial_regeneration_entitlement", "action_requests", "action_blocked",
    "action_proposed", "action_proposed_with_stale_state",
    "action_executed", "action_executed_with_stale_state",
    "action_commit_validation_checks", "action_commit_checked",
    "action_commit_validation_unavailable",
    "action_commit_refused_validation_unavailable",
    "action_rejected_at_commit", "action_recomputed_corrected",
    "action_commit_rejected_uncorrectable",
    "action_prevented_by_authorization", "action_commit_clean_passed",
    "action_committed", "action_committed_with_stale_state",
    "action_unauthorized_committed",
    "commit_validation_cost_units", "commit_validation_latency_units",
    "commit_recompute_cost_units", "commit_recompute_latency_units",
    "repopulation_events",
    "repopulation_from_memory", "validation_checks", "validation_rejected",
    "validation_unavailable_bypass", "events_delivered", "event_evictions",
    "regenerations", "served_full_cache", "served_partial_cache",
    "served_regenerated_only",
    "stale_rate_of_served_pct", "deleted_rate_of_served_pct",
    "unauthorized_rate_of_served_pct",
    "model_prompt_mismatch_rate_of_served_pct",
    "tool_mismatch_rate_of_served_pct",
    "kv_deployment_mismatch_rate_of_served_pct",
    "any_content_issue_rate_of_served_pct", "any_issue_rate_of_served_pct",
    "candidate_request_rate_pct", "served_full_cache_rate_of_requests_pct",
    "served_any_cache_rate_of_requests_pct", "blocked_or_refused_rate_pct",
    "action_stale_state_rate_of_executed_pct",
    "action_proposed_stale_rate_of_proposed_pct",
    "action_rejected_at_commit_rate_of_checked_pct",
    "action_recomputed_corrected_rate_of_rejected_pct",
    "action_prevented_by_authorization_rate_of_checked_pct",
    "action_refused_unavailable_rate_of_proposed_pct",
    "action_committed_rate_of_proposed_pct",
    "action_committed_stale_rate_of_committed_pct",
    "action_unauthorized_committed_rate_of_committed_pct",
    "mean_latency_units_per_request", "mean_cost_units_per_request",
    "overhead_cost_share_pct", "commit_cost_share_pct",
    "mean_commit_validation_latency_units_per_proposed",
    "mean_commit_validation_cost_units_per_proposed",
    "mean_commit_recompute_latency_units_per_proposed",
    "mean_commit_recompute_cost_units_per_proposed",
]


def aggregate(flat_runs):
    """flat_runs: list of flattened runs for one strategy/scenario."""
    out = {}
    for key in AGGREGATE_KEYS:
        if key in flat_runs[0]:
            out[key] = _summary([r[key] for r in flat_runs])
    # Pooled rates: totals across seeds, denominator stated.
    pooled = {}
    for name, (num, den) in RATES.items():
        if name == "served_any_cache_rate_of_requests":
            numerator = sum(r["served_any_cache"] for r in flat_runs)
        elif name == "blocked_or_refused_rate":
            numerator = sum(r["blocked_or_refused"] for r in flat_runs)
        else:
            numerator = sum(r[num] for r in flat_runs)
        denominator = sum(r[den] for r in flat_runs)  # flat carries synthetics
        pooled[name] = {"numerator": numerator, "denominator": denominator,
                        "pct": 100.0 * numerator / denominator if denominator else 0.0}
    out["_pooled_rates"] = pooled
    out["_seeds"] = [r["seed"] for r in flat_runs]
    out["_trace_hashes"] = {str(r["seed"]): r["trace_hash"] for r in flat_runs}
    return out


PAIRED_KEYS = [
    "any_content_issue_rate_of_served_pct", "stale_rate_of_served_pct",
    "deleted_rate_of_served_pct", "model_prompt_mismatch_rate_of_served_pct",
    "kv_deployment_mismatch_rate_of_served_pct",
    "served_any_cache_rate_of_requests_pct",
    "mean_latency_units_per_request", "mean_cost_units_per_request",
    "repopulation_events", "action_stale_state_rate_of_executed_pct",
    "action_proposed_stale_rate_of_proposed_pct",
    "action_rejected_at_commit", "action_recomputed_corrected",
    "action_refused_unavailable_rate_of_proposed_pct",
    "action_committed_rate_of_proposed_pct",
    "commit_validation_cost_units", "commit_recompute_cost_units",
]


def paired_differences(flat_runs, baseline="ttl_only"):
    """Per-seed difference (strategy - baseline) on identical traces."""
    by = {}
    for r in flat_runs:
        by.setdefault(r["strategy"], {})[r["seed"]] = r
    rows = []
    for strategy, per_seed in sorted(by.items()):
        if strategy == baseline:
            continue
        seeds = sorted(set(per_seed) & set(by[baseline]))
        for key in PAIRED_KEYS:
            diffs = [per_seed[s][key] - by[baseline][s][key] for s in seeds]
            summ = _summary(diffs)
            rows.append({"strategy": strategy, "baseline": baseline,
                         "metric": key, "seeds": seeds,
                         "per_seed_differences": diffs, **summ})
    return rows
