# Project Roadmap

This roadmap outlines the phased progression of ATestFramework from foundational design through capability discovery, specification design, initial ApolloOS validation, and subsequent multi-target expansion.

> **Status note:** Phase 1 foundational design is **complete**. Phase 2 **Stage 1** is **complete** with limitations ([`discovery/README.md`](discovery/README.md)). Host-only Increments 1–4 are **accepted and merged**. Physical Stage 2 has completed Observed `amiga_baseline`, Observed non-recursive `amiga_list` on `RAM:` (PR #19), and Observed defaults-only `amiga_screen_text` (PR #20; [`discovery/stage2-screen-text-closeout.md`](discovery/stage2-screen-text-closeout.md)). Bounded Stage 2 review: [`discovery/stage2-discovery-review.md`](discovery/stage2-discovery-review.md). Phase 3 simulated, isolated, and physical-formal `observe_directory_listing` on `LifecycleRunner` are **accepted** (PR #21 / PR #23 / PR #25). First physical formal smoke **executed and closed out** ([`discovery/phase3-physical-formal-observation-closeout.md`](discovery/phase3-physical-formal-observation-closeout.md)): lifecycle success + Observed enumeration; **not** inventory correctness; **not** verified operational baseline. Next: behavioural-test assessment ([`discovery/phase3-first-apolloos-behavioural-test-assessment.md`](discovery/phase3-first-apolloos-behavioural-test-assessment.md)). Area C remains **parked**. Verified operational baseline is **not** claimed.

---

## Phase Overview

| Phase | Name | Status | Primary Focus |
| --- | --- | --- | --- |
| **Phase 1** | Foundational Design | **Complete** | Charter, design principles (`DP-01`–`DP-15`), conceptual architecture, terminology, roadmap, capability discovery methodology, and accepted ADRs (`ADR-0001`–`ADR-0009`) |
| **Phase 2** | Discovery, Capability Audit & Specification Design | **In progress (Observed baseline + RAM: list + screen_text; tasks/loaded deferred)** | Three independent Observed discovery trees retained; Stage 2 inventory not fully verified; no verified operational baseline |
| **Phase 3** | Technology Selection & Vertical-Slice Prototype | **Partially underway** | Stack + simulated runner accepted ([`ADR-0010`](adr/0010-initial-implementation-technology-stack.md)); formal `observe_directory_listing` on `LifecycleRunner` **accepted** for simulated (PR #21), isolated FakeAmiga (PR #23), and first physical formal smoke (PR #25 + close-out); first substantive ApolloOS behavioural (AmigaDOS `rc`/output) test **assessed for review**; physical EXEC vertical slice still gated (Area C / `T:` / hardening) |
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

## Phase 2: Discovery, Capability Audit, and Specification Design (In Progress)

> **Boundary:** Methodology is **agreed** ([`CAPABILITY-DISCOVERY.md`](CAPABILITY-DISCOVERY.md), [`ADR-0009`](adr/0009-capability-classification-and-staged-discovery.md)). **Stage 1 is complete** (documentation + isolated installed-runtime metadata). Progression into Stage 2 MCP target calls, Stages 3–4, and physical Observed claims requires explicit operator authorisation. AmiGent Area C must not gate host-only preparation.

**Progress so far:**
- Stage 1 passive inspection and sibling-runtime Exposed verification (`amigent==1.4.0` six-tool surface) — complete with limitations ([`discovery/README.md`](discovery/README.md)).
- Testing-compatible capability requirements (Areas A–C) — recorded ([`discovery/amigent-capability-requirements.md`](discovery/amigent-capability-requirements.md)).
- AmiGent Areas A/B host-development delivery + Area C parked — integration record ([`discovery/amigent-capability-integration.md`](discovery/amigent-capability-integration.md)).
- Operator-assisted Stage 2 procedure — proposed ([`discovery/stage-2-operator-assisted-procedure.md`](discovery/stage-2-operator-assisted-procedure.md)).
- First host-only simulated-adapter increment — **accepted and merged** (PR #7) ([`discovery/host-only-implementation-increment.md`](discovery/host-only-implementation-increment.md)).
- Initial implementation technology stack — ratified ([`ADR-0010`](adr/0010-initial-implementation-technology-stack.md)); automated host CI introduced; deferred hardening recorded ([`discovery/deferred-host-hardening.md`](discovery/deferred-host-hardening.md)).
- Restricted AmiGent adapter (host-only Increment 2) — optional offline simulated adapter; **accepted** ([`discovery/restricted-amigent-adapter.md`](discovery/restricted-amigent-adapter.md)).
- Isolated AmiGent Areas A/B candidate runtime verification — host-local FakeAmiga only ([`discovery/isolated-amigent-runtime-verification.md`](discovery/isolated-amigent-runtime-verification.md)). Does **not** commence physical Stage 2 or install a live framework transport.
- Restricted MCP response handling + stdio transport (host-only Increment 3) — Gate 1 offline fixtures + Gate 2 deterministic subprocess ([`discovery/restricted-stdio-integration.md`](discovery/restricted-stdio-integration.md)).
- Isolated actual AmiGent integration (host-only Increment 4) — **accepted** (PR #12); verified `unshare -Urmn` boundary; sealed actual-provider admission; framework→stdio→AmiGent→FakeAmiga e2e ([`discovery/isolated-amigent-integration.md`](discovery/isolated-amigent-integration.md)). Not physical Stage 2.
- Physical Stage 2 preparation — merged (PR #13). Restricted admission — merged (PR #14). ADR-0011 amended for autonomous bootstrap discovery (PR #17). Observed baseline mapping fix (PR #18).
- **First physical discovery milestone (2026-12-04):** authorised bootstrap `amiga_baseline` over TLS to `apollo-v4-sa-phys-1`; raw protocol-5 telemetry obtained; host mapping defect corrected offline; hold reconciled. **Not** a verified operational baseline. Operational figures remain local.
- **Second physical discovery milestone (2026-12-04):** authorised single-op `amiga_list(path="RAM:", recursive=False)` under `readonly_discovery`; Observed listing; authorisation consumed; target disposition CLEAN; evidence retained locally. Close-out: [`discovery/stage2-ram-list-closeout.md`](discovery/stage2-ram-list-closeout.md). Still **not** a verified operational baseline; does not establish `T:` / write usability / EXEC readiness.
- **Third physical discovery milestone (2026-12-04):** authorised defaults-only `amiga_screen_text` under `readonly_discovery`; Observed hooked-text capture; authorisation consumed; CLEAN; screen bodies local-only. Close-out: [`discovery/stage2-screen-text-closeout.md`](discovery/stage2-screen-text-closeout.md). Bounded review: [`discovery/stage2-discovery-review.md`](discovery/stage2-discovery-review.md). Still **not** a verified operational baseline.

**Goals (remaining):**
- **Deferred Stage 2 tools:** `amiga_tasks` / `amiga_loaded` remain deferred pending protocol-5 extension evidence — do not re-run baseline/list/screen_text merely to refresh evidence.
- **Staged discovery Stages 2–4:** Stage 2 partially complete for three read-only ops; Stage 3 remains blocked on Area C hard bounds and live `T:` policy.
- **Phase 3 host increments (accepted):** simulated + isolated + physical-formal `observe_directory_listing` in `LifecycleRunner` — [`discovery/phase3-simulated-observation-acceptance.md`](discovery/phase3-simulated-observation-acceptance.md), [`discovery/phase3-isolated-observation-acceptance.md`](discovery/phase3-isolated-observation-acceptance.md), [`discovery/phase3-physical-formal-observation-acceptance.md`](discovery/phase3-physical-formal-observation-acceptance.md); examples `observe_directory_listing_pass.json` / `observe_directory_listing_ram_pass.json` / `observe_directory_listing_physical_ram_smoke.json`. First physical formal smoke **closed out** — [`discovery/phase3-physical-formal-observation-closeout.md`](discovery/phase3-physical-formal-observation-closeout.md). Next assessment (review): [`discovery/phase3-first-apolloos-behavioural-test-assessment.md`](discovery/phase3-first-apolloos-behavioural-test-assessment.md).
- **ApolloOS Baseline Documentation:** Physical hardware, memory, OS version, Workbench baseline, clean-state checks (operator-assisted and/or Observed).
- **Implicit Persistent-Write Audit:** Classify installed applications / Prefs / utilities for non-persistent testing.
- **Capability Abstraction Contract:** Host–target interface behind an adapter boundary ([`ADR-0001`](adr/0001-amigent-independence-and-mcp-abstraction.md)).
- **Safety & Resource Model / Orchestration / Outcome & Evidence / Test Spec Model / Operator Workflows:** Continue on the existing simulated runner path; physical vertical slice remains gated.

**Exit Criteria:**
- Completed staged discovery reviews and verified conceptual capability inventory entries for AmiGent on ApolloOS across applicable environments (where Stage progression is authorised).
- Approved ADRs for capability contract, outcome taxonomy, safety thresholds, queue/retry specification details, and exploratory-session alignment.
- Honest admission posture: EXEC / Area C incomplete remains blocked until resolved; Areas A/B used only after Exposed re-verification of the chosen runtime.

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
