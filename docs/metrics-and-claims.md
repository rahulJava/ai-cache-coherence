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
run (`results/raw/*.json`, 320 runs) records its trace hash, and
`scripts/run_benchmark.py` asserts the hash is identical across strategies
within each seed and that a repeat replay is byte-identical in flattened
metrics. Comparisons are therefore paired by seed.

Strategies: **TTL only** (long TTLs), **short TTL** (TTLs divided by 10),
**event invalidation** (long TTLs plus invalidation events delivered after
the trace propagation delay), and **invalidation + read-time validation**
(events plus a registry check of captured dependencies and version fields
before serving; registry unavailable means bypass and regenerate,
fail-closed, never serve unvalidated).

Action requests are **two-stage**. The cache strategy determines the
*proposed* action assembled from cached/regenerated components. A mandatory
**authoritative commit-time validation** stage, identical in all four
strategies, then independently re-verifies current state (every proposed
dependency version current and not deleted), current policy (proposed
tool-schema version current), and final authorization (operator/admin role
plus fresh entitlement to the primary source and to every source used in
the proposal) against current truth, not captured dependency metadata, so
dependency-coverage gaps do not hide staleness from it. A
stale/deleted/tool-mismatched proposal is **rejected at commit** and
recomputed from current state (**recomputed/corrected**) unless the primary
source is deleted (**rejected uncorrectable**); a proposal failing final
authorization is **prevented by authorization** and is never corrected into
a commit; if the authoritative validation service is unavailable the commit
is **refused** (fail-closed), never committed unvalidated. The corrected
plan commits but is not written back to any cache, so proposal-stage
metrics are not contaminated by the commit stage. Served-request and flag
metrics describe the proposal stage; committed-action metrics are separate.
Zero committed stale/unauthorized actions is a property of this mandatory
shared stage, not a coherence benefit of any one strategy: what coherence
changes is how many stale proposals reach commit and must be rejected and
recomputed.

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
  The zero is retained under the mandatory gates and is **not credited to
  cache coherence or to the commit stage**. Likewise, final authorization
  at commit prevented **0** proposals in the main benchmark (0 / 26,106–
  26,107 checked per strategy): the earlier fresh entitlement and role
  gates already applied in the same tick, so there was nothing left for
  the final check to catch. The prevented-by-authorization counter and its
  unit tests exist for the case where entitlement changes between proposal
  assembly and commit, which the same-tick model does not generate.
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
the denominator (requests not blocked/refused at proposal time); cache
rates use **all requests**. Action denominators are stage-specific:
proposed-stale, refused-unavailable, and committed rates use **proposed
actions**; rejected-at-commit and prevented-by-authorization rates use
**checked proposals** (proposed minus refused-unavailable, i.e. proposals
that reached a validation decision); corrected rate uses **rejected
proposals**; committed-stale and unauthorized-committed rates use
**committed actions**. Accounting identities, asserted on every raw run by
`scripts/verify_results.py consistency`: checked = clean-passed + rejected
+ prevented; rejected = corrected + uncorrectable; committed = clean-passed
+ corrected; proposed = checked + refused-unavailable. The legacy fields
`action_executed` / `action_executed_with_stale_state` are deprecated
aliases of the proposed counts, retained only so the pre-commit comparison
stays readable; nothing has executed at proposal time. Pooled rates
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
`simulator/engine.py` (`COSTS`), not milliseconds or dollars. Read-time
validation, event, authorization, hit, and regeneration costs are accounted
separately, as are commit-validation cost/latency (3.0 latency / 0.4 cost
units per proposed action, charged to every strategy) and
commit-recompute cost/latency (80.0 / 3.0 units per corrected proposal).
Overhead share = (read-validation + event + commit-validation cost) /
total cost; commit cost share (commit validation + recompute) is reported
separately.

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
| TTL only | 81.43% | 80.54% | 50.48% | 5.14 | 120.1 | 1.37% |
| Short TTL | 41.74% | 40.14% | 21.36% | 11.01 | 258.8 | 0.64% |
| Event invalidation | 80.53% | 79.63% | 49.17% | 5.41 | 124.1 | 3.00% |
| Invalidation + validation | 80.71% | 78.77% | 48.69% | 5.88 | 129.1 | 8.88% |

Cache rates are pooled % of all 150,000 requests; cost/latency are per-seed
means of arbitrary units. The honest trade-off in this regime: short TTL
matches event invalidation on content issues but halves cache serving and
roughly doubles cost; validation has the lowest content-issue rate and
eliminates model/prompt, tool, and KV mismatch (version fields are always
recorded, so validation always sees them), at +14.5% cost vs TTL only and
−1.77 percentage points of any-layer cache serving. Its residual content
issues are uncaptured dependencies, which neither events nor validation can
see.

Two-stage action results, pooled over 10 seeds. The pre-commit comparison
is preserved exactly: proposals assembled with stale/deleted/tool-mismatched
state were TTL 782/26,413 proposed (2.961%), short TTL 27/26,412 (0.102%),
event 36/26,412 (0.136%), validation 26/26,412 (0.098%). The commit stage
does not change those proposal numbers; it decides what may commit:

