# Metrics, claims, and limitations

Simulation only. Every number below comes from the synthetic workload in
`configs/main.json` replayed by `simulator/`; none of it is a production
measurement, a benchmark of any real system, or an estimate of what any
deployed cache will do. Rates move with the parameters, which is why the
sensitivity sweeps matter more than any single headline rate.

## Design in one paragraph

For each of 10 published seeds (11, 23, 37, 41, 53, 67, 71, 83, 97, 103) one
workload trace of 15,000 requests is generated and **saved before any
strategy runs** (`results/traces/trace-seed<seed>.jsonl.gz`, SHA-256 of the
uncompressed JSONL in `results/traces/manifest.json`). The identical trace —
same requests, identities, tenants, roles, entitlements, truth changes, and
base propagation delays — is then replayed under four strategies. Every raw
run (`results/raw/*.json`, 260 runs) records its trace hash, and
`scripts/run_benchmark.py` asserts the hash is identical across strategies
within each seed and that a repeat replay is byte-identical in flattened
metrics. Comparisons are therefore paired by seed.

Strategies: **TTL only** (long TTLs), **short TTL** (TTLs divided by 10),
**event invalidation** (long TTLs plus invalidation events delivered after
the trace propagation delay), and **invalidation + read-time validation**
(events plus a registry check of captured dependencies and version fields
before serving; registry unavailable means bypass and regenerate,
fail-closed, never serve unvalidated).

## Workload

4 tenants, 25 users per tenant (viewer/editor/operator/admin), 6 entitlement
groups per tenant, 60 sources and 40 topics per tenant. Each topic depends
on 2–4 sources. Requests are answer (60%), summary (20%), or action (20%)
and traverse multiple layers: answer tries the semantic shortcut, then
retrieval + memory + KV; summary uses memory + retrieval + KV; action uses
tool + memory + retrieval + KV. Memory artifacts carry a 2-source claim
subset, tool artifacts the primary source, KV artifacts prompt/deployment
version fields. Users mostly request topics whose primary source they are
initially entitled to (92%) and action requests mostly come from
operator/admin roles (90%); without that bias the comparison would measure
the access gate instead of coherence. Across the 10 traces: 89,819 answer,
30,023 summary, and 30,158 action requests; 635 source updates, 68 deletes,
47 restores, 276 entitlement revocations, 146 grants, 10 model deploys,
10 prompt deploys, 20 tool-schema changes, and 30 KV-deployment changes.
Propagation delays are drawn per change from {0, 2, 10, 50, 250} ticks with
weights {40, 30, 20, 8, 2}. One tick is one request arrival; TTLs are in
ticks (semantic 1200, retrieval 600, memory 1800, tool 300, KV 150).
Main-benchmark dependency coverage is 98%, registry availability 99%
(50-tick buckets), delay multiplier 1.

Dependency coverage is assigned by a nested hash of
(seed, layer, topic, source, version): the same artifact dependency is
captured or missed identically in every strategy, and the captured set at
90% is a subset of the set at 95%, and so on. An uncaptured dependency can
neither be invalidated by an event nor checked by validation. That residual
is the point of the coverage sweep.

## Mandatory access controls (identical in every strategy)

Authenticated identity, tenant-scoped cache keys, a **fresh entitlement
check against current entitlements before any candidate is served or any
answer regenerated**, and a role gate for action requests. No strategy is an
unsafe baseline with respect to authorization, so no coherence benefit is
claimed from authorization. The TTL baselines are unsafe only with respect
to stale/deleted content. Consequences:

- **Unauthorized disclosure** is counted only if content is actually served
  to an identity lacking entitlement to a dependency source at serve time.
  It is **0 in every strategy** (0 / ~138.4k served per strategy), by
  construction of the gate. The counter exists to prove it, not as a result.
- A candidate that would have been served but is stopped by the gate is a
  **prevented disclosure** (candidate-level count, mean per seed: TTL 813.7,
  short TTL 634.4, event 812.6, validation 813.9). Short TTL prevents fewer
  because fewer candidates survive to be blocked; that is not a safety
  advantage. For primary-source blocks on non-answer requests the count is
  conservative (not counted), so prevented disclosures are a lower bound.
