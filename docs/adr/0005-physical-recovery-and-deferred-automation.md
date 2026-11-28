# ADR-0005: Physical Operator Intervention as Initial Recovery Mechanism

- **Status:** Accepted
- **Decision Basis:** Agreed Requirement
- **Date:** 2026-11-28

## Context

Testing operating systems and applications on physical ApolloOS hardware inevitably encounters unrecoverable conditions: target crashes, system lockups, modal requesters blocking automation, loss of remote agent connectivity, or failed post-test cleanup leaving the target in a tainted state.

Full unattended recovery on physical hardware typically requires remote power switching, external hardware video capture, and automated boot/environment orchestration — all of which add substantial hardware and integration complexity.

## Decision

1. **Agreed requirement:** **Physical operator intervention** is adopted as the initial recovery mechanism when the target enters an unrecoverable or tainted state.
2. **Agreed requirement:** **Remote power control**, **independent video capture**, and **unattended recovery** are explicitly deferred features.
3. **Proposal (architectural guidance):** Host-side orchestration should model recovery as an explicit pause-and-confirm boundary so that automated recovery adapters can be introduced in future phases without restructuring the core lifecycle.
4. **Agreed requirement (clarification):** Target taint is cleared only through **recovery verification**, a procedure distinct from normal test admission, with explicit operator confirmation. Physical operator intervention does not necessarily require a reboot; where recovery does not involve a restart, recovery verification must explicitly establish the state of `RAM:` and any residual test-generated state, because it has not been cleared.

## Rationale

- **Pragmatic initial scope:** Deferring specialised hardware (power controllers, capture cards) allows the project to validate its core testing methodology, safety rules, and lifecycle semantics on real ApolloOS hardware immediately.
- **Honest failure handling:** Attempting unreliable software-only recovery from a potentially crashed or tainted target risks cascading false failures across subsequent tests.
- **Future extensibility:** Keeping recovery as a clean conceptual seam preserves a path to unattended hardware-in-the-loop operation later.

Alternatives rejected:
- *Requiring remote power control and video capture from day one:* Would introduce external hardware procurement, wiring, and driver integration before the testing methodology itself is proven.
- *Ignoring failed cleanup and continuing execution automatically:* Would silently contaminate subsequent test results.
- *Clearing taint by passing the next test's stage 1 checks:* Would be circular, because stage 1 requires the absence of unresolved taint, and would conflate returning a target to service with admitting a specific test.
- *Requiring a reboot for every recovery:* Would discard potentially retrievable evidence in `RAM:` and impose unnecessary disruption where a lesser intervention (such as dismissing a system requester) restores the target.

## Consequences

### Positive
- Minimises initial hardware setup and operational dependencies.
- Guarantees human observation of physical crash states (such as on-screen alerts or freezes) before the machine is reset.
- Simplifies initial host orchestration logic.

### Negative and Trade-Offs
- Long unattended overnight test runs are vulnerable to stalling whenever a crash or cleanup failure requires manual intervention.
- Without independent video capture, diagnosing silent target hangs or pre-agent boot failures relies on the operator visually inspecting the physical display and recording observations.

### Operational Implications
- When connectivity is lost, the target state becomes unknown, or cleanup fails or is withheld, the host must preserve all progressive evidence, mark the target tainted, stop executing further tests against that target, and present clear assessment and recovery instructions to the operator.
- Resuming execution requires successful **recovery verification** and explicit operator confirmation before target taint is cleared. Recovery verification is limited to verification checks and any operator-authorised remediation, and records its own evidence and outcome separately from any test result (see [`ARCHITECTURE.md`](../ARCHITECTURE.md), Section 6.4).
- Where recovery involves a reboot, recovery verification progresses explicitly through the post-reboot states — *target restarted*, *volatile test workspace cleared*, *target reachable*, *target operational*, *target baseline verified*, and *target eligible for subsequent testing*. Where recovery does not involve a restart, the first two states do not apply, and the state of the test workspace and residual test-generated state must be established explicitly.
- Once taint is cleared, the next test performs its own stage 1 and stage 2 checks as normal admission.

## Assumptions

- An operator is physically present (or available within acceptable turnaround times) during initial ApolloOS validation and testing sessions.
- While a reboot clears `RAM:` and removes the volatile test workspace and test-generated data ([`ADR-0003`](0003-ram-confinement-and-non-persistent-scope.md)) — an established characteristic of the target environment — it is **not** assumed that clearing `RAM:` alone demonstrates a verified operational baseline; post-reboot reachability, operational status, and baseline verification must still be confirmed.

## Unresolved Matters

- What exact operator checklist and host-side confirmation flow should confirm that a physically recovered target is back in the required environment (*CLI without Workbench running* vs *Workbench*)?
- What checks constitute recovery verification, and when is non-reboot recovery acceptable versus when a reboot should be required (for example, where operating system integrity may have been compromised by a crash)?
- What diagnostic observations should the operator record (and attach to the host evidence bundle) when inspecting a hung or crashed physical target before resetting it?
- What threshold of test-suite maturity or run duration will trigger prioritising deferred remote power control and independent video capture?

## Related Documents

- [`CHARTER.md`](../CHARTER.md) (Section 5)
- [`DESIGN-PRINCIPLES.md`](../DESIGN-PRINCIPLES.md) (DP-11, DP-12)
- [`ARCHITECTURE.md`](../ARCHITECTURE.md) (Sections 4.3, 6.3, 6.4)
- [`TERMINOLOGY.md`](../TERMINOLOGY.md)
- [`ROADMAP.md`](../ROADMAP.md) (Deferred Capabilities)
