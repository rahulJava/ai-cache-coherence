package coherence;

/**
 * A change notification for one source. Events are an optimisation that
 * evicts or quarantines entries early; they are not the correctness
 * mechanism. Correctness comes from checking epochs against the
 * {@link EpochRegistry} before serving, so a delayed, lost, duplicated, or
 * out-of-sequence event can waste work but cannot make a stale artifact valid.
 *
 * @param version the source epoch after the change
 */
public record InvalidationEvent(
        String eventId,
        String sourceId,
        long version,
        Type type,
        String tenantId,
        long occurredAt) {

    public enum Type {
        UPDATE,
        DELETE,
        PERMISSION_REVOKE,
        POLICY_CHANGE,
        MODEL_CHANGE
    }

    public static InvalidationEvent of(String eventId, String sourceId, long version, Type type) {
        return new InvalidationEvent(eventId, sourceId, version, type, "tenant-a", 0L);
    }
}
