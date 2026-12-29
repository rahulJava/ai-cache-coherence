#!/usr/bin/env python3
"""Run the full benchmark: scenarios, trace generation, paired replay,
sensitivity sweeps, aggregation. Standard library only.

Order matters and is enforced here: deterministic scenarios first, then one
workload trace per seed is generated and SAVED, and only then are strategies
replayed against the saved traces. Every raw run records its trace SHA-256;
the script asserts the hash is identical across strategies for each seed.
"""
import csv
import json
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from simulator.trace import generate_trace, save_trace, load_trace  # noqa: E402
from simulator.engine import replay  # noqa: E402
from simulator.metrics import flatten, aggregate, paired_differences  # noqa: E402
from simulator.scenarios import run_scenarios  # noqa: E402

RESULTS = os.path.join(ROOT, "results")


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        json.dump(obj, fh, indent=2, sort_keys=True)
        fh.write("\n")


def write_csv(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    keys = []
    for row in rows:
        for k in row:
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=keys)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in keys})


def replay_cfg(main_cfg, coverage=None, delay_mult=None, availability=None):
    return {
        "coverage_pct": main_cfg["dependency_coverage_pct"] if coverage is None else coverage,
        "delay_multiplier": main_cfg["propagation_delay_multiplier"] if delay_mult is None else delay_mult,
        "availability_pct": main_cfg["registry_availability_pct"] if availability is None else availability,
        "ttl_ticks": main_cfg["ttl_ticks"],
        "short_ttl_divisor": main_cfg["short_ttl_divisor"],
    }


