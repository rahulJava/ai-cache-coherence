# Release v1.1.0

Corrective release accompanying "Why AI Systems Need Cache Coherence" by Rahul Ratra. Version 1.1.0 rather than 1.0.1 because the simulator gains a significant new capability: an authoritative commit-time validation stage with separate action metrics. The v1.0.0 release and tag are preserved unchanged.

- Corrected Java provenance handling: missing or null lineage defaults to UNKNOWN, never COMPLETE; empty dependencies are not independence; scoped verified independence enforced; 134 Java checks pass.
- Simulator commit-time validation: mandatory final authorization identical across all four strategies, with proposed / rejected / corrected / refused / committed action metrics reported separately. Committed stale and unauthorized committed actions are zero in every strategy as a property of the shared commit stage; proposal-stage differences are preserved.
- Benchmark costs now include commit validation: 5.14 / 11.01 / 5.41 / 5.88 synthetic units per request. Content issue rates and cache reuse are unchanged from v1.0.0.
- Deterministic benchmark regression fixture, claim-to-output verification (11 claims, 204 values), result-consistency and documentation checks in CI with named steps.
- Figures renumbered by first appearance (dependency graph, architecture, sequence, benchmark, sensitivity), redesigned dependency graph and sequence alternative branch, charts regenerated programmatically from result files.
- Article editorial refinement: comparison table, residual-failure explanation, Java excerpt aligned with the tested Validator, three references retained.

Simulation results are synthetic mechanism tests, not production measurements.
