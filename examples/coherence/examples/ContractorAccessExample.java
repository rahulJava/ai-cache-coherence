package coherence.examples;

import coherence.CachedArtifact;
import coherence.Dependency;
import coherence.EpochRegistry;
import coherence.EventBus;
import coherence.InvalidationEvent;
import coherence.Outcome;
import coherence.Provenance;
import coherence.Purpose;
import coherence.RequestContext;
import coherence.Sensitivity;
import coherence.SourceState;
import coherence.ValidationResult;
import coherence.Validator;

import java.util.Map;

/**
 * Contractor access scenario.
 *
 * <p>Access policy v17 allows a contractor to open a project document for
 * 30 days after the project ends. The project ended 21 days ago, so a
 * cached answer built under v17 says access is allowed. Policy v18 then
 * shortens that period to 14 days after project end. The invalidation
 * event is delayed, so the stale cached answer is still in the cache;
 * epoch validation at serve time is what stops it being used. Before
 * access is granted and the document is opened, authorization is checked
 * again against the current policy, never against the cached answer. If
 * current policy cannot be verified, no access is granted, no document
 * is opened, and the user gets a safe message that makes no promise.
 *
 * <p>Run it with {@code ./java/build.sh} then
 * {@code java -cp java/out coherence.examples.ContractorAccessExample}
 * (see java/README.md for JDK setup).
 */
public final class ContractorAccessExample {

    public static final String POLICY_SOURCE = "contractor-access-policy";

    public record AccessPolicy(int version, int allowedDaysAfterProjectEnd) {
        public boolean allowsAccess(int daysSinceProjectEnd) {
            return daysSinceProjectEnd <= allowedDaysAfterProjectEnd;
        }
    }

    public record AccessRequest(String contractor, String projectDocument,
                                int daysSinceProjectEnd) {
    }

    public record AccessDecision(boolean approved, String userMessage, String reason) {
    }

    /**
     * Grants access only after a final authorization check against the
     * current policy in the registry. A cached answer, however fresh it
     * looked when produced, is never the authority for opening a document.
     */
    public static final class AccessService {
        private final Map<Integer, AccessPolicy> policiesByVersion;

        public AccessService(Map<Integer, AccessPolicy> policiesByVersion) {
            this.policiesByVersion = Map.copyOf(policiesByVersion);
        }

        public AccessDecision authorizeAccess(AccessRequest request, EpochRegistry registry) {
            if (!registry.isAvailable()) {
                return cannotVerify("registry unavailable");
            }
            var state = registry.state(POLICY_SOURCE);
            if (state.isEmpty() || state.get().deleted()) {
                return cannotVerify("current access policy not found");
            }
            AccessPolicy current = policiesByVersion.get((int) state.get().version());
            if (current == null) {
                return cannotVerify("unknown policy version " + state.get().version());
            }
            if (!current.allowsAccess(request.daysSinceProjectEnd())) {
                return new AccessDecision(false,
                        "Access is not allowed under the current policy: the project ended "
                                + request.daysSinceProjectEnd() + " days ago, beyond the "
                                + current.allowedDaysAfterProjectEnd() + "-day period after project end, so "
                                + "the project document will not be opened.",
                        "policy v" + current.version() + " allows " + current.allowedDaysAfterProjectEnd()
                                + " days after project end, project ended "
                                + request.daysSinceProjectEnd() + " days ago");
            }
            return new AccessDecision(true,
                    "Access is allowed under the current " + current.allowedDaysAfterProjectEnd()
                            + "-day policy after project end, and the project document "
                            + "may be opened.",
                    "policy v" + current.version() + " allows " + current.allowedDaysAfterProjectEnd()
                            + " days after project end, project ended "
                            + request.daysSinceProjectEnd() + " days ago");
        }

        private AccessDecision cannotVerify(String reason) {
            // Safe message: no access promise, no document opened.
            return new AccessDecision(false,
                    "We cannot verify access yet, so no access has been granted and "
                            + "no document has been opened. We will confirm the outcome shortly.",
                    "cannot verify: " + reason);
        }
    }

    public static void main(String[] args) {
        EpochRegistry registry = new EpochRegistry();
        EventBus bus = new EventBus();
        Validator validator = new Validator();
        AccessService access = new AccessService(Map.of(
                17, new AccessPolicy(17, 30),
                18, new AccessPolicy(18, 14)));
        AccessRequest request = new AccessRequest(
                "contractor-1", "project-document-1", 21);

        // Policy v17: 30 days after project end. Cached answer says access allowed.
        registry.register(SourceState.live(POLICY_SOURCE, "tenant-a", 17));
        CachedArtifact cachedAnswer = CachedArtifact.builder("answer-contractor-access")
                .provenance(Provenance.COMPLETE)
                .payload("Yes, access is allowed: the contractor may open the project document.")
                .dependencies(new Dependency(POLICY_SOURCE, 17))
                .build();
        RequestContext answerCtx = RequestContext.builder("tenant-a").build();
        System.out.println("1. Policy v17 (30 days after project end), project ended "
                + "21 days ago: cached answer -> "
                + validator.validate(cachedAnswer, answerCtx, registry).outcome());

        // Policy v18: 14 days after project end. The invalidation event is delayed.
        registry.advance(SourceState.live(POLICY_SOURCE, "tenant-a", 18));
        bus.publishDelayed(InvalidationEvent.of("evt-policy-18", POLICY_SOURCE, 18,
                InvalidationEvent.Type.POLICY_CHANGE), 1_000L);
        ValidationResult stale = validator.validate(cachedAnswer, answerCtx, registry);
        System.out.println("2. Policy v18 (14 days after project end), invalidation event "
                + "still delayed: cached answer -> " + stale.outcome()
                + " (" + stale.reasons() + ")");
        System.out.println("   Regenerated answer under v18: access is "
                + (new AccessPolicy(18, 14).allowsAccess(request.daysSinceProjectEnd())
                        ? "allowed" : "not allowed")
                + " (project ended 21 days ago, beyond 14 days after project end).");

        // Final authorization before access is granted, independent of any cached answer.
        AccessDecision decision = access.authorizeAccess(request, registry);
        System.out.println("3. Final authorization before access grant: approved="
                + decision.approved() + " - " + decision.userMessage());

        // Registry outage: fail closed, safe user message, no promise.
        registry.setAvailable(false);
        RequestContext accessCtx = RequestContext.builder("tenant-a")
                .sensitivity(Sensitivity.SENSITIVE)
                .purpose(Purpose.ACCESS_GRANT)
                .build();
        System.out.println("4. Registry outage, access grant request against cache -> "
                + validator.validate(cachedAnswer, accessCtx, registry).outcome()
                + " (expected " + Outcome.DENY + ")");
        AccessDecision unverified = access.authorizeAccess(request, registry);
        System.out.println("   Access during outage: approved=" + unverified.approved()
                + " - " + unverified.userMessage());
        registry.setAvailable(true);

        System.out.println("5. Delayed event finally delivered: "
                + bus.tick(1_000L) + " event(s). Correctness never depended on it.");
    }

    private ContractorAccessExample() {
    }
}
