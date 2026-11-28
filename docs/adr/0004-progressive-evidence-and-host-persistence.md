# ADR-0004: Progressive Evidence Retrieval and Host-Side Persistence

- **Status:** Accepted
- **Decision Basis:** Agreed Requirement
- **Date:** 2026-11-28

## Context

Because all target-side test writes are confined to volatile `RAM:` ([`ADR-0003`](0003-ram-confinement-and-non-persistent-scope.md)), target-side artefacts are only as available as the target itself. A crash, lockup, or loss of connectivity can make them inaccessible, and a reboot — which may be required for recovery — clears `RAM:` and loses any artefacts not yet transferred. A crash or lockup does not necessarily erase `RAM:` by itself, but target-side evidence cannot be relied upon to remain retrievable, or intact, once the target fails. Furthermore, accumulating logs, screenshots, or outputs in `RAM:` throughout a test reduces available system memory and risks breaching the OS memory reserve.

## Decision

1. **Agreed requirement:** Test evidence shall be retrieved progressively throughout test execution and persisted durably on the host, rather than collected solely at the end of a test.
2. **Agreed requirement (lifecycle reconciliation):** Within the nine-stage common test lifecycle ([`ADR-0006`](0006-common-test-lifecycle.md)), evidence capture and host persistence occur continuously across stages 3 to 8. Stage 7 (*Retrieve evidence*) serves as the final consolidation and completeness-verification step for test evidence generated before cleanup — performed before stage 8 removes target-side sources — rather than the sole retrieval point. Evidence generated during stage 8 cleanup is persisted progressively as it is produced, and the completeness of the overall evidence bundle, including stage 8 evidence, is recorded in stage 9.
3. **Agreed requirement (evidence semantics):** Evidence shall be distinguished by availability state — *durably persisted on the host*, *collected but not yet transferred*, *inaccessible*, and *lost on reboot* (defined in [`TERMINOLOGY.md`](../TERMINOLOGY.md)). Only evidence durably persisted on the host is treated as preserved.
4. **Agreed requirement (precedence):** Target safety takes precedence over evidence preservation. Where retaining untransferred target-side evidence would compromise target safety (for example, by threatening the OS memory reserve), testing shall halt and operator direction shall be sought. Any resulting evidence loss — including evidence discarded at operator direction — shall be recorded explicitly, with its cause.

## Rationale

- **Crash survival:** If the target hangs or crashes during preparation, execution, or assertion evaluation, all evidence already durably persisted on the host remains available to aid diagnosis, regardless of whether the target's own copies become inaccessible or are lost on reboot.
- **Honest evidence reporting:** Distinguishing availability states prevents a result from implying that evidence was preserved when it was only collected on the target, or lost when it may still be retrievable.
- **Target safety first:** Evidence exists to support diagnosis of the target; retaining it in a way that destabilises the physical target would undermine the subsequent results that evidence is meant to explain. Halting and seeking operator direction keeps any evidence loss a deliberate, recorded decision.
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
- Where target-side evidence is staged briefly in `RAM:` before transfer, cleanup and optional mid-test purging must only delete target files after host-side durability is confirmed, except at operator direction where retention compromises target safety (decision 4).
- If evidence transfer fails while the target remains reachable, the affected evidence remains *collected but not yet transferred* and is not deleted; because cleanup cannot then be verified as complete, the target is conservatively marked tainted pending an operator decision (see [`ARCHITECTURE.md`](../ARCHITECTURE.md), Section 4.3).
- If host persistence itself fails or the host runner fails mid-run, further test steps halt as safely as possible, target-side evidence is retained (subject to decision 4), and the target is conservatively treated as tainted until assessed.
- Stage 9 records the completeness of the evidence bundle, identifying any evidence that remains inaccessible, not yet transferred, or lost on reboot.

## Assumptions

- The host system has ample persistent storage relative to target `RAM:` and can persist artefacts promptly.
- AmiGent/MCP supports retrieving outputs or files incrementally between test steps (exact mechanisms and throughput to be verified in Phase 2).

## Unresolved Matters

- Can AmiGent/MCP stream command output or graphical captures directly to the host without staging intermediate files in `RAM:`, or will some artefacts always require temporary `RAM:` staging?
- For timing-sensitive or stability/stress tests, what progressive checkpoint granularity avoids perturbing the behaviour under test while still protecting diagnostic evidence?
- What standard metadata (timestamps, stage identifiers, integrity checks) should accompany every progressively persisted artefact? (To be defined in Phase 2.)
- What retry policy applies to failed evidence transfers, and how should the integrity of evidence retrieved after a crash or lockup be assessed?

## Related Documents

- [`DESIGN-PRINCIPLES.md`](../DESIGN-PRINCIPLES.md) (DP-06, DP-09, DP-10)
- [`ARCHITECTURE.md`](../ARCHITECTURE.md) (Sections 4.2 and 4.3)
- [`TERMINOLOGY.md`](../TERMINOLOGY.md)
- [`ADR-0003`](0003-ram-confinement-and-non-persistent-scope.md)
- [`ADR-0006`](0006-common-test-lifecycle.md)
