# Project Roadmap

This roadmap outlines the phased progression of ATestFramework from foundational design
through capability discovery, ApolloOS validation, and reusable multi-target support.

> **Status note (2026-12-06):** Phase 1 complete. Host simulated runner accepted
> ([`ADR-0010`](adr/0010-initial-implementation-technology-stack.md)). Physical Stage 2 and
> Phase 3 ApolloOS behavioural work produced an accepted **138-case native catalogue**
> baseline plus retained defect reports. **Further ApolloOS catalogue expansion is
> suspended.** Developer-preview `0.1.0rc1` is published and preserved. The
> **offline application-lifecycle foundation** is **accepted**
> ([`ADR-0013`](adr/0013-application-lifecycle-acceptance-contract.md),
> [`discovery/lifecycle-offline-foundation-acceptance.md`](discovery/lifecycle-offline-foundation-acceptance.md)).
> Genuine disposable lifecycle observation is **accepted**
> ([`discovery/genuine-disposable-lifecycle-observation-acceptance.md`](discovery/genuine-disposable-lifecycle-observation-acceptance.md);
> PR #35). Next authorised objective: **ApolloExplorer disposable lifecycle
> adoption**
> ([`discovery/apolloexplorer-disposable-lifecycle-adoption-objective.md`](discovery/apolloexplorer-disposable-lifecycle-adoption-objective.md))
> — disposable WinUAE only; no physical ApolloOS contact. Area C / general
> physical EXEC remains gated. Verified operational baseline for the physical
> target is **not** claimed solely from catalogue PASS counts.

---

## Phase Overview

| Phase | Name | Status | Primary Focus |
| --- | --- | --- | --- |
| **Phase 1** | Foundational Design | **Complete** | Charter, `DP-01`–`DP-15`, architecture, terminology, ADRs `0001`–`0009` |
| **Phase 2** | Discovery, Capability Audit & Specification Design | **In progress** | Observed discovery trees retained; inventory not fully verified; no verified operational baseline |
| **Phase 3** | Technology Selection & Vertical-Slice Prototype | **Partially complete** | Stack + simulated runner; formal observation; ApolloOS behavioural/native catalogue **baseline accepted (138)**; catalogue expansion **suspended** |
| **Phase 3b** | Framework Reusability & Portable Suites | **Accepted** | Consumer workflow milestone accepted; real-target portability follow-on delivered |
| **Phase 3c** | Real-target portability | **Accepted / live consumer closed** | Installed-package consumer CLI; live disposable WinUAE + physical ApolloOS; confined native app; secure key refs |
| **Preview** | Developer-preview RC `0.1.0rc1` | **Published / preserved** | Release-readiness notes ([`releases/0.1.0rc1-developer-preview.md`](releases/0.1.0rc1-developer-preview.md)); tag unmoved |
| **Lifecycle** | Offline application-lifecycle foundation | **Accepted** | ADR-0013 offline contract + reference evidence chain (PR #33); non-fictional genuine-target path still disabled |
| **Lifecycle next** | Genuine disposable-target lifecycle observation | **Accepted / closed** | `ba06198e` (Δ=0); PR #35 `991766d`; admission hold at close-out |
| **Lifecycle AE** | ApolloExplorer disposable lifecycle adoption | **Authorised / in progress** | Recovery before re-admission; AE consumer owns AE logic |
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

## Phase 3b: Framework Reusability and Portable Suites (Practical Increment Delivered)

**Delivered (demonstrated, not documentation-only):**

1. CLI suite execution + adapter selection (`atest run` / `suite` / `list-adapters`).
2. Registered extension interfaces for custom ops/assertions with safety enforcement.
3. Out-of-tree installed-package consumer workflow
   ([`tools/bootstrap_out_of_tree_consumer.py`](../tools/bootstrap_out_of_tree_consumer.py)).
4. Portable observation definitions against `simulated` and `isolated_observation`.
5. Target configuration separated from test definitions.
6. User guide: [`user/installation-and-suites.md`](user/installation-and-suites.md).
7. Close-out: [`discovery/phase3-framework-reusability-closeout.md`](discovery/phase3-framework-reusability-closeout.md).

**Accepted:** Phase 3b consumer workflow milestone.

### Phase 3c follow-on (delivered)

1. `register_adapter` so integrations need not edit the core factory.
2. Same portable defs against physical ApolloOS (confined Echo) and disposable
   AmigaOS observation via CLI + target-config.
3. Suite summary labels / complete accounting / exit codes agree.
4. Extensions documented as trusted executable code (not sandboxed).
5. Independent application-oriented suite (`examples/suites/app_oriented/`).
6. Close-out: [`discovery/phase3-real-target-portability-closeout.md`](discovery/phase3-real-target-portability-closeout.md).

**Live consumer close-out:**
[`discovery/phase3-live-consumer-portability-closeout.md`](discovery/phase3-live-consumer-portability-closeout.md)
(`tools/bootstrap_live_consumer_portability.py`).

**Still deferred:** AmigaOS catalogue campaign; unrestricted EXEC; ApolloOS
catalogue expansion (suspended).

---

## Lifecycle foundation (Accepted offline; genuine target next)

**Accepted (offline):**

- Capability `lifecycle.application` and sealed objective authorisation.
- Retained artefact digests; runner ownership ledger; authorised cleanup only.
- Post-cleanup durable final verification.
- Offline reference chain and negatives
  ([`discovery/lifecycle-offline-foundation-acceptance.md`](discovery/lifecycle-offline-foundation-acceptance.md)).

**Accepted / closed (`GENUINE_DISPOSABLE_LIFECYCLE_OBSERVATION`, PR #35):**

- Observation-mechanism run `ba06198e` **accepted** (reclaim Δ **0**).
- Historic TAINTED `e0186352` preserved; admission hold retained at close-out
  pending verified recovery under the successor objective.
- Shell task-termination is capability-aware (disposable opts in; confined
  physical routes remain window-only).

**Next (authorised):**

- `APOLLOEXPLORER_DISPOSABLE_LIFECYCLE_ADOPTION` —
  [`discovery/apolloexplorer-disposable-lifecycle-adoption-objective.md`](discovery/apolloexplorer-disposable-lifecycle-adoption-objective.md).
- Verified disposable recovery before re-admission; SystemTags async
  handle-ownership correction in the consumer; AE lifecycle integration with
  accepted framework mechanisms; preserve `b70adab4` rejected-run evidence.
- AE-specific logic stays in ApolloExplorer. No physical ApolloOS contact.
- Final merges remain reserved for explicit operator authorisation.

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
