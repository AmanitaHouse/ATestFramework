# ADR-0003: `RAM:` Write Confinement, Non-Persistent Scope, and Memory Reserve Protection

- **Status:** Accepted
- **Decision Basis:** Agreed Requirement
- **Date:** 2026-11-28

## Context

Initial testing targets physical ApolloOS hardware without remote power cycling, automated disk snapshot/restore, or unattended recovery. Allowing tests to write freely to persistent storage or exhaust target memory risks corrupting the target installation, introducing invisible cross-run state drift, or triggering target instability unrelated to the feature under test.

## Decision

1. **Agreed requirement:** All target-side test-generated write operations shall be confined to `RAM:`.
2. **Agreed requirement:** Persistent filesystem and boot configuration modifications are outside the initial scope.
3. **Agreed requirement:** Applications that implicitly write to persistent storage must be identified and appropriately constrained or excluded.
4. **Agreed requirement:** Test execution must account for available target memory, including temporary storage requirements in `RAM:` and mandatory operating system memory reserves.

## Rationale

- **Target integrity:** Confining writes to volatile `RAM:` protects the physical system's persistent media and ensures that a reboot clears `RAM:` and removes the temporary test workspace and test-generated data residing within it. (Clearing `RAM:` alone does not establish that the OS has returned to a verified operational baseline; see [`ADR-0005`](0005-physical-recovery-and-deferred-automation.md).)
- **Reproducibility:** Preventing persistent state mutations reduces hidden cross-run contamination.
- **Stability under finite RAM:** On Amiga-compatible systems, `RAM:` directly consumes system RAM. Enforcing memory awareness and an OS reserve prevents test data or staging artefacts from starving the operating system or remote agent.

Alternatives rejected:
- *Allowing temporary writes to a persistent scratch partition:* Would still risk cross-run contamination on crashes, filesystem corruption during hard resets, and accidental modification of target storage before snapshot/restore tooling exists.
- *Ignoring implicit application writes:* Would silently violate non-persistence when testing Preferences programs, system utilities, or installed applications.

## Consequences

### Positive
- Strong protection for physical target installations during early development and validation.
- Clear safety gate rules for lifecycle stage 2 (Resource and safety checks).
- Reliable clearing of the temporary test workspace and test-generated data in `RAM:` upon physical reboot (while verifying that the OS has returned to an operational baseline remains a separate post-reboot step; see [`ADR-0005`](0005-physical-recovery-and-deferred-automation.md)).

### Negative and Trade-Offs
- Persistent filesystem, boot-sequence, and persistent-save Preferences workflows cannot be tested under the initial safety profile.
- `RAM:` confinement competes directly with available working memory, tightening the footprint available to memory-intensive tests and large artefacts (mitigated by [`ADR-0004`](0004-progressive-evidence-and-host-persistence.md)).
- Auditing installed applications, Preferences, and utilities for implicit persistent writes requires deliberate Phase 2 investigation.

### Operational Implications
- Every test specification must declare (or inherit) its memory and `RAM:` storage requirements and confirm compliance with non-persistent constraints.
- Applications with unpreventable implicit persistent writes must be flagged in a verified application catalogue and excluded unless a verified volatile-only constraint exists.

## Assumptions

- Available free memory on the target can be queried reliably before and after test execution through verified capabilities.
- Dedicated test subdirectories within `RAM:` can be created and deleted cleanly during normal execution.

## Unresolved Matters

- **Tension with Preferences and system utilities:** Which Preferences programs and system utilities can be safely tested using volatile-only operations (for example, temporary apply/`Use` versus persistent `Save`), and which perform unavoidable persistent writes on launch or exit?
- **Enforcement vs convention:** Can non-persistent confinement be actively verified or monitored on ApolloOS, or will initial enforcement rely primarily on pre-audited specifications and application catalogues?
- **Memory metrics and reserve thresholds:** Which memory indicators (such as total free RAM or distinct memory pools, if applicable on ApolloOS and AmigaOS) must be checked, and what concrete OS reserve thresholds are required per environment?

## Related Documents

- [`CHARTER.md`](../CHARTER.md) (Section 5)
- [`DESIGN-PRINCIPLES.md`](../DESIGN-PRINCIPLES.md) (DP-06, DP-07, DP-08, DP-09)
- [`ARCHITECTURE.md`](../ARCHITECTURE.md) (Section 6)
- [`ADR-0004`](0004-progressive-evidence-and-host-persistence.md)
