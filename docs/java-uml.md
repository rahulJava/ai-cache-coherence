# Java reference implementation: class diagram

Source: [`figures/uml.puml`](figures/uml.puml) (PlantUML), rendered as
[`figures/uml.svg`](figures/uml.svg). The same diagram in Mermaid, for
renderers without PlantUML:

```mermaid
classDiagram
    class CachedArtifact {
        String id
        CacheKind kind
        String tenantId
        String requiredPermission
        long expiresAt
        long generation
        String modelVersion
        String promptVersion
        String toolVersion
        Provenance provenance
        Set verifiedIndependentOf
    }
    class Dependency {
        String sourceId
        long observedVersion
    }
    class Claim {
        String id
        List sourceIds
        boolean essential
        minimumSupport()
    }
    class SourceState {
        String sourceId
        String tenantId
        long version
        boolean deleted
        String requiredPermission
        Set revokedTenants
    }
    class EpochRegistry {
        register(state) boolean
        advance(state) boolean
        state(sourceId) Optional
        epoch(sourceId) long
        setAvailable(boolean)
    }
    class RequestContext {
        String tenantId
        Set permissions
        Sensitivity sensitivity
        Purpose purpose
        long now
        failClosed() boolean
    }
    class Validator {
        validate(artifact, ctx, registry) ValidationResult
    }
    class ValidationResult {
        Outcome outcome
        Disposition disposition
        List preservedClaimIds
        List droppedClaimIds
        List quarantinedClaimIds
    }
    class ArtifactCache {
        putIfCurrent(artifact, registry) boolean
        onEvent(event) int
        quarantinedIds() Set
    }
    class InvalidationEvent {
        String eventId
        String sourceId
        long version
        Type type
    }
    class EventBus {
        publish(event)
        publishDelayed(event, deliverAt)
        drop(eventId)
        tick(now) int
    }
    class Replica {
        String id
        double kvLocality
        int queueLoad
        long freshnessEpoch
        boolean healthy
    }
    class Router {
        route(replicas, ctx, requiredEpoch) RoutingDecision
    }

    CachedArtifact "1" *-- "*" Dependency
    CachedArtifact "1" *-- "*" Claim
    EpochRegistry "1" *-- "*" SourceState
    Validator ..> CachedArtifact : validates
    Validator ..> RequestContext : against
    Validator ..> EpochRegistry : current epochs
    Validator ..> ValidationResult : produces
    ArtifactCache "1" *-- "*" CachedArtifact
    ArtifactCache ..> InvalidationEvent : applies
    EventBus ..> InvalidationEvent : delivers (delay/loss/dup)
    Router ..> Replica : filters, then scores locality
    Router ..> RequestContext : compatibility
```

## Design notes

- **Serve-time validation is the correctness mechanism.** `Validator`
  compares every `Dependency.observedVersion` with the current
  `SourceState.version` in `EpochRegistry`, plus tenant, permission,
  expiry, deployment compatibility, and lineage. `EventBus` delivery
  (delayed, lost, duplicated, out of sequence) only affects how early
  `ArtifactCache` evicts or quarantines; it cannot make a stale artifact
  servable.
- **Monotonic epochs.** `EpochRegistry.advance` and
  `ArtifactCache.onEvent` both ignore versions that are not greater than
  what they have already applied, so duplicate and out-of-sequence events
  are harmless. Deleted sources remain as tombstones, which is what
  blocks resurrection from backups or lagging replicas.
- **Fail closed where harm is possible.** With the registry unavailable,
  sensitive data and actions (access grant, tool action) are denied; public
  answers bypass the cache. Refills during an outage are rejected.
- **Claim-level provenance.** A `Claim` records its supporting sources.
  When one is revoked, the artifact is quarantined and claims are
  reassessed: enough remaining support preserves the claim for
  regeneration, unrelated claims are untouched, an essential claim
  without support discards the artifact.
- **Missing lineage is not independence.** `Provenance.UNKNOWN` never
  serves; `VERIFIED_INDEPENDENT` serves despite changes to the named
  sources because independence was explicitly established.
- **Routing filters before scoring.** `Router` removes unhealthy,
  wrong-tenant, version-incompatible, or freshness-behind replicas
  first, then trades KV locality against queue load among the rest.
