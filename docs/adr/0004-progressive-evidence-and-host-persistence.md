# ADR-0004: Progressive Evidence Retrieval and Host-Side Persistence

- **Status:** Accepted
- **Decision Basis:** Agreed Requirement
- **Date:** 2026-11-28

## Context

Because all target-side test writes are confined to volatile `RAM:` ([`ADR-0003`](0003-ram-confinement-and-non-persistent-scope.md)), any crash, lockup, or reboot on the physical target permanently erases target-side artefacts. Furthermore, accumulating logs, screenshots, or outputs in `RAM:` throughout a test reduces available system memory and risks breaching the OS memory reserve.

## Decision

1. **Agreed requirement:** Test evidence shall be retrieved progressively throughout test execution and persisted durably on the host, rather than collected solely at the end of a test.
2. **Agreed requirement (lifecycle reconciliation):** Within the nine-stage common test lifecycle ([`ADR-0006`](0006-common-test-lifecycle.md)), evidence capture and host persistence occur continuously across stages 3 to 8; stage 7 (*Retrieve evidence*) serves as the final consolidation and completeness-verification step rather than the sole retrieval point.

## Rationale

- **Crash survival:** If the target hangs or crashes during preparation, execution, or assertion evaluation, all evidence captured up to the point of failure is already safely persisted on the host to aid diagnosis.
- **Memory relief:** Moving artefacts off `RAM:` to the host progressively — and purging already-persisted target copies when needed — protects the target's OS memory reserve.
- **Auditability:** Incremental timestamped persistence creates a reliable timeline for distinguishing OS failures from mid-run communications drops.

Alternatives rejected:
- *Deferred end-of-test bulk retrieval only:* Loses all diagnostic evidence precisely when it is most valuable (when the target crashes mid-test) and maximises peak `RAM:` usage.

## Consequences

### Positive
- Minimises evidence loss during target crashes, hangs, or connectivity drops.
- Reduces peak `RAM:` footprint on memory-constrained targets.
- Provides chronological context for post-failure triage and exploratory testing.

### Negative and Trade-Offs
- Increases host-to-target communication frequency during multi-step tests, which may introduce modest timing overhead.
- Requires careful handling so that evidence-transfer activity itself does not distort timing-sensitive tests.

### Operational Implications
- The host Evidence Store must support incremental, crash-safe writes (append/flush per milestone) so a mid-run abort still leaves a coherent partial evidence bundle.
- Where target-side evidence is staged briefly in `RAM:` before transfer, cleanup and optional mid-test purging must only delete target files after host-side durability is confirmed.

## Assumptions

- The host system has ample persistent storage relative to target `RAM:` and can persist artefacts promptly.
- AmiGent/MCP supports retrieving outputs or files incrementally between test steps (exact mechanisms and throughput to be verified in Phase 2).

## Unresolved Matters

- Can AmiGent/MCP stream command output or graphical captures directly to the host without staging intermediate files in `RAM:`, or will some artefacts always require temporary `RAM:` staging?
- For timing-sensitive or stability/stress tests, what progressive checkpoint granularity avoids perturbing the behaviour under test while still protecting diagnostic evidence?
- What standard metadata (timestamps, stage identifiers, integrity checks) should accompany every progressively persisted artefact? (To be defined in Phase 2.)

## Related Documents

- [`DESIGN-PRINCIPLES.md`](../DESIGN-PRINCIPLES.md) (DP-06, DP-09, DP-10)
- [`ARCHITECTURE.md`](../ARCHITECTURE.md) (Section 4.2)
- [`ADR-0003`](0003-ram-confinement-and-non-persistent-scope.md)
- [`ADR-0006`](0006-common-test-lifecycle.md)
