#!/usr/bin/env python3
"""Reproduce all results and figures from configs/.

Usage: python3 scripts/reproduce.py
Runs deterministic scenarios, regenerates and saves the per-seed traces,
replays every strategy/sensitivity scenario, aggregates, verifies
deterministic replay, and regenerates Figure 4 and Figure 5.
Simulator/benchmark: Python standard library only. Charts: matplotlib.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    for script in ["run_benchmark.py", "make_charts.py"]:
        print("== %s ==" % script, flush=True)
        subprocess.run([sys.executable, os.path.join(ROOT, "scripts", script)],
                       check=True, cwd=ROOT)
    expected = [
        "results/traces/manifest.json", "results/raw_runs.csv",
        "results/aggregate_main.csv", "results/aggregate_main.json",
        "results/paired_differences.csv", "results/sensitivity_coverage.csv",
        "results/sensitivity_delay_availability.csv",
        "results/deterministic_scenarios.json",
        "results/claim_to_output_map.json",
        "docs/figures/figure4-benchmark.png",
        "docs/figures/figure4-benchmark.svg",
        "docs/figures/figure5-sensitivity.png",
        "docs/figures/figure5-sensitivity.svg",
    ]
    missing = [p for p in expected if not os.path.exists(os.path.join(ROOT, p))]
    if missing:
        sys.exit("missing expected outputs: %s" % missing)
    print("all expected outputs present (%d files checked)" % len(expected))


if __name__ == "__main__":
    main()
