# ADR-0008: Separation of Operating System Failures from Infrastructure and Communications Failures

- **Status:** Accepted
- **Decision Basis:** Agreed Requirement
- **Date:** 2026-11-28

## Context

Remote testing of physical hardware over a network or agent layer introduces multiple distinct failure domains: defects in the operating system or application under test, unmet test prerequisites, memory/safety gate blocks, host-side orchestrator or specification errors, and transport or AmiGent/MCP communications failures.

Treating all non-passing outcomes as generic "test failures" corrupts regression metrics, erodes confidence in test results, and forces developers and operators to triage infrastructure glitches as operating system bugs.

## Decision

1. **Agreed requirement:** Test outcome reporting shall explicitly distinguish **operating system / subject-under-test failures** from **testing infrastructure and communications failures**.
2. **Agreed requirement (independent result dimensions):** Each result shall preserve, independently of one another, the **functional assertion verdict**, the **execution / infrastructure outcome**, and the **cleanup / target disposition**. A functional verdict (including a pass) makes no claim about cleanup or target state, and no dimension may mask another.
3. **Proposal (conceptual classification structure):** Within those dimensions, outcomes should be separated into distinct categories — subject-under-test verdicts (such as pass, fail, inconclusive/manual-pending, not evaluated); infrastructure, environment, safety-gate, interruption, and communications-loss outcomes; and cleanup/target dispositions (such as cleanup verified, failed, or withheld, and target clean or tainted). The candidate status codes in [`ARCHITECTURE.md`](../ARCHITECTURE.md), Section 5, are illustrative; the final status-code schema and suite aggregation policy are **not** ratified.

## Rationale

- **Diagnostic accuracy:** OS developers and application authors need clear signal on genuine behavioural regressions without noise from network drops, MCP errors, or host bugs.
- **Infrastructure visibility:** Separately tracking infrastructure and communications failures makes reliability issues in the host runner, test specifications, or AmiGent/MCP layer measurable and actionable.
- **Honest handling of ambiguous target loss:** On physical hardware without out-of-band video capture or hardware health monitoring, a severe OS crash/freeze can look identical to a transport drop from the host's perspective. Preserving a distinct communications-loss classification — rather than guessing either "OS fail" or "pass" — ensures the operator can inspect the machine and classify or annotate the root cause accurately.

- **Independent dimensions:** Functional behaviour, the conduct of the run, and the target's resulting state are separate facts. For example, assertions may pass while cleanup fails, or assertions may be evaluated before communications are lost during cleanup; folding these into one status would hide either the verdict or the target risk.

Alternatives rejected:
- *Binary pass/fail outcomes:* Masks infrastructure defects, safety-gate blocks, and communications drops as OS regressions.
- *Defining a pass as requiring verified cleanup:* Conflates the functional verdict with the cleanup/target disposition, so a correct functional result would be misreported whenever cleanup fails.

## Consequences

### Positive
- Higher trust in regression and compatibility reports across ApolloOS and AmigaOS.
- Clear separation of responsibility between OS/application defect triage and test-harness/AmiGent troubleshooting.
- Supports clean audit trails when an operator later confirms whether a communications loss was caused by an OS crash or a network/agent fault.

### Negative and Trade-Offs
- Reporting and outcome schemas are richer than simple pass/fail counters and require careful definition in Phase 2.
- Some failure scenarios (especially mid-test communications loss on physical hardware) legitimately require operator follow-up to disambiguate root cause until deferred observation tooling exists.

### Operational Implications
- Every lifecycle stage must report errors with enough structured context (stage identifier, adapter/transport error vs assertion mismatch, last known target liveness) for accurate classification.
- A test that passes its functional assertions in stage 6 but fails cleanup verification in stage 8 must preserve both facts rather than hiding the cleanup failure behind a simple `PASS`.
- Communications loss at any stage, including stages 1 and 2, is recorded as a communications-loss execution outcome rather than presumed to be a subject-under-test failure (pending any operator reclassification), while the target disposition records the resulting unknown (tainted) state.

## Assumptions

- The host orchestrator and capability adapter will be able to distinguish transport/protocol errors (timeouts, disconnections, malformed adapter responses) from normal target command exit codes and assertion evaluations.

## Unresolved Matters

- Exact Phase 2 taxonomy of outcome codes, severity/exit semantics for CI or batch runs, and operator annotation workflow for reclassifying `COMMUNICATIONS_LOST` after physical inspection (for example, confirming an OS crash vs a transport drop).
- How intermittent or non-deterministic failures during stability testing should be categorised and summarised across repeated iterations.
- How an assertion pass combined with a stage 8 cleanup failure should be summarised in aggregate suite metrics, and more generally how the three result dimensions combine into summary or exit statuses.
- How runtime resource budget breaches should be classified when their cause (test-specification defect, infrastructure effect, or OS/application failure) is not yet established.

## Related Documents

- [`DESIGN-PRINCIPLES.md`](../DESIGN-PRINCIPLES.md) (DP-14)
- [`ARCHITECTURE.md`](../ARCHITECTURE.md) (Sections 4.3, 5)
- [`TERMINOLOGY.md`](../TERMINOLOGY.md)
- [`ADR-0005`](0005-physical-recovery-and-deferred-automation.md)
- [`ADR-0006`](0006-common-test-lifecycle.md)
