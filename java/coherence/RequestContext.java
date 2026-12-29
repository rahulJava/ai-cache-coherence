package coherence;

import java.util.Set;

/**
 * Who is asking, for what, and on which deployment. The model/prompt/tool
 * versions describe the deployment that would consume the artifact; an
 * artifact built by an incompatible deployment is bypassed, not served.
 */
public record RequestContext(
        String tenantId,
        String principalId,
        Set<String> permissions,
        Sensitivity sensitivity,
        Purpose purpose,
        long now,
        String modelVersion,
        String promptVersion,
        String toolVersion) {

    public RequestContext {
        permissions = permissions == null ? Set.of() : Set.copyOf(permissions);
        if (sensitivity == null) {
            sensitivity = Sensitivity.INTERNAL;
        }
        if (purpose == null) {
            purpose = Purpose.ANSWER;
        }
    }

    /** Sensitive data and state-changing actions must fail closed. */
    public boolean failClosed() {
        return sensitivity == Sensitivity.SENSITIVE || purpose != Purpose.ANSWER;
    }

    public boolean hasPermission(String permission) {
        return permission == null || permissions.contains(permission);
    }

    public static Builder builder(String tenantId) {
        return new Builder(tenantId);
    }

    public static final class Builder {
        private final String tenantId;
        private String principalId = "user-1";
        private Set<String> permissions = Set.of();
        private Sensitivity sensitivity = Sensitivity.INTERNAL;
        private Purpose purpose = Purpose.ANSWER;
        private long now = 100L;
        private String modelVersion = "model-1";
        private String promptVersion = "prompt-1";
        private String toolVersion = "tool-1";

        private Builder(String tenantId) {
            this.tenantId = tenantId;
        }

        public Builder principal(String v) { principalId = v; return this; }
        public Builder permissions(String... v) { permissions = Set.of(v); return this; }
        public Builder sensitivity(Sensitivity v) { sensitivity = v; return this; }
        public Builder purpose(Purpose v) { purpose = v; return this; }
        public Builder now(long v) { now = v; return this; }
        public Builder versions(String model, String prompt, String tool) {
            modelVersion = model; promptVersion = prompt; toolVersion = tool; return this;
        }

        public RequestContext build() {
            return new RequestContext(tenantId, principalId, permissions, sensitivity,
                    purpose, now, modelVersion, promptVersion, toolVersion);
        }
    }
}
