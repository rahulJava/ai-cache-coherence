# Java reference implementation: class diagram

Source: [`figures/uml.puml`](figures/uml.puml) (PlantUML), rendered as
[`figures/uml.svg`](figures/uml.svg). The same diagram in Mermaid, for
renderers without PlantUML:

```mermaid
classDiagram
    class CachedArtifact {
        <<record>>
        String id
        CacheKind kind
        String tenantId
        String requiredPermission
        String payload
        long createdAt / expiresAt / generation
        String modelVersion / promptVersion / toolVersion
        List~Dependency~ dependencies
        List~Claim~ claims
        Provenance provenance = UNKNOWN (default)
        Set~String~ verifiedIndependentOf
        dependsOn(sourceId) boolean
        builder(id) Builder
    }
    class Dependency {
        <<record>>
        String sourceId
        long observedVersion
    }
    class Claim {
        <<record>>
        String id
        String text
        List~String~ sourceIds
        boolean essential
        minimumSupport() int
    }
    class CacheKind {
        <<enum>>
        KV_PREFIX
        SEMANTIC_ANSWER
        RETRIEVAL
        AGENT_MEMORY
        TOOL_RESULT
    }
    class Provenance {
        <<enum>>
        COMPLETE
        UNKNOWN (default)
        VERIFIED_INDEPENDENT
    }
    class SourceState {
        <<record>>
        String sourceId
        String tenantId
        long version
        boolean deleted
        String requiredPermission
        Set~String~ revokedTenants
        long updatedAt
        live(...) / withVersion(v)
        deletedAt(v) / revoking(t, v)
        requiring(p, v)
    }
    class EpochRegistry {
        register(state) boolean
        advance(state) boolean (monotonic only)
        state(sourceId) Optional~SourceState~
        epoch(sourceId) long
        snapshotEpochs() Map
        isAvailable() boolean
        setAvailable(boolean) (outage simulation)
    }
    class RequestContext {
        <<record>>
        String tenantId
        String principalId
        Set~String~ permissions
        Sensitivity sensitivity
        Purpose purpose
        long now
        String modelVersion / promptVersion / toolVersion
        failClosed() boolean
        hasPermission(p) boolean
        builder(tenantId) Builder
    }
    class Sensitivity {
        <<enum>>
        PUBLIC
        INTERNAL
        SENSITIVE
    }
    class Purpose {
        <<enum>>
        ANSWER
        ACCESS_GRANT
        TOOL_ACTION
    }
    class Validator {
        validate(artifact, ctx, registry) ValidationResult
    }
    class ValidationResult {
        <<record>>
        Outcome outcome
        List~String~ reasons
        Disposition disposition
        List~String~ preservedClaimIds
        List~String~ droppedClaimIds
        List~String~ quarantinedClaimIds
        canServe() boolean
    }
    class Outcome {
        <<enum>>
        SERVE
        BYPASS
        EVICT
        DENY
    }
    class Disposition {
        <<nested enum>>
        SERVE_AS_IS
        REGENERATE
        DISCARD
        NONE
    }
    class ArtifactCache {
        putIfCurrent(artifact, registry) boolean
        putUncheckedForSimulation(artifact)
        get(id) / contains(id) / size() / evict(id)
        onEvent(event) int (dedupe + monotonic)
        quarantinedIds() / quarantined(id)
        localEpoch(sourceId) long
    }
    class InvalidationEvent {
        <<record>>
        String eventId
        String sourceId
        long version
        Type type
        String tenantId
        long occurredAt
        of(id, source, version, type)
    }
    class Type {
        <<nested enum>>
        UPDATE
        DELETE
        PERMISSION_REVOKE
        POLICY_CHANGE
        MODEL_CHANGE
    }
    class EventBus {
        subscribe(consumer)
        publish(event)
        publishDelayed(event, deliverAt)
        drop(eventId)
        tick(now) int
        pendingCount() int
    }
    class Replica {
        <<record>>
        String id
        String modelVersion / promptVersion
        String toolVersion
        double kvLocality
        int queueLoad
        long freshnessEpoch
        boolean healthy
        String tenantId
        of(...) / withVersions(...) / withHealthy(v)
    }
    class Router {
        route(replicas, ctx, requiredEpoch) RoutingDecision
    }

    CachedArtifact "1" *-- "0..* dependencies (COMPLETE: 1..*)" Dependency
    CachedArtifact "1" *-- "0..* claims" Claim
    CachedArtifact --> CacheKind : 1 --> 1 kind
    CachedArtifact --> Provenance : 1 --> 1 provenance
    Claim ..> Dependency : sourceIds subset of dependency sourceIds
    EpochRegistry "1" *-- "0..* states" SourceState
    RequestContext --> Sensitivity : 1 --> 1
    RequestContext --> Purpose : 1 --> 1
    Validator ..> CachedArtifact : validates 1
    Validator ..> RequestContext : against 1
    Validator ..> EpochRegistry : current epochs
    Validator ..> ValidationResult : produces 1
    ValidationResult --> Outcome : 1 --> 1
    ValidationResult --> Disposition : 1 --> 1
    ArtifactCache "1" *-- "0..* entries + 0..* quarantined" CachedArtifact
    ArtifactCache ..> InvalidationEvent : applies 0..*
    ArtifactCache ..> EpochRegistry : putIfCurrent checks
    InvalidationEvent --> Type : 1 --> 1
    EventBus ..> InvalidationEvent : delivers 0..* (delay/loss/dup)
    EventBus ..> ArtifactCache : subscribers 0..*
    Router ..> Replica : filters 0..*, then scores locality
    Router ..> RequestContext : compatibility 1
```

