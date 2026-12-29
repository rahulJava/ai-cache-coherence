package coherence;

/**
 * One serving replica that may hold KV/prefix state for a request.
 *
 * @param kvLocality    0..1, how much of the request prefix this replica
 *                      already holds; a performance signal only
 * @param queueLoad     queued requests; lower is better
 * @param freshnessEpoch newest source epoch this replica has applied
 * @param tenantId      tenant this replica is isolated to, or {@code null}
 *                      for a shared replica
 */
public record Replica(
        String id,
        String modelVersion,
        String promptVersion,
        String toolVersion,
        double kvLocality,
        int queueLoad,
        long freshnessEpoch,
        boolean healthy,
        String tenantId) {

    public static Replica of(String id, double kvLocality, int queueLoad, long freshnessEpoch) {
        return new Replica(id, "model-1", "prompt-1", "tool-1",
                kvLocality, queueLoad, freshnessEpoch, true, null);
    }

    public Replica withVersions(String model, String prompt, String tool) {
        return new Replica(id, model, prompt, tool, kvLocality, queueLoad,
                freshnessEpoch, healthy, tenantId);
    }

    public Replica withHealthy(boolean value) {
        return new Replica(id, modelVersion, promptVersion, toolVersion,
                kvLocality, queueLoad, freshnessEpoch, value, tenantId);
    }
}
