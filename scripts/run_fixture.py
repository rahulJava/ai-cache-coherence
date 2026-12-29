#!/usr/bin/env python3
"""Run the deterministic benchmark regression fixture.

Usage: python3 scripts/run_fixture.py
Fixed small config (configs/regression_fixture.json): all four strategies
replay identical traces; trace digests and integer reference metrics must
match exactly, floats within the stated tolerance. This is a regression
fixture, not a full-benchmark reproduction. Synthetic data only.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from simulator.fixture import check_fixture  # noqa: E402


def main():
    summary = check_fixture()
    print("benchmark regression fixture: seeds %s, %d requests/seed, "
          "strategies %s, trace digests and reference metrics match"
          % (summary["seeds"], summary["requests_per_seed"],
             ", ".join(summary["strategies"])))
    for strategy, metrics in summary["pooled_by_strategy"].items():
        print("%-32s proposed %d (stale %d), rejected at commit %d, "
              "corrected %d, prevented by authorization %d, refused "
              "unavailable %d, committed %d, committed stale %d, "
              "unauthorized committed %d"
              % (strategy, metrics["action_proposed"],
                 metrics["action_proposed_with_stale_state"],
                 metrics["action_rejected_at_commit"],
                 metrics["action_recomputed_corrected"],
                 metrics["action_prevented_by_authorization"],
                 metrics["action_commit_refused_validation_unavailable"],
                 metrics["action_committed"],
                 metrics["action_committed_with_stale_state"],
                 metrics["action_unauthorized_committed"]))


if __name__ == "__main__":
    main()
