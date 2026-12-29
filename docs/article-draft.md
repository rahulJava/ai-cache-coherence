# Why AI Systems Need Cache Coherence

*How stale answers, revoked permissions and persistent agent memory are turning AI reliability into a distributed-systems problem.*

[[FIGURE:hero]]

At 9:00 a.m., an organization changes its access policy from v17 to v18: project documents that were accessible for 30 days after a project ends are now accessible for only 14 days. There is no grandfathering in this hypothetical policy, so there is no ambiguity about which rule applies. At 9:07, a contractor whose project ended 21 days ago asks an AI assistant whether they can still access the project documents.

The assistant says yes.

Nothing there requires a hallucinating model. Retrieval may surface the old access-policy document. A semantic cache may match a correct answer from yesterday. A cached access result may still say the contractor is allowed, and agent memory may retain that conclusion. The authoritative access service, if asked, would deny access under the 14-day rule. Each layer is plausible alone. Together they produce a promise the organization will not honor.

Telling the contractor they can access the documents is not the same as granting access or opening a document. The grant path can and should check authorization authoritatively before access is granted or any document is opened. But the wrong promise is already a failure: the contractor may plan work around documents they cannot open, or pass that assurance on to others. Protect both, at different strengths.

That leads to the question this article is organized around: when a fact changes, how do we identify and invalidate every cached answer, memory, derived conclusion and pending action that depended on it?

The engineering judgment behind the design in this article is simple to state and hard to retrofit: before reusing anything, ask which facts support it, which changes would invalidate it, which decisions need authoritative verification rather than a good-looking cache hit, and what the system does when dependency tracking is incomplete. Teams that cannot answer those questions do not have a caching strategy; they have several independent bets that yesterday is still true.

If it cannot verify the current policy, the safe message is: "I cannot verify your access yet, so I should not tell you that you can access these documents, and I will not grant access or open them. I can retry, or escalate this before you rely on an answer."

## Five places where yesterday survives

Not every architecture has all five layers, and boundaries vary, but the pattern is common.

| Layer | What is reused | Work saved | Typical failure | Check before reuse |
|---|---|---|---|---|
| GPU KV/prefix cache | Key-value state for a shared prompt prefix | Prompt processing | Changed prompt, policy text or tenant context treated as same prefix | Exact prefix, model/configuration version, tenant isolation |
| Semantic answer cache | Prior answer to a similar question | Retrieval and generation | Similar wording hides changed policy, entity, date or permission | Tenant, authorization, purpose, dependency versions, freshness |
| Retrieval/vector index | Embedded chunks, ranked documents | Source search | Deleted, revoked or superseded documents remain retrievable | Source revision, deletion markers, current access control |
| Agent memory | Summaries, facts, conclusions | Re-reading history, re-deriving context | Conclusion outlives its evidence or permission | Provenance, source status, scope, reassessment |
| Tool-result cache | Access, status and record responses | External calls | Decision replayed after state changed | Authoritative version or recheck before commit |

These layers fail differently. A KV cache does not normally produce an old access answer itself; prefix caching concerns shared computation, correct only if the prefix is identical in context. A semantic cache can skip the whole reasoning path. Recent work on semantic caching for private AI argues a hit should be re-authorized and checked against dependency revisions, not admitted on similarity alone [1]. Those mechanisms are not new in isolation. The gap is one coherence discipline across all five layers and pending actions.

## A TTL is a guess, not coherence

Expire answers after an hour, refresh the index nightly, keep tool results five minutes. TTLs are a useful backstop, but they say how old an entry is, not whether its facts are still true. A policy can change one minute after caching, leaving 59 minutes of confident error. A permission can be revoked seconds after a summary is written. Shortening the TTL narrows the window and raises cost; it cannot distinguish a stale public description from a stale access promise.

FreshCache, a July 2026 preprint on freshness-aware semantic caching, treats reuse as a risk decision against per-tier error budgets [2]. That helps with public, probabilistic freshness. It cannot prove a known-superseded policy or revoked permission is absent. Risk-based expiry decides when to recheck, not whether a specific dependency is still valid.

## What happens when AI remembers a conclusion after its evidence disappears?

Suppose memory says, "This contractor can access the project documents under access policy v17," traced to three sources: the v17 policy document, the project record showing when the project ended, and an access note. Now v17 is superseded, or one source is revoked.