def main():
    with open(os.path.join(ROOT, "configs", "main.json")) as fh:
        cfg = json.load(fh)
    with open(os.path.join(ROOT, "configs", "sensitivity.json")) as fh:
        sens = json.load(fh)
    seeds = cfg["seeds"]
    strategies = cfg["strategies"]
    log = {"phases": []}

    # Phase 0: deterministic scenarios with asserted expected outcomes.
    scenario_records = run_scenarios()
    write_json(os.path.join(RESULTS, "deterministic_scenarios.json"),
               scenario_records)
    log["phases"].append("deterministic_scenarios: %d checks passed"
                         % len(scenario_records))
    print(log["phases"][-1], flush=True)

    # Phase 1: generate and save one trace per seed BEFORE any strategy runs.
    traces = {}
    manifest = {"seeds": seeds, "traces": {}}
    for seed in seeds:
        trace = generate_trace(seed, cfg)
        path = os.path.join(RESULTS, "traces", "trace-seed%d.jsonl.gz" % seed)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        digest = save_trace(trace, path)
        # Reload from disk and replay from the saved artifact, not memory.
        loaded, loaded_digest = load_trace(path)
        assert loaded_digest == digest
        traces[seed] = loaded
        counts = Counter(e[2] if e[0] == "change" else "request:" + e[4]
                         for e in loaded["timeline"])
        manifest["traces"][str(seed)] = {
            "file": "results/traces/trace-seed%d.jsonl.gz" % seed,
            "sha256_uncompressed_jsonl": digest,
            "timeline_events": len(loaded["timeline"]),
            "event_counts": dict(sorted(counts.items())),
        }
        print("trace seed %d saved sha256=%s events=%d"
              % (seed, digest[:16], len(loaded["timeline"])), flush=True)
    write_json(os.path.join(RESULTS, "traces", "manifest.json"), manifest)
    log["phases"].append("traces_generated_and_saved_before_replay: %d seeds"
                         % len(seeds))

    # Phase 2: replay. Main benchmark + sensitivity, identical traces.
    flat_runs = []
    done = 0

    def run_one(scenario, seed, strategy, rcfg, extra):
        nonlocal done
        result = replay(traces[seed], strategy, rcfg)
        record = {"scenario": scenario, "seed": seed, "strategy": strategy,
                  "trace_hash": manifest["traces"][str(seed)]["sha256_uncompressed_jsonl"],
                  "coverage_pct": rcfg["coverage_pct"],
                  "delay_multiplier": rcfg["delay_multiplier"],
                  "availability_pct": rcfg["availability_pct"],
                  **extra, **result}
        write_json(os.path.join(
            RESULTS, "raw", "%s__seed%d__%s.json" % (scenario, seed, strategy)),
            record)
        flat_runs.append(flatten(record))
        done += 1
        if done % 20 == 0:
            print("replayed %d runs" % done, flush=True)

    for seed in seeds:
        for strategy in strategies:
            run_one("main", seed, strategy, replay_cfg(cfg), {})
    for coverage in sens["dependency_coverage_pct_sweep"]:
        for seed in seeds:
            for strategy in sens["strategies"]:
                run_one("coverage%d" % coverage, seed, strategy,
                        replay_cfg(cfg, coverage=coverage), {})
    for mult in sens["propagation_delay_multiplier_sweep"]:
        for seed in seeds:
            for strategy in sens["strategies"]:
                run_one("delayx%s" % mult, seed, strategy,
                        replay_cfg(cfg, delay_mult=mult), {})
    for avail in sens["registry_availability_pct_sweep"]:
        for seed in seeds:
            # Availability affects every strategy now: the mandatory
            # commit-time validation stage needs the authoritative
            # validation service regardless of cache strategy.
            for strategy in sens["availability_strategies"]:
                run_one("availability%s" % avail, seed, strategy,
                        replay_cfg(cfg, availability=avail), {})
    log["phases"].append("replay_runs_completed: %d" % done)
    print("replayed %d runs total" % done, flush=True)

    # Deterministic replay verification: same trace + strategy + config,
    # twice, byte-identical flattened metrics; and hash equality across
    # strategies within each seed (paired design).
    for seed in seeds:
        hashes = {r["trace_hash"] for r in flat_runs
                  if r["seed"] == seed and r["scenario"] == "main"}
        assert len(hashes) == 1, (seed, hashes)
    repeat = flatten({"scenario": "main", "seed": seeds[0],
                      "strategy": "invalidation_plus_validation",
                      "trace_hash": manifest["traces"][str(seeds[0])]["sha256_uncompressed_jsonl"],
                      "coverage_pct": cfg["dependency_coverage_pct"],
                      "delay_multiplier": cfg["propagation_delay_multiplier"],
                      "availability_pct": cfg["registry_availability_pct"],
                      **replay(traces[seeds[0]],
                               "invalidation_plus_validation",
                               replay_cfg(cfg))})
    original = [r for r in flat_runs if r["scenario"] == "main"
                and r["seed"] == seeds[0]
                and r["strategy"] == "invalidation_plus_validation"][0]
    assert repeat == original, "deterministic replay mismatch"
    log["phases"].append(
        "deterministic_replay_verified: trace hash identical across "
        "strategies per seed; repeat replay of seed %d identical" % seeds[0])
    print(log["phases"][-1], flush=True)

    write_csv(os.path.join(RESULTS, "raw_runs.csv"), flat_runs)

    # Phase 3: aggregation.
    main_runs = [r for r in flat_runs if r["scenario"] == "main"]
    aggregates = {}
    agg_rows = []
    for strategy in strategies:
        runs = [r for r in main_runs if r["strategy"] == strategy]
        aggregates[strategy] = aggregate(runs)
        row = {"strategy": strategy, "seeds": ";".join(map(str, seeds)),
               "n_seeds": len(seeds)}
        for key, summ in aggregates[strategy].items():
            if key.startswith("_"):
                continue
            row[key + "_mean"] = summ["mean"]
            row[key + "_sd"] = summ["sd"]
            row[key + "_ci95_low"] = summ["ci95_low"]
            row[key + "_ci95_high"] = summ["ci95_high"]
        for name, pooled in aggregates[strategy]["_pooled_rates"].items():
            row["pooled_" + name + "_numerator"] = pooled["numerator"]
            row["pooled_" + name + "_denominator"] = pooled["denominator"]
            row["pooled_" + name + "_pct"] = pooled["pct"]
        agg_rows.append(row)
    write_json(os.path.join(RESULTS, "aggregate_main.json"), aggregates)
    write_csv(os.path.join(RESULTS, "aggregate_main.csv"), agg_rows)

    paired = paired_differences(main_runs)
    write_json(os.path.join(RESULTS, "paired_differences.json"), paired)
    write_csv(os.path.join(RESULTS, "paired_differences.csv"),
              [{k: (";".join(map(str, v)) if isinstance(v, list) else v)
                for k, v in row.items()} for row in paired])

    def sensitivity_rows(prefix, values, label, sweep_strategies=None):
        rows, full = [], {}
        for value in values:
            scenario = prefix + str(value)
            for strategy in (sweep_strategies or sens["strategies"]):
                runs = [r for r in flat_runs if r["scenario"] == scenario
                        and r["strategy"] == strategy]
                agg = aggregate(runs)
                full["%s:%s" % (scenario, strategy)] = agg
                pooled = agg["_pooled_rates"]["any_content_issue_rate_of_served"]
                rows.append({
                    label: value, "strategy": strategy,
                    "seeds": ";".join(map(str, seeds)),
                    "any_content_issue_rate_mean_pct":
                        agg["any_content_issue_rate_of_served_pct"]["mean"],
                    "any_content_issue_rate_sd_pct":
                        agg["any_content_issue_rate_of_served_pct"]["sd"],
                    "any_content_issue_rate_ci95_low_pct":
                        agg["any_content_issue_rate_of_served_pct"]["ci95_low"],
                    "any_content_issue_rate_ci95_high_pct":
                        agg["any_content_issue_rate_of_served_pct"]["ci95_high"],
                    "pooled_numerator": pooled["numerator"],
                    "pooled_denominator_served": pooled["denominator"],
                    "pooled_pct": pooled["pct"],
                    "stale_rate_mean_pct": agg["stale_rate_of_served_pct"]["mean"],
                    "deleted_rate_mean_pct": agg["deleted_rate_of_served_pct"]["mean"],
                    "served_any_cache_rate_mean_pct":
                        agg["served_any_cache_rate_of_requests_pct"]["mean"],
                    "mean_cost_units_per_request":
                        agg["mean_cost_units_per_request"]["mean"],
                    "mean_latency_units_per_request":
                        agg["mean_latency_units_per_request"]["mean"],
                    # Two-stage action metrics, pooled over seeds with
                    # denominators stated in docs/metrics-and-claims.md.
                    "action_proposed_pooled":
                        agg["_pooled_rates"]["action_proposed_stale_rate_of_proposed"]["denominator"],
                    "action_proposed_with_stale_state_pooled":
                        agg["_pooled_rates"]["action_proposed_stale_rate_of_proposed"]["numerator"],
                    "action_proposed_stale_rate_pct":
                        agg["_pooled_rates"]["action_proposed_stale_rate_of_proposed"]["pct"],
                    "action_commit_checked_pooled":
                        agg["_pooled_rates"]["action_rejected_at_commit_rate_of_checked"]["denominator"],
                    "action_rejected_at_commit_pooled":
                        agg["_pooled_rates"]["action_rejected_at_commit_rate_of_checked"]["numerator"],
                    "action_recomputed_corrected_pooled":
                        agg["_pooled_rates"]["action_recomputed_corrected_rate_of_rejected"]["numerator"],
                    "action_prevented_by_authorization_pooled":
                        agg["_pooled_rates"]["action_prevented_by_authorization_rate_of_checked"]["numerator"],
                    "action_refused_validation_unavailable_pooled":
                        agg["_pooled_rates"]["action_refused_unavailable_rate_of_proposed"]["numerator"],
                    "action_committed_pooled":
                        agg["_pooled_rates"]["action_committed_rate_of_proposed"]["numerator"],
                    "action_committed_with_stale_state_pooled":
                        agg["_pooled_rates"]["action_committed_stale_rate_of_committed"]["numerator"],
                    "action_unauthorized_committed_pooled":
                        agg["_pooled_rates"]["action_unauthorized_committed_rate_of_committed"]["numerator"],
                    "mean_commit_validation_cost_units_per_proposed":
                        agg["mean_commit_validation_cost_units_per_proposed"]["mean"],
                    "mean_commit_validation_latency_units_per_proposed":
                        agg["mean_commit_validation_latency_units_per_proposed"]["mean"],
                    "mean_commit_recompute_cost_units_per_proposed":
                        agg["mean_commit_recompute_cost_units_per_proposed"]["mean"],
                    "mean_commit_recompute_latency_units_per_proposed":
                        agg["mean_commit_recompute_latency_units_per_proposed"]["mean"],
                })
        return rows, full

    cov_rows, cov_full = sensitivity_rows(
        "coverage", sens["dependency_coverage_pct_sweep"], "coverage_pct")
    write_csv(os.path.join(RESULTS, "sensitivity_coverage.csv"), cov_rows)
    write_json(os.path.join(RESULTS, "sensitivity_coverage.json"), cov_full)

    delay_rows, delay_full = sensitivity_rows(
        "delayx", sens["propagation_delay_multiplier_sweep"],
        "delay_multiplier")
    avail_rows, avail_full = sensitivity_rows(
        "availability", sens["registry_availability_pct_sweep"],
        "availability_pct", sweep_strategies=sens["availability_strategies"])
    write_csv(os.path.join(RESULTS, "sensitivity_delay_availability.csv"),
              [{**r, "sweep": "propagation_delay"} for r in delay_rows]
              + [{**r, "sweep": "registry_availability"} for r in avail_rows])
    write_json(os.path.join(RESULTS, "sensitivity_delay_availability.json"),
               {**delay_full, **avail_full})

    # Claim-to-output map: every headline claim points at a file + metric,
    # with machine-checkable verification entries (file, JSON pointer or CSV
    # column/row selector, expected value, rounding decimals). Verified by
    # scripts/verify_results.py claims.
    def pooled(strategy, rate):
        return aggregates[strategy]["_pooled_rates"][rate]

    def jcheck(pointer, expected, decimals=None):
        check = {"file": "results/aggregate_main.json", "pointer": pointer,
                 "expected": expected}
        if decimals is not None:
            check["decimals"] = decimals
        return check

    def pooled_checks(rate):
        checks = []
        for strategy in strategies:
            value = pooled(strategy, rate)
            base = "%s._pooled_rates.%s" % (strategy, rate)
            checks.append(jcheck(base + ".numerator", value["numerator"]))
            checks.append(jcheck(base + ".denominator", value["denominator"]))
            checks.append(jcheck(base + ".pct", round(value["pct"], 3), 3))
        return checks

    claims = [
        {"claim": "Headline content-issue rate per strategy (stale/deleted/"
                  "unauthorized actually served, % of served requests)",
         "output": "results/aggregate_main.json",
         "metric": "_pooled_rates.any_content_issue_rate_of_served",
         "values": {s: pooled(s, "any_content_issue_rate_of_served")
                    for s in strategies},
         "verification": pooled_checks("any_content_issue_rate_of_served")},
        {"claim": "Unauthorized disclosure actually served is zero in every "
                  "strategy under the identical mandatory entitlement gate; "
                  "prevented disclosures are counted separately. The zero is "
                  "retained under the mandatory gates and is not credited to "
                  "cache coherence or to the commit stage",
         "output": "results/aggregate_main.json",
         "metric": "flag_unauthorized (mean) and "
                   "prevented_disclosure_candidates (mean)",
         "values": {s: {"unauthorized_mean":
                        aggregates[s]["flag_unauthorized"]["mean"],
                        "prevented_mean":
                        aggregates[s]["prevented_disclosure_candidates"]["mean"]}
                    for s in strategies},
         "verification":
             [jcheck("%s.flag_unauthorized.mean" % s, 0) for s in strategies]
             + [jcheck("%s.prevented_disclosure_candidates.mean" % s,
                       round(aggregates[s]["prevented_disclosure_candidates"]["mean"], 1), 1)
                for s in strategies]},
        {"claim": "Pre-commit proposed stale actions per strategy "
                  "(proposal stage only; nothing has committed yet)",
         "output": "results/aggregate_main.json",
         "metric": "_pooled_rates.action_proposed_stale_rate_of_proposed",
         "values": {s: pooled(s, "action_proposed_stale_rate_of_proposed")
                    for s in strategies},
         "verification": pooled_checks(
             "action_proposed_stale_rate_of_proposed")},
        {"claim": "Mandatory commit-time validation outcomes per strategy: "
                  "rejected at commit, recomputed/corrected, prevented by "
                  "final authorization, refused when validation unavailable, "
                  "committed, committed with stale state, unauthorized "
                  "committed (identical stage in all four strategies)",
         "output": "results/aggregate_main.json",
         "metric": "_pooled_rates.action_rejected_at_commit_rate_of_checked, "
                   "_pooled_rates.action_recomputed_corrected_rate_of_rejected, "
                   "_pooled_rates.action_prevented_by_authorization_rate_of_checked, "
                   "_pooled_rates.action_refused_unavailable_rate_of_proposed, "
                   "_pooled_rates.action_committed_rate_of_proposed, "
                   "_pooled_rates.action_committed_stale_rate_of_committed, "
                   "_pooled_rates.action_unauthorized_committed_rate_of_committed",
         "values": {s: {
             "rejected_at_commit": pooled(s, "action_rejected_at_commit_rate_of_checked"),
             "recomputed_corrected": pooled(s, "action_recomputed_corrected_rate_of_rejected"),
             "prevented_by_authorization": pooled(s, "action_prevented_by_authorization_rate_of_checked"),
             "refused_validation_unavailable": pooled(s, "action_refused_unavailable_rate_of_proposed"),
             "committed": pooled(s, "action_committed_rate_of_proposed"),
             "committed_with_stale_state": pooled(s, "action_committed_stale_rate_of_committed"),
             "unauthorized_committed": pooled(s, "action_unauthorized_committed_rate_of_committed")}
             for s in strategies},
         "verification":
             pooled_checks("action_rejected_at_commit_rate_of_checked")
             + pooled_checks("action_recomputed_corrected_rate_of_rejected")
             + pooled_checks("action_prevented_by_authorization_rate_of_checked")
             + pooled_checks("action_refused_unavailable_rate_of_proposed")
             + pooled_checks("action_committed_rate_of_proposed")
             + pooled_checks("action_committed_stale_rate_of_committed")
             + pooled_checks("action_unauthorized_committed_rate_of_committed")},
        {"claim": "Commit-validation and commit-recompute cost/latency "
                  "(arbitrary simulation units, mean per proposed action)",
         "output": "results/aggregate_main.json",
         "metric": "mean_commit_validation_cost_units_per_proposed, "
                   "mean_commit_validation_latency_units_per_proposed, "
                   "mean_commit_recompute_cost_units_per_proposed, "
                   "mean_commit_recompute_latency_units_per_proposed",
         "values": {s: {
             "validation_cost": aggregates[s]["mean_commit_validation_cost_units_per_proposed"]["mean"],
             "validation_latency": aggregates[s]["mean_commit_validation_latency_units_per_proposed"]["mean"],
             "recompute_cost": aggregates[s]["mean_commit_recompute_cost_units_per_proposed"]["mean"],
             "recompute_latency": aggregates[s]["mean_commit_recompute_latency_units_per_proposed"]["mean"]}
             for s in strategies},
         "verification": [
             jcheck("%s.%s.mean" % (s, key),
                    round(aggregates[s][key]["mean"], 4), 4)
             for s in strategies for key in (
                 "mean_commit_validation_cost_units_per_proposed",
                 "mean_commit_validation_latency_units_per_proposed",
                 "mean_commit_recompute_cost_units_per_proposed",
                 "mean_commit_recompute_latency_units_per_proposed")]},
        {"claim": "Model/prompt mismatch and KV deployment mismatch are "
                  "separate from the headline content rate",
         "output": "results/aggregate_main.json",
         "metric": "_pooled_rates.model_prompt_mismatch_rate_of_served, "
                   "_pooled_rates.kv_deployment_mismatch_rate_of_served",
         "values": {s: {"model_prompt": pooled(
                        s, "model_prompt_mismatch_rate_of_served"),
                        "kv": pooled(s, "kv_deployment_mismatch_rate_of_served")}
                    for s in strategies},
         "verification":
             pooled_checks("model_prompt_mismatch_rate_of_served")
             + pooled_checks("kv_deployment_mismatch_rate_of_served")},
        {"claim": "Dependency-coverage sensitivity (100/99/98/95/90%)",
         "output": "results/sensitivity_coverage.csv",
         "metric": "any_content_issue_rate_mean_pct by coverage_pct/strategy",
         "values": cov_rows,
         "verification": [
             {"file": "results/sensitivity_coverage.csv",
              "column": "any_content_issue_rate_mean_pct",
              "where": {"coverage_pct": str(row["coverage_pct"]),
                        "strategy": row["strategy"]},
              "expected": round(row["any_content_issue_rate_mean_pct"], 3),
              "decimals": 3} for row in cov_rows]},
        {"claim": "Propagation-delay and registry-availability sensitivity "
                  "(availability swept for all four strategies because "
                  "commit-time validation needs the authoritative service)",
         "output": "results/sensitivity_delay_availability.csv",
         "metric": "any_content_issue_rate_mean_pct by sweep/strategy; "
                   "action_refused_validation_unavailable_pooled by "
                   "availability/strategy",
         "values": delay_rows + avail_rows,
         "verification":
             [{"file": "results/sensitivity_delay_availability.csv",
               "column": "any_content_issue_rate_mean_pct",
               "where": {"sweep": "propagation_delay",
                         "delay_multiplier": str(row["delay_multiplier"]),
                         "strategy": row["strategy"]},
               "expected": round(row["any_content_issue_rate_mean_pct"], 3),
               "decimals": 3} for row in delay_rows]
             + [{"file": "results/sensitivity_delay_availability.csv",
                 "column": "action_refused_validation_unavailable_pooled",
                 "where": {"sweep": "registry_availability",
                           "availability_pct": str(row["availability_pct"]),
                           "strategy": row["strategy"]},
                 "expected": row["action_refused_validation_unavailable_pooled"]}
                for row in avail_rows]},
        {"claim": "Paired per-seed differences vs ttl_only on identical traces",
         "output": "results/paired_differences.csv",
         "metric": "mean/sd/ci95 of per-seed differences",
         "values": "see file",
         "verification": [
             {"file": "results/paired_differences.csv", "column": "mean",
              "where": {"strategy": row["strategy"], "metric": row["metric"]},
              "expected": round(row["mean"], 4), "decimals": 4}
             for row in paired
             if row["metric"] in (
                 "any_content_issue_rate_of_served_pct",
                 "action_proposed_stale_rate_of_proposed_pct",
                 "action_committed_rate_of_proposed_pct")]},
        {"claim": "Deterministic delayed-event / repopulation / revocation / "
                  "KV / registry-outage / unknown-dependency / commit-stage "
                  "scenarios match known expected outcomes",
         "output": "results/deterministic_scenarios.json",
         "metric": "expected vs observed per scenario/strategy",
         "values": "%d checks passed" % len(scenario_records),
         "verification": [
             {"file": "results/deterministic_scenarios.json",
              "pointer": "length", "expected": len(scenario_records)}]},
        {"claim": "Identical workload replayed across strategies",
         "output": "results/traces/manifest.json",
         "metric": "sha256_uncompressed_jsonl per seed",
         "values": {str(seed): manifest["traces"][str(seed)][
                        "sha256_uncompressed_jsonl"] for seed in seeds},
         "verification": [
             {"file": "results/traces/manifest.json",
              "pointer": "traces.%d.sha256_uncompressed_jsonl" % seed,
              "expected": manifest["traces"][str(seed)][
                  "sha256_uncompressed_jsonl"]} for seed in seeds]},
    ]
    write_json(os.path.join(RESULTS, "claim_to_output_map.json"), claims)
    write_json(os.path.join(RESULTS, "run_log.json"), log)
    print("aggregation written to results/", flush=True)

    for strategy in strategies:
        p = pooled(strategy, "any_content_issue_rate_of_served")
        print("%-32s content issues %d/%d served = %.3f%% pooled"
              % (strategy, p["numerator"], p["denominator"], p["pct"]))
        prop = pooled(strategy, "action_proposed_stale_rate_of_proposed")
        rej = pooled(strategy, "action_rejected_at_commit_rate_of_checked")
        cor = pooled(strategy, "action_recomputed_corrected_rate_of_rejected")
        prev = pooled(strategy, "action_prevented_by_authorization_rate_of_checked")
        ref = pooled(strategy, "action_refused_unavailable_rate_of_proposed")
        com = pooled(strategy, "action_committed_rate_of_proposed")
        stale_com = pooled(strategy, "action_committed_stale_rate_of_committed")
        unauth_com = pooled(strategy, "action_unauthorized_committed_rate_of_committed")
        print("%-32s actions proposed stale %d/%d; rejected at commit "
              "%d/%d checked; corrected %d/%d rejected; prevented by "
              "authorization %d; refused unavailable %d; committed %d/%d "
              "proposed; committed stale %d; unauthorized committed %d"
              % (strategy, prop["numerator"], prop["denominator"],
                 rej["numerator"], rej["denominator"],
                 cor["numerator"], cor["denominator"], prev["numerator"],
                 ref["numerator"], com["numerator"], com["denominator"],
                 stale_com["numerator"], unauth_com["numerator"]))


if __name__ == "__main__":
    main()
