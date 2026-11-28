# ADR-0007: Sequential Test Execution as Initial Default

- **Status:** Proposed
- **Decision Basis:** Proposal
- **Date:** 2026-11-28

## Context

When executing multiple tests against a single physical ApolloOS (or later AmigaOS) target, tests share finite system RAM, `RAM:` storage, a single graphical desktop (Workbench), input focus, global ARexx ports, and a single remote-control channel. Running multiple independent tests concurrently against one target risks resource contention, non-deterministic interference, and ambiguous failure attribution.

## Decision

1. **Proposal:** **Sequential test execution** — running one test specification to completion (through stage 8 cleanup verification and stage 9 result recording) before starting the next — is proposed as the initial default execution model for a target system.
2. **Clarification:** Sequential *test orchestration* governs ordering between separate test runs; it does **not** prohibit a single test specification from internally exercising multitasking or concurrent OS behaviour where concurrency is itself the subject under test.

## Rationale

- **Isolation and reproducibility:** Eliminates cross-test interference over memory reserves, `RAM:` space, Workbench windows, input focus, and shared OS services.
- **Accurate failure attribution:** If the target crashes, hangs, or loses memory headroom during a test, responsibility is unambiguously linked to the active test.
- **Alignment with physical recovery:** When cleanup fails or connectivity drops, pausing a sequential queue for physical operator intervention ([`ADR-0005`](0005-physical-recovery-and-deferred-automation.md)) is straightforward and safe.

Alternatives deferred:
- *Concurrent execution of multiple tests on one target:* High risk of resource exhaustion, GUI/focus collisions, and invalid stability/memory observations.
- *Multi-target parallel execution (one test per physical machine across multiple machines):* Conceptually compatible with per-target sequential execution, but unnecessary until multiple targets are actively managed.

## Consequences

### Positive
- Simpler initial host orchestration and predictable memory budgeting.
- Clean taint propagation: a failed cleanup or crash halts the remaining queue on that target immediately.
- Clearer evidence timelines and simpler operator oversight.

### Negative and Trade-Offs
- Total suite execution time scales linearly with the number of tests on a single physical target.
- Slow manual or stability tests block subsequent queued tests on the same machine unless scheduled separately.

### Operational Implications
- A single-target run queue should support clean halt-on-taint behaviour and resumability once the operator restores a clean target state.
- Suite grouping (for example, separating fast automated CLI checks from slower manual or long-running stability tests) may be needed to keep operator workflows practical.

## Assumptions

- Initial validation suites will run against a single physical ApolloOS machine at a time.
- Sequential throughput is acceptable for initial functional, integration, compatibility, and regression validation.

## Unresolved Matters

- Formal stakeholder ratification of sequential execution as the initial default (moving this ADR from `Proposed` to `Accepted`).
- Exact queue policy when a test fails cleanly (assertion failure in stage 6, cleanup verified in stage 8): continue to the next test by default, or offer configurable fail-fast behaviour?
- Exact queue policy when a test fails cleanup or loses connectivity: always halt the suite pending operator recovery, or allow skipping remaining tests with a `BLOCKED_PREREQUISITE` (target tainted) status?

## Related Documents

- [`DESIGN-PRINCIPLES.md`](../DESIGN-PRINCIPLES.md) (DP-13)
- [`ARCHITECTURE.md`](../ARCHITECTURE.md) (Section 6.3)
- [`ADR-0005`](0005-physical-recovery-and-deferred-automation.md)
- [`ADR-0006`](0006-common-test-lifecycle.md)
