# Project Roadmap

This roadmap outlines the phased progression of ATestFramework from foundational design through capability discovery, specification design, initial ApolloOS validation, and subsequent multi-target expansion.

> **Status note:** Phase 1 foundational design — including sequential test orchestration rules ([`ADR-0007`](adr/0007-sequential-test-execution-default.md)) and the agreed Phase 2 capability discovery methodology ([`CAPABILITY-DISCOVERY.md`](CAPABILITY-DISCOVERY.md), [`ADR-0009`](adr/0009-capability-classification-and-staged-discovery.md)) — is **complete**. Actual Phase 2 capability interrogation has **not** yet commenced. The remaining Phase 2 specification deliverables, Phases 3 through 5, and the deferred backlog remain **proposed** and subject to review following Phase 2 capability discovery.

---

## Phase Overview

| Phase | Name | Status | Primary Focus |
| --- | --- | --- | --- |
| **Phase 1** | Foundational Design | **Complete** | Charter, design principles (`DP-01`–`DP-15`), conceptual architecture, terminology, roadmap, capability discovery methodology, and accepted ADRs (`ADR-0001`–`ADR-0009`) |
| **Phase 2** | Discovery, Capability Audit & Specification Design | **Next (Methodology Agreed; Interrogation Not Yet Commenced)** | Execute four-stage capability discovery on ApolloOS and AmiGent/MCP; define capability contract, outcome taxonomy, safety budgets, orchestration details, and format-agnostic test model |
| **Phase 3** | Technology Selection & Vertical-Slice Prototype | Proposed | Select implementation stack and test-definition format (via ADRs); build minimal host runner and validate full lifecycle on ApolloOS |
| **Phase 4** | ApolloOS Core Suite & Workflow Stabilisation | Proposed | Expand tests across CLI, Workbench, applications, and cross-cutting services; support human, model-assisted, automated, and exploratory modes |
| **Phase 5** | Multi-Target Expansion (AmigaOS & Beyond) | Proposed | Add AmigaOS target profile and capability mapping; generalise platform assumptions; evaluate additional compatible environments |
| **Deferred** | Advanced Automation & Persistent-State Testing | Deferred (Unscheduled) | Remote power control, independent video capture, unattended recovery, controlled persistent-storage testing, non-MCP adapters, concurrent/parallel orchestration |

---

## Phase 1: Foundational Design (Complete)

**Completed Goals:**
- Establish shared mission, scope, and boundaries ([`CHARTER.md`](CHARTER.md)).
- Catalogue the founding design principles (`DP-01`–`DP-15`) and clearly distinguish agreed requirements from proposals ([`DESIGN-PRINCIPLES.md`](DESIGN-PRINCIPLES.md)).
- Define the technology-agnostic conceptual architecture, 9-stage common test lifecycle, and sequential per-target queue orchestration model ([`ARCHITECTURE.md`](ARCHITECTURE.md), [`ADR-0006`](adr/0006-common-test-lifecycle.md), [`ADR-0007`](adr/0007-sequential-test-execution-default.md)).
- Establish shared terminology, explicitly separating *CLI without Workbench running* from *booting without `Startup-Sequence`* and confirming *Workbench* as the target desktop ([`TERMINOLOGY.md`](TERMINOLOGY.md)).
- Establish an ADR convention and ratify founding architectural decisions (`ADR-0001`–`ADR-0009`, [`docs/adr/README.md`](adr/README.md)).
- Establish the four-stage capability discovery methodology, three independent capability classifications, environment-specific verification rules, and thirteen-field conceptual capability inventory governing Phase 2 ([`CAPABILITY-DISCOVERY.md`](CAPABILITY-DISCOVERY.md), [`ADR-0009`](adr/0009-capability-classification-and-staged-discovery.md)).

**Exit Criteria (Satisfied):**
- Operator review and acceptance of Phase 1 foundational documentation and founding ADRs.
- Ratification of sequential test execution and queue management rules ([`ADR-0007`](adr/0007-sequential-test-execution-default.md)).
- Agreement on the staged Phase 2 capability discovery methodology ([`ADR-0009`](adr/0009-capability-classification-and-staged-discovery.md), [`CAPABILITY-DISCOVERY.md`](CAPABILITY-DISCOVERY.md)).

---

## Phase 2: Discovery, Capability Audit, and Specification Design (Next — Methodology Agreed; Remaining Deliverables Proposed)

> **Entry boundary:** The capability discovery methodology governing this phase is **agreed** ([`CAPABILITY-DISCOVERY.md`](CAPABILITY-DISCOVERY.md), [`ADR-0009`](adr/0009-capability-classification-and-staged-discovery.md)), but actual AmiGent/MCP capability interrogation and physical target interaction have **not** yet commenced. Progression into Stages 2, 3, and 4 requires prior stage review and explicit operator authorisation.

