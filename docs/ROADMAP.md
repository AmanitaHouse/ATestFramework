# Project Roadmap

This roadmap outlines the phased progression of ATestFramework from foundational design
through capability discovery, ApolloOS validation, and reusable multi-target support.

> **Status note (2026-12-05):** Phase 1 complete. Host simulated runner accepted
> ([`ADR-0010`](adr/0010-initial-implementation-technology-stack.md)). Physical Stage 2 and
> Phase 3 ApolloOS behavioural work produced an accepted **138-case native catalogue**
> baseline plus retained defect reports. **Further ApolloOS catalogue expansion is
> suspended.** Near-term focus is **framework reusability** for Amiga-compatible OS and
> applications ([`discovery/phase3-framework-reusability-assessment.md`](discovery/phase3-framework-reusability-assessment.md)).
> Area C / general physical EXEC remains gated where previously parked. Verified operational
> baseline for the physical target is **not** claimed solely from catalogue PASS counts.

---

## Phase Overview

| Phase | Name | Status | Primary Focus |
| --- | --- | --- | --- |
| **Phase 1** | Foundational Design | **Complete** | Charter, `DP-01`–`DP-15`, architecture, terminology, ADRs `0001`–`0009` |
| **Phase 2** | Discovery, Capability Audit & Specification Design | **In progress** | Observed discovery trees retained; inventory not fully verified; no verified operational baseline |
| **Phase 3** | Technology Selection & Vertical-Slice Prototype | **Partially complete** | Stack + simulated runner; formal observation; ApolloOS behavioural/native catalogue **baseline accepted (138)**; catalogue expansion **suspended** |
| **Phase 3b** | Framework Reusability & Portable Suites | **Current priority** | Public suite workflow; adapter-selectable CLI; extensibility policy; docs that match reality |
| **Phase 4** | ApolloOS Core Suite & Workflow Stabilisation | **Paused** | Resume only when reusability gaps that block multi-consumer use are addressed; preserve existing catalogue/defects |
| **Phase 5** | Multi-Target Expansion (AmigaOS & Beyond) | Proposed | AmigaOS target profile; generalise ApolloOS-specific assumptions |
| **Deferred** | Advanced Automation & Persistent-State Testing | Deferred | Remote power, video capture, unattended recovery, non-MCP adapters, concurrent/parallel orchestration |

---

## Phase 1: Foundational Design (Complete)

Unchanged exit criteria — see prior acceptance of Charter, Design Principles, Architecture,
Terminology, ADRs `0001`–`0009`, and capability-discovery methodology.

---

## Phase 2: Discovery, Capability Audit, and Specification Design (In Progress)

**Progress retained:** Stage 1 complete with limitations; Areas A/B host increments accepted;
physical Observed baseline / RAM: list / screen_text close-outs retained under
[`discovery/`](discovery/); formal observation path accepted.

**Remaining (not blocking Phase 3b):** deferred Stage 2 tools; Stage 3/Area C; ApolloOS
baseline hardware documentation; implicit persistent-write audit; ratified outcome taxonomy
details.

---

## Phase 3: Technology Selection and Vertical-Slice Prototype (Partially Complete)

**Achieved:**

- Initial stack ratified ([`ADR-0010`](adr/0010-initial-implementation-technology-stack.md)).
- Simulated + isolated + physical-formal `observe_directory_listing` on `LifecycleRunner`.
- AmigaDOS echo / small regression vertical slices (where recorded under `docs/discovery/`).
- ADR-0012 Shell-route ApolloOS native behavioural campaign with **strict catalogue
  accounting** — accepted baseline **138 cases**
  ([`discovery/phase3-apolloos-full-catalogue-accounting.md`](discovery/phase3-apolloos-full-catalogue-accounting.md)).
- Retained defect assets: NewShell reclaim; ScrollRaster.

**Suspended:**

- Further growth of the ApolloOS native case catalogue and related campaign scripts,
  unless required to triage a newly observed defect against the preserved baseline.

**Exit criteria (Phase 3 vertical slice) — partially met:**

- End-to-end simulated lifecycle: **met**.
- Physical ApolloOS behavioural evidence: **met at campaign scale** (baseline accepted).
- Portable multi-consumer suite story: **deferred to Phase 3b** (demonstration started).

---

## Phase 3b: Framework Reusability and Portable Suites (Current Priority)

**Goals:**

1. Keep ApolloOS catalogue and defect reports as **validation assets** (no reopen without
   evidence).
2. Prove that third parties can author/run suites via **public interfaces** without core
   edits per test — reference:
   [`examples/suites/reusable_smoke/`](../examples/suites/reusable_smoke/).
3. Close **demonstrated** gaps from
   [`discovery/phase3-framework-reusability-assessment.md`](discovery/phase3-framework-reusability-assessment.md):
   - CLI adapter selection (today hardcodes simulated).
   - Documented extensibility policy for ops/assertions (whitelist vs registration).
   - Installation and user-facing docs that match the actual tree (README refreshed).
4. Prepare AmigaOS target-profile **sketch** without implementing a second physical campaign yet.

**Exit criteria:**

- Documented suite authoring path exercises lifecycle + queue + three-dimensional results on
  the simulated adapter without ApolloOS modules.
- Explicit backlog items for adapter CLI and extensibility either delivered or captured as
  ADRs/proposals with acceptance criteria.
- README and this roadmap remain consistent with suspended catalogue expansion.

---

## Phase 4: ApolloOS Core Suite and Workflow Stabilisation (Paused)

Previously proposed expansion across CLI / Workbench / applications remains valuable but is
**paused** so reusable framework gaps are not papered over by more ApolloOS-specific cases.

Resume when Phase 3b exit criteria are met or the operator explicitly re-authorises catalogue
work under [`ADR-0012`](adr/0012-objective-level-operator-authorisation.md).

---

## Phase 5: Multi-Target Support — AmigaOS and Compatibility Expansion (Proposed)

**Goals:**

- Define the initial AmigaOS target profile (release/hardware scope TBD).
- Audit capability parity vs ApolloOS.
- Generalise ApolloOS-specific assumptions discovered in Phases 3–3b.
- Introduce compatibility specs executable across both profiles.

---

## Deferred Capabilities (Unscheduled)

Unchanged in intent ([`DP-12`](DESIGN-PRINCIPLES.md#dp-12-deferral-of-remote-power-control-video-capture-and-unattended-recovery),
[`ADR-0005`](adr/0005-physical-recovery-and-deferred-automation.md)):

- Remote power control; independent video capture; unattended recovery.
- Controlled persistent-filesystem / boot-configuration testing.
- Alternative non-MCP target adapters.
- Concurrent single-target and parallel multi-target orchestration.
