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

## Rationale

- **Pragmatic initial scope:** Deferring specialised hardware (power controllers, capture cards) allows the project to validate its core testing methodology, safety rules, and lifecycle semantics on real ApolloOS hardware immediately.
- **Honest failure handling:** Attempting unreliable software-only recovery from a potentially crashed or tainted target risks cascading false failures across subsequent tests.
- **Future extensibility:** Keeping recovery as a clean conceptual seam preserves a path to unattended hardware-in-the-loop operation later.

Alternatives rejected:
- *Requiring remote power control and video capture from day one:* Would introduce external hardware procurement, wiring, and driver integration before the testing methodology itself is proven.
- *Ignoring failed cleanup and continuing execution automatically:* Would silently contaminate subsequent test results.

## Consequences

### Positive
- Minimises initial hardware setup and operational dependencies.
- Guarantees human observation of physical crash states (such as on-screen alerts or freezes) before the machine is reset.
- Simplifies initial host orchestration logic.

### Negative and Trade-Offs
- Long unattended overnight test runs are vulnerable to stalling whenever a crash or cleanup failure requires manual intervention.
- Without independent video capture, diagnosing silent target hangs or pre-agent boot failures relies on the operator visually inspecting the physical display and recording observations.

### Operational Implications
- When connectivity is lost or cleanup fails, the host must preserve all progressive evidence, mark the target tainted, stop executing further tests against that target, and present clear recovery instructions to the operator.
- Resuming execution after physical recovery requires progressing explicitly through post-reboot verification — distinguishing *target restarted*, *volatile test workspace cleared*, *target reachable*, *target operational*, *target baseline verified*, and *target eligible for subsequent testing* — with explicit operator confirmation and fresh stage 1/2 checks before clearing target taint.

## Assumptions

- An operator is physically present (or available within acceptable turnaround times) during initial ApolloOS validation and testing sessions.
- While a reboot clears `RAM:` and removes the volatile test workspace and test-generated data ([`ADR-0003`](0003-ram-confinement-and-non-persistent-scope.md)) — an established characteristic of the target environment — it is **not** assumed that clearing `RAM:` alone demonstrates a verified operational baseline; post-reboot reachability, operational status, and baseline verification must still be confirmed.

## Unresolved Matters

- What exact operator checklist and host-side confirmation flow should confirm that a physically recovered target is back in the required environment (*CLI without Workbench running* vs *Workbench*)?
- What diagnostic observations should the operator record (and attach to the host evidence bundle) when inspecting a hung or crashed physical target before resetting it?
- What threshold of test-suite maturity or run duration will trigger prioritising deferred remote power control and independent video capture?

## Related Documents

- [`CHARTER.md`](../CHARTER.md) (Section 5)
- [`DESIGN-PRINCIPLES.md`](../DESIGN-PRINCIPLES.md) (DP-11, DP-12)
- [`ARCHITECTURE.md`](../ARCHITECTURE.md) (Sections 4.3, 6.3)
- [`ROADMAP.md`](../ROADMAP.md) (Deferred Capabilities)