**Goals:**
- **Staged AmiGent & MCP Capability Discovery:** Execute the agreed four-stage progression (Stage 1 Passive inspection, Stage 2 Read-only target interrogation, Stage 3 Controlled volatile operations in `RAM:`, Stage 4 Graphical and application interaction), recording capabilities independently as **documented**, **exposed**, and **observed** per target environment (*CLI without Workbench running*, *Workbench*, and installed applications) in the conceptual capability inventory without assuming undocumented features.
- **ApolloOS Baseline Documentation:** Record the reference physical ApolloOS hardware, memory configuration, OS version, Workbench baseline, and clean-state verification checks.
- **Implicit Persistent-Write Audit:** Catalogue candidate installed applications, Preferences programs, and system utilities, classifying each as volatile-safe, constrainable, or excluded for initial non-persistent testing (with unclassified items treated as excluded in every operating mode), and define how classification is checked before exploratory and one-off operations.
- **Capability Abstraction Contract:** Define the host–target capability interface from verified discovery findings so AmiGent/MCP sits cleanly behind an adapter boundary.
- **Safety & Resource Model:** Define memory measurement procedures, OS memory reserve thresholds, runtime resource protection mechanisms and breach responses, `RAM:` workspace conventions, cleanup safety criteria, and cleanup verification criteria.
- **Orchestration & Queue Specification:** Resolve concrete queue persistence, concrete retry policies, optional fail-fast behaviour, and aggregate suite status semantics building on [`ADR-0007`](adr/0007-sequential-test-execution-default.md).
- **Outcome Taxonomy & Evidence Model:** Formalise outcome classifications across the three independent result dimensions (separating OS vs infrastructure/communications failures), concrete capability and test status codes, suite aggregation policy, target taint semantics, evidence availability states, and progressive host-side evidence bundle structure.
- **Test Specification Conceptual Model:** Define the model- and harness-independent fields and lifecycle hooks required in a test specification (prior to choosing a concrete serialisation format).
- **Operator Workflows:** Document standard operating procedures for manual verification steps, exploratory sessions, queue suspension/resumption, and recovery verification after crashes or tainted states (including recovery with and without reboot).

**Exit Criteria:**
- Completed staged discovery reviews and verified conceptual capability inventory entries for AmiGent on ApolloOS across applicable environments.
- Approved ADRs for capability contract, outcome taxonomy, safety thresholds, queue/retry specification details, and exploratory-session alignment.

---

## Phase 3: Technology Selection and Vertical-Slice Prototype (Proposed)

**Goals:**
- Evaluate and select host programming language(s), test-definition format, evidence persistence layout, and any required libraries (each captured in ADRs).
- Implement a minimal host-side runner and AmiGent/MCP adapter exercising all 9 stages of the common test lifecycle, progressive evidence persistence, safety gating, and taint handling.
- Execute a small, controlled vertical slice of representative tests on physical ApolloOS hardware:
  - One CLI-without-Workbench test (AmigaDOS command/script in `RAM:`).
  - One native Amiga test executable staged and run from `RAM:`.
  - One Workbench graphical interaction test (subject to verified MCP capability).
  - One installed application or ARexx test (confirmed non-persistent).
  - One manually verified test and one controlled failure/cleanup-verification/recovery dry run.

**Exit Criteria:**
- Reproducible end-to-end execution of the vertical slice with complete host-persisted evidence and verified separation of OS vs infrastructure outcomes.

---

## Phase 4: ApolloOS Core Suite and Workflow Stabilisation (Proposed)

**Goals:**
- Expand test specifications across all three primary environments and cross-cutting OS services (functional, integration, stability, and regression coverage).
- Validate all operating modes: human-operated, model-assisted, model-independent automated, and exploratory testing (particularly supporting application developers).
- Refine memory budgeting, cleanup verification, and operator recovery ergonomics based on real physical-hardware run history.

**Exit Criteria:**
- Stable, repeatable ApolloOS regression suite with documented operator procedures and low false-positive infrastructure noise.

---

## Phase 5: Multi-Target Support — AmigaOS and Compatibility Expansion (Proposed)

**Goals:**
- Define the initial AmigaOS target profile (specific release(s) and hardware/environment scope to be confirmed).
- Audit capability parity and differences between ApolloOS and AmigaOS.
- Generalise any ApolloOS-specific assumptions discovered during Phases 3–4.
- Introduce compatibility test specifications executable across both ApolloOS and AmigaOS.
- Evaluate potential future compatible environments.

---

## Deferred Capabilities (Unscheduled)

The following capabilities are explicitly deferred by design principle ([`DP-12`](DESIGN-PRINCIPLES.md#dp-12-deferral-of-remote-power-control-video-capture-and-unattended-recovery), [`ADR-0005`](adr/0005-physical-recovery-and-deferred-automation.md)) and will only be scheduled once the core methodology is proven:

- **Remote power control** (switched PDU / hardware reset automation).
- **Independent video capture** (out-of-band hardware frame grabber for crash screens, early boot, and pre-agent observation).
- **Unattended target recovery** (automated reboot, environment restoration, and post-crash triage).
- **Controlled persistent-filesystem and boot-configuration testing** (requiring verified backup/restore or sacrificial test media).
- **Alternative non-MCP target adapters** (for targets or environments where MCP/AmiGent is unavailable or unsuitable).
- **Concurrent single-target and parallel multi-target orchestration:** Concurrent execution of multiple independent tests on a single target remains deferred; future parallel execution across independent target systems is conceptually compatible with per-target sequential execution ([`ADR-0007`](adr/0007-sequential-test-execution-default.md)) and deferred until multiple targets are actively managed.
