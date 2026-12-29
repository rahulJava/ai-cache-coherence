package coherence;

import coherence.examples.ContractorAccessExample;
import coherence.examples.ContractorAccessExample.AccessRequest;
import coherence.examples.ContractorAccessExample.AccessDecision;
import coherence.examples.ContractorAccessExample.AccessService;
import coherence.examples.ContractorAccessExample.AccessPolicy;

import java.util.List;
import java.util.Map;

/**
 * Dependency-free test harness: plain assertions, one line per check,
 * non-zero exit on any failure. Run via {@code ./java/test.sh}.
 */
public final class CoherenceTests {
    private static int passed;
    private static int failed;

    public static void main(String[] args) {
        freshArtifactServes();
        allFiveCachesShareTheProtocol();
        staleUpdateEvicts();
        deletedSourceEvicts();
        revokedPermissionDenies();
        crossTenantDenies();
        missingPermissionDenies();
        expiredEvicts();
        unknownLineageNeverServes();
        verifiedIndependenceServes();
        missingSourceStateBypasses();
        incompatibleDeploymentBypasses();
        registryOutageFailsClosed();
        delayedAndLostEventsCannotServeStale();
        duplicateAndOutOfSequenceEventsAreHarmless();
        monotonicEpochsRejectOlderStates();
        unaffectedEntriesRemainReusable();
        revokeQuarantinesInsteadOfDeleting();
        claimWithThreeSourcesSurvivesOneRevocation();
        essentialClaimWithoutSupportDiscards();
        unsupportedClaimDroppedUnrelatedPreserved();
        concurrentRefillStaleLoserRejected();
        staleRefillRejectedAtPutTime();
        resurrectionAfterDeleteRejected();
        routerFiltersBeforeLocality();
        routerWithNoCompatibleReplicaReturnsEmpty();
        contractorAccessScenario();
        contractorAccessFinalCheckAndOutage();

        System.out.println();
        System.out.println(passed + " passed, " + failed + " failed");
        if (failed > 0) {
            System.exit(1);
        }
    }

    // ---------- helpers ----------

    private static void check(String name, boolean condition) {
        if (condition) {
            passed++;
            System.out.println("PASS " + name);
        } else {
            failed++;
            System.out.println("FAIL " + name);
        }
    }

    private static EpochRegistry registryWith(String sourceId, long version) {
        EpochRegistry registry = new EpochRegistry();
        registry.register(SourceState.live(sourceId, "tenant-a", version));
        return registry;
    }

    private static CachedArtifact artifactOn(String sourceId, long observedVersion) {
        return CachedArtifact.builder("artifact-" + sourceId)
                .dependencies(new Dependency(sourceId, observedVersion))
                .build();
    }

    private static RequestContext ctx() {
        return RequestContext.builder("tenant-a").build();
    }

    private static final Validator VALIDATOR = new Validator();

    // ---------- basic validation ----------

    private static void freshArtifactServes() {
        var registry = registryWith("doc-1", 3);
        var result = VALIDATOR.validate(artifactOn("doc-1", 3), ctx(), registry);
        check("fresh artifact serves", result.outcome() == Outcome.SERVE && result.canServe());
    }

    private static void allFiveCachesShareTheProtocol() {
        for (CacheKind kind : CacheKind.values()) {
            var registry = registryWith("doc-1", 1);
            var artifact = CachedArtifact.builder("a-" + kind).kind(kind)
                    .dependencies(new Dependency("doc-1", 1)).build();
            check(kind + " fresh entry serves",
                    VALIDATOR.validate(artifact, ctx(), registry).outcome() == Outcome.SERVE);
            registry.advance(SourceState.live("doc-1", "tenant-a", 2));
            check(kind + " stale entry evicts after source update",
                    VALIDATOR.validate(artifact, ctx(), registry).outcome() == Outcome.EVICT);
        }
    }

    private static void staleUpdateEvicts() {
        var registry = registryWith("doc-1", 1);
        var artifact = artifactOn("doc-1", 1);
        registry.advance(SourceState.live("doc-1", "tenant-a", 2));
        check("stale artifact evicted after update",
                VALIDATOR.validate(artifact, ctx(), registry).outcome() == Outcome.EVICT);
    }

