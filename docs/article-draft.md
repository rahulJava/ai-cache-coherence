# AI Systems Have Five Caches and No Cache Coherence

*How stale answers, revoked permissions and persistent agent memory are turning AI reliability into a distributed-systems problem.*

[[FIGURE:hero]]

At 9:00 a.m., an organization changes its access policy from v17 to v18: project documents that were accessible for 30 days after a project ends are now accessible for only 14 days. There is no grandfathering in this hypothetical policy, so there is no ambiguity about which rule applies. At 9:07, a contractor whose project ended 21 days ago asks an AI assistant whether they can still access the project documents.

The assistant says yes.

Nothing there requires a hallucinating model. Retrieval may surface the old access-policy document. A semantic cache may match a correct answer from yesterday. A cached access result may still say the contractor is allowed, and agent memory may retain that conclusion. The authoritative access service, if asked, would deny access under the 14-day rule. Each layer is plausible alone. Together they produce a promise the organization will not honor.

Telling the contractor they can access the documents is not the same as granting access or opening a document. The grant path can and should check authorization authoritatively before access is granted or any document is opened. But the wrong promise is already a failure: the contractor may plan work around documents they cannot open, or pass that assurance on to others. Protect both, at different strengths.

That leads to the question this article is organized around: when a fact changes, how do we identify and invalidate every cached answer, memory, derived conclusion and pending action that depended on it?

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

These layers fail differently. A KV cache does not normally produce an old access answer itself; vLLM's prefix-caching configuration concerns shared computation, correct only if the prefix is identical in context [5]. A semantic cache can skip the whole reasoning path. Enterprise retrieval writing treats event-based invalidation as part of keeping answers current [1], and recent work on semantic caching for private AI argues a hit should be re-authorized and checked against dependency revisions, not admitted on similarity alone [2]. Those mechanisms are not new in isolation. The gap is one coherence discipline across all five layers and pending actions.

## A TTL is a guess, not coherence

Expire answers after an hour, refresh the index nightly, keep tool results five minutes. TTLs are a useful backstop, but they say how old an entry is, not whether its facts are still true. A policy can change one minute after caching, leaving 59 minutes of confident error. A permission can be revoked seconds after a summary is written. Shortening the TTL narrows the window and raises cost; it cannot distinguish a stale public description from a stale access promise.

FreshCache, a July 2026 preprint on freshness-aware semantic caching, treats reuse as a risk decision against per-tier error budgets [3]. That helps with public, probabilistic freshness. It cannot prove a known-superseded policy or revoked permission is absent. Risk-based expiry decides when to recheck, not whether a specific dependency is still valid.

## What happens when AI remembers a conclusion after its evidence disappears?

Suppose memory says, "This contractor can access the project documents under access policy v17," traced to three sources: the v17 policy document, the project record showing when the project ended, and an access note. Now v17 is superseded, or one source is revoked.

Deleting the source is not enough; deleting everything is too much. Quarantine the claim from reuse and reassess it against the remaining authorized evidence. If two sources support a narrower claim, keep that with new provenance. If not, retire it. Preserve unrelated memories, such as a preferred language supported elsewhere.

Blocking reuse differs from physical erasure. Stop serving the memory immediately while replicas, indexes, backups and logs are cleaned up separately. For sensitive material, the read path must refuse it before erasure completes everywhere, or "deleted" means only one table no longer shows it.

With incomplete lineage, the safe options are broader quarantine, reconstruction from authorized sources, or retirement. Guessing it is probably unaffected is how revoked material survives. Provenance can itself be sensitive, so keep identifiers, versions and hashes under access control, not copied source text. A December 2026 IETF Internet-Draft, still work in progress, explores transitive revocation and non-revival for derived memory [4]. Read it as a proposal, not a settled standard.

[[FIGURE:figure2]]

## A coherence protocol in five rules

This needs shared dependency metadata and read-time validation across separate cache layers, not one giant cache.

**1. Record dependencies at write time.** Each answer, chunk, memory, claim and pending action carries tenant, purpose, authorization scope, source identifiers and revisions, policy version, and model and prompt version where relevant. Unknown dependencies are marked unknown, not treated as none.

**2. Advance an epoch when a fact changes.** An epoch is a monotonic version marker for a scope such as contractor access policy, a document collection or a tenant permission set. The authoritative owner advances it: policy service, identity system, or document/deletion service. Entries record the epoch they were built under.

**3. Find affected entries through a dependency index.** A reverse index maps dependency and epoch to entries that used it, so events mark them stale, quarantined or deleted without scanning answer text for implications. Epoch comparison at read time covers an incomplete index.

**4. Validate at read time.** Compare tenant and authorization, revisions and epochs, deletion markers, model and prompt compatibility, and maximum age. A hit is a new disclosure and, for tools, a potential action. Similarity nominates a candidate; validation decides.

**5. Revalidate before commitment.** Pending actions recheck authoritative state before committing. Cache may explain, prepare and queue. It may not grant access or open a document on a cached access result alone.

Cache layers keep their own eviction and latency profiles. They cannot keep separate notions of whether v17 is current.

```java
Decision validate(Entry e, Request r, Registry reg) {
    if (!e.tenantId().equals(r.tenantId()) || !r.authorizedFor(e.scope())) return DENY;
    if (e.deleted() || e.dependencies().isEmpty()) return EVICT;
    for (Dependency d : e.dependencies()) {
        var current = reg.current(d.id());          // version, epoch, deleted flag
        if (current == null || current.deleted()) return EVICT;
        if (current.epoch() != d.epoch() || !current.version().equals(d.version()))
            return BYPASS; // recompute from authoritative sources; do not serve stale
    }
    return SERVE;
}
```

Bypass means recompute, evict means never offer it again, deny means this requester must not receive it even if another could.