| Strategy | Proposed | Proposed stale | Refused: validation unavailable | Checked | Rejected at commit | Recomputed/corrected | Uncorrectable | Prevented by authorization | Committed | Committed stale | Unauthorized committed |
|---|---|---|---|---|---|---|---|---|---|---|---|
| TTL only | 26,413 | 782 (2.961% of proposed) | 306 (1.159% of proposed) | 26,107 | 771 (2.953% of checked) | 770 (99.87% of rejected) | 1 | 0 | 26,106 (98.838% of proposed) | 0/26,106 | 0/26,106 |
| Short TTL | 26,412 | 27 (0.102%) | 306 (1.159%) | 26,106 | 27 (0.103% of checked) | 27 (100% of rejected) | 0 | 0 | 26,106 (98.841%) | 0/26,106 | 0/26,106 |
| Event invalidation | 26,412 | 36 (0.136%) | 306 (1.159%) | 26,106 | 35 (0.134% of checked) | 35 (100% of rejected) | 0 | 0 | 26,106 (98.841%) | 0/26,106 | 0/26,106 |
| Invalidation + validation | 26,412 | 26 (0.098%) | 306 (1.159%) | 26,106 | 26 (0.100% of checked) | 26 (100% of rejected) | 0 | 0 | 26,106 (98.841%) | 0/26,106 | 0/26,106 |

Rejected-at-commit is slightly below proposed-stale for TTL (771 vs 782)
and event (35 vs 36) because 11 TTL and 1 event stale proposals fell in
validation-unavailable buckets and were refused before a stale decision;
they are counted under refused-unavailable, not rejected. Refused counts
are identical across strategies (306) because the outage buckets and the
proposed-action ticks are the same on identical traces. One TTL proposal
was rejected uncorrectable (deleted primary source). Commit cost/latency,
mean per proposed action: validation 0.400 cost / 3.000 latency units in
every strategy; recompute TTL 0.087 cost / 2.333 latency, short TTL
0.003 / 0.082, event 0.004 / 0.106, validation 0.003 / 0.079. That
recompute burden is where proposal quality shows up after the mandatory
commit stage has made committed staleness zero for everyone.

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
| Short TTL | −3.113 (0.836) | −40.398 (0.448) | +5.876 (0.091) | +138.71 (2.07) |
| Event invalidation | −3.079 (0.849) | −0.911 (0.106) | +0.275 (0.016) | +3.97 (0.34) |
| Invalidation + validation | −3.154 (0.850) | −1.767 (0.503) | +0.747 (0.069) | +9.03 (1.60) |

Every seed improves on content rate under every alternative strategy
(per-seed differences in `results/paired_differences.csv`). The large SD on
content rate is driven by TTL-only variability across seeds, not by the
alternatives. Paired action differences vs TTL only (mean per seed):
proposed-stale rate −2.860 / −2.826 / −2.864 percentage points for short
TTL / event / validation; rejected-at-commit −74.4 / −73.6 / −74.5
proposals per seed; commit-recompute cost −222.9 / −220.5 / −223.2 units
per seed. Committed rate barely differs (+0.004 points) because the
mandatory commit stage, not the cache strategy, governs commit safety.

## Sensitivity (same 10 traces; coverage/delay vary the event/validation strategies, availability varies all four)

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
residual is pure propagation delay. Proposed-stale actions pooled across
seeds at 100/99/98/95/90% coverage: event 10/14/36/45/69 of 26,412
proposed, validation 0/3/26/34/55; rejected at commit tracks those counts
minus stale proposals refused during validation-unavailable buckets
(306 refused in every coverage row, since availability stays at 99%).
Commit validation itself is coverage-independent because it checks current
truth, not captured dependencies.

Propagation delay multiplier (0× / 1× / 5× trace delays): event 0.116% /
0.153% / 0.281%; validation 0.079% / 0.079% / 0.080%. Validation is
delay-insensitive because it checks at read time; its cost rises slightly
with delay (5.866 / 5.883 / 5.914 units per request) as more candidates are
rejected and regenerated. Proposed-stale actions pooled: event 27/36/92,
validation 26/26/26, of 26,412 proposed.

Registry availability (100% / 99% / 95%) is swept for **all four
strategies**, because commit-time validation needs the authoritative
service in every strategy. Served content-issue rate: TTL 3.232% at every
availability and short TTL 0.119% (their proposal stage does not consume
the registry), event 0.153% / 0.153% / 0.162% (event delivery queues during
control-plane outage), validation 0.081% / 0.079% / 0.076% with cost
5.783 / 5.883 / 6.237 units per request and any-layer cache rate
79.58% / 78.77% / 75.92%. Commit refusals for validation unavailability,
pooled and identical in every strategy on identical traces: 0 / 306 /
1,390 of ~26,412 proposed (0% / 1.159% / 5.263%); committed actions
26,412 / 26,106 / 25,022 per strategy (TTL commits 26,412 at 100% because
its one uncorrectable deleted-primary proposal never commits). Lower
availability does not make any strategy safer; fail-closed refusal and
bypass regenerate or refuse more, which incidentally avoids some
uncaptured-dependency candidates while costing more, serving less from
cache, and committing fewer actions. A fail-open policy would behave
differently and is not modelled.