## Design notes

- **Serve-time validation is the correctness mechanism.** `Validator`
  compares every `Dependency.observedVersion` with the current
  `SourceState.version` in `EpochRegistry`, plus tenant, permission,
  expiry, deployment compatibility, and lineage. `EventBus` delivery
  (delayed, lost, duplicated, out of sequence) only affects how early
  `ArtifactCache` evicts or quarantines; it cannot make a stale artifact
  servable.
- **Lineage defaults to unknown, and unknown is never reused.**
  `CachedArtifact`'s canonical constructor and its builder both default
  provenance to `Provenance.UNKNOWN` (including a `null` provenance);
  missing lineage is never promoted to `COMPLETE`. The validator denies
  unknown lineage for sensitive data and consequential actions (access
  grant, tool action) and bypasses the cache to recompute for public or
  internal answers, preserving no claims. Refills with unknown lineage
  are not cached, and an invalidation event evicts unknown-lineage
  entries for its tenant because they cannot be proved unaffected.
- **Complete lineage must be recorded, independence must be scoped.**
  `COMPLETE` requires a non-empty `dependencies` list and an empty
  `verifiedIndependentOf`: empty dependencies are missing lineage, not
  proof of independence. `VERIFIED_INDEPENDENT` requires a named,
  non-empty scope in `verifiedIndependentOf`, disjoint from
  `dependencies`; changes to the named sources do not invalidate the
  artifact, but remaining dependencies (possibly none) are still
  validated and tenant, permission, expiry, and model/prompt/tool
  compatibility checks still apply in full. `UNKNOWN` cannot claim
  verified independence. Inconsistent combinations are rejected with
  `IllegalArgumentException` at construction, as are duplicate
  dependency source ids, duplicate claim ids, and claims citing a source
  outside `dependencies` (claim `sourceIds` are non-empty, distinct, and
  a subset of the dependency source ids).
- **Monotonic epochs.** `EpochRegistry.advance` and
  `ArtifactCache.onEvent` both ignore versions that are not greater than
  what they have already applied, so duplicate and out-of-sequence events
  are harmless. Deleted sources remain as tombstones, which is what
  blocks resurrection from backups or lagging replicas.
- **Fail closed where harm is possible.** With the registry unavailable,
  sensitive data and actions (access grant, tool action) are denied;
  public answers bypass the cache. The same split applies when a
  dependency has no registry state or the registry is behind the
  artifact's observed version. Refills during an outage are rejected.
- **Claim-level provenance.** A `Claim` records its supporting sources.
  When one is revoked, the artifact is quarantined and claims are
  reassessed: enough remaining support preserves the claim for
  regeneration, unrelated claims are untouched, an essential claim
  without support discards the artifact.
- **Routing filters before scoring.** `Router` removes unhealthy,
  wrong-tenant, version-incompatible, or freshness-behind replicas
  first, then trades KV locality against queue load among the rest.
