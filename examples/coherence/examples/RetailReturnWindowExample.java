package coherence.examples;

import coherence.CachedArtifact;
import coherence.Dependency;
import coherence.EpochRegistry;
import coherence.EventBus;
import coherence.InvalidationEvent;
import coherence.Outcome;
import coherence.Purpose;
import coherence.RequestContext;
import coherence.Sensitivity;
import coherence.SourceState;
import coherence.ValidationResult;
import coherence.Validator;

import java.util.Map;

/**
 * Retail return-window scenario.
 *
 * <p>Return policy v17 allows returns within 30 days. A customer bought an
 * item 21 days ago, so a cached answer built under v17 says the return is
 * eligible. Policy v18 then shortens the window to 14 days. The
 * invalidation event is delayed, so the stale cached answer is still in the
 * cache; epoch validation at serve time is what stops it being used. Before
 * any refund is issued, eligibility is checked again against the current
 * policy, never against the cached answer. If current policy cannot be
 * verified, no refund is approved and the customer gets a safe message that
 * makes no promise.
 *
 * <p>Run it with {@code ./java/build.sh} then
 * {@code java -cp java/out coherence.examples.RetailReturnWindowExample}
 * (see java/README.md for JDK setup).
 */
public final class RetailReturnWindowExample {

    public static final String POLICY_SOURCE = "return-policy";

    public record ReturnPolicy(int version, int windowDays) {
        public boolean eligible(int daysSincePurchase) {
            return daysSincePurchase <= windowDays;
        }
    }

    public record Purchase(String id, int daysSincePurchase, long amountCents) {
    }

    public record RefundDecision(boolean approved, String customerMessage, String reason) {
    }

    /**
     * Issues refunds only after a final eligibility check against the
     * current policy in the registry. A cached answer, however fresh it
     * looked when produced, is never the authority for moving money.
     */
    public static final class RefundService {
        private final Map<Integer, ReturnPolicy> policiesByVersion;

        public RefundService(Map<Integer, ReturnPolicy> policiesByVersion) {
            this.policiesByVersion = Map.copyOf(policiesByVersion);
        }

        public RefundDecision authorizeRefund(Purchase purchase, EpochRegistry registry) {
            if (!registry.isAvailable()) {
                return cannotVerify("registry unavailable");
            }
            var state = registry.state(POLICY_SOURCE);
            if (state.isEmpty() || state.get().deleted()) {
                return cannotVerify("current return policy not found");
            }
            ReturnPolicy current = policiesByVersion.get((int) state.get().version());
            if (current == null) {
                return cannotVerify("unknown policy version " + state.get().version());
            }
            if (!current.eligible(purchase.daysSincePurchase())) {
                return new RefundDecision(false,
                        "This purchase is outside the current " + current.windowDays()
                                + "-day return window, so we cannot approve a refund for it.",
                        "policy v" + current.version() + " window " + current.windowDays()
                                + " days, purchase " + purchase.daysSincePurchase()
                                + " days ago");
            }
            return new RefundDecision(true,
                    "Your return is within the " + current.windowDays()
                            + "-day window and your refund has been approved.",
                    "policy v" + current.version() + " window " + current.windowDays()
                            + " days, purchase " + purchase.daysSincePurchase() + " days ago");
        }

        private RefundDecision cannotVerify(String reason) {
            // Safe message: no eligibility promise, no refund claimed.
            return new RefundDecision(false,
                    "We could not verify your return eligibility just now, so no refund "
                            + "has been issued yet. We will confirm the outcome shortly.",
                    "cannot verify: " + reason);
        }
    }

    public static void main(String[] args) {
        EpochRegistry registry = new EpochRegistry();
        EventBus bus = new EventBus();
        Validator validator = new Validator();
        RefundService refunds = new RefundService(Map.of(
                17, new ReturnPolicy(17, 30),
                18, new ReturnPolicy(18, 14)));
        Purchase purchase = new Purchase("order-1001", 21, 4_999);

        // Policy v17: 30-day window. Cached answer says eligible.
        registry.register(SourceState.live(POLICY_SOURCE, "tenant-a", 17));
        CachedArtifact cachedAnswer = CachedArtifact.builder("answer-return-eligibility")
                .payload("Yes, this purchase is eligible for a return.")
                .dependencies(new Dependency(POLICY_SOURCE, 17))
                .build();
        RequestContext answerCtx = RequestContext.builder("tenant-a").build();
        System.out.println("1. Policy v17 (30 days), purchase 21 days ago: cached answer -> "
                + validator.validate(cachedAnswer, answerCtx, registry).outcome());

        // Policy v18: 14-day window. The invalidation event is delayed.
        registry.advance(SourceState.live(POLICY_SOURCE, "tenant-a", 18));
        bus.publishDelayed(InvalidationEvent.of("evt-policy-18", POLICY_SOURCE, 18,
                InvalidationEvent.Type.POLICY_CHANGE), 1_000L);
        ValidationResult stale = validator.validate(cachedAnswer, answerCtx, registry);
        System.out.println("2. Policy v18 (14 days), invalidation event still delayed: "
                + "cached answer -> " + stale.outcome() + " (" + stale.reasons() + ")");
        System.out.println("   Regenerated answer under v18: purchase is "
                + (new ReturnPolicy(18, 14).eligible(purchase.daysSincePurchase())
                        ? "eligible" : "not eligible") + " (21 days > 14-day window).");

        // Final check before money moves, independent of any cached answer.
        RefundDecision decision = refunds.authorizeRefund(purchase, registry);
        System.out.println("3. Final eligibility check before refund: approved="
                + decision.approved() + " - " + decision.customerMessage());

        // Registry outage: fail closed, safe customer message, no promise.
        registry.setAvailable(false);
        RequestContext refundCtx = RequestContext.builder("tenant-a")
                .sensitivity(Sensitivity.SENSITIVE)
                .purpose(Purpose.REFUND)
                .build();
        System.out.println("4. Registry outage, refund request against cache -> "
                + validator.validate(cachedAnswer, refundCtx, registry).outcome()
                + " (expected " + Outcome.DENY + ")");
        RefundDecision unverified = refunds.authorizeRefund(purchase, registry);
        System.out.println("   Refund during outage: approved=" + unverified.approved()
                + " - " + unverified.customerMessage());
        registry.setAvailable(true);

        System.out.println("5. Delayed event finally delivered: "
                + bus.tick(1_000L) + " event(s). Correctness never depended on it.");
    }

    private RetailReturnWindowExample() {
    }
}