## Deterministic scenarios (known expected outcomes, asserted)

`simulator/scenarios.py`, results in `results/deterministic_scenarios.json`
(28 checks, all passing; the benchmark aborts if any fails):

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
  stale — neither mechanism can see an uncaptured dependency. Commit-time
  validation still can, because it checks current truth.
- **Commit stale proposal corrected**: an action proposed from stale state
  under TTL/event is rejected at commit, recomputed, and committed with
  committed-stale 0; under read-time validation it proposes fresh and
  passes commit cleanly.
- **Commit validation unavailable**: in every strategy the action proposed
  during the outage is refused at commit and does not commit.
- **Commit deleted primary uncorrectable**: TTL proposes with a deleted
  primary, commit rejects it as uncorrectable and it does not commit;
  read-time validation refuses earlier, at proposal time.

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
layer versus about 79–81% for the others, and costs about 11.0 units per
request versus 5.1–5.9 for the others (including mandatory commit-time
validation cost in every strategy).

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

Machine-readable version: `results/claim_to_output_map.json`. Each entry
carries machine-checkable verification records (file, JSON pointer or CSV
column/row selector, expected value, rounding decimals);
`python3 scripts/verify_results.py claims` checks that the files exist,
the metrics are present, and the values agree within the stated rounding.
`python3 scripts/verify_results.py consistency` recomputes pooled rates
from the raw runs and asserts trace-hash identity and the action
accounting identities; `python3 scripts/verify_results.py docs` checks
referenced artifacts and synthetic labeling.

| Claim | Output | Metric |
|---|---|---|
| Headline content-issue rates | `results/aggregate_main.json` | `_pooled_rates.any_content_issue_rate_of_served` |
| Unauthorized served = 0, not credited to coherence/commit; prevented counted separately | `results/aggregate_main.json` | `flag_unauthorized`, `prevented_disclosure_candidates` |
| Pre-commit proposed stale actions | `results/aggregate_main.json` | `_pooled_rates.action_proposed_stale_rate_of_proposed` |
| Commit outcomes: rejected / corrected / prevented by authorization / refused unavailable / committed / committed stale / unauthorized committed | `results/aggregate_main.json` | `_pooled_rates.action_*` (see claim map) |
| Commit-validation and recompute cost/latency per proposed action | `results/aggregate_main.json` | `mean_commit_*_per_proposed` |
| Model/prompt and KV mismatch separate from headline | `results/aggregate_main.json` | `_pooled_rates.model_prompt_mismatch_rate_of_served`, `_pooled_rates.kv_deployment_mismatch_rate_of_served` |
| Coverage sensitivity 100/99/98/95/90 | `results/sensitivity_coverage.csv` | `any_content_issue_rate_mean_pct`, `action_*_pooled` |
| Delay / availability sensitivity (availability: all four strategies) | `results/sensitivity_delay_availability.csv` | `any_content_issue_rate_mean_pct`, `action_refused_validation_unavailable_pooled` |
| Paired differences vs TTL only | `results/paired_differences.csv` | per-seed differences, mean/SD/CI |
| Deterministic scenarios match expected outcomes | `results/deterministic_scenarios.json` | expected vs observed |
| Identical workload across strategies | `results/traces/manifest.json`, `trace_hash` in `results/raw/*.json` | SHA-256 per seed |
| Figures 4 and 5 | `docs/figures/figure4-benchmark.*`, `figure5-sensitivity.*` | generated from aggregate/sensitivity CSVs |

## Reproduce

```
python3 scripts/reproduce.py
```

Runs deterministic scenarios, regenerates and saves traces, replays 320
runs (40 main + 100 coverage + 60 delay + 120 availability), aggregates,
verifies deterministic replay, result consistency, and claim-to-output
values, runs the fixed regression fixture, and regenerates both figures.
Simulator and benchmark are Python standard library only; charts require
matplotlib (see `requirements.txt`). Runtime is about a minute on one core.

For a fast regression check without rerunning the benchmark, the
deterministic fixture in `configs/regression_fixture.json` (seeds 11/23/37,
2,500 requests per seed, 92% dependency coverage, 92% registry
availability, 3x propagation delay, all four strategies on identical
traces) is checked by `python3 scripts/run_fixture.py`: trace digests and
integer reference metrics must match exactly, float metrics within the
stated tolerance. It is a regression fixture, not a full reproduction, and
CI labels it as such.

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
- Commit-time validation is modelled as authoritative and atomic within
  the proposal tick: no truth or entitlement change lands between proposal
  assembly and commit, the corrected plan is not written back to any
  cache, and correction always succeeds unless the primary source is
  deleted. A real system must additionally handle races between validation
  and commit (for example with version-checked conditional writes),
  partial correction failure, and idempotency of the committed action;
  none of that is measured here. Prevented-by-authorization is therefore
  0 in the benchmark by construction of the same-tick gates, and committed
  stale/unauthorized zeros must not be quoted as a coherence result.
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
