# Protocol guarantees and failure behavior

- Public content may use bounded staleness with a stated maximum age.
- Operational status and schedule estimates need a short freshness window and visible uncertainty.
- Access decisions need the current policy at answer time and a recheck before access is granted or a document is opened.
- Access grants and account changes require authoritative validation at commit.
- Permissions and sensitive deletions require current authorization/deletion checks before disclosure or reuse.

Events may be delayed, lost, duplicated or out of sequence. Monotonic epochs make duplicates harmless and prevent older events overwriting newer state. Durable replay and reconciliation rebuild missed invalidations. Safe refill records the epoch read and is rejected or quarantined if that epoch is no longer current. Registry outage fails closed for sensitive, access-grant and tool-action requests; public content may use explicit monitored bounded-stale mode. Cache bypass still enforces authentication and authorization. Request coalescing, staggered refresh, load shedding and per-tenant limits control invalidation stampedes.

Blocking reuse is distinct from physical erasure. Sensitive material is refused on the read path immediately while replicas, indexes, backups and logs are cleaned separately.
