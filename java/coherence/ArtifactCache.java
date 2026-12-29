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
 * <p>Refills are guarded two ways. {@link #putIfCurrent} refuses an artifact
 * whose dependencies are no longer current, whose generation is not newer
 * than the entry it would replace (a slow stale refill finishing after a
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
     * Stores a refill only if it is still current and newer than what it
     * replaces. Returns true if stored. Fails closed when the registry is
     * unavailable: an unverifiable refill is not cached.
     */
    public synchronized boolean putIfCurrent(CachedArtifact artifact, EpochRegistry registry) {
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
                    || state.get().version() != dep.observedVersion()) {
                return false; // built from state that is no longer current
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
     * Returns the number of entries evicted or quarantined. Entries that do
     * not depend on the changed source are left untouched and stay reusable.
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
            if (!dependsOnStale) {
                continue; // unaffected entry remains reusable
            }
            iterator.remove();
            affected++;
            if (event.type() == InvalidationEvent.Type.PERMISSION_REVOKE) {
                // Quarantine for claim-level reassessment instead of blind deletion.
                quarantine.put(artifact.id(), artifact);
            }
        }
        return affected;
    }
}
