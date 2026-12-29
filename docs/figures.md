# Figures — "AI Systems Have Five Caches and No Cache Coherence"

All figures tell one consistent story: the return-window policy changes from
**v17 (30 days)** to **v18 (14 days)**, and a customer asks to return an item
on **day 21**. Layer names are identical everywhere: GPU KV / prefix,
semantic answer, retrieval / vector, agent memory, tool result. Solid lines
are the request path; dashed lines are change / invalidation events. Status
is always written in words with a symbol (✓, ✕, ↻), never carried by colour
alone. The GPU KV/prefix layer is always shown as model/prefix state needing
a compatibility check — it never stores the business rule.

Editable source for every figure below is
[`figures/make_figures.py`](figures/make_figures.py) (matplotlib, no other
dependencies). Regenerate all PNG + SVG outputs with:

```bash
cd docs/figures && python3 make_figures.py
```

PNGs are rendered at 300 dpi (~3,770 px wide). SVGs keep live `<text>`
elements (`svg.fonttype = "none"`, DejaVu Sans), so labels stay editable in
Illustrator / Inkscape / Figma; install DejaVu Sans or substitute a similar
humanist sans if text reflows. Figure 4/5 result charts and the UML class
diagram are produced separately (simulator / Java code) and are not covered
here.

## Hero — `figures/hero.png`

![Hero: five disconnected caches on the left, five coherent caches connected to one source of truth on the right](figures/hero.png)

- **Caption:** Five caches, one source of truth: disconnected reuse layers drift into different versions of reality; coherence keeps them aligned.
- **Takeaway:** The same five reuse layers are stale and disconnected without coherence, and validated against one source of truth with it.
- **Alt text:** Split illustration. On the dark left side, five disconnected cache cards show warning and clock symbols. On the light right side, the same five cache cards connect through glowing lines to one central database and show check marks.

## Policy-change overview — `figures/policy-change-overview.png` / `figures/policy-change-overview.svg`

![Policy change overview: one policy change, five caches](figures/policy-change-overview.png)

- **Caption:** One policy change — return window v17 (30 days) to v18 (14 days) — must reach all five cache layers, or the system keeps answering from yesterday's copy.
- **Takeaway:** Without coherence the stale 30-day answer wins; with coherence the 14-day rule is validated before use.

## Figure 1 — Architecture — `figures/figure1-architecture.png` / `.svg`

![Figure 1: coherence architecture](figures/figure1-architecture.png)

- **Caption:** Coherence architecture. Cache hits are candidates, not
  answers: each must pass a validation gate (epoch, dependency, permission)
  against authoritative state before use, and eligibility is checked again
  immediately before any refund. Dashed lines are change events on the
  durable event bus; they clean up copies eventually, but validation is what
  protects a request that arrives before the event.
- **Takeaway:** Events make caches converge eventually; validation makes
  each individual request safe now.
- **Alt text:** Architecture diagram with numbered steps. (1) A requester
  asks "Return on day 21?" and the orchestrator (router plus agent runtime)
  receives it. (2) A compatibility check verifies model, prompt, and
  tokenizer match before routing to a warm GPU KV replica. (3) The
  orchestrator looks up five cache stores: GPU KV / prefix (prefix state
  only, not the rule), semantic answer (cached answer), retrieval / vector
  (policy chunk), agent memory (stored claim), and tool result (eligibility
  result). (4) Candidate hits flow to (5) a validation gate that checks
  epoch, dependencies, and permission against authoritative state — the
  policy service (v18, 14 days), auth service (permission scope), epoch
  registry (current epoch per evidence item), and dependency lookup
  (evidence to dependents). The gate is labelled "candidate ≠ usable";
  rejected candidates are recomputed from v18 and re-cached. (6) Only
  validated results reach "Use / answer". (7) A final authoritative
  eligibility check runs just before acting, and (8) the refund action runs
  only if eligible under v18; day 21 exceeds 14 days, so no refund occurs.
  Below, a durable event bus carries PolicyChanged v18, PermissionRevoked,
  and DocumentDeleted events (replayable, at-least-once), published by the
  policy and auth services and delivered as dashed invalidation arrows to
  every cache store and to the dependency lookup.

## Figure 2 — Dependency graph — `figures/figure2-dependency-graph.png` / `.svg`

![Figure 2: what one policy change invalidates](figures/figure2-dependency-graph.png)

