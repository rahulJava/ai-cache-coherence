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
            for strategy in sens["strategies"]:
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

    def sensitivity_rows(prefix, values, label):
        rows, full = [], {}
        for value in values:
            scenario = prefix + str(value)
            for strategy in sens["strategies"]:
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
        "availability_pct")
    write_csv(os.path.join(RESULTS, "sensitivity_delay_availability.csv"),
              [{**r, "sweep": "propagation_delay"} for r in delay_rows]
              + [{**r, "sweep": "registry_availability"} for r in avail_rows])
    write_json(os.path.join(RESULTS, "sensitivity_delay_availability.json"),
               {**delay_full, **avail_full})

    # Claim-to-output map: every headline claim points at a file + metric.
    def pooled(strategy, rate):
        return aggregates[strategy]["_pooled_rates"][rate]

    claims = [
        {"claim": "Headline content-issue rate per strategy (stale/deleted/"
                  "unauthorized actually served, % of served requests)",
         "output": "results/aggregate_main.json",
         "metric": "_pooled_rates.any_content_issue_rate_of_served",
         "values": {s: pooled(s, "any_content_issue_rate_of_served")
                    for s in strategies}},
        {"claim": "Unauthorized disclosure actually served is zero in every "
                  "strategy under the identical mandatory entitlement gate; "
                  "prevented disclosures are counted separately",
         "output": "results/aggregate_main.json",
         "metric": "flag_unauthorized (mean) and "
                   "prevented_disclosure_candidates (mean)",
         "values": {s: {"unauthorized_mean":
                        aggregates[s]["flag_unauthorized"]["mean"],
                        "prevented_mean":
                        aggregates[s]["prevented_disclosure_candidates"]["mean"]}
                    for s in strategies}},
        {"claim": "Model/prompt mismatch and KV deployment mismatch are "
                  "separate from the headline content rate",
         "output": "results/aggregate_main.json",
         "metric": "_pooled_rates.model_prompt_mismatch_rate_of_served, "
                   "_pooled_rates.kv_deployment_mismatch_rate_of_served",
         "values": {s: {"model_prompt": pooled(
                        s, "model_prompt_mismatch_rate_of_served"),
                        "kv": pooled(s, "kv_deployment_mismatch_rate_of_served")}
                    for s in strategies}},
        {"claim": "Dependency-coverage sensitivity (100/99/98/95/90%)",
         "output": "results/sensitivity_coverage.csv",
         "metric": "any_content_issue_rate_mean_pct by coverage_pct/strategy",
         "values": cov_rows},
        {"claim": "Propagation-delay and registry-availability sensitivity",
         "output": "results/sensitivity_delay_availability.csv",
         "metric": "any_content_issue_rate_mean_pct by sweep/strategy",
         "values": delay_rows + avail_rows},
        {"claim": "Paired per-seed differences vs ttl_only on identical traces",
         "output": "results/paired_differences.csv",
         "metric": "mean/sd/ci95 of per-seed differences",
         "values": "see file"},
        {"claim": "Deterministic delayed-event / repopulation / revocation / "
                  "KV / registry-outage / unknown-dependency scenarios match "
                  "known expected outcomes",
         "output": "results/deterministic_scenarios.json",
         "metric": "expected vs observed per scenario/strategy",
         "values": "%d checks passed" % len(scenario_records)},
        {"claim": "Identical workload replayed across strategies",
         "output": "results/traces/manifest.json + trace_hash in every "
                   "results/raw/*.json",
         "metric": "sha256_uncompressed_jsonl per seed",
         "values": {str(seed): manifest["traces"][str(seed)][
                        "sha256_uncompressed_jsonl"] for seed in seeds}},
    ]
    write_json(os.path.join(RESULTS, "claim_to_output_map.json"), claims)
    write_json(os.path.join(RESULTS, "run_log.json"), log)
    print("aggregation written to results/", flush=True)

    for strategy in strategies:
        p = pooled(strategy, "any_content_issue_rate_of_served")
        print("%-32s content issues %d/%d served = %.3f%% pooled"
              % (strategy, p["numerator"], p["denominator"], p["pct"]))


if __name__ == "__main__":
    main()
