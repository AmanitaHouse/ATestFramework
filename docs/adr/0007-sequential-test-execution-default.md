# ADR-0007: Sequential Test Execution as Initial Default

- **Status:** Accepted
- **Decision Basis:** Agreed Requirement
- **Date:** 2026-11-28

## Context

When executing multiple tests against a single physical ApolloOS (or later AmigaOS) target, tests share finite system RAM, `RAM:` storage, a single graphical desktop (Workbench), input focus, global ARexx ports, and a single remote-control channel. Running multiple independent tests concurrently against one target risks resource contention, non-deterministic interference, and ambiguous failure attribution.

In addition, executing a queue of tests against physical hardware without automated recovery requires clear rules governing when execution may continue after a test failure or block, when the queue must suspend, how completed work and pending entries are preserved, how an operator may resume execution once safe conditions are restored, and how an operator may terminate the remaining queue without recovering the target.

## Decision

### 1. Sequential Orchestration (Agreed Requirement)

- **Sequential test execution per target system** is the initial default execution model.
- Each admitted test completes its applicable lifecycle (including stage 8 cleanup verification where applicable, and stage 9 result recording; see [`ADR-0006`](0006-common-test-lifecycle.md)) before another test is admitted against the same target.
- Sequential *test orchestration* governs ordering between separate tests; it does **not** prohibit multitasking or concurrent activity within an individual test (for example, where OS multitasking or concurrent application interaction is part of the scenario under test).
- Future parallel execution across independent target systems remains possible and is conceptually compatible with per-target sequential execution.

### 2. Queue Continuation (Agreed Requirement)

- An **ordinary assertion failure** (stage 6) does **not**, by itself, prevent subsequent tests in the queue from executing.
- Continuation to subsequent queued tests requires:
  - verified cleanup where applicable (stage 8);
  - a satisfactory operational baseline;
  - functioning testing infrastructure; and
  - compliance with each subsequent test's own admission checks (stages 1 and 2).
- **Test-specific prerequisite or resource blocks** (for example, a test blocked at stage 1 due to an unavailable capability or mismatched environment, or blocked at stage 2 due to a test-specific memory footprint or safety-profile restriction) may permit consideration of subsequent queued tests, provided no unresolved target condition (such as target taint) or infrastructure condition prevents safe continuation.

### 3. Queue Suspension, Resumption, and Termination (Agreed Requirement)

- The orchestrator shall **suspend** the affected target's queue following any of the following conditions:
  - Failed, withheld, or unverifiable cleanup.
  - Unexpected or unverified target state (including target taint).
  - Communications loss (at any lifecycle stage).
  - Confirmed or suspected target crash or lockup.
  - Infrastructure failure preventing safe continuation (for example, host persistence or orchestrator failure, or failed evidence transfer leaving target-side evidence retained and the target tainted).
  - Operator interruption.
- While a queue is suspended, the orchestrator shall preserve all **completed results**, progressively persisted **evidence**, and **pending queue entries**.
- **Resuming execution** requires applicable **recovery verification** ([`ADR-0005`](0005-physical-recovery-and-deferred-automation.md)), **infrastructure restoration**, and **explicit operator authorisation**, after which the operator may:
  - **retry** the interrupted or affected test; or
  - **resume** with the next pending test.
- **Terminating the remaining queue** is distinct from resuming execution: the operator may **terminate** a suspended queue without recovering the target. Queue termination shall preserve all completed results and progressively persisted evidence, shall **not** clear target taint, and shall **not** classify unexecuted tests as failed tests.
- **Retries constitute separately recorded executions** and must **not** overwrite previous results or previously persisted evidence.
- **Unexecuted tests** (whether pending during suspension or remaining after queue termination) must **not** be reported as failed tests.

## Rationale