- **Caption:** Dependency graph for the v17 → v18 policy change. Arrows
  point from evidence to dependents (A → B means B depends on A), numbered in
  propagation order. Only dependents of the changed evidence are blocked,
  revalidated, or regenerated; unrelated memory is untouched.
- **Takeaway:** Claim-level provenance turns invalidation from a full flush
  into targeted work — and holds the pending refund until eligibility is
  regenerated under v18.
- **Alt text:** Directed graph under a banner "Policy v18 commits: return
  window 30 days to 14 days." A numbered chain runs left to right: policy
  v17 (evidence, 30-day window, superseded) → retrieved chunk from the
  retrieval / vector store quoting v17 (revalidated) → cached answer in the
  semantic cache, "Yes, 30 days" (blocked) → agent claim in agent memory,
  "customer eligible" (regenerated) → eligibility conclusion from the tool
  result, eligible = true (regenerated) → pending refund, an action waiting
  to execute (blocked — held). Below, independent evidence (the delivery
  date from the order record, unchanged) points to an unrelated claim in
  agent memory, "address confirmed" (unaffected), with a note that there is
  no path from policy v17 to it, so no work is needed. A legend explains
  that A → B means B depends on A and a change to A affects B, and lists the
  status symbols: ✕ blocked, ✓ revalidated / unaffected, ↻ regenerated.

## Figure 3 — Sequence race — `figures/figure3-sequence-race.png` / `.svg`

![Figure 3: the race validation has to win](figures/figure3-sequence-race.png)

- **Caption:** The invalidation race. Policy v18 commits at 09:00:00.000 but
  its event is not delivered until +300 ms; a request at +50 ms still gets a
  v17 candidate hit at +100 ms. Validation against the authoritative service
  and epoch registry rejects the stale candidate before the event arrives,
  and a final eligibility check stops the refund. If validation is
  unavailable, the safe response is to use nothing and act on nothing.
- **Takeaway:** The event is cleanup; validation is the safety mechanism —
  it has to win the race the event loses.
- **Alt text:** Sequence diagram with five lifelines: requester,
  orchestrator, cache layers, authoritative service plus epoch registry, and
  durable event bus. Solid arrows are the request path, dashed arrows are
  events. At 09:00:00.000 the authoritative service commits policy v18, the
  14-day window, and publishes PolicyChanged v18 to the event bus, but
  delivery is delayed. At +50 ms the requester asks the orchestrator "Can I
  return this on day 21?" The orchestrator looks up a candidate in the
  semantic, retrieval, memory, and tool caches. At +100 ms the cache layers
  return a candidate hit: v17, "yes, 30 days", labelled "candidate ≠
  usable". The orchestrator validates epoch, dependencies, and permission
  with the authoritative service, which replies "REJECT — v17 superseded by
  v18; recompute"; the orchestrator recomputes from v18 and re-caches fresh
  copies. At +300 ms the delayed invalidation finally arrives from the event
  bus and copies are evicted — useful cleanup, but too late to protect this
  request. The orchestrator then runs a final eligibility check (day 21
  versus the 14-day window), the authoritative service replies "not eligible
  — do not refund", and the requester is told "No — the window is now
  14 days". An alt box states: if validation is unavailable, do not use the
  candidate and do not refund; reply "I can't verify this yet" and retry or
  escalate, with no action taken. A footnote notes GPU KV/prefix state is
  compatibility-checked separately and does not hold the return-window rule.

## Mobile and grayscale notes

- **Mobile:** The hero is designed to read at phone width (~390 px): title,
  v17 → v18 banner, layer names, and both outcome panels stay legible
  without zooming (verified on a 390 px render). Figures 1–3 are dense by
  necessity; serve the SVG (crisp at any zoom) or link the PNG full-size so
  readers can pinch-zoom, rather than shrinking them into a narrow column.
  Body labels are ≥ ~9 pt at full figure width; titles and outcomes are
  12–21 pt.
- **Grayscale:** Every status is a word plus a symbol (✓ revalidated /
  unaffected, ✕ blocked, ↻ regenerated, ◐ superseded), request vs event
  paths differ by line style (solid vs dashed) as well as colour, and
  authoritative services are dark-filled while caches are light. Figure 2
  was checked in grayscale and remains fully readable; the same encoding is
  used in the other figures.
- **Colour:** Teal = cache layers / validated, amber = caution / events /
  gates, red = blocked or rejected, green = safe outcome, blue = regenerated
  or orchestration, dark navy = authoritative state and focal banners.
