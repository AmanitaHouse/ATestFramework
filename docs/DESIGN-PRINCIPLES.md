# Design Principles

This document is the authoritative catalogue of the founding design principles for ATestFramework. Each principle states its **status** (`Agreed` or `Proposed`), its **rationale**, its **implications**, and any **unresolved considerations**.

Architectural trade-offs and formal decisions arising from these principles are recorded in [`docs/adr/README.md`](adr/README.md). Conceptual system components that satisfy these principles are described in [`ARCHITECTURE.md`](ARCHITECTURE.md).

---

## Summary Index

| ID | Principle | Status | Related ADR |
| --- | --- | --- | --- |
| DP-01 | Independence from AmiGent | Agreed | [`ADR-0001`](adr/0001-amigent-independence-and-mcp-abstraction.md) |
| DP-02 | ApolloOS as Initial Target | Agreed | [`ADR-0002`](adr/0002-target-platform-progression-and-environments.md) |
| DP-03 | AmigaOS as Intended Subsequent Target | Agreed | [`ADR-0002`](adr/0002-target-platform-progression-and-environments.md) |
| DP-04 | Three Primary Testing Environments | Agreed | [`ADR-0002`](adr/0002-target-platform-progression-and-environments.md) |
| DP-05 | Cross-Cutting OS Services Across Environments | Agreed | [`ADR-0002`](adr/0002-target-platform-progression-and-environments.md) |
| DP-06 | Confinement of Target-Side Writes to `RAM:` | Agreed | [`ADR-0003`](adr/0003-ram-confinement-and-non-persistent-scope.md) |
| DP-07 | Exclusion of Persistent Filesystem and Boot Configuration Changes | Agreed | [`ADR-0003`](adr/0003-ram-confinement-and-non-persistent-scope.md) |
| DP-08 | Constraint or Exclusion of Applications with Implicit Persistent Writes | Agreed | [`ADR-0003`](adr/0003-ram-confinement-and-non-persistent-scope.md) |
| DP-09 | Target Memory Awareness and OS Reserve Protection | Agreed | [`ADR-0003`](adr/0003-ram-confinement-and-non-persistent-scope.md) |
| DP-10 | Progressive Evidence Retrieval and Host-Side Persistence | Agreed | [`ADR-0004`](adr/0004-progressive-evidence-and-host-persistence.md) |
| DP-11 | Physical Operator Intervention as Initial Recovery Mechanism | Agreed | [`ADR-0005`](adr/0005-physical-recovery-and-deferred-automation.md) |
| DP-12 | Deferral of Remote Power Control, Video Capture, and Unattended Recovery | Agreed | [`ADR-0005`](adr/0005-physical-recovery-and-deferred-automation.md) |
| DP-13 | Sequential Test Execution as Initial Default | **Proposed** | [`ADR-0007`](adr/0007-sequential-test-execution-default.md) |
| DP-14 | Separation of OS Failures from Infrastructure and Communications Failures | Agreed | [`ADR-0008`](adr/0008-failure-classification-separation.md) |

---

## Principles

### DP-01: Independence from AmiGent

- **Status:** Agreed
- **Statement:** ATestFramework is independent of AmiGent, consuming its capabilities rather than becoming part of its implementation.
- **Rationale:** Testing methodology, test specifications, lifecycle semantics, and outcome reporting have a longer lifespan and broader scope than any single remote-control agent or protocol. Keeping ATestFramework decoupled allows both projects to evolve independently and permits alternative transports or execution backends in the future.
- **Implications:**
  - Interaction with AmiGent and MCP must sit behind a clear capability/adapter boundary on the host side.
  - Canonical test specifications must not embed AmiGent-internal implementation details or model-specific prompts.
- **Unresolved considerations:** The exact capability contract between ATestFramework and AmiGent awaits verification of documented AmiGent MCP capabilities.

### DP-02: ApolloOS as Initial Target

- **Status:** Agreed
- **Statement:** ApolloOS running on physical hardware is the initial development and validation target.
- **Rationale:** Focussing initial validation on real ApolloOS hardware grounds the framework in actual operating system behaviour, hardware timing, memory constraints, and recovery realities rather than abstract assumptions.
- **Implications:**
  - Early discovery, capability verification, and pilot tests will prioritise ApolloOS.
  - Documentation and design must not assume undocumented ApolloOS internals or confuse ApolloOS's desktop environment with Directory Opus (the target desktop environment is Workbench).