Deleting the source is not enough; deleting everything is too much. Quarantine the claim from reuse and reassess it against the remaining authorized evidence. If two sources support a narrower claim, keep that with new provenance. If not, retire it. Preserve unrelated memories, such as a preferred language supported elsewhere.

Blocking reuse differs from physical erasure. Stop serving the memory immediately while replicas, indexes, backups and logs are cleaned up separately. For sensitive material, the read path must refuse it before erasure completes everywhere, or "deleted" means only one table no longer shows it.

With incomplete lineage, the safe options are broader quarantine, reconstruction from authorized sources, or retirement. Guessing it is probably unaffected is how revoked material survives. Provenance can itself be sensitive, so keep identifiers, versions and hashes under access control, not copied source text. A December 2026 IETF Internet-Draft, still work in progress, explores transitive revocation and non-revival for derived memory [3]. Read it as a proposal, not a settled standard.

[[FIGURE:figure1]]

## A coherence protocol in five rules

This needs shared dependency metadata and read-time validation across separate cache layers, not one giant cache.

**1. Record dependencies at write time.** Each answer, chunk, memory, claim and pending action carries tenant, purpose, authorization scope, source identifiers and revisions, policy version, and model and prompt version where relevant. Unknown dependencies are marked unknown, not treated as none.

**2. Advance an epoch when a fact changes.** An epoch is a monotonic version marker for a scope such as contractor access policy, a document collection or a tenant permission set. The authoritative owner advances it: policy service, identity system, or document/deletion service. Entries record the epoch they were built under.

**3. Find affected entries through a dependency index.** A reverse index maps dependency and epoch to entries that used it, so events mark them stale, quarantined or deleted without scanning answer text for implications. Epoch comparison at read time covers an incomplete index.

**4. Validate at read time.** Compare tenant and authorization, revisions and epochs, deletion markers, model and prompt compatibility, and maximum age. A hit is a new disclosure and, for tools, a potential action. Similarity nominates a candidate; validation decides.

**5. Revalidate before commitment.** Pending actions recheck authoritative state before committing. Cache may explain, prepare and queue. It may not grant access or open a document on a cached access result alone.

Cache layers keep their own eviction and latency profiles. They cannot keep separate notions of whether v17 is current.

```java
// Simplified excerpt of the tested Validator (full code linked below).
// Epochs are monotonic source revisions: each dependency records the
// source version it observed; the registry holds the current version.
ValidationResult validate(CachedArtifact a, RequestContext ctx, EpochRegistry reg) {
    if (!a.tenantId().equals(ctx.tenantId())) return deny("cross-tenant");
    if (!ctx.hasPermission(a.requiredPermission())) return deny("missing permission");
    if (!reg.isAvailable())
        return ctx.failClosed() ? deny("registry unavailable") : bypass("cannot verify");
    if (ctx.now() >= a.expiresAt()) return evict("expired");
    if (a.provenance() == Provenance.UNKNOWN)   // default when lineage is missing
        return ctx.failClosed() ? deny("unknown lineage") : bypass("recompute");
    if (incompatibleModelPromptOrTool(a, ctx)) return bypass("incompatible deployment");
    for (Dependency d : a.dependencies()) {
        SourceState cur = reg.state(d.sourceId()).orElse(null);
        if (cur == null || cur.version() < d.observedVersion())
            return ctx.failClosed() ? deny("unverifiable") : bypass("unverifiable");
        if (revokedFor(cur, ctx)) return deny("source access revoked");
        if (cur.deleted() || cur.version() > d.observedVersion())
            return evict("source deleted or superseded");
    }
    return serve(); // complete lineage, or scoped verified independence
}
```

Bypass means recompute through an authorized path, evict means never offer that entry again, and deny means this requester must not receive it even if another could. Missing lineage defaults to unknown, never to complete: an artifact with no recorded dependencies is not independent, it is unproven. The full tested implementation, including claim-level reassessment under quarantine, is at https://github.com/rahulJava/ai-cache-coherence/blob/v1.1.0/java/coherence/Validator.java

[[FIGURE:figure2]]

## Not every answer needs the same guarantee


| Use | Minimum guarantee |
|---|---|
| Public help or reference content | Bounded staleness with a stated maximum age and version display where useful |
| Operational status or schedule estimate | Short freshness window, with uncertainty shown when the window cannot be met |
| Access decisions | Current policy at answer time; recheck before access is granted or a document is opened |
| Access grants and account changes | Authoritative check at commit, regardless of what any cache said |
| Permissions and sensitive deletions | Current authorization and deletion checks before disclosure or reuse |

