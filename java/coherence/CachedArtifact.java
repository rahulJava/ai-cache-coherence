package coherence;

import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * A derived artifact held in one of the five caches: a KV/prefix entry, a
 * semantic answer, a retrieval result, an agent-memory summary, or a
 * tool result. Every artifact carries the metadata validation needs:
 * tenant and permission scope, model/prompt/tool versions, expiry, a
 * generation counter for refill races, its dependencies with observed
 * source versions, claim-level provenance, and lineage status.
 *
 * <p>Lineage defaults to {@link Provenance#UNKNOWN}: missing, {@code null},
 * or simply unrecorded provenance is never silently promoted to
 * {@link Provenance#COMPLETE}. The canonical constructor enforces the
 * invariants of each lineage state and rejects inconsistent combinations
 * instead of letting them reach the validator:
 *
 * <ul>
 *   <li>{@code UNKNOWN} - lineage was not recorded (or is known to be
 *       incomplete). Any dependencies listed are partial at best, and
 *       {@code verifiedIndependentOf} must be empty: nothing has been
 *       verified. Such an artifact can never be proved unaffected by a
 *       change, so it is never served.</li>
 *   <li>{@code COMPLETE} - {@code dependencies} is the full set of sources
 *       the artifact was derived from, so it must be non-empty: an empty
 *       list is missing lineage, not proof of independence.
 *       {@code verifiedIndependentOf} must be empty; naming sources the
 *       artifact is independent of is {@code VERIFIED_INDEPENDENT}.</li>
 *   <li>{@code VERIFIED_INDEPENDENT} - independence was explicitly
 *       established for the named sources only, so
 *       {@code verifiedIndependentOf} must be non-empty and disjoint from
 *       {@code dependencies}. The dependencies that remain (possibly
 *       none, if the named sources were the only candidates) are the
 *       complete remaining lineage and are still validated normally.
 *       Independence is scoped: it says nothing about any other source,
 *       and it never waives tenant, permission, expiry, or deployment
 *       compatibility checks.</li>
 * </ul>
 *
 * <p>Claim-level consistency is enforced too: dependency source ids are
 * distinct, claim ids are distinct, and every source a claim cites must
 * appear in {@code dependencies}, so a claim can never rest on a source
 * the validator does not check.
 *
 * <p>Times are logical ticks (any monotonic clock the caller chooses), so
 * tests and simulations stay deterministic.
 */
public record CachedArtifact(
        String id,
        CacheKind kind,
        String tenantId,
        String requiredPermission,
        String payload,
        long createdAt,
        long expiresAt,
        long generation,
        String modelVersion,
        String promptVersion,
        String toolVersion,
        List<Dependency> dependencies,
        List<Claim> claims,
        Provenance provenance,
        Set<String> verifiedIndependentOf) {

    public CachedArtifact {
        if (id == null || id.isBlank()) {
            throw new IllegalArgumentException("id is required");
        }
        if (kind == null) {
            throw new IllegalArgumentException("kind is required");
        }
        if (tenantId == null || tenantId.isBlank()) {
            throw new IllegalArgumentException("tenantId is required");
        }
        payload = payload == null ? "" : payload;
        if (dependencies != null && dependencies.stream().anyMatch(d -> d == null)) {
            throw new IllegalArgumentException("dependencies must not contain null");
        }
        if (claims != null && claims.stream().anyMatch(c -> c == null)) {
            throw new IllegalArgumentException("claims must not contain null");
        }
        if (verifiedIndependentOf != null
                && verifiedIndependentOf.stream().anyMatch(v -> v == null)) {
            throw new IllegalArgumentException(
                    "verifiedIndependentOf must not contain null");
        }
        dependencies = dependencies == null ? List.of() : List.copyOf(dependencies);
        claims = claims == null ? List.of() : List.copyOf(claims);
        verifiedIndependentOf = verifiedIndependentOf == null
                ? Set.of() : Set.copyOf(verifiedIndependentOf);
        if (provenance == null) {
            // Missing lineage defaults to UNKNOWN, never to COMPLETE.
            provenance = Provenance.UNKNOWN;
        }
        for (String sourceId : verifiedIndependentOf) {
            if (sourceId == null || sourceId.isBlank()) {
                throw new IllegalArgumentException(
                        "verifiedIndependentOf must name sources explicitly");
            }
        }

        Set<String> dependencyIds = new HashSet<>();
        for (Dependency dep : dependencies) {
            if (!dependencyIds.add(dep.sourceId())) {
                throw new IllegalArgumentException(
                        "duplicate dependency on source " + dep.sourceId());
            }
        }
        Set<String> claimIds = new HashSet<>();
        for (Claim claim : claims) {
            if (!claimIds.add(claim.id())) {
                throw new IllegalArgumentException("duplicate claim id " + claim.id());
            }
            for (String sourceId : claim.sourceIds()) {
                if (!dependencyIds.contains(sourceId)) {
                    throw new IllegalArgumentException("claim " + claim.id()
                            + " cites source " + sourceId
                            + " which is not in dependencies");
                }
            }
        }

        switch (provenance) {
            case UNKNOWN -> {
                if (!verifiedIndependentOf.isEmpty()) {
                    throw new IllegalArgumentException(
                            "UNKNOWN lineage cannot claim verified independence; "
                                    + "use VERIFIED_INDEPENDENT with an explicit scope");
                }
            }
            case COMPLETE -> {
                if (dependencies.isEmpty()) {
                    throw new IllegalArgumentException(
                            "COMPLETE lineage requires the dependencies it was "
                                    + "derived from; empty dependencies are UNKNOWN, "
                                    + "or VERIFIED_INDEPENDENT if independence from "
                                    + "named sources was explicitly established");
                }
                if (!verifiedIndependentOf.isEmpty()) {
                    throw new IllegalArgumentException(
                            "COMPLETE lineage with verifiedIndependentOf is "
                                    + "inconsistent; use VERIFIED_INDEPENDENT");
                }
            }
            case VERIFIED_INDEPENDENT -> {
                if (verifiedIndependentOf.isEmpty()) {
                    throw new IllegalArgumentException(
                            "VERIFIED_INDEPENDENT requires an explicit scope: "
                                    + "name the sources independence was verified for");
                }
                for (String sourceId : verifiedIndependentOf) {
                    if (dependencyIds.contains(sourceId)) {
                        throw new IllegalArgumentException(
                                "artifact both depends on and claims verified "
                                        + "independence from source " + sourceId);
                    }
                }
            }
        }
    }

    public boolean dependsOn(String sourceId) {
        return dependencies.stream().anyMatch(d -> d.sourceId().equals(sourceId));
    }

    public static Builder builder(String id) {
        return new Builder(id);
    }

    public static final class Builder {
        private final String id;
        private CacheKind kind = CacheKind.SEMANTIC_ANSWER;
        private String tenantId = "tenant-a";
        private String requiredPermission;
        private String payload = "";
        private long createdAt = 0L;
        private long expiresAt = Long.MAX_VALUE;
        private long generation = 1L;
        private String modelVersion = "model-1";
        private String promptVersion = "prompt-1";
        private String toolVersion = "tool-1";
        private List<Dependency> dependencies = List.of();
        private List<Claim> claims = List.of();
        // Default lineage is UNKNOWN: a builder that never states its
        // provenance produces an artifact that is never served, not one
        // silently assumed to have complete lineage.
        private Provenance provenance = Provenance.UNKNOWN;
        private Set<String> verifiedIndependentOf = Set.of();

        private Builder(String id) {
            this.id = id;
        }

        public Builder kind(CacheKind v) { kind = v; return this; }
        public Builder tenant(String v) { tenantId = v; return this; }
        public Builder requiredPermission(String v) { requiredPermission = v; return this; }
        public Builder payload(String v) { payload = v; return this; }
        public Builder createdAt(long v) { createdAt = v; return this; }
        public Builder expiresAt(long v) { expiresAt = v; return this; }
        public Builder generation(long v) { generation = v; return this; }
        public Builder modelVersion(String v) { modelVersion = v; return this; }
        public Builder promptVersion(String v) { promptVersion = v; return this; }
        public Builder toolVersion(String v) { toolVersion = v; return this; }
        public Builder versions(String model, String prompt, String tool) {
            modelVersion = model; promptVersion = prompt; toolVersion = tool; return this;
        }
        public Builder dependencies(Dependency... v) {
            dependencies = v == null ? List.of() : List.of(v); return this;
        }
        public Builder dependencies(List<Dependency> v) { dependencies = v; return this; }
        public Builder claims(Claim... v) {
            claims = v == null ? List.of() : List.of(v); return this;
        }
        public Builder claims(List<Claim> v) { claims = v; return this; }
        /** Passing {@code null} leaves lineage {@link Provenance#UNKNOWN}. */
        public Builder provenance(Provenance v) { provenance = v; return this; }
        public Builder verifiedIndependentOf(String... v) {
            verifiedIndependentOf = v == null ? Set.of() : Set.of(v); return this;
        }
        public Builder verifiedIndependentOf(Set<String> v) {
            verifiedIndependentOf = v; return this;
        }

        public CachedArtifact build() {
            return new CachedArtifact(id, kind, tenantId, requiredPermission, payload,
                    createdAt, expiresAt, generation, modelVersion, promptVersion,
                    toolVersion, dependencies, claims, provenance, verifiedIndependentOf);
        }
    }
}