- **Isolation and reproducibility:** Sequential per-target execution eliminates cross-test interference over memory reserves, `RAM:` space, Workbench windows, input focus, and shared OS services.
- **Clearer failure attribution (without presuming causation):** Sequential orchestration establishes which test was active when a crash, hang, communications loss, or resource anomaly occurred and reduces attribution ambiguity, but does not by itself establish causation — preserving the separation of operating system, infrastructure, and communications failures ([`ADR-0008`](0008-failure-classification-separation.md)).
- **Practical continuation:** Allowing a queue to continue after an ordinary assertion failure — once cleanup and a clean operational baseline are verified — avoids halting an entire regression run over a single well-behaved functional defect, while test-specific blocks do not needlessly discard unrelated tests that remain safe to evaluate.
- **Honest suspension and auditability:** Suspending immediately on unsafe, unverified, or interrupted states aligns with physical operator recovery ([`ADR-0005`](0005-physical-recovery-and-deferred-automation.md)) and prevents cascading contamination. Recording retries separately preserves full diagnostic history (including intermittent failures or recovery attempts), and prohibiting unexecuted tests from being reported as failures maintains the integrity of outcome classification ([`ADR-0008`](0008-failure-classification-separation.md)).

Alternatives rejected or deferred:
- *Concurrent execution of multiple independent tests on one target:* High risk of resource exhaustion, GUI/focus collisions, and invalid stability/memory observations.
- *Continuing a queue after failed cleanup, taint, or infrastructure loss:* Risks silent cross-test contamination and cascading false failures.
- *Overwriting prior attempt records on retry:* Destroys evidence of earlier crashes, flakes, or infrastructure interruptions.
- *Reporting unexecuted queued tests as failed:* Conflates skipped or unrun entries with verified subject-under-test failures.
- *Multi-target parallel orchestration:* Conceptually compatible with per-target sequential execution, but deferred until multiple targets are actively managed.

## Consequences

### Positive
- Simple, predictable single-target orchestration and memory budgeting.
- Clear boundary between safe continuation (after verified cleanup or test-specific blocks) and mandatory suspension (after unsafe, unknown, or interrupted states).
- Complete audit trail across interrupted runs, recovery actions, and operator-authorised retries.
- Clean conceptual path to future parallel execution across independent target machines.

### Negative and Trade-Offs
- Total suite execution time scales linearly with the number of tests on a single physical target.
- Slow manual or stability tests delay subsequent queued tests on the same machine unless grouped or scheduled separately.
- Preserving pending queue state and separately recorded retry histories adds conceptual state-management requirements for Phase 2 specification design.

### Operational Implications
- A per-target execution queue must track completed entries, pending entries, and suspension reasons without losing completed results or progressive evidence.
- Retrying an interrupted test or resuming with the next pending test requires both restored technical preconditions (recovery verification and/or infrastructure restoration) and explicit operator authorisation. By contrast, terminating the remaining queue may be authorised without recovering the target; termination preserves completed results and evidence, leaves any target taint intact, and does not classify unexecuted tests as failures.
- Suite grouping (for example, separating fast automated CLI checks from slower manual or long-running stability tests) may be used to keep operator workflows practical.

## Assumptions

- Initial validation suites will run against a single physical ApolloOS machine at a time.
- Sequential per-target throughput is acceptable for initial functional, integration, compatibility, and regression validation.

## Unresolved Matters

- Concrete **queue persistence** mechanism and storage format (deferred to Phase 2/3 design and technology selection).
- Concrete **retry policies** (for example, whether retry limits, cooldown rules, or retry eligibility classifications are needed beyond operator-initiated retries).
- **Optional fail-fast behaviour** (for example, whether operators may opt into halting a queue immediately upon an ordinary assertion failure).
- **Aggregate suite status** and summary or exit semantics across completed, retried, blocked, and unexecuted tests (see also [`ADR-0008`](0008-failure-classification-separation.md)).
- Concrete recovery verification and infrastructure restoration checks required prior to operator-authorised resumption (see [`ADR-0005`](0005-physical-recovery-and-deferred-automation.md)).

## Related Documents

- [`DESIGN-PRINCIPLES.md`](../DESIGN-PRINCIPLES.md) (DP-13, DP-14)
- [`ARCHITECTURE.md`](../ARCHITECTURE.md) (Sections 1.1, 4.3, 5, 6.3, 6.4)
- [`TERMINOLOGY.md`](../TERMINOLOGY.md)
- [`ROADMAP.md`](../ROADMAP.md)
- [`ADR-0005`](0005-physical-recovery-and-deferred-automation.md)
- [`ADR-0006`](0006-common-test-lifecycle.md)
- [`ADR-0008`](0008-failure-classification-separation.md)
