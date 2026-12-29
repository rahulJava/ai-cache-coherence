# Figures — "AI Systems Have Five Caches and No Cache Coherence"

Figure numbers follow first appearance in the article: Figure 1 is the
dependency graph, Figure 2 the architecture, Figure 3 the sequence,
Figure 4 the benchmark, and Figure 5 the sensitivity analysis. The
policy-change overview is unnumbered supplementary material, and the
opening image is unnumbered as well.

All figures tell one consistent story: the contractor access policy changes
from **v17 (project documents accessible for 30 days after project end)** to
**v18 (14 days)**, and a contractor whose project ended **21 days ago** asks
an AI assistant for a project document. Layer names are identical
everywhere: GPU KV / prefix, semantic answer, retrieval / vector, agent
memory, tool result. Solid lines are synchronous requests; dashed lines are
asynchronous change / invalidation events. Status is always written in
words with a symbol (✓, ✕, ↻, ◐), never carried by colour alone. The GPU
KV/prefix layer is always shown as model/prefix state needing a
compatibility check — it never holds the access rule.

Editable source for every figure below except the opening image and the
UML diagram is [`figures/make_figures.py`](figures/make_figures.py).
Figures 1–3 and the supplementary overview also have Mermaid sources
(`.mmd`) that paste into Eraser, Mermaid Live, or BlockDiagram. Figures 4–5
read their numbers directly from `../results/aggregate_main.json`,
`../results/sensitivity_coverage.json`,
`../results/sensitivity_delay_availability.json`, and
`../configs/main.json`, so after the simulator results change, one rerun
refreshes every chart value, label, and pooled total:

```bash
cd docs/figures && PYTHONPATH=/tmp/pylibs python3 make_figures.py
```

(cairosvg renders the PNGs; without it the SVGs and `.mmd` sources are
still written.) PNGs are rendered 3,000 px wide. SVGs keep live `<text>`
elements, so labels stay editable in Illustrator / Inkscape / Figma;
install Inter or a similar humanist sans if text reflows.

## Opening image — `figures/hero.png`

![Opening image: five disconnected caches on the left, five coherent caches connected to one source of truth on the right](figures/hero.png)

- **Caption:** Five caches, one source of truth: disconnected reuse layers drift into different versions of reality; coherence keeps them aligned.
- **Takeaway:** The same five reuse layers are stale and disconnected without coherence, and validated against one source of truth with it.
- **Alt text:** Split illustration. On the dark left side, five disconnected cache cards show warning and clock symbols. On the light right side, the same five cache cards connect through glowing lines to one central database and show check marks.

## Supplementary — Policy-change overview — `figures/policy-change-overview.png` / `.svg` / `.mmd`

![Supplementary policy-change overview: one policy change, five caches](figures/policy-change-overview.png)

- **Caption:** One access-policy change — project documents accessible for 30 days after project end under v17, 14 days under v18 — must reach all five cache layers, or the system keeps answering from yesterday's copy.
- **Takeaway:** Without coherence the stale 30-day answer wins and the contractor is wrongly told they can access the documents; with coherence the 14-day rule is validated before use, and final authorization denies the access grant.
- **Alt text:** The policy service supersedes v17 (30 days) with v18 (14 days, commits 09:00, no grandfathering) while a contractor whose project ended 21 days ago asks at 09:07 to open a project document. Dashed change events reach five reuse layers: GPU KV / prefix (prefix state only, compatibility check first), semantic answer (stale answer blocked), retrieval / vector (chunk revalidated), agent memory (claim regenerated), and tool result (result rechecked). Without coherence the contractor hears "Yes, you can open it" from a stale v17 copy; with coherence the answer is "No — access ended after 14 days", or, if access cannot be verified, no grant and no document opening.

## Figure 1 — Dependency graph — `figures/figure1-dependency-graph.png` / `.svg` / `.mmd`

![Figure 1: what one policy change invalidates](figures/figure1-dependency-graph.png)

- **Caption:** Dependency graph for the v17 → v18 policy change. Arrows point from evidence to dependents (A → B means B depends on A, so changing A affects B), and the graph branches and converges: policy v17 feeds retrieved chunks, semantic answers, and a memory claim, while the memory claim and the derived access conclusion each depend on two sources — the policy and the project completion date. Only dependents of the changed evidence are quarantined, reassessed, or regenerated under v18; independent claims are untouched.
- **Takeaway:** Selective invalidation turns a policy change from a full flush into targeted work — unrelated memory survives, and the pending access grant stays blocked until reassessment finishes.
- **Alt text:** Three columns. Sources: policy v17 (30 days, superseded), the project record (completion date, project ended 21 days ago, unchanged), an independent assignment record (preferred language, unchanged), and policy v18 (14 days, current). Derived entries: retrieved chunks quoting v17 (invalid, quarantined), semantic answers saying "Yes — 30 days" (quarantined, do not serve), a memory claim "contractor can access" where policy and completion date converge (reassessed), a derived access conclusion "access = true" also depending on policy and completion date (regenerated under v18), a pending access grant (blocked pending reassessment), and independent claims for the completion date and preferred language (unaffected, no path from policy v17). Outcomes: quarantined or invalid entries must not be served; the memory claim and access conclusion are reassessed and regenerated under v18 as "access ended 14 days after project end" and "access = false" because day 21 exceeds 14; the grant stays blocked until the conclusion is rebuilt and final authorization passes; independent claims are preserved as-is. A legend defines superseded, blocked / quarantined, reassessed / regenerated, revalidated / unaffected, and dashed arrows as new v18 evidence.

