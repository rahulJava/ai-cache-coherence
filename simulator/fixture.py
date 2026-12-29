"""Deterministic benchmark regression fixture.

A small, fixed configuration (seeds, requests per seed, dependency
coverage, registry availability, propagation-delay multiplier) replayed
under all four strategies on identical traces. Expected trace digests and
reference metrics live in configs/regression_fixture.json: integer metrics
must match exactly, float metrics within the stated tolerance. This is a
regression fixture, not a reproduction of the full benchmark and not a
production measurement; all data is synthetic.
"""
import json
import os

from .engine import replay
from .metrics import flatten
from .trace import generate_trace, trace_hash

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURE_PATH = os.path.join(ROOT, "configs", "regression_fixture.json")


def load_fixture(path=FIXTURE_PATH):
    with open(path) as fh:
        return json.load(fh)


def run_fixture(fixture):
    """Return (trace_digests, pooled_by_strategy) for the fixture config."""
    workload = fixture["workload"]
    replay_cfg = {
        "coverage_pct": fixture["replay"]["coverage_pct"],
        "delay_multiplier": fixture["replay"]["delay_multiplier"],
        "availability_pct": fixture["replay"]["availability_pct"],
        "ttl_ticks": workload["ttl_ticks"],
        "short_ttl_divisor": workload["short_ttl_divisor"],
    }
    digests = {}
    pooled = {strategy: {} for strategy in fixture["strategies"]}
    for seed in workload["seeds"]:
        trace = generate_trace(seed, workload)
        digests[str(seed)] = trace_hash(trace)
        for strategy in fixture["strategies"]:
            record = {"scenario": "regression_fixture", "seed": seed,
                      "strategy": strategy, "trace_hash": digests[str(seed)],
                      "coverage_pct": replay_cfg["coverage_pct"],
                      "delay_multiplier": replay_cfg["delay_multiplier"],
                      "availability_pct": replay_cfg["availability_pct"],
                      **replay(trace, strategy, replay_cfg)}
            flat = flatten(record)
            for key in fixture["reference_metrics"]:
                pooled[strategy][key] = pooled[strategy].get(key, 0) + flat[key]
    return digests, pooled


def check_fixture(fixture=None):
    """Raise AssertionError on any digest/metric mismatch; return summary."""
    fixture = fixture or load_fixture()
    digests, pooled = run_fixture(fixture)
    expected = fixture["expected"]
    if digests != expected["trace_sha256"]:
        raise AssertionError("fixture trace digests differ: %r != %r"
                             % (digests, expected["trace_sha256"]))
    tolerance = fixture["float_tolerance"]
    for strategy, metrics in expected["pooled_by_strategy"].items():
        for key, want in metrics.items():
            got = pooled[strategy][key]
            if isinstance(want, int):
                if got != want:
                    raise AssertionError(
                        "fixture %s/%s: expected exact %r, got %r"
                        % (strategy, key, want, got))
            elif abs(got - want) > tolerance:
                raise AssertionError(
                    "fixture %s/%s: expected %r +/- %r, got %r"
                    % (strategy, key, want, tolerance, got))
    return {"seeds": fixture["workload"]["seeds"],
            "requests_per_seed": fixture["workload"]["requests_per_seed"],
            "strategies": fixture["strategies"],
            "trace_sha256": digests, "pooled_by_strategy": pooled}