    private static void deletedSourceEvicts() {
        var registry = registryWith("doc-1", 1);
        var artifact = artifactOn("doc-1", 1);
        registry.advance(SourceState.live("doc-1", "tenant-a", 1).deletedAt(2));
        check("artifact from deleted source evicted",
                VALIDATOR.validate(artifact, ctx(), registry).outcome() == Outcome.EVICT);
    }

    private static void revokedPermissionDenies() {
        var registry = registryWith("doc-1", 1);
        var artifact = artifactOn("doc-1", 1);
        registry.advance(SourceState.live("doc-1", "tenant-a", 1).revoking("tenant-a", 2));
        check("revoked source access denies",
                VALIDATOR.validate(artifact, ctx(), registry).outcome() == Outcome.DENY);

        var registry2 = registryWith("doc-2", 1);
        registry2.advance(SourceState.live("doc-2", "tenant-a", 1).requiring("doc:read", 2));
        check("source now requiring a permission the caller lacks denies",
                VALIDATOR.validate(artifactOn("doc-2", 1), ctx(), registry2).outcome()
                        == Outcome.DENY);
        var permitted = RequestContext.builder("tenant-a").permissions("doc:read").build();
        check("caller with the new permission still cannot serve the stale version",
                VALIDATOR.validate(artifactOn("doc-2", 1), permitted, registry2).outcome()
                        == Outcome.EVICT);
    }

    private static void crossTenantDenies() {
        var registry = registryWith("doc-1", 1);
        var otherTenant = RequestContext.builder("tenant-b").build();
        check("cross-tenant request denied",
                VALIDATOR.validate(artifactOn("doc-1", 1), otherTenant, registry).outcome()
                        == Outcome.DENY);
    }

    private static void missingPermissionDenies() {
        var registry = registryWith("doc-1", 1);
        var artifact = CachedArtifact.builder("a").requiredPermission("records:read")
                .dependencies(new Dependency("doc-1", 1)).build();
        check("missing artifact permission denied",
                VALIDATOR.validate(artifact, ctx(), registry).outcome() == Outcome.DENY);
        var permitted = RequestContext.builder("tenant-a").permissions("records:read").build();
        check("with permission the fresh artifact serves",
                VALIDATOR.validate(artifact, permitted, registry).outcome() == Outcome.SERVE);
    }

    private static void expiredEvicts() {
        var registry = registryWith("doc-1", 1);
        var artifact = CachedArtifact.builder("a").expiresAt(50)
                .dependencies(new Dependency("doc-1", 1)).build();
        check("expired artifact evicted even though dependencies are current",
                VALIDATOR.validate(artifact, ctx(), registry).outcome() == Outcome.EVICT);
    }

    private static void unknownLineageNeverServes() {
        var registry = registryWith("doc-1", 1);
        var artifact = CachedArtifact.builder("a").provenance(Provenance.UNKNOWN).build();
        check("missing lineage bypasses (cannot prove unaffected)",
                VALIDATOR.validate(artifact, ctx(), registry).outcome() == Outcome.BYPASS);
        var sensitive = RequestContext.builder("tenant-a")
                .sensitivity(Sensitivity.SENSITIVE).build();
        check("missing lineage fails closed for sensitive data",
                VALIDATOR.validate(artifact, sensitive, registry).outcome() == Outcome.DENY);
    }

    private static void verifiedIndependenceServes() {
        var registry = registryWith("doc-1", 1);
        registry.register(SourceState.live("doc-2", "tenant-a", 1));
        var artifact = CachedArtifact.builder("a")
                .provenance(Provenance.VERIFIED_INDEPENDENT)
                .verifiedIndependentOf("doc-1")
                .dependencies(new Dependency("doc-2", 1))
                .build();
        registry.advance(SourceState.live("doc-1", "tenant-a", 1).deletedAt(2));
        check("verified-independent artifact serves despite that source being deleted",
                VALIDATOR.validate(artifact, ctx(), registry).outcome() == Outcome.SERVE);
    }

    private static void missingSourceStateBypasses() {
        var registry = new EpochRegistry();
        check("dependency with no registry state bypasses",
                VALIDATOR.validate(artifactOn("ghost", 1), ctx(), registry).outcome()
                        == Outcome.BYPASS);
    }