## Figure 2 — Architecture — `figures/figure2-architecture.png` / `.svg` / `.mmd`

![Figure 2: coherence architecture](figures/figure2-architecture.png)

- **Caption:** Coherence architecture. Solid arrows are synchronous requests and replies; dashed arrows are asynchronous change events on the durable event bus. Cache hits are candidates, not answers: each must pass a logical validation gate — epoch, dependency, and permission checked synchronously against the policy service, authorization service, epoch registry, and dependency lookup — before use. Validation is a logical check, not necessarily a centralized service; it can run in the orchestrator, a cache client, or a validation service. Only validated results may be used, and final authorization is rechecked immediately before any access grant or document opening.
- **Takeaway:** Events make caches converge eventually; validation makes each individual request safe now.
- **Alt text:** Numbered architecture diagram. (1) A requester whose project ended 21 days ago asks to open a project document; the orchestrator receives it. (2) KV compatibility comes first: filter to replicas where model, tokenizer, prompt / template, adapter, and prefix all match, and only then choose by locality and latency among compatible replicas; KV holds prefix state, not the rule. (3) The orchestrator looks up five cache layers: GPU KV / prefix, semantic answer, retrieval / vector, agent memory, and tool result. (4) Amber candidate hits — a candidate is not usable — flow to a validation gate that checks epoch, dependencies, and permission through synchronous arrows to the policy service (policy v18), authorization service (permission), epoch registry (epoch), and dependency lookup (dependents). Rejected candidates are recomputed from v18 and re-cached. (5) Only green validated results may be used or answered. (6) A highlighted final authorization step rechecks authoritative permission immediately before granting or opening; day 21 exceeds 14, so access is denied, with no grant and the document closed. Below, a durable event bus carries PolicyChanged v18, PermissionRevoked, and DocumentDeleted as dashed asynchronous events, published by the authoritative services, invalidating dependents in every layer and marking affected entries stale in the dependency lookup.

## Figure 3 — Sequence — `figures/figure3-sequence.png` / `.svg` / `.mmd`

![Figure 3: the race validation has to win](figures/figure3-sequence.png)

- **Caption:** The invalidation race. Policy v18 commits at 09:00:00.000 but its event is not delivered until +300 ms; a request at +50 ms still gets a v17 candidate hit at +100 ms. In alt A (registry available) the policy + epoch registry returns current policy v18 and rejects the v17 candidate before the event arrives; the orchestrator recomputes under v18, and a final authorization check denies access because day 21 exceeds the 14-day window. In alt B (registry unavailable) the system fails closed: the candidate is not used, nothing is granted or opened, and the reply is "I cannot verify your access yet", then retry or escalate. This assumes the registry read reflects the committed v18 epoch (a linearizable / read-your-writes policy read); a stale registry replica must fail closed rather than approve from v17.
- **Takeaway:** The event is cleanup; validation is the safety mechanism — it has to win the race the event loses.
- **Alt text:** Sequence diagram with six lifelines: requester, orchestrator, cache layers, policy + epoch registry, authorization service, and event bus. Solid arrows are synchronous requests, dashed arrows are asynchronous events. At 09:00:00.000 the registry commits policy v18 (access ends after 14 days) and publishes PolicyChanged v18 to the event bus, but delivery is delayed. At +50 ms the requester asks to open a project document, project ended 21 days ago. The orchestrator looks up a candidate in the semantic, retrieval, memory, and tool caches; at +100 ms the candidate is v17, "yes, access allowed", labelled "candidate is not usable". Alt A, registry available: the orchestrator validates epoch, dependencies, and permission; the registry returns current policy v18 (14 days) and rejects the v17 candidate as superseded; the orchestrator recomputes from v18 and re-caches fresh copies. At +300 ms the delayed invalidation arrives and copies are evicted — useful cleanup, too late to protect this request. A final authorization check (day 21 versus 14-day access) returns "access denied — day 21 > 14, no grant, do not open", and the requester is told "No — access ended after 14 days". Alt B, registry unavailable: fail closed — do not use the candidate, no access grant, no document opening; reply "I cannot verify your access yet", then retry or escalate. A consistency note states the registry read must reflect committed v18, and GPU KV / prefix state is compatibility-checked separately and does not hold the access rule.

## Figure 4 — Benchmark — `figures/figure4-benchmark.png` / `.svg`

![Figure 4: four strategies on identical traces](figures/figure4-benchmark.png)