### DP-03: AmigaOS as Intended Subsequent Target

- **Status:** Agreed
- **Statement:** AmigaOS is an intended subsequent target, with other compatible environments potentially supported later.
- **Rationale:** Designing for portability from the outset prevents ApolloOS-specific quirks from leaking into the core methodology and test specification model.
- **Implications:**
  - Platform-specific behaviour, prerequisites, and capability differences must be modelled explicitly (for example, via target profiles or capability declarations) rather than hard-coded into the core lifecycle.
- **Unresolved considerations:** Which specific AmigaOS release(s) and hardware/emulated configurations will serve as the first AmigaOS target has not yet been decided.

### DP-04: Three Primary Testing Environments

- **Status:** Agreed
- **Statement:** The three primary testing environments are:
  1. CLI without Workbench running.
  2. Workbench.
  3. Installed applications, including Preferences and system utilities.
- **Rationale:** Operating system and application behaviour differs substantially depending on whether the graphical desktop is active and whether third-party or system applications are running. Explicitly modelling these environments makes test preconditions reproducible.
- **Implications:**
  - Every test specification must declare its required environment(s).
  - "CLI without Workbench running" must be treated as distinct from "booting without `Startup-Sequence`" (see [`TERMINOLOGY.md`](TERMINOLOGY.md)).
  - Workbench is the target desktop environment; Directory Opus must not be assumed.
- **Unresolved considerations:** How the target transitions cleanly between "CLI without Workbench running" and "Workbench" — and whether AmiGent operates identically in both environments — requires verification on ApolloOS.

### DP-05: Cross-Cutting OS Services Across Environments

- **Status:** Agreed
- **Statement:** Cross-cutting operating system services may be tested from multiple environments.
- **Rationale:** Core subsystems (such as filesystem handlers, memory allocation, networking, ARexx, or shared libraries) serve both CLI and Workbench/application workloads and can exhibit environment-dependent behaviour or interactions.
- **Implications:**
  - Test classification must distinguish the *service or subject under test* from the *execution environment* in which a test runs.
  - The same conceptual test scenario may be parameterised or instantiated across multiple environments where meaningful.

### DP-06: Confinement of Target-Side Writes to `RAM:`

- **Status:** Agreed
- **Statement:** All target-side test-generated write operations shall be confined to `RAM:`.
- **Rationale:** Confining writes to volatile memory protects the physical target's persistent storage from corruption, stray artefacts, and cross-run state drift, and ensures that a reboot clears `RAM:` and removes the temporary test workspace and test-generated data. (Clearing `RAM:` alone does not verify that the operating system has returned to an operational baseline; see DP-11 and [`TERMINOLOGY.md`](TERMINOLOGY.md).)
- **Implications:**
  - Test staging directories, temporary inputs, generated outputs, and local logs on the target must reside under `RAM:`.
  - Cleanup routines operate on well-defined `RAM:` paths and verify removal where possible.
- **Unresolved considerations:** Because `RAM:` consumes system memory on Amiga-compatible systems, DP-06 interacts directly with DP-09 (memory awareness) and DP-10 (progressive evidence retrieval). The maximum target-side `RAM:` footprint per test will need explicit budgeting.

### DP-07: Exclusion of Persistent Filesystem and Boot Configuration Changes

- **Status:** Agreed
- **Statement:** Persistent filesystem and boot configuration modifications are outside the initial scope.
- **Rationale:** Modifying persistent partitions, system files, or startup scripts introduces high risk of rendering a physical test machine unbootable or silently invalidating subsequent test runs, especially while unattended recovery and snapshot/restore are not available.
- **Implications:**
  - Tests that require altering boot configuration, system partitions, or persistent media are excluded from initial phases.
  - Pre-execution safety checks must reject or block tests that declare persistent-write requirements under the initial safety profile.
  - This exclusion applies equally to human-operated, model-assisted, model-independent automated, and exploratory testing, including one-off operations.

### DP-08: Constraint or Exclusion of Applications with Implicit Persistent Writes