Bounded staleness is acceptable only where the bound is stated and the error absorbable, not as an unstated hope for permissions or access grants.

## The 9:00 race

At 09:00:00.000 policy v18 is committed and the authoritative revision advances; an asynchronous invalidation event is published. At about +50 milliseconds a request arrives while that event is still in transit. At about +100 milliseconds the cache layers return a candidate answer built under v17. The orchestrator validates the candidate against the registry, which returns the current revision, v18, so the validation gate rejects the v17 candidate and the answer is recomputed under v18. Final authorization then denies access, because 21 days exceeds the 14-day window. At about +300 milliseconds the delayed invalidation event reaches the cache layers and evicts the stale copies. Correctness never depended on waiting for it.

Because invalidation events can arrive late, an access decision must be checked against an authoritative source that reflects the latest committed policy. That carries a consistency assumption worth naming: the registry read used for validation must reflect the committed change, through a linearizable or read-your-writes read. A lagging registry replica cannot independently guarantee freshness, so if the registry cannot prove it is current, sensitive requests fail closed: no cached access decision is trusted, no access is granted, no document is opened, and the requester is told access cannot currently be verified. Events clean up; read-time validation protects the decision. Low-risk public content may accept a stale read inside a declared bound. An access decision should not.

[[FIGURE:figure3]]

## Failure behavior is the design

Assume invalidation messages are delayed, lost, duplicated and out of sequence. Give events identifiers, scope and monotonic epochs so duplicates are harmless and older events cannot overwrite newer state. Durable replay and reconciliation must rebuild missed invalidations. Concurrent writes need version checks: a safe refill records the epoch it read and is rejected or quarantined if that epoch is no longer current, so a slow writer cannot restore pre-change data.

If the registry is unavailable, bypass still requires authentication and authorization. For sensitive entries, fail closed or recompute through the authorized path. Public content may use an explicit, monitored bounded-stale mode.

Invalidating a popular entry can cause a stampede. Use request coalescing, staggered refresh, load shedding and per-tenant limits, or coherence melts the authoritative service at 9:00.

## What a simulation can and cannot show

A deterministic simulation checks protocol logic under controlled change rates. It is not evidence about real production traffic.

The companion simulator saves one workload trace per seed before any strategy runs, then replays identical requests, identities, entitlements and truth changes under four strategies: TTL only, short TTL, event invalidation, and invalidation plus read-time validation. The main run uses 10 seeds, 15,000 requests per seed, 150,000 requests per strategy, multi-layer answer, summary and action pipelines, artifacts with two to four dependencies, 98% dependency coverage, 99% registry availability and propagation delays. Mandatory tenant and entitlement checks are identical in every strategy, so coherence gets no benefit from authorization.

A content issue is stale, deleted or unauthorized material actually served; its rate uses served requests as the denominator. Cache reuse is the share of all requests served from at least one cache layer, which is different from merely finding a candidate: candidates can be rejected by validation, and that rejection is the mechanism working, not a failed lookup. Cost is in synthetic units per request, including read-time validation and the commit-time check described below, so the strategies are compared on equal terms.

| Strategy | Content issue rate | Cache reuse | Synthetic cost/request |
|---|---|---|---|
| TTL only | 3.233% (4,476 / 138,467 served) | 80.54% | 5.14 |
| Short TTL | 0.119% (165 / 138,374 served) | 40.14% | 11.01 |
| Event invalidation | 0.153% (212 / 138,373 served) | 79.63% | 5.41 |
| Invalidation + validation | 0.079% (109 / 138,372 served) | 78.77% | 5.88 |

The trade-off is the finding. Short TTL nearly matches validation on content issues, but it buys that safety by giving up most reuse: 40.14% of requests served from cache at 11.01 synthetic cost units, about 1.87 times the cost of invalidation plus validation, which keeps 78.77% reuse. Event invalidation is inexpensive and effective when dependencies are known. Read-time validation closes the gap created by delayed events when the registry reflects the latest committed state. Both mechanisms remain vulnerable to dependencies the system never captured. No strategy here is universally optimal. A public help page and an access decision should not pay the same price for freshness, which is why the guarantee table earlier matters more than any single row.

