package coherence;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

/**
 * Decides, at serve time, whether a cached artifact may be used. This check
 * is the correctness mechanism of the protocol: invalidation events only
 * evict early, so a delayed or lost event cannot make a stale, deleted, or
 * unauthorized artifact servable.
 *
 * <p>Checks run in a fixed sequence so the outcome is explainable:
 * tenant, permission, registry availability (fail closed for sensitive data
 * and actions), expiry, lineage, deployment compatibility, then every
 * dependency against current source state. Unknown lineage is never
 * reused: sensitive or consequential requests are denied, other requests
 * bypass the cache and recompute. Verified independence is scoped to the
 * named sources only and waives none of the other checks. When a claim's
 * source is stale,
 * deleted, or revoked, the artifact is quarantined and its claims are
 * reassessed: claims with enough remaining support and unrelated claims are
 * preserved for regeneration, unsupported non-essential claims are dropped,
 * and an essential claim without enough support discards the artifact.
 */
public final class Validator {

    public ValidationResult validate(CachedArtifact artifact, RequestContext ctx,
                                     EpochRegistry registry) {
        // 1. Tenant isolation: never serve another tenant's derived state.
        if (!artifact.tenantId().equals(ctx.tenantId())) {
            return ValidationResult.simple(Outcome.DENY, ValidationResult.Disposition.NONE,
                    "cross-tenant: artifact belongs to " + artifact.tenantId());
        }
        // 2. Artifact-level permission.
        if (!ctx.hasPermission(artifact.requiredPermission())) {
            return ValidationResult.simple(Outcome.DENY, ValidationResult.Disposition.NONE,
                    "missing permission " + artifact.requiredPermission());
        }
        // 3. Registry outage: fail closed where harm is possible, bypass otherwise.
        if (!registry.isAvailable()) {
            if (ctx.failClosed()) {
                return ValidationResult.simple(Outcome.DENY, ValidationResult.Disposition.NONE,
                        "registry unavailable: failing closed for "
                                + ctx.sensitivity() + "/" + ctx.purpose());
            }
            return ValidationResult.simple(Outcome.BYPASS, ValidationResult.Disposition.NONE,
                    "registry unavailable: cannot verify, bypassing cache");
        }
        // 4. Expiry is necessary but never sufficient on its own.
        if (ctx.now() >= artifact.expiresAt()) {
            return ValidationResult.simple(Outcome.EVICT, ValidationResult.Disposition.DISCARD,
                    "expired at " + artifact.expiresAt());
        }
        // 5. Missing lineage cannot be proved unaffected by any change, so
        //    it is never reused. This precedes compatibility so a sensitive
        //    or consequential request is denied outright rather than merely
        //    bypassed for deployment reasons.
        if (artifact.provenance() == Provenance.UNKNOWN) {
            if (ctx.failClosed()) {
                return ValidationResult.simple(Outcome.DENY, ValidationResult.Disposition.NONE,
                        "unknown lineage: failing closed for "
                                + ctx.sensitivity() + "/" + ctx.purpose());
            }
            return ValidationResult.simple(Outcome.BYPASS,
                    ValidationResult.Disposition.REGENERATE,
                    "unknown lineage: cannot prove artifact is unaffected, "
                            + "bypassing cache and recomputing");
        }
        // 6. Deployment compatibility: built by another model/prompt/tool
        //    version. Verified independence does not waive this, nor the
        //    tenant, permission, registry, or expiry checks above.
        String incompatible = incompatibleVersion(artifact, ctx);
        if (incompatible != null) {
            return ValidationResult.simple(Outcome.BYPASS, ValidationResult.Disposition.NONE,
                    "incompatible deployment: " + incompatible);
        }
        // 7. Every dependency against current source state.
        Map<String, Dependency> bySource = new HashMap<>();
        artifact.dependencies().forEach(d -> bySource.put(d.sourceId(), d));

        List<String> reasons = new ArrayList<>();
        boolean revoked = false;
        boolean staleOrDeleted = false;
        boolean unverifiable = false;

        for (Dependency dep : artifact.dependencies()) {
            Optional<SourceState> maybe = registry.state(dep.sourceId());
            if (maybe.isEmpty()) {
                unverifiable = true;
                reasons.add("no registry state for source " + dep.sourceId());
                continue;
            }
            SourceState state = maybe.get();
            if (!state.tenantId().equals(ctx.tenantId())
                    || state.revokedTenants().contains(ctx.tenantId())
                    || !ctx.hasPermission(state.requiredPermission())) {
                revoked = true;
                reasons.add("access to source " + dep.sourceId() + " revoked or not permitted");
            } else if (state.deleted()) {
                staleOrDeleted = true;
                reasons.add("source " + dep.sourceId() + " deleted at version "
                        + state.version());
            } else if (state.version() > dep.observedVersion()) {
                staleOrDeleted = true;
                reasons.add("source " + dep.sourceId() + " at version " + state.version()
                        + ", artifact built from " + dep.observedVersion());
            } else if (state.version() < dep.observedVersion()) {
                unverifiable = true;
                reasons.add("registry behind artifact for source " + dep.sourceId()
                        + " (registry " + state.version() + ", artifact "
                        + dep.observedVersion() + ")");
            }
        }

        if (!revoked && !staleOrDeleted && !unverifiable) {
            // Complete lineage and scoped verified independence both land
            // here: every recorded dependency is current (for a verified-
            // independent artifact with no remaining dependencies there is
            // nothing left to check), and changes to sources named in
            // verifiedIndependentOf do not invalidate it.
            List<String> preserved = artifact.claims().stream().map(Claim::id).toList();
            String serveReason = artifact.provenance() == Provenance.VERIFIED_INDEPENDENT
                    ? "verified independent of " + artifact.verifiedIndependentOf()
                            + "; all remaining dependencies current"
                    : "complete lineage; all dependencies current";
            return new ValidationResult(Outcome.SERVE, List.of(serveReason),
                    ValidationResult.Disposition.SERVE_AS_IS, preserved, List.of(), List.of());
        }

        // Claim-level reassessment under quarantine.
        ClaimAssessment assessment = assessClaims(artifact, ctx, registry, bySource);
        reasons.addAll(assessment.reasons());

        Outcome outcome = revoked ? Outcome.DENY
                : staleOrDeleted ? Outcome.EVICT
                : ctx.failClosed() ? Outcome.DENY : Outcome.BYPASS;
        ValidationResult.Disposition disposition = assessment.discard()
                ? ValidationResult.Disposition.DISCARD
                : ValidationResult.Disposition.REGENERATE;
        if (unverifiable && !revoked && !staleOrDeleted) {
            disposition = ValidationResult.Disposition.NONE;
        }
        return new ValidationResult(outcome, reasons, disposition,
                assessment.preserved(), assessment.dropped(), assessment.quarantined());
    }

