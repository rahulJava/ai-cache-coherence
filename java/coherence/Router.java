package coherence;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;

/**
 * Routes a request to a replica. Compatibility is a filter, not a score:
 * replicas with the wrong model/prompt/tool version, the wrong tenant,
 * poor health, or a freshness epoch behind the required epoch are removed
 * first, and only then is KV locality traded off against queue load. A
 * replica with perfect prefix locality must never win over correctness.
 * If no replica is compatible, the decision is empty and the caller
 * regenerates or queues instead of serving from an incompatible replica.
 */
public final class Router {

    public record RoutingDecision(Optional<Replica> chosen,
                                  Map<String, String> rejected,
                                  double chosenScore) {
    }

    public RoutingDecision route(List<Replica> replicas, RequestContext ctx,
                                 long requiredFreshnessEpoch) {
        Map<String, String> rejected = new LinkedHashMap<>();
        Replica best = null;
        double bestScore = Double.NEGATIVE_INFINITY;
        for (Replica replica : replicas) {
            String reason = rejectionReason(replica, ctx, requiredFreshnessEpoch);
            if (reason != null) {
                rejected.put(replica.id(), reason);
                continue;
            }
            double score = replica.kvLocality() * 100.0 - replica.queueLoad();
            if (score > bestScore
                    || (score == bestScore && best != null
                            && replica.id().compareTo(best.id()) < 0)) {
                best = replica;
                bestScore = score;
            }
        }
        return new RoutingDecision(Optional.ofNullable(best), Map.copyOf(rejected),
                best == null ? 0.0 : bestScore);
    }

    private String rejectionReason(Replica replica, RequestContext ctx,
                                   long requiredFreshnessEpoch) {
        if (!replica.healthy()) {
            return "unhealthy";
        }
        if (replica.tenantId() != null && !replica.tenantId().equals(ctx.tenantId())) {
            return "tenant isolation: replica serves " + replica.tenantId();
        }
        if (!replica.modelVersion().equals(ctx.modelVersion())) {
            return "incompatible model " + replica.modelVersion();
        }
        if (!replica.promptVersion().equals(ctx.promptVersion())) {
            return "incompatible prompt " + replica.promptVersion();
        }
        if (!replica.toolVersion().equals(ctx.toolVersion())) {
            return "incompatible tool " + replica.toolVersion();
        }
        if (replica.freshnessEpoch() < requiredFreshnessEpoch) {
            return "freshness epoch " + replica.freshnessEpoch()
                    + " behind required " + requiredFreshnessEpoch;
        }
        return null;
    }
}
