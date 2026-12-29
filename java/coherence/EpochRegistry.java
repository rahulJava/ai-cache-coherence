package coherence;

import java.util.HashMap;
import java.util.Map;
import java.util.Optional;

/**
 * The registry of current source state and monotonic per-source epochs.
 *
 * <p>Epochs only move forward: {@link #advance(SourceState)} ignores a state
 * whose version is not greater than the version already recorded, which is
 * what makes duplicate and out-of-sequence invalidation events harmless.
 * Deleted sources stay in the registry as tombstones so a derived copy
 * restored from a backup or a lagging replica can be recognised and refused
 * instead of resurrecting deleted data.
 *
 * <p>{@link #setAvailable(boolean)} simulates a registry outage. Validation
 * fails closed for sensitive data and actions while the registry is down;
 * it never guesses that unverified state is still valid.
 */
public final class EpochRegistry {
    private final Map<String, SourceState> states = new HashMap<>();
    private boolean available = true;

    /** Records the first state of a source. Returns false if already known. */
    public synchronized boolean register(SourceState state) {
        return states.putIfAbsent(state.sourceId(), state) == null;
    }

    /**
     * Moves a source to a newer state. Returns true if applied; false if the
     * version was not greater than the current epoch (duplicate or
     * out-of-sequence delivery), leaving the registry unchanged.
     */
    public synchronized boolean advance(SourceState state) {
        SourceState current = states.get(state.sourceId());
        if (current != null && state.version() <= current.version()) {
            return false;
        }
        states.put(state.sourceId(), state);
        return true;
    }

    public synchronized Optional<SourceState> state(String sourceId) {
        return Optional.ofNullable(states.get(sourceId));
    }

    /** Current epoch of a source, or -1 if the source is unknown. */
    public synchronized long epoch(String sourceId) {
        SourceState state = states.get(sourceId);
        return state == null ? -1L : state.version();
    }

    public synchronized Map<String, Long> snapshotEpochs() {
        Map<String, Long> snapshot = new HashMap<>();
        states.forEach((id, state) -> snapshot.put(id, state.version()));
        return Map.copyOf(snapshot);
    }

    public synchronized boolean isAvailable() {
        return available;
    }

    /** Simulates a registry outage (false) and recovery (true). */
    public synchronized void setAvailable(boolean available) {
        this.available = available;
    }
}