    private static void incompatibleDeploymentBypasses() {
        var registry = registryWith("doc-1", 1);
        var artifact = CachedArtifact.builder("a").versions("model-2", "prompt-1", "tool-1")
                .dependencies(new Dependency("doc-1", 1)).build();
        check("artifact built by another model version bypassed",
                VALIDATOR.validate(artifact, ctx(), registry).outcome() == Outcome.BYPASS);
        var matching = RequestContext.builder("tenant-a")
                .versions("model-2", "prompt-1", "tool-1").build();
        check("same artifact serves on the matching deployment",
                VALIDATOR.validate(artifact, matching, registry).outcome() == Outcome.SERVE);
    }

    private static void registryOutageFailsClosed() {
        var registry = registryWith("doc-1", 1);
        var artifact = artifactOn("doc-1", 1);
        registry.setAvailable(false);
        var sensitive = RequestContext.builder("tenant-a")
                .sensitivity(Sensitivity.SENSITIVE).build();
        check("registry outage denies sensitive request (fail closed)",
                VALIDATOR.validate(artifact, sensitive, registry).outcome() == Outcome.DENY);
        var accessGrant = RequestContext.builder("tenant-a").purpose(Purpose.ACCESS_GRANT).build();
        check("registry outage denies access grant (fail closed)",
                VALIDATOR.validate(artifact, accessGrant, registry).outcome() == Outcome.DENY);
        var toolAction = RequestContext.builder("tenant-a").purpose(Purpose.TOOL_ACTION).build();
        check("registry outage denies tool action (fail closed)",
                VALIDATOR.validate(artifact, toolAction, registry).outcome() == Outcome.DENY);
        var publicAnswer = RequestContext.builder("tenant-a")
                .sensitivity(Sensitivity.PUBLIC).build();
        check("registry outage bypasses public answer instead of serving unverified",
                VALIDATOR.validate(artifact, publicAnswer, registry).outcome() == Outcome.BYPASS);
        registry.setAvailable(true);
        check("after recovery the fresh artifact serves again",
                VALIDATOR.validate(artifact, ctx(), registry).outcome() == Outcome.SERVE);
    }

    // ---------- events ----------

    private static void delayedAndLostEventsCannotServeStale() {
        var registry = registryWith("doc-1", 1);
        var cache = new ArtifactCache();
        var bus = new EventBus();
        bus.subscribe(cache::onEvent);
        var artifact = artifactOn("doc-1", 1);
        cache.putUncheckedForSimulation(artifact);

        registry.advance(SourceState.live("doc-1", "tenant-a", 2));
        bus.publishDelayed(InvalidationEvent.of("e-delayed", "doc-1", 2,
                InvalidationEvent.Type.UPDATE), 500);
        check("delayed event: entry still in cache before delivery",
                cache.contains(artifact.id()));
        check("delayed event: serve-time epoch check still evicts",
                VALIDATOR.validate(cache.get(artifact.id()).orElseThrow(), ctx(), registry)
                        .outcome() == Outcome.EVICT);
        check("delayed event delivered on tick", bus.tick(500) == 1 && !cache.contains(artifact.id()));

        var cache2 = new ArtifactCache();
        var bus2 = new EventBus();
        bus2.subscribe(cache2::onEvent);
        cache2.putUncheckedForSimulation(artifact);
        bus2.drop("e-lost");
        bus2.publish(InvalidationEvent.of("e-lost", "doc-1", 2, InvalidationEvent.Type.UPDATE));
        check("lost event: entry remains but serve-time check still evicts",
                cache2.contains(artifact.id())
                        && VALIDATOR.validate(artifact, ctx(), registry).outcome() == Outcome.EVICT);
    }

    private static void duplicateAndOutOfSequenceEventsAreHarmless() {
        var cache = new ArtifactCache();
        cache.putUncheckedForSimulation(artifactOn("doc-1", 1));
        var event = InvalidationEvent.of("e1", "doc-1", 3, InvalidationEvent.Type.UPDATE);
        check("first delivery evicts dependent entry", cache.onEvent(event) == 1);
        check("duplicate delivery is a no-op", cache.onEvent(event) == 0);
        check("out-of-sequence older event ignored",
                cache.onEvent(InvalidationEvent.of("e2", "doc-1", 2,
                        InvalidationEvent.Type.UPDATE)) == 0
                        && cache.localEpoch("doc-1") == 3);
    }