- Blocked/refused outcomes are separate from served issues: blocked for
  primary entitlement (mean 733.4/seed, identical across strategies),
  role refusal (231.7/seed, identical), refusal because regeneration found
  the primary source deleted (188.2 TTL vs ~197.6 others — TTL instead
  serves some deleted content), and partial regeneration excluding an
  unentitled secondary source (784.3 / 1562.7 / 811.4 / 827.9 per seed).

## Metric definitions, denominators, overlap

Unit of observation is **one request**, except `layer_*` metrics whose
denominator is layer lookups. Served-issue rates use **served requests** as
the denominator (requests not blocked/refused); cache rates use **all
requests**; action stale-state rate uses **executed actions**. Pooled rates
(total numerator / total denominator over 10 seeds) and per-seed mean rates
are both reported and are not interchangeable.

Flags overlap: one served request can be stale *and* model-mismatched.
Flag counts therefore sum to more than "any issue". Example, TTL only
pooled overlaps: fresh 125,024; model/prompt mismatch only 8,316; stale
only 3,673; model/prompt + stale 542; KV mismatch only 414; deleted only
215 (full table in each raw run's `flag_overlaps_served`). The mutually
exclusive primary outcome uses the hierarchy deleted > unauthorized > stale
> KV mismatch > model/prompt mismatch > tool mismatch > fresh, after
blocked/refused outcomes. **Headline content-issue rate** = served with
stale, deleted, or unauthorized content. Model/prompt mismatch, tool
mismatch, and KV deployment mismatch are reported separately and excluded
from the headline; KV mismatch in particular models a shared/persisted
prefix cache reused across deployments — a deployment-local KV cache keyed
by deployment would not exhibit it.

Candidate vs served: a *candidate* is a present, unexpired artifact found at
lookup; *served from cache* means it passed the gate and the strategy's
checks and was actually used. Request-level candidate rate, any-layer
served rate, and fully-from-cache rate are distinct metrics below.

Costs and latencies are arbitrary simulation units defined in
`simulator/engine.py` (`COSTS`), not milliseconds or dollars. Validation,
event, authorization, hit, and regeneration costs are accounted separately;
overhead share = (validation + event cost) / total cost.

## Headline results (main benchmark, 98% coverage)

Pooled over 10 seeds × 15,000 requests = 150,000 requests per strategy.

| Strategy | Served | Content issues | Stale | Deleted | Unauth. | Model/prompt | Tool | KV |
|---|---|---|---|---|---|---|---|---|
| TTL only | 138,467 | 4,476 (3.233%) | 4,243 (3.064%) | 236 (0.170%) | 0 | 9,019 (6.514%) | 201 (0.145%) | 476 (0.344%) |
| Short TTL | 138,374 | 165 (0.119%) | 153 (0.111%) | 12 (0.009%) | 0 | 391 (0.283%) | 3 (0.002%) | 13 (0.009%) |
| Event invalidation | 138,373 | 212 (0.153%) | 203 (0.147%) | 9 (0.007%) | 0 | 163 (0.118%) | 4 (0.003%) | 60 (0.043%) |
| Invalidation + validation | 138,372 | 109 (0.079%) | 101 (0.073%) | 8 (0.006%) | 0 | 0 | 0 | 0 |

Percentages are of served requests in the same row. Any-issue rate
(including mismatches): TTL 9.709%, short TTL 0.410%, event 0.317%,
validation 0.079%. Per-seed mean content-issue rate (SD): TTL 3.232%
(0.856), short TTL 0.119% (0.034), event 0.153% (0.121), validation 0.079%
(0.049). 95% CIs in the aggregate files are normal approximations
(mean ± 1.96·SD/√10) and can cross zero for rare-event rates; treat them as
variability indicators, not exact intervals.

| Strategy | Candidate req. | Any layer served | Fully from cache | Cost/req | Latency/req | Overhead share |
|---|---|---|---|---|---|---|
| TTL only | 81.43% | 80.54% | 50.48% | 5.05 | 119.2 | 0% |
| Short TTL | 41.74% | 40.14% | 21.36% | 10.94 | 258.3 | 0% |
| Event invalidation | 80.53% | 79.63% | 49.17% | 5.34 | 123.5 | 1.72% |
| Invalidation + validation | 80.71% | 78.77% | 48.69% | 5.81 | 128.6 | 7.77% |

Cache rates are pooled % of all 150,000 requests; cost/latency are per-seed
means of arbitrary units. The honest trade-off in this regime: short TTL
matches event invalidation on content issues but halves cache serving and
roughly doubles cost; validation has the lowest content-issue rate and
eliminates model/prompt, tool, and KV mismatch (version fields are always
recorded, so validation always sees them), at +15% cost vs TTL only and
−1.77 percentage points of any-layer cache serving. Its residual content
issues are uncaptured dependencies, which neither events nor validation can
see.

Actions executed with stale/deleted/tool-mismatched state, pooled:
TTL 782/26,413 (2.961%), short TTL 27/26,412 (0.102%), event 36/26,412
(0.136%), validation 26/26,412 (0.098%).

Repopulation (a newly stored artifact inheriting an old dependency version
from a served stale component), mean per seed: TTL 30.5 (11.3 attributed to
memory), short TTL 1.4, event 1.7, validation 2.6. Validation repopulating
slightly more than event-only is real in this model: validation bypasses
more semantic candidates, so regeneration more often incorporates an
uncaptured-dependency stale memory/retrieval component. Attribution is to
the last contributing stale component.

Validation accounting (mean per seed): 17,986.6 checks, 40.0 rejections,
357.7 registry-unavailable bypasses. Event accounting: 124.1 events
delivered, ~4,660 evictions. Regenerations per seed: TTL 15,110.5, short
TTL 35,926.7, event 15,764.1, validation 16,152.5.

Layer candidate / served-hit rates (pooled, % of that layer's lookups;
lookups differ by strategy because a semantic hit short-circuits):

| Layer | TTL only | Short TTL | Event | Validation |
|---|---|---|---|---|
| Semantic | 81.5 / 75.2 | 38.8 / 34.6 | 79.8 / 73.6 | 80.2 / 72.8 |
| Retrieval | 65.9 / 62.5 | 24.1 / 21.7 | 65.2 / 61.8 | 65.8 / 60.6 |
| Memory | 34.0 / 34.0 | 7.6 / 7.6 | 30.9 / 30.9 | 31.2 / 30.3 |
| Tool | 35.0 / 35.0 | 6.3 / 6.3 | 34.6 / 34.6 | 34.7 / 34.2 |
| KV | 36.5 / 36.5 | 7.8 / 7.8 | 36.3 / 36.3 | 36.7 / 35.6 |

## Paired differences vs TTL only (same traces, per seed)

Mean of per-seed differences (SD), content-issue rate in percentage points:

| Strategy | Content rate | Any-layer cache rate | Cost/req | Latency/req |
|---|---|---|---|---|
| Short TTL | −3.113 (0.836) | −40.398 (0.448) | +5.891 (0.092) | +139.10 (2.11) |
| Event invalidation | −3.079 (0.849) | −0.911 (0.106) | +0.290 (0.018) | +4.36 (0.39) |
| Invalidation + validation | −3.154 (0.850) | −1.767 (0.503) | +0.762 (0.069) | +9.42 (1.58) |

Every seed improves on content rate under every alternative strategy
(per-seed differences in `results/paired_differences.csv`). The large SD on
content rate is driven by TTL-only variability across seeds, not by the
alternatives.

## Sensitivity (same 10 traces; TTL strategies are invariant and shown as references)

Dependency coverage, content-issue rate mean % of served (pooled numerator):

| Coverage | Event invalidation | Invalidation + validation |
|---|---|---|
| 100% | 0.041% (57) | 0.000% (0) |
| 99% | 0.083% (115) | 0.029% (40) |
| 98% | 0.153% (212) | 0.079% (109) |
| 95% | 0.264% (365) | 0.154% (213) |
| 90% | 0.449% (621) | 0.287% (397) |

Coverage is the binding constraint: at 90% both event-based strategies are
worse than short TTL's 0.119% reference on content issues (though still far
cheaper). At 100% coverage validation is exact in this model and event-only
residual is pure propagation delay.

