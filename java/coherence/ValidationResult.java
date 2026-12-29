package coherence;

import java.util.List;

/**
 * The validator's decision plus the claim-level detail behind it.
 *
 * @param disposition        what to do with the artifact as a whole
 * @param preservedClaimIds  claims that remain supported (after reassessment,
 *                           if any) and must be carried into a regenerated artifact
 * @param droppedClaimIds    claims that lost all support and are removed
 * @param quarantinedClaimIds claims that were quarantined for reassessment
 *                           because one of their sources changed, was deleted,
 *                           or was revoked
 */
public record ValidationResult(
        Outcome outcome,
        List<String> reasons,
        Disposition disposition,
        List<String> preservedClaimIds,
        List<String> droppedClaimIds,
        List<String> quarantinedClaimIds) {

    public enum Disposition {
        /** Serve the artifact unchanged. */
        SERVE_AS_IS,
        /** Do not serve as-is; rebuild it from the preserved claims/sources. */
        REGENERATE,
        /** Do not serve and do not rebuild from it; discard it. */
        DISCARD,
        /** No artifact-level action (for example a denied request). */
        NONE
    }

    public ValidationResult {
        reasons = reasons == null ? List.of() : List.copyOf(reasons);
        preservedClaimIds = preservedClaimIds == null ? List.of() : List.copyOf(preservedClaimIds);
        droppedClaimIds = droppedClaimIds == null ? List.of() : List.copyOf(droppedClaimIds);
        quarantinedClaimIds = quarantinedClaimIds == null
                ? List.of() : List.copyOf(quarantinedClaimIds);
    }

    public boolean canServe() {
        return outcome == Outcome.SERVE;
    }

    static ValidationResult simple(Outcome outcome, Disposition disposition, String reason) {
        return new ValidationResult(outcome, List.of(reason), disposition,
                List.of(), List.of(), List.of());
    }
}