    private static void monotonicEpochsRejectOlderStates() {
        var registry = registryWith("doc-1", 5);
        check("equal version rejected", !registry.advance(SourceState.live("doc-1", "tenant-a", 5)));
        check("older version rejected", !registry.advance(SourceState.live("doc-1", "tenant-a", 4)));
        check("newer version applied", registry.advance(SourceState.live("doc-1", "tenant-a", 6)));
        check("epoch is monotonic", registry.epoch("doc-1") == 6);
    }

    private static void unaffectedEntriesRemainReusable() {
        var registry = registryWith("doc-1", 1);
        registry.register(SourceState.live("doc-2", "tenant-a", 1));
        var cache = new ArtifactCache();
        var affected = artifactOn("doc-1", 1);
        var unaffected = artifactOn("doc-2", 1);
        cache.putUncheckedForSimulation(affected);
        cache.putUncheckedForSimulation(unaffected);

        registry.advance(SourceState.live("doc-1", "tenant-a", 2));
        int evicted = cache.onEvent(InvalidationEvent.of("e1", "doc-1", 2,
                InvalidationEvent.Type.UPDATE));
        check("event evicts only dependents of the changed source",
                evicted == 1 && !cache.contains(affected.id()) && cache.contains(unaffected.id()));
        check("unaffected entry remains reusable and serves",
                VALIDATOR.validate(unaffected, ctx(), registry).outcome() == Outcome.SERVE);
    }

    private static void revokeQuarantinesInsteadOfDeleting() {
        var cache = new ArtifactCache();
        var artifact = artifactOn("doc-1", 1);
        cache.putUncheckedForSimulation(artifact);
        cache.onEvent(InvalidationEvent.of("e1", "doc-1", 2,
                InvalidationEvent.Type.PERMISSION_REVOKE));
        check("revoke quarantines the entry for reassessment",
                !cache.contains(artifact.id())
                        && cache.quarantinedIds().contains(artifact.id()));
    }

    // ---------- claims ----------

    private static EpochRegistry claimRegistry() {
        var registry = new EpochRegistry();
        for (String source : List.of("s1", "s2", "s3", "s4")) {
            registry.register(SourceState.live(source, "tenant-a", 1));
        }
        return registry;
    }

    private static CachedArtifact memoryArtifact(Claim... claims) {
        return CachedArtifact.builder("memory-1")
                .kind(CacheKind.AGENT_MEMORY)
                .dependencies(new Dependency("s1", 1), new Dependency("s2", 1),
                        new Dependency("s3", 1), new Dependency("s4", 1))
                .claims(claims)
                .build();
    }

    private static void claimWithThreeSourcesSurvivesOneRevocation() {
        var registry = claimRegistry();
        var artifact = memoryArtifact(
                new Claim("claim-main", "Supported by three sources",
                        List.of("s1", "s2", "s3"), true),
                new Claim("claim-unrelated", "Supported elsewhere", List.of("s4"), false));
        registry.advance(SourceState.live("s1", "tenant-a", 1).revoking("tenant-a", 2));
        var result = VALIDATOR.validate(artifact, ctx(), registry);
        check("one revoked source of three: original artifact denied",
                result.outcome() == Outcome.DENY);
        check("claim quarantined for reassessment",
                result.quarantinedClaimIds().contains("claim-main"));
        check("claim preserved on remaining two sources, regenerate",
                result.preservedClaimIds().contains("claim-main")
                        && result.disposition() == ValidationResult.Disposition.REGENERATE);
        check("unrelated claim preserved untouched",
                result.preservedClaimIds().contains("claim-unrelated")
                        && !result.quarantinedClaimIds().contains("claim-unrelated"));
    }

    private static void essentialClaimWithoutSupportDiscards() {
        var registry = claimRegistry();
        var artifact = memoryArtifact(
                new Claim("claim-essential", "Only source", List.of("s1"), true),
                new Claim("claim-unrelated", "Supported elsewhere", List.of("s4"), false));
        registry.advance(SourceState.live("s1", "tenant-a", 1).revoking("tenant-a", 2));
        var result = VALIDATOR.validate(artifact, ctx(), registry);
        check("essential claim losing its support discards the artifact",
                result.disposition() == ValidationResult.Disposition.DISCARD
                        && result.outcome() == Outcome.DENY);
    }