- **Status:** Agreed
- **Statement:** Applications that implicitly write to persistent storage must be identified and appropriately constrained or excluded.
- **Rationale:** Even when test scripts themselves only write to `RAM:`, certain applications, system utilities, and Preferences tools may write configuration, caches, logs, or saved settings to persistent storage automatically or as part of normal operations.
- **Implications:**
  - These restrictions apply equally to human-operated, model-assisted, model-independent automated, and exploratory testing, including one-off operations; they are not limited to automated or repeated execution.
  - Before an application, Preferences program, or system utility is used in any operating mode, its persistent-write behaviour must be audited, classified, and documented.
  - Unknown or unclassified persistent-write behaviour must not be treated as evidence of safety: such applications and operations are treated as potentially persistent and are not admitted until classified. The absence of an observed persistent write is not, by itself, proof that none occurs.
  - Applications with unpreventable persistent writes must either be constrained (if a verified, safe non-persistent mechanism exists on the target OS) or excluded from non-persistent testing.
- **Unresolved considerations:** This creates an active design tension with DP-04's inclusion of Preferences and system utilities; safe constraint patterns on ApolloOS (for example, avoiding persistent save operations or verifying whether environment-only operations remain in `RAM:`) must be investigated in Phase 2. How classification is recorded and enforced for exploratory and one-off operations, as opposed to pre-audited test specifications, also remains to be determined.

### DP-09: Target Memory Awareness and OS Reserve Protection

- **Status:** Agreed
- **Statement:** Test execution must account for available target memory, including temporary storage requirements and necessary operating system memory reserves.
- **Rationale:** Amiga-compatible systems have finite memory pools, and `RAM:` shares memory with running tasks and the operating system. Exhausting memory can cause cascading failures, instability, or loss of agent connectivity that obscure the true test outcome.
- **Implications:**
  - Resource and safety checks (lifecycle stage 2) must verify available memory against both the test's estimated footprint (executables, working data, `RAM:` artefacts) and a mandatory OS reserve margin.
  - Tests that exceed safe memory headroom must be blocked before execution rather than allowed to starve the target.
  - A successful pre-execution memory check does not guarantee continued compliance with the OS memory reserve during execution. Runtime resource protection, and safe responses to resource budget breaches, are therefore required during target-modifying stages and during baseline capture where that activity consumes significant target resources (see [`ARCHITECTURE.md`](ARCHITECTURE.md), Section 6.2).
- **Unresolved considerations:** How free memory (and any relevant memory type distinctions, if applicable on ApolloOS/AmigaOS) is measured via verified capabilities, and what minimum OS reserve thresholds apply per environment, remain to be determined. Concrete runtime monitoring mechanisms, thresholds, enforcement methods, and breach responses are deferred to Phase 2.

### DP-10: Progressive Evidence Retrieval and Host-Side Persistence

- **Status:** Agreed
- **Statement:** Test evidence should be retrieved progressively and persisted on the host, minimising the consequences of target system crashes and memory limitations.
- **Rationale:** If the target system crashes, locks up, or loses connectivity mid-test, evidence retained solely on the target becomes inaccessible, and is permanently lost if recovery requires a reboot (which clears `RAM:`). A crash or lockup does not necessarily erase `RAM:` by itself, but such evidence cannot be relied upon to remain retrievable or intact. Progressive host-side persistence also prevents artefacts from accumulating in `RAM:` and violating DP-09.
- **Implications:**
  - Evidence collection occurs continuously throughout execution (initial state capture, intermediate outputs, observations, screenshots, logs, cleanup actions, and cleanup verification) as well as at the dedicated final retrieval stage.
  - Stage 7 consolidates test evidence generated before cleanup; evidence generated during stage 8 cleanup is persisted progressively, and the completeness of the overall evidence bundle is recorded in stage 9 (see [`ARCHITECTURE.md`](ARCHITECTURE.md), Section 4.2).
  - Evidence is distinguished by availability state — *durably persisted on the host*, *collected but not yet transferred*, *inaccessible*, and *lost on reboot* — and only durably persisted evidence is treated as preserved (see [`TERMINOLOGY.md`](TERMINOLOGY.md)).
  - Once an intermediate artefact is durably persisted on the host, target-side copies in `RAM:` may be eligible for early purging if memory headroom requires it.
  - Target safety takes precedence over evidence preservation: where retaining untransferred evidence would compromise target safety, testing halts and operator direction is sought, and any resulting evidence loss is recorded explicitly.

