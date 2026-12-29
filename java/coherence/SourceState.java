package coherence;

import java.util.Set;

/**
 * Current state of one source of truth, as held by the {@link EpochRegistry}.
 *
 * @param version          monotonic epoch/version of this source; only ever increases
 * @param deleted          true after the source is deleted (a tombstone state,
 *                         kept so old derived copies cannot resurrect it)
 * @param requiredPermission permission a reader must hold, or {@code null}
 * @param revokedTenants   tenants whose access to this source was revoked
 */
public record SourceState(
        String sourceId,
        String tenantId,
        long version,
        boolean deleted,
        String requiredPermission,
        Set<String> revokedTenants,
        long updatedAt) {

    public SourceState {
        revokedTenants = revokedTenants == null ? Set.of() : Set.copyOf(revokedTenants);
    }

    public static SourceState live(String sourceId, String tenantId, long version) {
        return new SourceState(sourceId, tenantId, version, false, null, Set.of(), 0L);
    }

    public SourceState withVersion(long newVersion) {
        return new SourceState(sourceId, tenantId, newVersion, deleted,
                requiredPermission, revokedTenants, updatedAt);
    }

    public SourceState deletedAt(long newVersion) {
        return new SourceState(sourceId, tenantId, newVersion, true,
                requiredPermission, revokedTenants, updatedAt);
    }

    public SourceState revoking(String tenant, long newVersion) {
        var revoked = new java.util.HashSet<>(revokedTenants);
        revoked.add(tenant);
        return new SourceState(sourceId, tenantId, newVersion, deleted,
                requiredPermission, revoked, updatedAt);
    }

    public SourceState requiring(String permission, long newVersion) {
        return new SourceState(sourceId, tenantId, newVersion, deleted,
                permission, revokedTenants, updatedAt);
    }
}