    private static void unsupportedClaimDroppedUnrelatedPreserved() {
        var registry = claimRegistry();
        var artifact = memoryArtifact(
                new Claim("claim-weak", "Only source", List.of("s1"), false),
                new Claim("claim-unrelated", "Supported elsewhere", List.of("s4"), false));
        registry.advance(SourceState.live("s1", "tenant-a", 1).deletedAt(2));
        var result = VALIDATOR.validate(artifact, ctx(), registry);
        check("unsupported non-essential claim dropped",
                result.droppedClaimIds().contains("claim-weak"));
        check("unrelated claim preserved and artifact regenerated without dropped claim",
                result.preservedClaimIds().contains("claim-unrelated")
                        && result.disposition() == ValidationResult.Disposition.REGENERATE);
    }

    // ---------- refills and resurrection ----------

    private static void concurrentRefillStaleLoserRejected() {
        // Deterministic interleaving of a refill race: a slow refill built
        // from version 1 (generation 1) finishes after a fresh refill built
        // from version 2 (generation 2) has already been stored.
        var registry = registryWith("doc-1", 2);
        var cache = new ArtifactCache();
        var freshRefill = CachedArtifact.builder("a").generation(2)
                .dependencies(new Dependency("doc-1", 2)).build();
        var slowStaleRefill = CachedArtifact.builder("a").generation(1)
                .dependencies(new Dependency("doc-1", 1)).build();
        check("fresh refill stored", cache.putIfCurrent(freshRefill, registry));
        check("slow stale refill finishing later is rejected",
                !cache.putIfCurrent(slowStaleRefill, registry));
        check("cache still holds the fresh generation",
                cache.get("a").orElseThrow().generation() == 2);
        check("equal-generation refill also rejected",
                !cache.putIfCurrent(CachedArtifact.builder("a").generation(2)
                        .dependencies(new Dependency("doc-1", 2)).build(), registry));
    }

    private static void staleRefillRejectedAtPutTime() {
        var registry = registryWith("doc-1", 2);
        var cache = new ArtifactCache();
        var stale = CachedArtifact.builder("a").generation(9)
                .dependencies(new Dependency("doc-1", 1)).build();
        check("refill built from a superseded version rejected even with newer generation",
                !cache.putIfCurrent(stale, registry) && !cache.contains("a"));
        registry.setAvailable(false);
        var current = CachedArtifact.builder("b").generation(1)
                .dependencies(new Dependency("doc-1", 2)).build();
        check("refill during registry outage rejected (fail closed)",
                !cache.putIfCurrent(current, registry));
    }

    private static void resurrectionAfterDeleteRejected() {
        var registry = registryWith("doc-1", 1);
        var cache = new ArtifactCache();
        var artifact = artifactOn("doc-1", 1);
        cache.putUncheckedForSimulation(artifact);

        registry.advance(SourceState.live("doc-1", "tenant-a", 1).deletedAt(2));
        cache.onEvent(InvalidationEvent.of("e-del", "doc-1", 2, InvalidationEvent.Type.DELETE));
        check("delete event evicts derived entry", !cache.contains(artifact.id()));

        // A backup restore or lagging replica tries to put the old copy back.
        var restored = CachedArtifact.builder(artifact.id()).generation(99)
                .dependencies(new Dependency("doc-1", 1)).build();
        check("resurrected copy rejected by tombstone/current-state check",
                !cache.putIfCurrent(restored, registry) && !cache.contains(artifact.id()));
        check("resurrected copy in another cache still evicted at serve time",
                VALIDATOR.validate(restored, ctx(), registry).outcome() == Outcome.EVICT);
    }

    // ---------- routing ----------