### DP-11: Physical Operator Intervention as Initial Recovery Mechanism

- **Status:** Agreed
- **Statement:** Physical operator intervention is the initial recovery mechanism.
- **Rationale:** Physical hardware crashes, hard hangs, and unrecoverable dirty states cannot be reliably cleared from software alone on the affected target. Accepting physical operator intervention initially keeps early architecture simple, honest, and safe.
- **Implications:**
  - The host runner must detect unrecoverable or unknown states (connectivity loss, unresponsive target, failed or withheld cleanup) and halt cleanly with actionable context for the operator rather than retrying blindly.
  - Target taint is cleared only through **recovery verification**, which is distinct from normal test admission and requires explicit operator confirmation; a tainted target is not returned to service by attempting to admit a test against it.
  - Physical operator intervention does not necessarily require a reboot (for example, dismissing a system requester may suffice). Where recovery does not involve a restart, `RAM:` has not been cleared, so recovery verification must explicitly establish the state of the test workspace and any residual test-generated state.
  - Where recovery involves a reboot, operator recovery procedures must explicitly model the progression through post-reboot verification — distinguishing *target restarted*, *volatile test workspace cleared*, *target reachable*, *target operational*, *target baseline verified*, and *target eligible for subsequent testing* — rather than assuming a reboot alone restores a verified operational baseline (see [`ARCHITECTURE.md`](ARCHITECTURE.md), Section 6.4).
- **Unresolved considerations:** The exact recovery verification checks, and when non-reboot recovery is acceptable versus when a reboot should be required, remain to be determined.

### DP-12: Deferral of Remote Power Control, Video Capture, and Unattended Recovery

- **Status:** Agreed
- **Statement:** Remote power control, independent video capture, and unattended recovery are deferred features.
- **Rationale:** These capabilities require additional hardware, external integration, and operational complexity that would delay establishing the core testing methodology and validation workflow.
- **Implications:**
  - The initial architecture must not require external capture hardware or switched power distribution to operate.
  - Conceptual interfaces (such as observation channels and recovery hooks) should avoid design choices that would preclude adding these capabilities later.

### DP-13: Sequential Test Execution as Initial Default

- **Status:** **Proposed** (initial default, subject to confirmation)
- **Statement:** Sequential test execution is the proposed initial default.
- **Rationale:** Running one test at a time eliminates cross-test interference on shared target resources (memory, `RAM:`, Workbench state, ARexx ports, focus/input), simplifies failure attribution, and aligns with physical operator recovery.
- **Implications:**
  - Test suites execute tests one after another, requiring successful cleanup verification (or successful recovery verification) before the next test begins.
  - Sequential *test orchestration* does not prevent an *individual test* from internally exercising concurrent or multitasking OS behaviour where that is the subject under test.
- **Unresolved considerations:** Confirm whether any early use cases require concurrent test orchestration, and define exact rules for halting versus skipping remaining queued tests after a dirty failure.

### DP-14: Separation of OS Failures from Infrastructure and Communications Failures

- **Status:** Agreed
- **Statement:** Test outcomes must distinguish operating system failures from testing infrastructure and communications failures.
- **Rationale:** Conflating a broken network link, MCP timeout, host-side defect, or unmet prerequisite with an ApolloOS or application bug undermines trust in regression results and wastes diagnostic effort.
- **Implications:**
  - The outcome classification model must maintain distinct categories for subject-under-test failures versus infrastructure, transport, environment, and safety-gate failures.
  - The functional assertion verdict, the execution/infrastructure outcome, and the cleanup/target disposition must be recorded independently, so that (for example) a functional pass does not conceal a failed cleanup (see [`ARCHITECTURE.md`](ARCHITECTURE.md), Section 5). The final status-code schema and suite aggregation policy remain unresolved.
  - Where a target crash causes loss of communications, the framework must handle the ambiguity honestly (for example, marking the outcome as communications-loss / suspected target crash pending operator confirmation, rather than silently reporting a clean pass or an unverified assertion failure).
