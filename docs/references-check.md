# References check

Checked 28 December 2026 by fetching or searching the public pages below. This file records verification only; it is not part of the article.

## 1. The AI Journal — Beyond Simple Lookups

- URL: https://aijourn.com/beyond-simple-lookups-building-enterprise-grade-rag-systems/
- Status: live page fetched successfully; title confirmed as "Beyond Simple Lookups: Building Enterprise-Grade RAG Systems".
- Use in article: enterprise RAG and event-based cache invalidation as part of keeping answers current. The page describes an event-based cache invalidation system using API notifications, feedback thresholds, verification checks and content change detection.
- Caution: article does not rely on the page's performance claims.

## 2. VDF — Semantic Caching for Private AI

- URL: https://vdf.ai/blog/semantic-caching-private-ai-security-freshness/
- Status: live page fetched successfully; title confirmed as "Semantic Caching for Private AI: Security, Freshness, Cost".
- Use in article: overlap explicitly acknowledged. The page argues for dependency manifests (source IDs/revisions, index generation, entitlement-policy, model, prompt, tool and safety-policy versions), re-authorizing every cache hit against current permissions, event-driven invalidation, tombstones, reconciliation and freshness objectives by answer class.
- Differentiation in article: extending one coherence discipline across semantic answers, retrieval, agent memory/derived claims, tool results and pending actions, rather than claiming dependency manifests or access/freshness checks are new.

## 3. FreshCache preprint

- Reference: Muhammad Mansoor, Tahir Ahmad and Yeo-Chan Yoon, "Risk-Constrained Freshness-Aware Semantic Caching for Open-Web Retrieval-Augmented LLMs", arXiv:2607.04281.
- URL: https://arxiv.org/abs/2607.04281
- Status: arXiv record found in search; submitted 5 July 2026, v1. Treated in article as a preprint, not peer-reviewed evidence.
- Use in article: risk-constrained / risk-based freshness, staleness probability estimates and per-tier error budgets for semantic cache reuse in open-web RAG. Article distinguishes probabilistic freshness from proof that a specific superseded policy or revoked permission is absent.
- Caution: no FreshCache performance numbers are quoted in the article.

## 4. IETF Internet-Draft on derived-memory erasure

- Reference: Sangam Das, "Derived-Memory Provenance Erasure, Non-Revival and Task-Preserving Context Minimization for AI Agents", draft-das-agent-memory-erasure-minimization-00.
- URL: https://datatracker.ietf.org/doc/draft-das-agent-memory-erasure-minimization/00/
- Status: IETF datatracker record found in search; dated 1 December 2026, expires 4 June 2027, marked Work in Progress / I-D Exists, intended status Informational. Not an RFC or settled standard.
- Use in article: transitive revocation through a derivation graph / revocation closure, preserving items with independent authority, retrieval admission refusing revoked material, and non-revival after restoration or asynchronous jobs.
- Caution: article labels it a draft proposal still in progress and does not present it as adopted guidance.

## 5. vLLM cache configuration documentation

- URL: https://docs.vllm.ai/en/latest/api/vllm/config/cache/
- Status: live documentation page fetched successfully; describes KV cache configuration including `enable_prefix_caching`, prefix-cache block hashing and related settings.
- Use in article: supports the narrow point that prefix/KV caching reuses shared computation for a prompt prefix. Article does not claim vLLM returns cached business answers.
- Caution: "latest" documentation can change; recheck field names before publication if any are named. The article names no specific configuration field.