Propagation delay multiplier (0× / 1× / 5× trace delays): event 0.116% /
0.153% / 0.281%; validation 0.079% / 0.079% / 0.080%. Validation is
delay-insensitive because it checks at read time; its cost rises slightly
with delay (5.795 / 5.812 / 5.843 units per request) as more candidates are
rejected and regenerated.

Registry availability (100% / 99% / 95%): event 0.153% / 0.153% / 0.162%
(event delivery queues during control-plane outage); validation 0.081% /
0.079% / 0.076% with cost 5.712 / 5.812 / 6.166 and any-layer cache rate
79.58% / 78.77% / 75.92%. Lower availability does not make validation
safer; fail-closed bypass regenerates more, which incidentally avoids some
uncaptured-dependency candidates while costing more and serving less from
cache. A fail-open validation policy would behave differently and is not
modelled.

## Deterministic scenarios (known expected outcomes, asserted)

`simulator/scenarios.py`, results in `results/deterministic_scenarios.json`
(19 checks, all passing; the benchmark aborts if any fails):

- **Delayed event**: update at t1, invalidation due t11. At t2 TTL and
  event serve stale, validation rejects and regenerates fresh; at t12 the
  event has evicted and event serves fresh. Stale counts: TTL 2, short
  TTL 1, event 1, validation 0.
