# ADR-0006: Nine-Stage Common Test Lifecycle with Fault and Interruption Handling

- **Status:** Accepted
- **Decision Basis:** Agreed Requirement
- **Date:** 2026-11-28

## Context

ATestFramework must support diverse testing mechanisms (AmigaDOS commands/scripts, native executables, graphical MCP interaction, ARexx, manual verification, and combinations), multiple operating modes (human-operated, model-assisted, model-independent automated, and supplementary exploratory testing), and physical hardware subject to memory limits, crashes, and connectivity drops.

A consistent lifecycle is required so that safety gating, progressive evidence collection, cleanup verification, and outcome classification behave predictably across all test types.

## Decision

1. **Agreed requirement:** All formal test executions follow a common nine-stage conceptual lifecycle:
   1. Capability and prerequisite checks.
   2. Resource and safety checks.
   3. Capture initial state.
   4. Prepare the test environment.
   5. Execute the test.
   6. Evaluate assertions.
   7. Retrieve evidence.
   8. Perform cleanup and verify its outcome.
   9. Record the result.
2. **Agreed requirement:** Progressive evidence collection occurs continuously throughout execution (not solely at stage 7); stage 7 acts as final evidence consolidation and completeness verification ([`ADR-0004`](0004-progressive-evidence-and-host-persistence.md)).
3. **Agreed requirement:** The lifecycle explicitly accommodates failure at any stage (including during baseline capture, test execution, evidence transfer, and host persistence), operator interruption or timeout, loss of connectivity at any stage (including during prerequisite checks), and situations where cleanup cannot be completed, verified, or safely attempted.

## Rationale

- **Uniform safety guarantees:** Placing capability checks (stage 1) and resource/safety checks (stage 2) ahead of any target modification ensures unsafe or unsupported tests are blocked cleanly before touching target state.
- **Reproducible baselines:** Capturing initial state (stage 3) before preparation (stage 4) enables objective cleanup verification (stage 8) and post-mortem comparison.
- **Resilience to physical faults:** Explicitly defining abnormal paths prevents crashes, hangs, or failed assertions from bypassing evidence preservation, cleanup attempts, or target-taint signalling.
- **Technology independence:** The lifecycle defines conceptual responsibilities without prescribing a specific runner language, scripting format, or execution engine.

## Consequences

### Positive
- Consistent operational semantics across CLI, Workbench, application, ARexx, native-binary, and manual tests.
- Clear mapping between the stage at which a fault occurs and the resulting outcome classification ([`ADR-0008`](0008-failure-classification-separation.md)).
- Cleanup verification is elevated to a first-class stage rather than an unverified best-effort afterthought.

### Negative and Trade-Offs
- Adds structured overhead to very simple tests (such as single CLI command checks), though individual stages may be lightweight when preconditions are minimal.
- Requires careful definition of how exploratory testing relates to the full nine-stage flow so developer agility is preserved without bypassing safety checks.

### Operational Implications
- Stage 9 (*Record the result*) must always be attempted on the host, regardless of the preceding failure, interruption, or loss of target connectivity, subject to host availability. Where the host itself is unavailable, the incomplete run must remain detectable and be recorded as soon as the host becomes available.
- Stage 8 (*Perform cleanup and verify its outcome*) must be attempted whenever stage 4 or later has been reached (or an earlier stage has left target-side artefacts), the target remains reachable, and the safety of cleanup can be established — including after assertion failures in stage 6. Cleanup must not be attempted blindly: where its safety cannot be established, it is withheld and the reason is recorded.
- Whenever stage 8 fails, is withheld, or cannot run due to connectivity loss, the target must be flagged as tainted for subsequent runs.
- Communications loss at any stage, including stages 1 and 2, leaves the target state unknown; the target must be flagged as tainted pending operator assessment and recovery verification ([`ADR-0005`](0005-physical-recovery-and-deferred-automation.md)), without presuming that the subject under test caused the loss.
- If stage 3 baseline capture is unsuccessful, stage 4 must not begin, because stage 8 cleanup verification depends on the baseline.
- Following unsuccessful evidence transfer (with untransferred target-side evidence retained) or a host failure mid-run, the target must be conservatively flagged as tainted until assessed ([`ADR-0004`](0004-progressive-evidence-and-host-persistence.md)).
- Target safety takes precedence over evidence preservation: where retaining untransferred evidence would compromise target safety, testing halts and operator direction is sought, and any resulting evidence loss is recorded explicitly ([`ADR-0004`](0004-progressive-evidence-and-host-persistence.md)).
- Runtime resource protection applies during target-modifying stages and during stage 3 where baseline capture consumes significant target resources ([`ADR-0003`](0003-ram-confinement-and-non-persistent-scope.md)).
- Stage 7 consolidates test evidence generated before cleanup; evidence generated during stage 8 is persisted progressively, and the overall evidence bundle's completeness is recorded in stage 9 ([`ADR-0004`](0004-progressive-evidence-and-host-persistence.md)).
- Behaviour for each abnormal path — including failures during baseline capture, execution, evidence transfer, and host persistence — is detailed in [`ARCHITECTURE.md`](../ARCHITECTURE.md), Sections 4.3 and 4.4.

## Assumptions

- Target-side state indicators sufficient for stage 3 (baseline capture) and stage 8 (cleanup verification) can be observed via verified capabilities (to be confirmed during Phase 2).
- Host-side orchestration can reliably detect command timeouts and transport disconnection.

## Unresolved Matters

- How should **exploratory testing** sessions map onto this lifecycle (for example, using a session-level wrapper of stages 1–3, iterative execution/evidence loops, and session-level stages 7–9)?
- What concrete criteria constitute "verified cleanup" across different environments (for example, `RAM:` directory removal, free-memory delta tolerance, absence of stray tasks or windows)?
- Should timeouts be defined per stage, per test specification, or both?
- What objective criteria establish that cleanup is safe to attempt (see the conceptual preconditions proposed in [`ARCHITECTURE.md`](../ARCHITECTURE.md), Section 4.4)?
- How are incomplete runs detected and recorded after a host-side orchestrator or persistence failure, and what retry policy applies to failed evidence transfers?

## Related Documents

- [`ARCHITECTURE.md`](../ARCHITECTURE.md) (Section 4)
- [`TERMINOLOGY.md`](../TERMINOLOGY.md)
- [`ADR-0004`](0004-progressive-evidence-and-host-persistence.md)
- [`ADR-0007`](0007-sequential-test-execution-default.md)
- [`ADR-0008`](0008-failure-classification-separation.md)
