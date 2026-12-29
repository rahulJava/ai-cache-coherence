# Java reference implementation

Reference implementation of the cache-coherence protocol described in
"Why AI Systems Need Cache Coherence". It covers the five
derived-state caches (GPU KV/prefix, semantic answer, retrieval/vector,
agent memory, tool result) with one validation protocol: every artifact
carries tenant/permission scope, model/prompt/tool versions, expiry,
dependencies with observed source versions, and claim-level provenance;
epochs are checked against a registry before serving, so delayed, lost,
duplicated, or out-of-sequence invalidation events cannot make stale,
deleted, or unauthorized state servable.

Plain Java, no external dependencies, no build tool. Times are logical
ticks so tests and simulations are deterministic.

## Requirements

- JDK 21 (developed and tested with Eclipse Temurin 21.0.13.1+2,
  `openjdk version "21.0.13.1"`, linux/amd64).
- If no JDK is installed, download a Temurin 21 tarball from
  <https://adoptium.net/temurin/releases/?version=21>, unpack it, and
  either put its `bin/` on `PATH` or set `JAVA_HOME` to the unpacked
  directory.

## Build, test, run

From the repository root:

```bash
./java/build.sh    # compile java/ + examples/ into java/out
./java/test.sh     # build, compile tests/, run the test harness
java -cp java/out coherence.examples.ContractorAccessExample
```

If `java` is not on `PATH`, use `$JAVA_HOME/bin/java` instead.

`test.sh` prints one line per check and exits non-zero on any failure.
The harness is dependency-free (`tests/coherence/CoherenceTests.java`);
it is not JUnit, so there is nothing to download.

## Layout

| Path | Contents |
|---|---|
| `java/coherence/` | The protocol: `CachedArtifact`, `Dependency`, `Claim`, `SourceState`, `RequestContext`, `EpochRegistry`, `InvalidationEvent`, `EventBus`, `Validator`, `ArtifactCache`, `Replica`, `Router`, and the `CacheKind`/`Outcome`/`Sensitivity`/`Purpose`/`Provenance` enums |
| `examples/coherence/examples/` | `ContractorAccessExample`: access policy v17 (project documents accessible 30 days after project end) to v18 (14 days, no grandfathering), contractor whose project ended 21 days ago, delayed invalidation, final authorization check before any access grant or document opening, safe cannot-verify-access-yet message with retry or escalation when validation is unavailable |
| `tests/coherence/` | `CoherenceTests` harness |
| `docs/java-uml.md` | Class diagram and design notes (`docs/figures/uml.puml`, `docs/figures/uml.svg`) |

## Semantics worth knowing

- Outcomes are `SERVE`, `BYPASS` (skip for this request, regenerate),
  `EVICT` (stale/expired/deleted-derived, remove), and `DENY`
  (authorization failure or fail-closed refusal).
- Lineage defaults to `Provenance.UNKNOWN` in both the canonical
  constructor (including a `null` provenance) and the builder. Missing
  lineage is never silently promoted to `COMPLETE`, and an artifact with
  unknown lineage is never reused: it cannot be proved unaffected by any
  change, so sensitive data and consequential actions (access grant, tool
  action) are `DENY`, while public or internal answers `BYPASS` the cache
  and recompute (`Disposition.REGENERATE`, preserving no claims).
- `Provenance.COMPLETE` means `dependencies` is the full recorded lineage,
  so it must be non-empty; empty dependencies are missing lineage, not
  proof of independence. Every dependency is validated against current
  registry state before serving. `Provenance.VERIFIED_INDEPENDENT` is the
  opposite of unknown: independence from the sources named in
  `verifiedIndependentOf` was explicitly established, so their changes do
  not invalidate the artifact. The scope must be named and disjoint from
  `dependencies`; remaining dependencies (possibly none) are still
  validated, and tenant, permission, expiry, and model/prompt/tool
  compatibility checks still apply in full. Inconsistent combinations
  (for example `COMPLETE` with empty dependencies, `UNKNOWN` claiming
  verified independence, unscoped independence, a claim citing a source
  outside `dependencies`, or duplicate dependencies or claim ids) are
  rejected with `IllegalArgumentException` at construction.
- Registry outage fails closed for sensitive data and for actions
  (access grant, tool action): `DENY`. Public answers `BYPASS` rather than
  serving unverified state. The same split applies when a dependency has
  no registry state or the registry is behind the artifact's observed
  version: unverifiable is never served.
- A claim supported by three sources with one revoked is quarantined and
  reassessed: it survives on the remaining two sources and the artifact
  is regenerated, unrelated claims preserved. An essential claim without
  enough remaining support discards the artifact; an unsupported
  non-essential claim is dropped.
- Refills are rejected when their lineage is unknown, when built from
  superseded or no longer accessible state, when their generation is not
  newer than the entry they would replace (slow stale refill losing a
  race), or when they would resurrect a tombstoned (deleted/revoked)
  source. An invalidation event evicts unknown-lineage entries for its
  tenant (they cannot be proved unaffected), while verified-independent
  and otherwise unaffected entries stay reusable.
- The router filters replicas by health, tenant, model/prompt/tool
  compatibility, and freshness epoch before scoring KV locality against
  queue load. Locality never overrides correctness.
- Invalidation events evict or quarantine early; they are an
  optimisation, not the correctness mechanism. Serve-time epoch
  validation is.