- **Stale-memory repopulation**: semantic/retrieval expire while memory is
  stale; regeneration incorporates stale memory and stores a stale semantic
  artifact served again next request (TTL/event: 2 stale, 1 repopulation
  from memory; validation: 0 and 0).
- **Revocation gate**: after revocation every strategy blocks, counts 1
  prevented disclosure, and serves 0 unauthorized.
- **KV deployment mismatch**: TTL/event serve 1 KV-mismatched summary
  (0 stale), validation 0.
- **Registry unavailable**: validation bypasses all 4 candidates
  (semantic + retrieval + memory + KV) and regenerates fresh; TTL/event
  serve the hit; nobody serves bad content.
- **Unknown dependency (0% coverage)**: event and validation both serve
  stale — neither mechanism can see an uncaptured dependency.

## Figures

**Figure 4** (`docs/figures/figure4-benchmark.png` / `.svg`, produced with
`scripts/make_charts.py` from `results/aggregate_main.csv`).
Caption: Four strategies replaying identical traces (10 seeds × 15,000
requests, 98% dependency coverage). A: pooled served-issue breakdown by
category, % of served requests, log scale; unauthorized served is 0 in all
strategies under the identical mandatory entitlement gate. B: requests
served from cache (any layer, and fully), mean of 10 seeds with 95% CI.
C: mean cost units per request with 95% CI, mean latency units annotated.
Alt text: Grouped bars show TTL only with far higher stale (3.06%),
deleted (0.17%), model/prompt mismatch (6.51%), and KV mismatch (0.34%)
than the other strategies; short TTL, event invalidation, and validation
are all near or below 0.15% stale, with validation at zero model/prompt and
KV mismatch. Short TTL serves only about 40% of requests from any cache
layer versus about 79–81% for the others, and costs about 10.9 units per
request versus 5.1–5.8 for the others.

**Figure 5** (`docs/figures/figure5-sensitivity.png` / `.svg`, from
`results/sensitivity_coverage.csv` and
`results/sensitivity_delay_availability.csv`).
Caption: Sensitivity of content-issue rate (% of served, mean of 10 seeds,
95% CI band) for event invalidation and invalidation + validation on the
same traces. A: dependency coverage 100–90%, with short-TTL reference
(0.119%) and TTL-only reference (3.23%, off scale). B: propagation-delay
multiplier 0×/1×/5×. C: registry availability 100%/99%/95% with
fail-closed validation.
Alt text: As coverage falls from 100% to 90%, content issues rise from
0.04% to 0.45% for event invalidation and from 0% to 0.29% for validation,
crossing the short-TTL reference near 95–98% coverage. Fivefold propagation
delay raises event invalidation to 0.28% while validation stays near
0.08%. Registry availability from 100% to 95% barely moves either line;
validation's cost, not shown, rises as fail-closed bypass regenerates more.

