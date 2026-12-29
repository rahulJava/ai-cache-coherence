# Why AI Systems Need Cache Coherence

Author: Rahul Ratra

Companion repository for the article of the same name. It contains a corrected Python simulator, a dependency-free Java reference implementation, deterministic tests, figures, raw and aggregate results, and claim-to-output mapping.

The central question is: when a fact changes, how do we identify and invalidate every cached answer, memory, derived conclusion and pending action that depended on it?

## Quick start

Requirements: Python 3.12+ for the simulator (standard library only; CI uses 3.12), matplotlib only for charts (pinned in `requirements.txt`), and JDK 21 for the Java reference implementation (CI uses Temurin 21). Commands below use explicit `bash` so they also work from a downloaded release archive where executable bits may not be preserved.

```sh
bash scripts/smoke.sh
bash scripts/reproduce.sh --quick  # smoke-level checks only, not full reproduction
python3 -m unittest discover -s tests -p 'test_*.py' -v
bash java/test.sh
```

Run the contractor-access example after the Java tests:

```sh
java -cp java/out coherence.examples.ContractorAccessExample
```

## Full reproduction

```sh
python3 -m pip install -r requirements.txt
bash scripts/reproduce.sh
```

This regenerates saved traces, replays four strategies over identical traces, aggregates paired results, verifies deterministic replay, and redraws Figures 4 and 5. This is the full reproduction; `--quick` runs smoke-level checks only and does not regenerate the benchmark. Expected headline output is documented in `docs/metrics-and-claims.md`; raw runs are in `results/raw/`, aggregates in `results/aggregate_main.csv`, and every article number maps through `results/claim_to_output_map.json`.

## Layout

- `simulator/` trace generation, replay engine, metrics, deterministic scenarios
- `configs/` workload, TTL, strategy, seed, coverage, delay and availability settings
- `java/` reference implementation and build/test scripts
- `examples/` runnable contractor-access example
- `tests/` Python tests and Java test harness
- `results/` traces, raw runs, aggregates, paired differences, sensitivity tables
- `scripts/` benchmark, chart, smoke and reproduction commands
- `docs/` article draft, architecture, protocol guarantees, metrics, figures, UML, references

## Boundaries and limitations

The Python simulator is a synthetic mechanism test, not a production benchmark. Ticks and cost/latency units are invented. The Java code is a reference implementation of validation, invalidation, claim handling, authorization and compatible routing; it is not a production cache, identity system, event bus or access-grant service. Mandatory tenant and entitlement checks, and an authoritative commit-time validation stage for consequential actions, are identical across simulator strategies, so no authorization or committed-action benefit is claimed for coherence; strategies differ in how much stale work reaches that final gate. Missing dependency lineage defaults to unknown in the Java implementation and is never reused for sensitive or consequential requests. Dependency coverage is the binding constraint in the sensitivity analysis.

## Troubleshooting

- If `java` is not found, install JDK 21 or set `JAVA_HOME` to its directory.
- If charts fail, install `requirements.txt`; simulator and tests do not need matplotlib.
- If results differ, check `results/traces/manifest.json` hashes and use the committed configs and seeds.

## License

MIT. See `LICENSE`.
