# Examples

`coherence/examples/RetailReturnWindowExample.java` is the runnable retail trace: policy v17 allows 30 days, policy v18 allows 14 days, a 21-day purchase is requested, invalidation is delayed, the cached v17 answer is rejected at validation, and the refund service performs a final eligibility check before any refund. On validation outage it returns a safe no-promise message.

Build and run from the repository root:

```sh
./java/build.sh
java -cp java/out coherence.examples.RetailReturnWindowExample
```

Cross-layer deterministic traces for updates, deletion, revocation, redeployment, stale-memory repopulation and registry outage are in `simulator/scenarios.py` and `results/deterministic_scenarios.json`.
