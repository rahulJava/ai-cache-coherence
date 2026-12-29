package coherence;

/**
 * One source an artifact was derived from, and the source version (epoch)
 * observed when the artifact was built. Validation compares
 * {@code observedVersion} with the source's current version in the
 * {@link EpochRegistry}.
 */
public record Dependency(String sourceId, long observedVersion) {
    public Dependency {
        if (sourceId == null || sourceId.isBlank()) {
            throw new IllegalArgumentException("sourceId is required");
        }
        if (observedVersion < 0) {
            throw new IllegalArgumentException("observedVersion must be >= 0");
        }
    }
}
