package coherence;

import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Optional;
import java.util.Set;

/**
 * One cache node's entry map. It applies invalidation events early (evict on
 * update/delete, quarantine on permission revoke), but serving still goes
 * through {@link Validator}, because events can be delayed or lost.
 *
 * <p>Refills are guarded three ways. {@link #putIfCurrent} refuses an
 * artifact with unknown lineage (it could never be served, so caching it
 * only stores unverifiable state), an artifact whose dependencies are no
 * longer current or no longer accessible to its tenant, whose generation
 * is not newer than the entry it would replace (a slow stale refill finishing after a
 * fresh one), or that depends on a tombstoned source at or before the
 * deletion epoch (resurrection from a backup or lagging replica).
 */
public final class ArtifactCache {
    private final Map<String, CachedArtifact> entries = new HashMap<>();
    private final Map<String, CachedArtifact> quarantine = new HashMap<>();
    private final Map<String, Long> localEpochs = new HashMap<>();
    private final Map<String, Long> tombstones = new HashMap<>();
    private final Set<String> seenEventIds = new HashSet<>();

    /** Seeds an entry without checks; for simulating pre-existing cache state. */
    public synchronized void putUncheckedForSimulation(CachedArtifact artifact) {
        entries.put(artifact.id(), artifact);
    }

    /**
     * Stores a refill only if its lineage is known, it is still current,
     * and it is newer than what it replaces. Returns true if stored.
     * Fails closed when the registry is unavailable or lineage is unknown:
     * an unverifiable refill is not cached. A verified-independent refill
     * is stored on the strength of its remaining dependencies (possibly
     * none); the named independent sources are not consulted.
     */
    public synchronized boolean putIfCurrent(CachedArtifact artifact, EpochRegistry registry) {
        if (artifact.provenance() == Provenance.UNKNOWN) {
            return false; // unknown lineage can never be served; do not cache it
        }
        if (!registry.isAvailable()) {
            return false;
        }
        CachedArtifact existing = entries.get(artifact.id());
        if (existing != null && artifact.generation() <= existing.generation()) {
            return false; // stale refill must not overwrite a fresher entry
        }
        for (Dependency dep : artifact.dependencies()) {
            Long tombstone = tombstones.get(dep.sourceId());
            if (tombstone != null && dep.observedVersion() <= tombstone) {
                return false; // would resurrect deleted/revoked data
            }
            Optional<SourceState> state = registry.state(dep.sourceId());
            if (state.isEmpty() || state.get().deleted()
                    || state.get().version() != dep.observedVersion()
                    || !state.get().tenantId().equals(artifact.tenantId())
                    || state.get().revokedTenants().contains(artifact.tenantId())) {
                return false; // built from state no longer current or accessible
            }
        }
        entries.put(artifact.id(), artifact);
        quarantine.remove(artifact.id());
        return true;
    }

    public synchronized Optional<CachedArtifact> get(String artifactId) {
        return Optional.ofNullable(entries.get(artifactId));
    }

    public synchronized boolean contains(String artifactId) {
        return entries.containsKey(artifactId);
    }

    public synchronized Set<String> quarantinedIds() {
        return Set.copyOf(quarantine.keySet());
    }

    public synchronized Optional<CachedArtifact> quarantined(String artifactId) {
        return Optional.ofNullable(quarantine.get(artifactId));
    }

    public synchronized int size() {
        return entries.size();
    }

    public synchronized void evict(String artifactId) {
        entries.remove(artifactId);
    }

    /** Local view of a source epoch from applied events; -1 if none applied. */
    public synchronized long localEpoch(String sourceId) {
        return localEpochs.getOrDefault(sourceId, -1L);
    }

    /**
     * Applies one invalidation event. Duplicate event ids and versions that
     * are not newer than the local epoch (out-of-sequence delivery) are ignored.
     * Returns the number of entries evicted or quarantined. Entries with
     * known lineage that do not depend on the changed source are left
     * untouched and stay reusable, including verified-independent entries
     * whose named scope covers the changed source. Entries with unknown
     * lineage are evicted by any event for their tenant: with no recorded
     * dependencies there is no way to prove the change does not affect
     * them, and no claim support to reassess under quarantine.
     */
    public synchronized int onEvent(InvalidationEvent event) {
        if (!seenEventIds.add(event.eventId())) {
            return 0; // duplicate delivery
        }
        if (event.version() <= localEpoch(event.sourceId())) {
            return 0; // out-of-sequence: a newer epoch was already applied
        }
        localEpochs.put(event.sourceId(), event.version());
        if (event.type() == InvalidationEvent.Type.DELETE
                || event.type() == InvalidationEvent.Type.PERMISSION_REVOKE) {
            tombstones.merge(event.sourceId(), event.version(), Math::max);
        }
        int affected = 0;
        var iterator = entries.values().iterator();
        while (iterator.hasNext()) {
            CachedArtifact artifact = iterator.next();
            boolean dependsOnStale = artifact.dependencies().stream()
                    .anyMatch(d -> d.sourceId().equals(event.sourceId())
                            && d.observedVersion() < event.version());
            boolean unknownLineage = artifact.provenance() == Provenance.UNKNOWN
                    && (event.tenantId() == null
                            || event.tenantId().equals(artifact.tenantId()));
            if (!dependsOnStale && !unknownLineage) {
                continue; // unaffected entry remains reusable
            }
            iterator.remove();
            affected++;
            if (dependsOnStale
                    && event.type() == InvalidationEvent.Type.PERMISSION_REVOKE) {
                // Quarantine for claim-level reassessment instead of blind deletion.
                quarantine.put(artifact.id(), artifact);
            }
        }
        return affected;
    }
}