    private static void routerFiltersBeforeLocality() {
        var router = new Router();
        var incompatibleHighLocality = Replica.of("r-incompatible", 1.0, 0, 10)
                .withVersions("model-2", "prompt-1", "tool-1");
        var staleHighLocality = Replica.of("r-stale", 0.99, 0, 3);
        var compatible = Replica.of("r-compatible", 0.40, 5, 10);
        var decision = router.route(
                List.of(incompatibleHighLocality, staleHighLocality, compatible), ctx(), 10);
        check("router picks compatible fresh replica over higher-locality incompatible/stale ones",
                decision.chosen().map(Replica::id).orElse("none").equals("r-compatible"));
        check("rejections explain compatibility and freshness filtering",
                decision.rejected().containsKey("r-incompatible")
                        && decision.rejected().containsKey("r-stale"));

        var busyLocal = Replica.of("r-busy", 0.90, 80, 10);
        var idleLessLocal = Replica.of("r-idle", 0.50, 0, 10);
        check("among compatible replicas locality is traded against queue load",
                router.route(List.of(busyLocal, idleLessLocal), ctx(), 10)
                        .chosen().map(Replica::id).orElse("none").equals("r-idle"));
    }

    private static void routerWithNoCompatibleReplicaReturnsEmpty() {
        var router = new Router();
        var wrongModel = Replica.of("r1", 1.0, 0, 10).withVersions("model-9", "prompt-1", "tool-1");
        var unhealthy = Replica.of("r2", 1.0, 0, 10).withHealthy(false);
        var decision = router.route(List.of(wrongModel, unhealthy), ctx(), 1);
        check("no compatible replica: empty decision, never an incompatible pick",
                decision.chosen().isEmpty() && decision.rejected().size() == 2);
    }

    // ---------- contractor access example ----------

    private static void contractorAccessScenario() {
        var registry = new EpochRegistry();
        registry.register(SourceState.live(ContractorAccessExample.POLICY_SOURCE, "tenant-a", 17));
        var cachedAnswer = CachedArtifact.builder("answer")
                .payload("Access allowed: the contractor may open the project document")
                .dependencies(new Dependency(ContractorAccessExample.POLICY_SOURCE, 17))
                .build();
        check("contractor access: cached answer serves under policy v17 "
                        + "(30 days after project end)",
                VALIDATOR.validate(cachedAnswer, ctx(), registry).outcome() == Outcome.SERVE);
        check("contractor access: project ended 21 days ago, access allowed "
                        + "under v17, not under v18",
                new AccessPolicy(17, 30).allowsAccess(21)
                        && !new AccessPolicy(18, 14).allowsAccess(21));

        registry.advance(SourceState.live(ContractorAccessExample.POLICY_SOURCE, "tenant-a", 18));
        check("contractor access: cached v17 answer rejected after policy v18 "
                        + "(14 days after project end)",
                VALIDATOR.validate(cachedAnswer, ctx(), registry).outcome() == Outcome.EVICT);
    }

    private static void contractorAccessFinalCheckAndOutage() {
        var access = new AccessService(Map.of(
                17, new AccessPolicy(17, 30),
                18, new AccessPolicy(18, 14)));
        var registry = new EpochRegistry();
        registry.register(SourceState.live(ContractorAccessExample.POLICY_SOURCE, "tenant-a", 18));

        AccessDecision denied = access.authorizeAccess(
                new AccessRequest("contractor-1", "project-document-1", 21), registry);
        check("contractor access: final authorization denies access when the "
                        + "project ended 21 days ago under v18",
                !denied.approved());
        AccessDecision approved = access.authorizeAccess(
                new AccessRequest("contractor-1", "project-document-1", 10), registry);
        check("contractor access: final authorization approves access inside "
                        + "14 days after project end",
                approved.approved());

        registry.setAvailable(false);
        AccessDecision unverified = access.authorizeAccess(
                new AccessRequest("contractor-1", "project-document-1", 10), registry);
        check("contractor access: outage grants no access, opens no document, "
                        + "and makes no promise",
                !unverified.approved()
                        && unverified.userMessage().contains("cannot verify access yet")
                        && unverified.userMessage().contains("no access has been granted")
                        && unverified.userMessage().contains("no document has been opened"));
        var accessCtx = RequestContext.builder("tenant-a")
                .sensitivity(Sensitivity.SENSITIVE).purpose(Purpose.ACCESS_GRANT).build();
        var cachedAnswer = CachedArtifact.builder("answer")
                .dependencies(new Dependency(ContractorAccessExample.POLICY_SOURCE, 18))
                .build();
        check("contractor access: outage denies access grant request against "
                        + "cache (fail closed)",
                VALIDATOR.validate(cachedAnswer, accessCtx, registry).outcome() == Outcome.DENY);
    }

    private CoherenceTests() {
    }
}
