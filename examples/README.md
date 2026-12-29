# Examples

`coherence/examples/ContractorAccessExample.java` is the runnable contractor-access trace: access policy v17 makes project documents accessible for 30 days after project end, v18 shortens that to 14 days with no grandfathering, and a contractor whose project ended 21 days ago asks an AI assistant for a project document. Invalidation is delayed, the stale v17 answer is rejected at validation, and the authoritative access service performs a final authorization check before any access grant or document opening, and denies it. On validation outage it gives a safe message that access cannot be verified yet, grants nothing and opens nothing, and offers to retry or escalate.

Build and run from the repository root:

```sh
./java/build.sh
java -cp java/out coherence.examples.ContractorAccessExample
```

Cross-layer deterministic traces for updates, deletion, revocation, redeployment, stale-memory repopulation and registry outage are in `simulator/scenarios.py` and `results/deterministic_scenarios.json`.