[[FIGURE:figure1]]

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

At 9:00:00.000 the policy changes and the epoch advances. At +50 milliseconds the invalidation event is in flight. At +100 milliseconds a request reads an answer built under the old epoch. At +300 milliseconds the event arrives and evicts it.

If the +100 millisecond request only listens for events, it serves stale data. If it validates epoch against the registry, it bypasses. State the assumption plainly: delivery may lag, so consequential correctness cannot depend on events alone. Events clean up; read-time validation protects the decision. Low-risk public content may accept that stale read inside a declared bound. An access decision should not.

[[FIGURE:figure3]]

## Failure behavior is the design

Assume invalidation messages are delayed, lost, duplicated and out of sequence. Give events identifiers, scope and monotonic epochs so duplicates are harmless and older events cannot overwrite newer state. Durable replay and reconciliation must rebuild missed invalidations. Concurrent writes need version checks: a safe refill records the epoch it read and is rejected or quarantined if that epoch is no longer current, so a slow writer cannot restore pre-change data.

If the registry is unavailable, bypass still requires authentication and authorization. For sensitive entries, fail closed or recompute through the authorized path. Public content may use an explicit, monitored bounded-stale mode.

Invalidating a popular entry can cause a stampede. Use request coalescing, staggered refresh, load shedding and per-tenant limits, or coherence melts the authoritative service at 9:00.

## What a simulation can and cannot show

A deterministic simulation checks protocol logic under controlled change rates. It is not evidence about real production traffic.

The companion simulator saves one workload trace per seed before any strategy runs, then replays identical requests, identities, entitlements and truth changes under four strategies: TTL only, short TTL, event invalidation, and invalidation plus read-time validation. The main run uses 10 seeds, 15,000 requests per seed, 150,000 requests per strategy, multi-layer answer, summary and action pipelines, artifacts with two to four dependencies, 98% dependency coverage, 99% registry availability and propagation delays. Mandatory tenant and entitlement checks are identical in every strategy, so coherence gets no benefit from authorization.

Pooled content issues, meaning stale, deleted or unauthorized material actually served, were 4,476 of 138,467 served requests for TTL only (3.233%), 165 of 138,374 for short TTL (0.119%), 212 of 138,373 for event invalidation (0.153%), and 109 of 138,372 for invalidation plus validation (0.079%). Unauthorized disclosure was zero in every strategy because the entitlement gate was mandatory. Short TTL nearly matched validation on content issues but served any layer from cache for only 40.14% of requests at 10.94 synthetic cost units per request. Validation served 78.77% from some cache layer at 5.81 units, versus 80.54% and 5.05 units for TTL only. The paired validation improvement over TTL was 3.154 percentage points on average across seeds, with standard deviation 0.850. At 90% dependency coverage, validation content issues rose to 0.287%; coverage, not event speed, became the binding constraint. These are synthetic paired comparisons, not production rates.

Report stale reuse removed, hit rate given up and validation load together.

[[FIGURE:figure4]]

[[FIGURE:figure5]]

### Resurrection tests

After a policy change, revocation or deletion, verify old material cannot reappear through a semantic hit, rebuilt index, restored backup, replayed event, stale refill, summarized memory or earlier pending action. Test duplicate and out-of-sequence events and a writer that starts before the change and finishes after it.

## Adoption roadmap

First, catalogue the caches and memories affecting promises, permissions or access grants, naming an owner per cache layer. Second, add dependency and epoch fields to new writes; mark legacy entries unknown-lineage. Third, add read-time validation for semantic answers, memory and tool results, in shadow mode first to measure false bypasses. Fourth, connect policy, identity and document change events, with durable replay and reconciliation owned by the platform team. Fifth, require commit-time revalidation, owned by the action service and the policy owner. Finally, run resurrection tests in release pipelines and drills, with security and privacy owners reviewing sensitive deletions.

Back to 9:07. The cached result names policy v17, but the epoch has advanced. Validation rejects the stale answer, retrieval excludes the superseded document, the memory claiming access is allowed is quarantined, and any pending access grant rechecks authorization before commit, where the authoritative access service denies it. The assistant gives the correct answer under the 14-day rule, or says it cannot verify access yet and does not grant access or open the document. Coherence is reuse that knows when it has expired.

Five caches are fine. Five independent versions of reality are not.

Companion repository and release: https://github.com/rahulJava/ai-cache-coherence/releases/tag/v1.0.0

## About the author

Rahul Ratra is a Staff Software Engineer working on large-scale distributed systems. He is an IEEE Senior Member. LinkedIn: www.linkedin.com/in/rahulratra

## References

1. Beyond Simple Lookups: Building Enterprise-Grade RAG Systems, The AI Journal. https://aijourn.com/beyond-simple-lookups-building-enterprise-grade-rag-systems/
2. Semantic Caching for Private AI: Security, Freshness, Cost, VDF. https://vdf.ai/blog/semantic-caching-private-ai-security-freshness/
3. Muhammad Mansoor, Tahir Ahmad and Yeo-Chan Yoon, Risk-Constrained Freshness-Aware Semantic Caching for Open-Web Retrieval-Augmented LLMs, arXiv:2607.04281, preprint submitted 5 July 2026. https://arxiv.org/abs/2607.04281
4. Sangam Das, Derived-Memory Provenance Erasure, Non-Revival and Task-Preserving Context Minimization for AI Agents, draft-das-agent-memory-erasure-minimization-00, Internet-Draft, work in progress, December 2026, expires 4 June 2027. https://datatracker.ietf.org/doc/draft-das-agent-memory-erasure-minimization/00/
5. vLLM cache configuration documentation. https://docs.vllm.ai/en/latest/api/vllm/config/cache/
