package coherence;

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
        dependencies = dependencies == null ? List.of() : List.copyOf(dependencies);
        claims = claims == null ? List.of() : List.copyOf(claims);
        verifiedIndependentOf = verifiedIndependentOf == null
                ? Set.of() : Set.copyOf(verifiedIndependentOf);
        if (provenance == null) {
            provenance = Provenance.COMPLETE;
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
        private Provenance provenance = Provenance.COMPLETE;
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
        public Builder dependencies(Dependency... v) { dependencies = List.of(v); return this; }
        public Builder dependencies(List<Dependency> v) { dependencies = v; return this; }
        public Builder claims(Claim... v) { claims = List.of(v); return this; }
        public Builder claims(List<Claim> v) { claims = v; return this; }
        public Builder provenance(Provenance v) { provenance = v; return this; }
        public Builder verifiedIndependentOf(String... v) {
            verifiedIndependentOf = Set.of(v); return this;
        }

        public CachedArtifact build() {
            return new CachedArtifact(id, kind, tenantId, requiredPermission, payload,
                    createdAt, expiresAt, generation, modelVersion, promptVersion,
                    toolVersion, dependencies, claims, provenance, verifiedIndependentOf);
        }
    }
}
