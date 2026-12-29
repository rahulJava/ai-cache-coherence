package coherence;

/**
 * What is known about an artifact's lineage. This is the default-safe axis
 * of the protocol: lineage that was never recorded is {@link #UNKNOWN},
 * and only an explicit, scoped check earns {@link #VERIFIED_INDEPENDENT}.
 * The invariants of each state are enforced by
 * {@link CachedArtifact}'s canonical constructor, which rejects
 * inconsistent combinations rather than letting them be served.
 */
public enum Provenance {
    /**
     * The full set of sources the artifact was derived from is recorded in
     * {@code dependencies} (which must therefore be non-empty) and every
     * one is validated against current registry state before serving.
     * Empty dependencies are never COMPLETE: they are missing lineage, or
     * verified independence if that was explicitly established.
     */
    COMPLETE,

    /**
     * Lineage is missing, {@code null}, unrecorded, or known to be
     * incomplete. This is the default for both the canonical constructor
     * and the builder. An artifact whose sources were never recorded
     * cannot be proved unaffected by any change, so it is never reused:
     * sensitive or consequential requests are denied, other requests
     * bypass the cache and recompute. UNKNOWN is not independence.
     */
    UNKNOWN,

    /**
     * Independence from the sources named in {@code verifiedIndependentOf}
     * was explicitly established (checked or re-derived without them), so
     * changes to those named sources do not invalidate the artifact. The
     * scope must be named and must not overlap {@code dependencies}; the
     * remaining dependencies (possibly none) are the complete remaining
     * lineage and are still validated, and tenant, permission, expiry,
     * and deployment compatibility checks still apply in full.
     */
    VERIFIED_INDEPENDENT
}
