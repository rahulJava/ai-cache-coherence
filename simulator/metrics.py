"""Flattening, rates, aggregation, and paired differences.

Unit of observation is one request unless a metric name says otherwise
(layer_* metrics use layer lookups). Every rate is reported with its
numerator and denominator in the aggregate tables; pooled rates
(total numerator / total denominator across seeds) and per-seed mean rates
are both reported and are not interchangeable.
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
    "action_stale_state_rate_of_executed": (
        "action_executed_with_stale_state", "action_executed"),
}


def flatten(run):
    """One flat dict per run for CSV; nested detail stays in the raw JSON."""
    flat = {k: v for k, v in run.items()
            if isinstance(v, (int, float, str)) and k not in ("outcomes",)}
    flat["served_any_cache"] = run["served_full_cache"] + run["served_partial_cache"]
    flat["blocked_or_refused"] = (run["blocked_entitlement_primary"]
                                  + run["refusal_role"]
                                  + run["refusal_deleted_primary"])
    for name, (num, den) in RATES.items():
        if name == "served_any_cache_rate_of_requests":
            numerator = flat["served_any_cache"]
        elif name == "blocked_or_refused_rate":
            numerator = flat["blocked_or_refused"]
        else:
            numerator = run[num]
        flat[name + "_pct"] = (100.0 * numerator / run[den]) if run[den] else 0.0
    flat["mean_latency_units_per_request"] = run["latency_units"] / run["requests"]
    flat["mean_cost_units_per_request"] = run["cost_units"] / run["requests"]
    flat["overhead_cost_share_pct"] = (
        100.0 * (run["validation_cost_units"] + run["event_cost_units"])
        / run["cost_units"]) if run["cost_units"] else 0.0
    for layer, st in run["layer_stats"].items():
        for k, v in st.items():
            flat["layer_%s_%s" % (layer, k)] = v
        flat["layer_%s_candidate_rate_pct" % layer] = (
            100.0 * st["candidates"] / st["lookups"]) if st["lookups"] else 0.0
        flat["layer_%s_served_hit_rate_pct" % layer] = (
            100.0 * st["served_hits"] / st["lookups"]) if st["lookups"] else 0.0
    for outcome, count in run["outcomes"].items():
        flat["outcome_" + outcome] = count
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
    "partial_regeneration_entitlement", "action_executed",
    "action_executed_with_stale_state", "repopulation_events",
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
    "mean_latency_units_per_request", "mean_cost_units_per_request",
    "overhead_cost_share_pct",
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
        denominator = sum(r[den] for r in flat_runs)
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
