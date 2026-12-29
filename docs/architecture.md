# Architecture

The request path and change-event path are separate. A request may find candidate artifacts in GPU KV/prefix state, semantic answer cache, retrieval/vector index, agent memory or tool-result cache. A candidate is not usable until tenant, authorization, dependency epoch/version, deletion state, model/prompt/tool compatibility and freshness checks pass. Pending actions revalidate authoritative state before commit.

Change events are durable and replayable. Policy, identity, document and deployment owners advance monotonic epochs and publish invalidation events. A dependency index maps sources to dependent artifacts for targeted eviction or quarantine. Read-time validation catches delayed, lost or out-of-order events. Routing filters incompatible or stale replicas before optimizing KV locality, load or cost.

See `docs/figures/figure1-architecture.svg`, `docs/figures/figure2-dependency-graph.svg`, `docs/figures/figure3-sequence-race.svg`, and `docs/java-uml.md`.
