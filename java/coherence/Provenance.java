package coherence;

/**
 * What is known about an artifact's lineage.
 *
 * <p>{@code UNKNOWN} (missing lineage) is not the same as independence: an
 * artifact whose sources were never recorded cannot be proved unaffected by
 * a change, so it is never served. {@code VERIFIED_INDEPENDENT} means the
 * artifact was explicitly checked or re-derived without the named sources
 * (see {@link CachedArtifact#verifiedIndependentOf()}), so a change to one of
 * those sources does not invalidate it.
 */
public enum Provenance {
    COMPLETE,
    UNKNOWN,
    VERIFIED_INDEPENDENT
}