## Claim-to-output map

Machine-readable version: `results/claim_to_output_map.json`.

| Claim | Output | Metric |
|---|---|---|
| Headline content-issue rates | `results/aggregate_main.json` | `_pooled_rates.any_content_issue_rate_of_served` |
| Unauthorized served = 0; prevented counted separately | `results/aggregate_main.json` | `flag_unauthorized`, `prevented_disclosure_candidates` |
| Model/prompt and KV mismatch separate from headline | `results/aggregate_main.json` | `_pooled_rates.model_prompt_mismatch_rate_of_served`, `_pooled_rates.kv_deployment_mismatch_rate_of_served` |
| Coverage sensitivity 100/99/98/95/90 | `results/sensitivity_coverage.csv` | `any_content_issue_rate_mean_pct` |
| Delay / availability sensitivity | `results/sensitivity_delay_availability.csv` | `any_content_issue_rate_mean_pct` |
| Paired differences vs TTL only | `results/paired_differences.csv` | per-seed differences, mean/SD/CI |
| Deterministic scenarios match expected outcomes | `results/deterministic_scenarios.json` | expected vs observed |
| Identical workload across strategies | `results/traces/manifest.json`, `trace_hash` in `results/raw/*.json` | SHA-256 per seed |
| Figures 4 and 5 | `docs/figures/figure4-benchmark.*`, `figure5-sensitivity.*` | generated from aggregate/sensitivity CSVs |

## Reproduce

```
python3 scripts/reproduce.py
```

Runs deterministic scenarios, regenerates and saves traces, replays 260
runs (40 main + 100 coverage + 60 delay + 60 availability), aggregates,
verifies deterministic replay, and regenerates both figures. Simulator and
benchmark are Python standard library only; charts require matplotlib.
Runtime is about a minute on one core.

## Limitations

- Synthetic workload with invented parameters (change rates, TTLs in ticks,
  delay distribution, cost/latency units, 92%/90% request biases). Absolute
  rates are parameter artefacts; only paired comparisons and sensitivity
  shapes should be quoted, always with denominators and seeds.
- One tick is one request arrival, not wall-clock time; TTLs, delays, and
  registry buckets are all in ticks. No queueing, load, routing, eviction
  capacity limits, or partial network partitions are modelled. Caches are
  unbounded; expiry and invalidation are the only removals.
- Semantic matching is exact topic identity, not embedding similarity;
  there are no false-positive semantic hits, paraphrase collisions, or
  embedding-model drift beyond a version flag.
- Dependency capture is an independent per-dependency hash draw. Real
  capture failures are correlated (a missing instrumentation path misses
  whole dependency classes), which would make the coverage sweep optimistic.
- The entitlement gate is assumed fresh and always available, in every
  strategy. If authorization itself is cached, unauthorized disclosure
  re-enters through that cache; that configuration is deliberately not
  modelled as a baseline because it would credit coherence with an
  authorization fix.
- Validation is fail-closed on registry outage; fail-open behaviour,
  stale-while-revalidate, and negative caching are not modelled.
- KV mismatch assumes a shared/persisted prefix cache across deployments.
  Deployment-local KV caches keyed by deployment/model/tokenizer would not
  serve cross-deployment prefixes.
- Model/prompt/tool version fields are always recorded on artifacts, so
  validation always catches those mismatches. Systems that do not record
  them would behave more like the TTL baselines for those categories.
- Prevented-disclosure counting is a lower bound (see above), and
  repopulation attribution is to the last contributing stale component.
- 10 seeds give useful paired comparisons but wide intervals for
  rare-event categories such as deleted-content serving; pooled numerators
  are reported so readers can see the actual counts.
