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
3. **Agreed requirement:** The lifecycle explicitly accommodates failure at any stage, operator interruption or timeout, loss of connectivity, and situations where cleanup cannot be completed or verified.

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
- Stage 9 (*Record the result*) must always execute on the host, even when earlier stages fail, are interrupted, or lose target connectivity.
- Stage 8 (*Perform cleanup and verify its outcome*) must execute whenever stage 4 or later has been reached and the target remains reachable, including after assertion failures in stage 6.
- Whenever stage 8 fails or cannot run due to connectivity loss, the target must be flagged as tainted for subsequent runs.

## Assumptions

- Target-side state indicators sufficient for stage 3 (baseline capture) and stage 8 (cleanup verification) can be observed via verified capabilities (to be confirmed during Phase 2).
- Host-side orchestration can reliably detect command timeouts and transport disconnection.

## Unresolved Matters

- How should **exploratory testing** sessions map onto this lifecycle (for example, using a session-level wrapper of stages 1–3, iterative execution/evidence loops, and session-level stages 7–9)?
- What concrete criteria constitute "verified cleanup" across different environments (for example, `RAM:` directory removal, free-memory delta tolerance, absence of stray tasks or windows)?
- Should timeouts be defined per stage, per test specification, or both?

## Related Documents

- [`ARCHITECTURE.md`](../ARCHITECTURE.md) (Section 4)
- [`TERMINOLOGY.md`](../TERMINOLOGY.md)
- [`ADR-0004`](0004-progressive-evidence-and-host-persistence.md)
- [`ADR-0007`](0007-sequential-test-execution-default.md)
- [`ADR-0008`](0008-failure-classification-separation.md)
