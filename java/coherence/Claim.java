package coherence;

import java.util.HashSet;
import java.util.List;

/**
 * One claim inside an artifact (typically an agent-memory summary), with the
 * sources that support it. Claim-level provenance is what allows targeted
 * reassessment when one source is revoked instead of discarding every claim
 * in the artifact.
 *
 * <p>Every source a claim cites must also appear in the artifact's
 * {@code dependencies} (enforced by {@link CachedArtifact}), so claim
 * support is always a subset of the lineage the validator checks. A claim
 * must cite at least one source, without duplicates: a claim resting on
 * no recorded source is unknown lineage at claim level and is rejected
 * at construction.
 *
 * <p>An essential claim needs at least two remaining valid sources to survive
 * reassessment; a non-essential claim needs one. An essential claim that
 * loses too much support discards the whole artifact; a non-essential claim
 * that loses all support is dropped while unrelated claims are preserved.
 */
public record Claim(String id, String text, List<String> sourceIds, boolean essential) {
    public Claim {
        if (id == null || id.isBlank()) {
            throw new IllegalArgumentException("claim id is required");
        }
        text = text == null ? "" : text;
        if (sourceIds != null && sourceIds.stream().anyMatch(v -> v == null)) {
            throw new IllegalArgumentException(
                    "claim " + id + " cites a null source id");
        }
        sourceIds = sourceIds == null ? List.of() : List.copyOf(sourceIds);
        if (sourceIds.isEmpty()) {
            throw new IllegalArgumentException(
                    "claim " + id + " must cite at least one supporting source");
        }
        var seen = new HashSet<String>();
        for (String sourceId : sourceIds) {
            if (sourceId == null || sourceId.isBlank()) {
                throw new IllegalArgumentException(
                        "claim " + id + " cites a blank source id");
            }
            if (!seen.add(sourceId)) {
                throw new IllegalArgumentException(
                        "claim " + id + " cites source " + sourceId + " twice");
            }
        }
    }

    /** Minimum valid sources for this claim to survive reassessment. */
    public int minimumSupport() {
        return essential ? 2 : 1;
    }
}