Unauthorized disclosure was zero in every strategy, because mandatory tenant and entitlement checks were identical across strategies. That zero belongs to the authorization gate, not to coherence, and this article does not claim otherwise. The paired improvement of validation over TTL only was 3.154 percentage points on average across the ten seeds (standard deviation 0.850). These are synthetic paired comparisons under stated assumptions, not production rates.

Why do 109 content issues remain under validation? Because validation can only inspect recorded dependencies. At 98% dependency coverage, roughly two in every hundred dependencies were never captured, so an artifact can pass every check the system knows how to run while still resting on a fact that changed. That is different from explicitly unknown provenance, which the protocol handles conservatively by bypassing or denying: the residual failures come from dependencies the system failed to discover at all, compounded in some runs by delayed events and registry unavailability. The sensitivity analysis makes the point directly. At 100% captured dependencies, validation produced zero observed content issues in this simulation; at 90% coverage the rate rose to 0.287%. Across the workloads and parameter ranges tested, dependency coverage had the greatest influence on residual content failures. Complete dependency capture produced zero observed content issues in this simulation, but production systems may contain dependencies that are considerably harder to identify and track.

Actions need one more distinction. Before commit, the strategies proposed stale-state actions at very different rates: 782 of 26,413 proposed actions under TTL only, 27 under short TTL, 36 under event invalidation and 26 under validation, each out of 26,412 proposed. Those are proposals, not executions. The simulator therefore adds a separate authoritative commit-time stage, identical for every strategy, which re-verifies current state, policy and authorization immediately before an action commits, at a charged cost of 0.4 synthetic units per proposed action. Stale proposals are rejected and recomputed where possible; 306 proposals per strategy were refused outright when validation was unavailable, failing closed. After that stage, committed actions carrying stale state were zero in every strategy, as were unauthorized committed actions. That zero is a property of the shared mandatory commit check, not of any caching strategy. What coherence changes is how much wrong work reaches that gate: 771 rejected proposals under TTL only, against 26 under validation. Measuring proposals and committed actions separately reveals how much incorrect work each caching strategy allows to reach the final authorization check.

[[FIGURE:figure4]]

[[FIGURE:figure5]]

### Resurrection tests

After a policy change, revocation or deletion, verify old material cannot reappear through a semantic hit, rebuilt index, restored backup, replayed event, stale refill, summarized memory or earlier pending action. Test duplicate and out-of-sequence events and a writer that starts before the change and finishes after it.

## Adoption roadmap

First, catalogue the caches and memories affecting promises, permissions or access grants, naming an owner per cache layer. Second, add dependency and epoch fields to new writes; mark legacy entries unknown-lineage. Third, add read-time validation for semantic answers, memory and tool results, in shadow mode first to measure false bypasses. Fourth, connect policy, identity and document change events, with durable replay and reconciliation owned by the platform team. Fifth, require commit-time revalidation, owned by the action service and the policy owner. Finally, run resurrection tests in release pipelines and drills, with security and privacy owners reviewing sensitive deletions.

Back to 9:07. The cached result names policy v17, but the epoch has advanced. Validation rejects the stale answer, retrieval excludes the superseded document, the memory claiming access is allowed is quarantined, and any pending access grant rechecks authorization before commit, where the authoritative access service denies it. The assistant gives the correct answer under the 14-day rule, or says it cannot verify access yet and does not grant access or open the document. Coherence is reuse that knows when it has expired.

Five caches are fine. Five independent versions of reality are not.

Companion repository and release: https://github.com/rahulJava/ai-cache-coherence/releases/tag/v1.1.0

## About the author

Rahul Ratra is a Staff Software Engineer working on large-scale distributed systems. He is an IEEE Senior Member. LinkedIn: www.linkedin.com/in/rahulratra

## References

1. Semantic Caching for Private AI: Security, Freshness, Cost, VDF. https://vdf.ai/blog/semantic-caching-private-ai-security-freshness/
2. Muhammad Mansoor, Tahir Ahmad and Yeo-Chan Yoon, Risk-Constrained Freshness-Aware Semantic Caching for Open-Web Retrieval-Augmented LLMs, arXiv:2607.04281, preprint submitted 5 July 2026. https://arxiv.org/abs/2607.04281
3. Sangam Das, Derived-Memory Provenance Erasure, Non-Revival and Task-Preserving Context Minimization for AI Agents, draft-das-agent-memory-erasure-minimization-00, Internet-Draft, work in progress, December 2026, expires 4 June 2027. https://datatracker.ietf.org/doc/draft-das-agent-memory-erasure-minimization/00/
