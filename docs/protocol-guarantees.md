# Protocol guarantees and failure behavior

- Public content may use bounded staleness with a stated maximum age.
- Availability and delivery estimates need a short freshness window and visible uncertainty.
- Pricing needs current rules at quote time and recheck on conversion.
- Refunds, credits and account changes require authoritative validation at commit.
- Permissions and sensitive deletions require current authorization/deletion checks before disclosure or reuse.

Events may be delayed, lost, duplicated or out of order. Monotonic epochs make duplicates harmless and prevent older events overwriting newer state. Durable replay and reconciliation rebuild missed invalidations. Safe refill records the epoch read and is rejected or quarantined if that epoch is no longer current. Registry outage fails closed for sensitive, refund and tool-action requests; public content may use explicit monitored bounded-stale mode. Cache bypass still enforces authentication and authorization. Request coalescing, staggered refresh, load shedding and per-tenant limits control invalidation stampedes.

Blocking reuse is distinct from physical erasure. Sensitive material is refused on the read path immediately while replicas, indexes, backups and logs are cleaned separately.
