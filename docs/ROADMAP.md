# Project Roadmap

This roadmap outlines the phased progression of ATestFramework from foundational design through capability discovery, specification design, initial ApolloOS validation, and subsequent multi-target expansion.

> **Status note:** Phase 1 represents the current agreed foundational activity. Phases 2 through 5 and the deferred backlog are **proposed** and remain subject to review following Phase 1 completion and Phase 2 capability discovery.

---

## Phase Overview

| Phase | Name | Status | Primary Focus |
| --- | --- | --- | --- |
| **Phase 1** | Foundational Design | **In Progress (Current)** | Charter, design principles, conceptual architecture, terminology, roadmap, ADR convention and founding ADRs |
| **Phase 2** | Discovery, Capability Audit & Specification Design | Proposed | Audit ApolloOS and AmiGent/MCP capabilities; define capability contract, outcome taxonomy, safety budgets, and format-agnostic test model |
| **Phase 3** | Technology Selection & Vertical-Slice Prototype | Proposed | Select implementation stack and test-definition format (via ADRs); build minimal host runner and validate full lifecycle on ApolloOS |
| **Phase 4** | ApolloOS Core Suite & Workflow Stabilisation | Proposed | Expand tests across CLI, Workbench, applications, and cross-cutting services; support human, model-assisted, automated, and exploratory modes |
| **Phase 5** | Multi-Target Expansion (AmigaOS & Beyond) | Proposed | Add AmigaOS target profile and capability mapping; generalise platform assumptions; evaluate additional compatible environments |
| **Deferred** | Advanced Automation & Persistent-State Testing | Deferred (Unscheduled) | Remote power control, independent video capture, unattended recovery, controlled persistent-storage testing, non-MCP adapters |

---

## Phase 1: Foundational Design (Current)

**Goals:**
- Establish shared mission, scope, and boundaries ([`CHARTER.md`](CHARTER.md)).
- Catalogue the 14 founding design principles and clearly distinguish agreed requirements from proposals ([`DESIGN-PRINCIPLES.md`](DESIGN-PRINCIPLES.md)).
- Define the technology-agnostic conceptual architecture and 9-stage common test lifecycle ([`ARCHITECTURE.md`](ARCHITECTURE.md)).
- Establish shared terminology, explicitly separating *CLI without Workbench running* from *booting without `Startup-Sequence`* and confirming *Workbench* as the target desktop ([`TERMINOLOGY.md`](TERMINOLOGY.md)).
- Establish an ADR convention and record founding architectural decisions ([`docs/adr/README.md`](adr/README.md)).

**Exit Criteria:**
- Stakeholder review and approval of all Phase 1 documentation and founding ADRs.
- Confirmation or refinement of proposed items (notably sequential execution default in [`ADR-0007`](adr/0007-sequential-test-execution-default.md)).
- Agreement on Phase 2 discovery priorities.

---

## Phase 2: Discovery, Capability Audit, and Specification Design (Proposed)

**Goals:**
- **AmiGent & MCP Capability Audit:** Document verified AmiGent MCP capabilities, limitations, error semantics, latency/timeout characteristics, and behaviour in both *CLI without Workbench running* and *Workbench* environments (without assuming undocumented features).
- **ApolloOS Baseline Documentation:** Record the reference physical ApolloOS hardware, memory configuration, OS version, Workbench baseline, and clean-state verification checks.
- **Implicit Persistent-Write Audit:** Catalogue candidate installed applications, Preferences programs, and system utilities, classifying each as volatile-safe, constrainable, or excluded for initial non-persistent testing (with unclassified items treated as excluded in every operating mode), and define how classification is checked before exploratory and one-off operations.
- **Capability Abstraction Contract:** Define the host–target capability interface so AmiGent/MCP sits cleanly behind an adapter boundary.
- **Safety & Resource Model:** Define memory measurement procedures, OS memory reserve thresholds, runtime resource protection mechanisms and breach responses, `RAM:` workspace conventions, cleanup safety criteria, and cleanup verification criteria.
- **Outcome Taxonomy & Evidence Model:** Formalise outcome classifications across the three independent result dimensions (separating OS vs infrastructure/communications failures), status codes and suite aggregation policy, target taint semantics, evidence availability states, and progressive host-side evidence bundle structure.
- **Test Specification Conceptual Model:** Define the model- and harness-independent fields and lifecycle hooks required in a test specification (prior to choosing a concrete serialisation format).
- **Operator Workflows:** Document standard operating procedures for manual verification steps, exploratory sessions, and recovery verification after crashes or tainted states (including recovery with and without reboot).

**Exit Criteria:**
- Verified capability matrix for AmiGent on ApolloOS.
- Approved ADRs for capability contract, outcome taxonomy, safety thresholds, and exploratory-session alignment.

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
- **Concurrent / non-sequential test orchestration**, if safe multi-target or isolated-execution use cases emerge.