- **Caption:** Four strategies replay identical saved traces (10 seeds × 15,000 requests per strategy, 98% dependency coverage). Panel A is the served issue breakdown as a percentage of served requests on a log scale — each gridline is ×10, so equal vertical distances mean equal ratios, not equal differences. Panel B is the share of all requests served from any cache layer (solid) and fully from cache (pale). Panel C is mean synthetic cost units per request, with synthetic latency units annotated; neither is milliseconds or money. Strategy order and colours are the same in every panel: TTL only, short TTL, event invalidation, invalidation + validation.
- **Uncertainty:** Bars are means across the 10 seeds and whiskers are 95% confidence intervals across seeds, so they show seed-to-seed variability in this synthetic workload, not uncertainty about any production system. The pooled content-issue totals printed under the chart (TTL only 3.233%, 4,476 / 138,467; short TTL 0.119%, 165 / 138,374; event invalidation 0.153%, 212 / 138,373; invalidation + validation 0.079%, 109 / 138,372) pool all seeds together and can differ slightly from the per-seed means. A "0" in panel A means none were observed in this synthetic run; it is not a guarantee that the rate is zero in general. Unauthorized material served was 0 in all four strategies because the entitlement gate was mandatory and identical.
- **Takeaway:** Short TTL nearly matches validation on content issues but serves far less from cache at roughly double the synthetic cost; validation keeps most of the cache benefit.
- **Alt text:** Three panels. Panel A, log scale: TTL only has by far the most stale, deleted, model / prompt mismatch, and KV deployment mismatch issues served; short TTL, event invalidation, and invalidation + validation are one to two orders of magnitude lower, with validation at zero observed model / prompt and KV deployment mismatches. Panel B: TTL only, event invalidation, and validation serve about 79–81% of requests from some cache layer and about 49–50% fully from cache, while short TTL serves about 40% from any layer and 21% fully. Panel C: synthetic cost per request is about 5.14 units for TTL only, 11.01 for short TTL, 5.41 for event invalidation, and 5.88 for invalidation + validation, with synthetic latency annotations of about 120, 259, 124, and 129. Whiskers show 95% confidence intervals across seeds throughout.

## Figure 5 — Sensitivity — `figures/figure5-sensitivity.png` / `.svg`

![Figure 5: sensitivity to coverage, delay, and availability](figures/figure5-sensitivity.png)

- **Caption:** Content issues as a percentage of served requests for event invalidation and invalidation + validation while one factor varies at a time on the same traces. Panel A, dependency coverage, is deliberately the widest panel: it is the binding constraint. As captured dependencies fall from 100% to 90%, validation content issues rise from 0.000% to 0.287% (mean across seeds), crossing the short-TTL reference line. Panel B varies propagation delay and panel C registry availability; validation stays nearly flat in both, while event-only invalidation worsens with delay.
- **Uncertainty:** Lines are means across 10 seeds and shaded bands are 95% confidence intervals across seeds. The bands are wide and overlap between neighbouring settings, especially for event invalidation, so small differences between adjacent points should not be read as precise rankings; the large coverage trend is the robust signal. Point labels are per-seed means and can differ in the third decimal from pooled rates. The 0.000% label at 100% coverage means no content issues were observed for validation in that synthetic setting, not that the true rate is exactly zero. All values are synthetic simulation results, not production rates.
- **Takeaway:** Capturing dependencies matters more than event speed: missing dependency metadata, not delayed events or brief registry unavailability, is what lets stale material through.
- **Alt text:** Three line panels with shaded 95% confidence bands, event invalidation in blue and invalidation + validation in teal. Panel A, dependency coverage from 100% down to 90%: event invalidation rises from 0.041% to 0.449% content issues and validation rises from 0.000% to 0.287%, with the main-run 98% points at 0.153% and 0.079% and a dashed short-TTL reference at 0.119%. Panel B, propagation delay multiplier 0 to 5: event invalidation rises from 0.116% to 0.281% while validation stays at about 0.079–0.080%. Panel C, registry availability 100% to 95%: both lines barely move, event invalidation about 0.153–0.162% and validation about 0.081–0.076%.

## Mobile and grayscale notes

- **Mobile:** Figures 1–3 and the supplementary overview are dense by necessity; serve the SVG (crisp at any zoom) or link the 3,000 px PNG full-size so readers can pinch-zoom, rather than shrinking them into a narrow column. Body labels are at least about 14 px on a 1,600 px-wide canvas (titles 27 px), which stays legible at full width and on zoom.
- **Grayscale:** Every status is a word plus a symbol (✓ revalidated / unaffected, ✕ blocked / quarantined, ↻ reassessed / regenerated, ◐ superseded), synchronous vs asynchronous paths differ by line style (solid vs dashed) as well as colour, candidates are amber and labelled untrusted while validated results are green and labelled usable, and chart strategies keep a fixed order in every panel so position identifies them without colour.
- **Colour:** Teal = cache layers / validation, amber = candidates / asynchronous events / final authorization highlight, red = blocked, quarantined, or rejected, green = validated or safe outcome, blue = reassessed / regenerated or orchestration, dark navy = authoritative state and focal banners.