    private record ClaimAssessment(boolean discard, List<String> preserved,
                                   List<String> dropped, List<String> quarantined,
                                   List<String> reasons) {
    }

    private ClaimAssessment assessClaims(CachedArtifact artifact, RequestContext ctx,
                                         EpochRegistry registry,
                                         Map<String, Dependency> bySource) {
        List<String> preserved = new ArrayList<>();
        List<String> dropped = new ArrayList<>();
        List<String> quarantined = new ArrayList<>();
        List<String> reasons = new ArrayList<>();
        boolean discard = false;

        for (Claim claim : artifact.claims()) {
            List<String> validSources = new ArrayList<>();
            boolean affected = false;
            for (String sourceId : claim.sourceIds()) {
                if (isSourceCurrentlyValid(sourceId, ctx, registry, bySource)) {
                    validSources.add(sourceId);
                } else {
                    affected = true;
                }
            }
            if (!affected) {
                preserved.add(claim.id()); // unrelated claim: preserved untouched
                continue;
            }
            quarantined.add(claim.id());
            if (validSources.size() >= claim.minimumSupport()) {
                preserved.add(claim.id());
                reasons.add("claim " + claim.id() + " quarantined and reassessed: "
                        + validSources.size() + " valid source(s) remain "
                        + validSources + ", claim preserved for regeneration");
            } else if (claim.essential()) {
                discard = true;
                reasons.add("essential claim " + claim.id() + " quarantined and reassessed: "
                        + "only " + validSources.size() + " valid source(s) remain, "
                        + "discarding artifact");
            } else {
                dropped.add(claim.id());
                reasons.add("claim " + claim.id() + " quarantined and reassessed: "
                        + "no sufficient support remains, claim dropped, "
                        + "unrelated claims preserved");
            }
        }
        return new ClaimAssessment(discard, preserved, dropped, quarantined, reasons);
    }

    private boolean isSourceCurrentlyValid(String sourceId, RequestContext ctx,
                                           EpochRegistry registry,
                                           Map<String, Dependency> bySource) {
        Dependency dep = bySource.get(sourceId);
        Optional<SourceState> maybe = registry.state(sourceId);
        if (dep == null || maybe.isEmpty()) {
            return false;
        }
        SourceState state = maybe.get();
        return !state.deleted()
                && state.version() == dep.observedVersion()
                && state.tenantId().equals(ctx.tenantId())
                && !state.revokedTenants().contains(ctx.tenantId())
                && ctx.hasPermission(state.requiredPermission());
    }

    private String incompatibleVersion(CachedArtifact artifact, RequestContext ctx) {
        if (artifact.modelVersion() != null && ctx.modelVersion() != null
                && !artifact.modelVersion().equals(ctx.modelVersion())) {
            return "model " + artifact.modelVersion() + " != " + ctx.modelVersion();
        }
        if (artifact.promptVersion() != null && ctx.promptVersion() != null
                && !artifact.promptVersion().equals(ctx.promptVersion())) {
            return "prompt " + artifact.promptVersion() + " != " + ctx.promptVersion();
        }
        if (artifact.toolVersion() != null && ctx.toolVersion() != null
                && !artifact.toolVersion().equals(ctx.toolVersion())) {
            return "tool " + artifact.toolVersion() + " != " + ctx.toolVersion();
        }
        return null;
    }
}
