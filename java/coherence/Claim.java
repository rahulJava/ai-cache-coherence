package coherence;

import java.util.List;

/**
 * One claim inside an artifact (typically an agent-memory summary), with the
 * sources that support it. Claim-level provenance is what allows targeted
 * reassessment when one source is revoked instead of discarding every claim
 * in the artifact.
 *
 * <p>An essential claim needs at least two remaining valid sources to survive
 * reassessment; a non-essential claim needs one. An essential claim that
 * loses too much support discards the whole artifact; a non-essential claim
 * that loses all support is dropped while unrelated claims are preserved.
 */
public record Claim(String id, String text, List<String> sourceIds, boolean essential) {
    public Claim {
        sourceIds = sourceIds == null ? List.of() : List.copyOf(sourceIds);
    }

    /** Minimum valid sources for this claim to survive reassessment. */
    public int minimumSupport() {
        return essential ? 2 : 1;
    }
}
