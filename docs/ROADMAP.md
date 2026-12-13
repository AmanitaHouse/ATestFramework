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
> PR #35). **ApolloExplorer disposable lifecycle adoption** is **closed**
> as successful independent framework adoption and genuine defect detection
> ([`discovery/apolloexplorer-disposable-lifecycle-adoption-acceptance.md`](discovery/apolloexplorer-disposable-lifecycle-adoption-acceptance.md);
> framework PR #36 `36c762a`, consumer PR #2 `d6b8583`). The accepted outcome
> is the detected `209,728`-byte `ApolloExplorerSrv` reclaim failure on the
> disposable AmigaOS 3.1 target (run `289d6efd-47ce-4180-87c8-0d5f14abb998`). The
> disposable target remains **TAINTED**, and no successor lifecycle objective is yet
> authorised. **Developer usability and distribution readiness** makes the existing
> capabilities usable by independent Amiga developers: verified wheel and sdist,
> non-editable consumer installs on Windows and Linux in Host CI, and consumer
> documentation in [`user/`](user/README.md)
> ([`discovery/developer-usability-distribution-readiness-acceptance.md`](discovery/developer-usability-distribution-readiness-acceptance.md);
> PR #38 `f4814ec`, closed). **Developer preview `0.1.0rc2`** is **published**
> ([release](https://github.com/AmanitaHouse/ATestFramework/releases/tag/v0.1.0rc2),
> tag `v0.1.0rc2` → `468cf49`). A later documentation correction on `main`
> (`0fe4c7c`) attributes ApolloExplorer run `289d6efd` to framework `efae401`;
> the tag and the release assets are unchanged. **Phase 5** now includes both
> the offline `0.1.0rc2` reference-consumer increment and **verified
> independent disposable target registration and admission**
> ([`ADR-0014`](adr/0014-independent-disposable-target-registration-and-admission.md),
> [`targets/amigaos31-independent-disposable-provisioning.md`](targets/amigaos31-independent-disposable-provisioning.md),
> [`discovery/independent-disposable-target-admission-acceptance.md`](discovery/independent-disposable-target-admission-acceptance.md)):
> the single-machine `disposable-amigaos-a4000` / `16801` restriction is removed
> behind one host admission authority with durable disposition initialisation,
> fail-closed protected storage and runner-level adapter binding. Five
> independent Commodore AmigaOS 3.1 A4000 targets (`indep-1` to `indep-5`) were
> provisioned and every one is accounted for. On `indep-5` (`fafc3781`, port
> `16806`) bounded `C:Avail` returned `0` and satisfied the independent oracle
> with all 9 durable artefacts verified. Stage 8 then detected `1,480` bytes not
> reclaimed against the unchanged 64-byte clamp, with no cause assigned; it
> tainted the target and refused the follow-up run before contact. The
> evidence-derived verdict is `DEFECT_DETECTION_DEMONSTRATED`, **not** a
> functional application PASS, and every other target's run is `REJECTED`.
> `disposable-amigaos-a4000` remains `TAINTED` and untouched. The bounded
> ADR-0015 AmigaOS 3.1 qualification profile is now implemented and its live
> objective is closed **`REJECTED`**. Offline re-analysis of retained target 2
> evidence confirmed that the live comparison included a temporary 392-byte
> framework workspace; equivalent-state initialisation is exactly Chip `1,040`,
> Fast `320`, total `1,360`. The boundary is corrected on the PR #48 branch,
> but the authentic live verdict remains unchanged and no qualified
> environment or application acceptance was demonstrated
> ([`discovery/qualified-application-lifecycle-acceptance.md`](discovery/qualified-application-lifecycle-acceptance.md)).
> Multi-target compatibility suites and long-running AmigaOS GUI/application
> campaigns remain open Phase 5 work. Area C / general
> physical EXEC remains gated. Verified operational baseline for the physical
> target is **not** claimed solely from catalogue PASS counts.
>
> **Status note (2026-12-08):** Release-readiness assessment merged (Pull Request
> #59, squash `f2c39c6`). Qualified application lifecycle on `qualified-3` is a
> preserved `FUNCTIONAL_PASS` and does not reclassify the earlier `REJECTED`
> qualification objective. **Developer preview `0.1.0rc3` is published** as
> GitHub pre-release `v0.1.0rc3` → `be115b8`
> ([`releases/0.1.0rc3-developer-preview.md`](releases/0.1.0rc3-developer-preview.md)).
> PyPI remains deferred. Phase 5 remains in progress. Genuine non-loopback
> confined Echo contact stays refused.
>
> **Status note (2026-12-13):** Offline common Echo disposable lifecycle
> integration merged in Pull Request #62 (squash `dcf6de7`, tree `6f8ad3e4`).
> One authorised disposable live validation on `amigaos31-a4000-echo-1` is
> closed `REJECTED` at qualification `Q1I`. Echo was not contacted. The target
> remains `TAINTED`. The live budget is exhausted
> ([`discovery/common-echo-disposable-live-validation.md`](discovery/common-echo-disposable-live-validation.md)).
> No retry, replacement target, physical contact or release publication.
>
> **Status note (2026-12-13, measurement boundaries):** The offline ADR-0015
> boundary review is completed with recommendation `PROFILE_UNCHANGED`
> ([`discovery/qualification-measurement-boundary-review.md`](discovery/qualification-measurement-boundary-review.md)).
> The profile, measurement boundaries, accepted signatures, 64-byte tolerance
> and five-cycle requirement are unchanged. The unidentified-allocation
> classification remains. Echo run `0277f5b2` remains `REJECTED`, and
> `amigaos31-a4000-echo-1` remains `TAINTED`.
>
> **Status note (2026-12-13, physical Echo contract):** ADR-0016 is ratified
> as contract design
> ([`adr/0016-confined-echo-physical-execution-contract.md`](adr/0016-confined-echo-physical-execution-contract.md)).
> Ratification does not enable contact, issuance or admission, and it does not
> establish that the production observations are available. Exact command
> return code zero is required. The WARN-class capture is not that return
> code. Offline implementation is **BLOCKED** and preserved unmerged at
> Pull Request #66 head `0a66fa6`
> ([`discovery/physical-echo-execution-contract-implementation-closeout.md`](discovery/physical-echo-execution-contract-implementation-closeout.md)).
> Contact and usable real approval issuance stay refused.
> Disposable Echo live acceptance remains outstanding.
>
> **Status note (2026-12-13, Shell return-code diagnostic):** Closed
> `REJECTED`. Case 0 established resident Echo output and `$RC` 0. Case 7
> produced no capture file and no numeric value; that absence does not show
> that `$RC` cannot represent 7. Case 20 was not run. Cleanup stayed
> `CLEANUP_FAILED` (1360 bytes retained, 392 bytes recovered from the
> execution reading, tolerance 64, signature not subtracted) and
> `amigaos31-a4000-shell-rc-diag-1` stays `TAINTED`. The one-target budget is
> exhausted
> ([`discovery/native-shell-return-code-capture-diagnostic.md`](discovery/native-shell-return-code-capture-diagnostic.md)).
> An offline review of the missing capture and of a separate-command
> alternative is in
> [`discovery/native-shell-capture-mechanism-review.md`](discovery/native-shell-capture-mechanism-review.md).
> It does not authorise another target. The operator later authorised one
> separate interactive measurement. That session observed the bytes of
> decimal 7 for this command pair only
> ([`discovery/native-shell-interactive-return-code-diagnostic.md`](discovery/native-shell-interactive-return-code-diagnostic.md)).
> Reclamation stayed `CLEANUP_FAILED` and
> `amigaos31-a4000-shell-rc-interactive-1` stays `TAINTED`. The observation
> is not an arbitrary return code and not ApolloOS behaviour. Independent
> review accepted that observation. Both Shell diagnostic live budgets are
> exhausted: future grant provisioning and the live channel are closed, and
> historical registrations and dispositions are unchanged. The common
> disposable Echo route now has a prospective in-script `$RC` capture. That
> route has not been run live
> ([`discovery/common-echo-numeric-capture-adoption.md`](discovery/common-echo-numeric-capture-adoption.md)).
> The Shell capture investigation is closed. ADR-0015 and ADR-0016 are
> unchanged.
>
> **Status note (2026-12-13, Phase 5 reassessment):** Priorities are revised.
> The recurring 1,360-byte retention is a standing environmental observation
> of unresolved allocation ownership. Report the full measured shortfall.
> The 64-byte tolerance, historical verdicts and authoritative dispositions
> stay as recorded. Do not subtract 1,360 bytes, add a tolerance, or
> attribute that retention to the application because it recurred. Recurrence
> alone does not open another investigation and does not block a later test
> on a fresh disposable. Investigate materially different reclamation when it
> is actionable. ADR-0015 qualification is not a prerequisite for ordinary
> diagnostic application testing. A run that skipped it is not
> qualified-environment acceptance. Formal Sort, common Echo live acceptance,
> physical Echo, further Shell diagnostics, catalogue expansion and release
> publication wait for a concrete workload. Phase 5 is complete when one
> fresh disposable application test uses the existing lifecycle, separates
> the functional and reclamation results, records an authoritative
> disposition and verifies teardown, without a new framework objective. An
> application defect is not a framework failure.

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
| **Lifecycle AE** | ApolloExplorer disposable lifecycle adoption | **Accepted / closed** | Independent consumer adoption (`36c762a` / AE `d6b8583`); genuine reclaim defect detected on disposable AmigaOS 3.1 (`289d6efd`, Δ 209,728); target TAINTED |
| **Usability** | Developer usability & distribution readiness | **Accepted / closed** | Wheel/sdist verification, non-editable consumer installs (Windows + Linux, Host CI), consumer docs, CLI input errors, suite validation; PR #38 `f4814ec` |
| **Preview 2** | Developer preview `0.1.0rc2` | **Published** | GitHub pre-release `v0.1.0rc2` → `468cf49`, six verified assets; PyPI deferred. Tag and assets unchanged by the later notes correction |
| **Preview 3** | Developer preview `0.1.0rc3` | **Published** | GitHub pre-release `v0.1.0rc3` → `be115b8`, six verified assets; PyPI deferred. Phase 5 not complete |
| **Phase 4** | ApolloOS Core Suite & Workflow Stabilisation | **Paused** | Resume only when reusability gaps that block multi-consumer use are addressed; preserve existing catalogue/defects |
| **Phase 5** | Multi-Target Expansion (AmigaOS & Beyond) | **In progress** | ADR-0014 admission delivered; ADR-0015 `qualified-3` preserved; AE Target A Δ176 TAINTED preserved; upstream FreeArgs PR #15 open (left to maintainers); Sort `b1b6a333`/`0f2dd259` preserved (formal Sort acceptance outstanding); R3_COPY `5da95ea3` FUNCTIONAL_PASS (PR #56); `PORTABLE_COMPATIBILITY_READINESS` closed as investigation with genuine physical Echo **BLOCKED**; offline common Echo disposable lifecycle integration merged (Pull Request #62, squash `dcf6de7`); one authorised disposable live validation on `amigaos31-a4000-echo-1` returned `REJECTED` at qualification `Q1I` with no Echo contact ([`discovery/common-echo-disposable-live-validation.md`](discovery/common-echo-disposable-live-validation.md)); development identity `0.1.0rc4.dev0`; live cross-platform compatibility not demonstrated; Phase 5 not complete |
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

## Lifecycle foundation (Accepted offline; genuine disposable observation and AE adoption closed)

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

**Accepted / closed (`APOLLOEXPLORER_DISPOSABLE_LIFECYCLE_ADOPTION`, PR #36 /
ApolloExplorer PR #2):**

- ApolloExplorer adopted the framework as an independent consumer: a pinned,
  non-editable install with AE-specific logic kept in the consumer.
- Run `289d6efd` observed genuine startup, readiness, fixture protocol,
  orderly shutdown, task and port termination, target health and filesystem
  cleanup. It then **failed honestly on memory reclaim** (`209,728` bytes
  against the unchanged 64-byte clamp). The operator accepted this as a valid
  defect-detection outcome. The product defect is recorded in the consumer,
  and no product code was changed.
- Framework additions:
  - harness-owned emulator sessions with verified teardown (`AGENTS.md`
    Section 4);
  - reclaim-gated recovery bound to the tainting run.
- `disposable-amigaos-a4000` remains **TAINTED** (`recovery_requirements:
  ["reclaim_verified"]`). No recovery was attempted at close-out.
- Close-out:
  [`discovery/apolloexplorer-disposable-lifecycle-adoption-acceptance.md`](discovery/apolloexplorer-disposable-lifecycle-adoption-acceptance.md).

**Next:** no successor lifecycle objective is authorised. Any re-admission of
the disposable target requires measured reclaim recovery against run
`289d6efd`'s baseline, plus operator confirmation, under a newly authorised
objective.

---

## Developer usability and distribution readiness (Accepted / closed)

Objective `DEVELOPER_USABILITY_AND_DISTRIBUTION_READINESS` (ADR-0012): make the
existing capabilities accessible to ordinary Amiga developers without expanding
testing capabilities.

- Wheel and sdist build cleanly (SPDX licence metadata, single-sourced version)
  and are verified by `tools/verify_installed_package.py`: non-editable offline
  install outside the checkout, then the consumer example's pass, assertion
  failure, infrastructure failure and hold, suite, evidence inspection, extension
  registration, application lifecycle and programmatic API. It runs in every
  Host CI cell.
- Usability blockers corrected: a circular import when
  `atestframework.extensions` or `atestframework.validate` was imported first;
  tracebacks for invalid input; usage errors sharing exit status `2` with
  assertion failures. Added `atest --version` and `atest list-capabilities`.
- Consumer documentation in [`user/`](user/README.md), including the
  application-lifecycle and managed-session interfaces delivered after `0.1.0rc1`.
- ApolloExplorer offline compatibility verified against the branch wheel, with
  ApolloExplorer's pinned-version gate stubbed and disclosed, without changing its
  historical evidence.
- Suite manifests validated before execution; a suite with unexecuted tests is
  `SUITE_INFRA_FAIL`, never `SUITE_PASS`. Verification tools delete only scratch
  directories they created.
- Release decisions were listed in
  [`releases/next-developer-preview-requirements.md`](releases/next-developer-preview-requirements.md)
  and have since been ratified (below).
- Acceptance:
  [`discovery/developer-usability-distribution-readiness-acceptance.md`](discovery/developer-usability-distribution-readiness-acceptance.md).
  Merged in PR #38 (`f4814ec`).

---

## Developer preview `0.1.0rc2` (Published)

Objective `DEVELOPER_PREVIEW_RC2_RELEASE` (ADR-0012). Operator-ratified
parameters: version `0.1.0rc2`, developer preview / pre-release, MIT licence
(Copyright (c) 2026 AmanitaHouse), distribution through GitHub Releases with the
wheel, sdist, `SHA256SUMS` and verification reports as assets; PyPI deferred.

- Version single-sourced at `0.1.0rc2`; `LICENSE` in the repository, the wheel and
  the sdist, checked by the installed-package verification.
- Verification tools write reports only to new paths and never into a
  distribution directory or the package source; reports record the distributions'
  SHA-256 before and after verification. `tools/release_checksums.py` creates
  `SHA256SUMS` and checks files and reports against it.
- Release notes: [`releases/0.1.0rc2-developer-preview.md`](releases/0.1.0rc2-developer-preview.md).
- Acceptance record and exact post-merge publication procedure:
  [`releases/0.1.0rc2-release-acceptance.md`](releases/0.1.0rc2-release-acceptance.md).
- No new testing capabilities, live testing or target recovery during that
  objective. `v0.1.0rc1`, the known defects and the `TAINTED` disposition are
  preserved.
- Published 2026-12-06 as GitHub pre-release `v0.1.0rc2` → `468cf49`, six
  assets. The tag was not moved when the run-`289d6efd` attribution was
  corrected on `main` (`0fe4c7c`).

---

## Phase 4: ApolloOS Core Suite and Workflow Stabilisation (Paused)

Previously proposed expansion across CLI / Workbench / applications remains valuable but is
**paused** so reusable framework gaps are not papered over by more ApolloOS-specific cases.

Resume when Phase 3b exit criteria are met or the operator explicitly re-authorises catalogue
work under [`ADR-0012`](adr/0012-objective-level-operator-authorisation.md).

---

## Phase 5: Multi-Target Support — AmigaOS and Compatibility Expansion (In progress — qualified-environment demonstration rejected)

**Achieved under `AMIGAOS_REFERENCE_CONSUMER_WORKFLOW` (offline increment on `0.1.0rc2`):**

- AmigaOS 3.1 / WinUAE reference profile from the existing disposable
  configuration and system volume, without booting it
  ([`targets/amigaos31-winuae-reference-profile.md`](targets/amigaos31-winuae-reference-profile.md)).
  Kickstart identity, 68040 / AGA configuration and the embedded `C:Avail`
  version string are file observations. The WinUAE 5 binary named by
  `config_version` 5.3.1 was not found.
- Capability comparison against the preserved ApolloOS session (Kickstart
  51.51, 68080). Differences that were not measured are stated as such.
- Offline reference consumer of the published `0.1.0rc2` wheel
  ([`examples/amigaos31-reference-consumer/`](../examples/amigaos31-reference-consumer/README.md)).
  Static inspection, simulated replay and genuine execution stay distinct. The
  replay of the embedded `C:Avail` version string is not execution of Avail.
  Each workflow invocation has its own state directory. The published wheel
  checksum is required, and the running non-editable install is checked against
  that exact wheel. Two consecutive invocations each record
  `COMMUNICATIONS_LOST` and then `PREREQUISITE_BLOCKED`.
- The hardcoded disposable identity `disposable-amigaos-a4000` and endpoint
  loopback port `16801` were recorded as a demonstrated Phase 5 architectural
  blocker on `0.1.0rc2`. That id stays `TAINTED`.

**Achieved under `INDEPENDENT_DISPOSABLE_TARGET_ADMISSION` ([`ADR-0014`](adr/0014-independent-disposable-target-registration-and-admission.md)):**

- Reusable host-side disposable target registration and fail-closed admission
  (`atestframework.admit.disposable_registry`), binding `machine_id`, emulator
  executable and `.uae` SHA-256 digests, complete writable storage mount
  accounting, filesystem symlink / Windows NTFS junction / parent-child overlap
  rejection, explicit non-cloned provisioning provenance, fixed
  `authoritative_disposition_dir` (blocking `--state-dir` and workload-alias
  hold bypasses), dedicated loopback endpoint, live `ManagedSession` PID /
  creation-token / `.uae` command-line ownership, and objective authorisation
  grants. Loopback bypass guards close alternative real-target adapters
  (`confined_echo_shell`, `PhysicalDosRegressionAdapter`,
  `PhysicalNativeCoverageAdapter`).
- Packaged session CLI (`python -m atestframework.session.cli`) and repeatable
  clean Commodore AmigaOS 3.1 provisioning tool
  ([`tools/provision_amigaos31_disposable_target.py`](../tools/provision_amigaos31_disposable_target.py),
  [`targets/amigaos31-independent-disposable-provisioning.md`](targets/amigaos31-independent-disposable-provisioning.md))
  using standalone WinUAE 6.0.3.0, shared read-only Kickstart 40.68 ROM, clean
  Commodore AmigaOS 3.1 base tree (workstation developer customisations
  excluded), pure Amiga LF (`\n`) `S:UserStartup`, and Kickstart 40.68
  ROM-resident `NewShell` support.
- Genuine bounded execution from a non-editable `0.1.0rc3.dev0` wheel
  (`fafc3781`, distinct from published `0.1.0rc2`) via
  [`examples/amigaos31-independent-consumer/`](../examples/amigaos31-independent-consumer/README.md)
  on independently provisioned target `amigaos31-a4000-indep-5` (`127.0.0.1:16806`)
  inside `ManagedSession`:
  - Live AmigaOS 3.1 (`Kickstart 40.68`, `Exec 40.10`, `68040`, 2 MiB Chip +
    8 MiB Fast) and `amigentd` capabilities verified before test execution.
  - Bounded `C:Avail` (`avail 40.1`) executed; Stage 6 independent memory-pool
    conservation oracle (`avail_memory_table_valid`) **satisfied**; all **9
    durable lifecycle artefacts** persisted and SHA-256 verified
    (`target_health=healthy`, `process_termination=ORDERLY`,
    `RAM:atest/lifecycle-disposable/` `confirmed_absent`).
  - Stage 8 detected `1,480` bytes not reclaimed after cleanup
    (`baseline=9,556,400`, `final=9,554,920`, unchanged 64-byte clamp; the
    same values were observed on `indep-4`; no cause assigned), durably
    tainted `amigaos31-a4000-indep-5` bound to run `3134c1b5`, and refused the
    follow-up run with `PREREQUISITE_BLOCKED`. `ManagedSession` teardown was
    verified separately.
  - Evidence-derived acceptance verdict: `DEFECT_DETECTION_DEMONSTRATED`
    (defect detection, **not** a functional application PASS). The runs on
    `indep-1` to `indep-4` are `REJECTED`; every provisioned target is
    accounted for, and its records are preserved.
- Admission-integrity correction pass (ADR-0014 amendments 9–13): one host
  admission authority; durable disposition initialisation at registration;
  fail-closed protected storage; runner-level binding of every real-target
  adapter to the authoritative disposition and registered grant; acceptance
  verdict independent of teardown. Verified offline against retained evidence;
  no target provisioned or contacted.
- Final correction pass: admission bound to the active run and managed session
  and revoked on every run exit; acceptance validates the meaning of the
  retained evidence (health, orderly termination, confirmed cleanup, measured
  reclamation, no masked failures); exact host authority configuration
  prepared and verified without installing the anchor, whose installation is
  routine authorised configuration rather than an operator task.
  - Historical `disposable-amigaos-a4000` (`TAINTED`), `v0.1.0rc1`, and
    `v0.1.0rc2` preserved untouched.
  - Acceptance record:
    [`discovery/independent-disposable-target-admission-acceptance.md`](discovery/independent-disposable-target-admission-acceptance.md).
- Host-authority establishment verifications: establishment is complete or
  refused on every path, scanning fails closed, authority is never conferred
  by store location, and the production tool always scans the framework host
  state and pins the reserved legacy store.
- **Closed (2026-12-07).** PR #42 was squash-merged into `main` as `c09bac7`,
  and the host admission authority was installed and verified through the
  normal admission path. The legacy target stays refused as `TAINTED`, and
  `indep-1` to `indep-5` stay refused as uninitialised. Implementation
  acceptance of the admission layer is distinct from the historical
  `DEFECT_DETECTION_DEMONSTRATED` verdict of run `3134c1b5`, which is unchanged
  and is not a functional application PASS.

**Under `HOST_ADMISSION_AUTHORITY_PORTABILITY` (closed 2026-12-07; PR #44 squash-merged into `main` as `0dfa9fc`):**

- One host admission authority location for every interpreter
  ([`ADR-0014`](adr/0014-independent-disposable-target-registration-and-admission.md),
  requirement 14):
  - admission, verify-only and establishment share one location boundary;
  - a package-private (MSIX) copy of the authority folder refuses every path;
  - anchor reads and the establishment write must resolve to the real
    per-user location;
  - packaged interpreters such as the Microsoft Store Python may admit but
    never establish;
  - WSL is refused.
- Verified on the operator's host under conventional and packaged
  interpreters, including a genuine reproduction of the virtualised write. The
  installed anchor is unchanged. Record:
  [`discovery/host-admission-authority-portability.md`](discovery/host-admission-authority-portability.md).

**Under `FRESH_DISPOSABLE_LIVE_ACCEPTANCE` (closed 2026-12-07 with outcome `REJECTED`; PR #45 squash-merged into `main` as `1c9d85f`; run `3f9056f2` not reclassified):**

- A non-editable wheel was built from `main` `0dfa9fc`, with every installed
  module byte-identical to the commit. Host admission was verified under the
  packaged consumer interpreter.
- A fresh target, `amigaos31-a4000-indep-6` (`127.0.0.1:16807`), was
  provisioned with durable `CLEAN` initialisation.
- The control workload was pre-registered before launch.
- One genuine `ManagedSession` run, `3f9056f2`:
  - `C:Avail` returned code 0, the assertions and the independent oracle were
    satisfied, and all 9 durable artefacts were verified;
  - health and `ORDERLY` termination were verified, and cleanup was confirmed;
  - teardown was verified.
- Reclamation reproduced the `1,480`-byte shortfall exactly (baseline
  9,556,400, final 9,554,920; identical at every measurement point to
  `indep-5`; no cause assigned). The target is held `TAINTED`, bound to the
  run, and the follow-up was refused before contact.
- Evidence-derived verdict: **`REJECTED`**. The consumer workflow's
  outside-session probe is now refused by the objective gate before the
  managed-session gate. A narrow offline correction is on the branch; it is
  not validated live.
- Record:
  [`discovery/fresh-disposable-live-acceptance.md`](discovery/fresh-disposable-live-acceptance.md).

**Under `AMIGAOS31_RECLAMATION_DIAGNOSIS` (closed 2026-12-07; merged as `98370ab`, PR #46):**

- Offline review of the measurement, preparation, execution and cleanup
  paths. The workspace parent `RAM:atest` was created after the baseline and
  never removed, which is a framework cleanup defect; the correction removes it
  only when this run observed it absent and created it, and only once empty.
- A narrow, read-only `diagnose_reclamation` capability, admitted only
  through an objective grant that names it and a live `ManagedSession`. It
  records fresh per-operation Chip, Fast and total figures, fragmentation
  indicators, `RAM:` inventories, tasks, libraries, ports, DOS residents and
  CLI tables. It is never an acceptance result, and the unchanged Stage 8
  reclaim verification still applies.
- Plan pre-registered and pushed (`f1faaea`) before any launch: one fresh
  target, one diagnostic run. Record:
  [`discovery/amigaos31-reclamation-diagnosis.md`](discovery/amigaos31-reclamation-diagnosis.md).
- Executed on `amigaos31-a4000-indep-7` (run `c16114d2`, session
  `disposable-amigaos31-a4000-indep-7-f52e8b581a47`, teardown verified). The
  corrected outside-session probe was validated live: it reached the
  managed-session gate and was refused before contact.
- Measured: the 1,480 bytes on this route decompose into 120 bytes for the
  `RAM:atest` parent (framework cleanup defect, corrected and verified live)
  and 1,360 bytes (Chip 1,040, Fast 320) retained once by the first Shell
  creation. A second identical Shell retains 0. No file, task, port, library
  or resident change accounts for the 1,360 bytes. Their structure is
  unidentified and they are not classified as benign caching (operator
  review). No observation interference was measured.
- Outcome: `CLEANUP_FAILED` (Δ 1,360 against the unchanged 64-byte
  tolerance); `indep-7` held `TAINTED`, not recovered. Diagnostic only; no
  acceptance claim.
- Post-review corrections (offline only):
  - workspace preparation is refused before any mutation when ownership
    cannot be established;
  - each directory is tracked as owned the moment it is created;
  - a partial preparation is cleaned through the runner's authorised
    cleanup, without deleting pre-existing resources;
  - a creation whose effect is unknown is never removed and fails
    verification.
- Reclamation policy: the 64-byte tolerance is unchanged. No fixed allowance,
  platform exception or baseline adjustment is authorised. The **proposed
  direction** (not authorised) separates execution environment initialisation
  from application lifecycle accounting.

**Under `AMIGAOS31_EXECUTION_ENVIRONMENT_QUALIFICATION` (authorised 2026-12-07; closed 2026-12-08 as completed but incomplete diagnostic investigation; PR #47 merge `b40d514`, reviewed tree `003c949`). Does not demonstrate a qualified execution environment. Holds on `indep-8`/`indep-9`/`indep-10` preserved:**

- Scope: the proposal in
  [`discovery/amigaos31-execution-environment-qualification-proposal.md`](discovery/amigaos31-execution-environment-qualification-proposal.md),
  under the operator's decisions recorded in
  [`discovery/amigaos31-execution-environment-qualification.md`](discovery/amigaos31-execution-environment-qualification.md).
- Draft ADR for execution environment initialisation and qualification (not
  ratified); current-run live baseline provenance correction; offline
  investigation; then at most three fresh disposable AmigaOS 3.1 targets, one
  `ManagedSession` each, under a pre-registered adaptive plan.
- The 64-byte tolerance is unchanged; no application-ready baseline is
  implemented or approved under this objective.
- Offline work done before any launch: draft
  [`ADR-0015`](adr/0015-execution-environment-initialisation-and-qualification.md)
  (Proposed); current-run live baseline provenance with regressions (historical
  `fictional: true` records preserved byte for byte); the extended DOS reads;
  the narrowly admitted `qualify_execution_environment` operation; and the
  [pre-registered plan](discovery/amigaos31-execution-environment-qualification-plan.md).
- Live results (three targets, each `TAINTED` and held): the first-use loss of
  1,360 bytes (Chip 1,040, Fast 320) reproduced exactly on `indep-9`, with
  cycles 2–5 stable within 24 bytes. It is localised to the first opening of the
  Execute Command requester (Chip 288) and the first Shell creation (Chip 752).
  The owner is not identified and legitimacy is not shown. Requester
  cancellation is not achievable as authorised (AmiGent dependency AD-2), so
  the alternative routes were not tested. The `C:Resident` cross-check did not
  run (target 3 was lost to an invocation error, now refused before launch).
  The DOS resident list is confirmed genuinely empty.
- Delivered as proposals only: the existing route as a candidate
  initialisation route, and a qualification policy for the AmigaOS 3.1
  profile. Operator policy direction (2026-12-08) revises ADR-0015 (still
  Proposed): independent cold/init/qualification/application results; bounded
  profiles may support a future application-ready baseline for an unidentified
  allocation without establishing legitimacy; five post-initialisation cycles
  required (four demonstrated); disposition compatibility with ADR-0013/0014.
  Next objective authorised:
  [`discovery/qualified-application-lifecycle-acceptance-proposal.md`](discovery/qualified-application-lifecycle-acceptance-proposal.md)
  under ADR-0015 **bounded adoption** for the AmigaOS 3.1 disposable A4000
  profile.
- Offline evidence-contract correction: the independent consumer evaluator now
  distinguishes the historical nine-artefact contract from the current
  ten-artefact contract (exactly one verified `baseline_observation`, sealed
  admission, independent identity and Stage 3 / reclamation baseline agreement).

**Under `QUALIFIED_APPLICATION_LIFECYCLE_ACCEPTANCE` (closed 2026-12-08;
complete but unsuccessful / demonstration incomplete):**

- Implemented the bounded ADR-0015 AmigaOS 3.1 disposable A4000 profile,
  offline rehearsal, sealed application-ready admission, qualified-scope
  evaluator and strengthened evidence contract. Historical nine-artefact and
  current ten-artefact contracts remain valid; qualified runs require their
  additional independent evidence.
- Target 1 halted on the host before application contact with
  `No module named 'PIL'`. This exposed a package/preflight defect. Commit
  `2890000` now requires `PIL`, `PIL.Image` and `capstone` imports before
  launch.
- Target 2 passed the corrected preflight, then explicit `I:newshell`
  initialisation retained Chip `1,040`, Fast `688`, total `1,728`. The bounded
  live implementation rejected it because the then-current boundary matched
  neither the approved `1,040` / `320` / `1,360` signature at ±64 nor the
  zero-retention branch.
- The plan halted before the five qualification cycles, application-ready
  baseline and application contact. The cold comparison remained independently
  **`REJECT`**; cleanup verification failed; both targets are `TAINTED`; both
  managed sessions completed verified teardown.
- Final acceptance verdict: **`REJECTED`** with `qualified_environment` scope.
  No qualified execution environment, application acceptance or
  `FUNCTIONAL_PASS` was demonstrated. The 64-byte tolerance, historical holds,
  protected `indep-8`/`indep-9`/`indep-10` records and release tags are
  unchanged. Record:
  [`discovery/qualified-application-lifecycle-acceptance.md`](discovery/qualified-application-lifecycle-acceptance.md).
- Offline PR #48 re-analysis confirmed that prepare retained 392 Fast bytes and
  the live signature comparison crossed that framework-workspace boundary.
  Equivalent-state `E1` → `Q1I_after` is exactly −1,040 Chip / −320 Fast /
  −1,360 total; cleanup returns the 392-byte workspace footprint. Commit
  `c8d3629` corrects the boundary offline. It does not retrospectively pass the
  live run, clear either `TAINTED` hold or qualify the environment.

**Under `QUALIFIED_APPLICATION_LIFECYCLE_VALIDATION` (closed / accepted
2026-12-08; ADR-0012; ADR-0015 bounded adoption unchanged):**

- PR #49 squash-merged → `main` `201bb09` (tree == reviewed `9972e71`). Prior
  acceptance objective remains authentic **`REJECTED`**; runs `4398759e` /
  `d843fcbc` and both `TAINTED` holds are preserved without reclassification.
- Live target `amigaos31-a4000-qualified-3` :16814 demonstrated
  qualified-environment **`FUNCTIONAL_PASS`**: equivalent-state init Chip
  `1,040` / Fast `320` / total `1,360`; five stable cycles; sealed
  application-ready baseline; `C:Avail` reclaim delta 0; CLEAN; verified
  teardown. Record:
  [`discovery/qualified-application-lifecycle-validation.md`](discovery/qualified-application-lifecycle-validation.md).
- Cold-start rejection and the unidentified first-use allocation remain
  separately reported; the qualified result is not generalised beyond the
  demonstrated profile. Preserve `qualified-3` as the successful control.

**Under `APOLLOEXPLORER_QUALIFIED_LIFECYCLE_ACCEPTANCE` (closed 2026-12-08;
ADR-0012):**

- Fresh target `amigaos31-a4000-ae-1` :16815; framework at execution `e05575f`;
  product `d6b8583`; server SHA-256 `a0a164b7…`.
- Qualification `053ba244` ACCEPT; application `235c6bf4` assertions passed;
  Stage 8 reclaim **FAIL Δ176**; disposition **TAINTED**; teardown verified.
  Write-once verdict **`DEFECT_DETECTION_DEMONSTRATED`**. Stricter offline
  reassessment **`REJECTED`**. Product attribution unresolved. Historical
  `289d6efd` Δ 209728 unreclassified. `qualified-3` preserved.
- ApolloExplorer PR #3 squash-merged → `main` `8984903` (reviewed head
  `6a06eab`). Three reassessment evidence deficiencies preserved.

**Under `APOLLOEXPLORER_RESOURCE_RECLAMATION_CORRECTION` (authorised
2026-12-08; ADR-0012; closed for containment investigation):**

- Successful genuine framework functional acceptance remains separately
  preserved (`qualified-3` / ADR-0015 `FUNCTIONAL_PASS` control).
- Demonstrated ApolloExplorer reclamation failure preserved: Target A
  (`amigaos31-a4000-rrc-a`, control `a0a164b7…`) **REJECTED**, Δ**176**,
  **TAINTED**; offline reassessment **DEFECT_DETECTION_DEMONSTRATED**;
  FreeArgs runtime attribution **explicitly unmeasured**.
- Source-level FreeArgs correction completed on the consumer fork
  (`9427c666…` product rebuild) and prepared for upstream as
  `fix/freeargs-unreachable` (host regression: defective fails / corrected
  passes). **Upstream PR not submitted** pending operator authorisation.
- Contained FreeArgs comparison attempt
  `contained-freeargs-comparison-2026-12-08` closed
  **`BLOCKED_BEFORE_PROVISIONING`** (0 targets consumed). WFAS
  process-scoped backend **unavailable** on this host; firewall experiment
  must not be repeated. AE PR #6 squash-merged → `main` `13b3880` (tree ==
  reviewed `dfde2a2`).
- Controlled live FreeArgs runtime validation **deferred** until a suitable
  isolated execution environment is available. No Hyper-V install, Windows
  guest acquisition or new host-authority onboarding under this closeout.
- Binary identities retained: original `a0a164b7…`, corrected `9427c666…`;
  64-byte reclaim tolerance **unchanged**.

**Under `MULTI_APPLICATION_LIFECYCLE_VALIDATION` (authorised 2026-12-08;
ADR-0012; closed unsuccessful for this attempt):**

- Framework execution HEAD `5a3d5a2` (offline foundation). Workloads planned:
  sealed `C:Sort` then `C:Copy` on ≤2 fresh ADR-0015 disposables. Plan:
  [`discovery/multi-application-lifecycle-validation-plan.md`](discovery/multi-application-lifecycle-validation-plan.md).
- Live Sort on `amigaos31-a4000-multi-sort` :16820: qualification ACCEPT;
  application **`SETUP_FAILED`** (`prepare write` directory-normalised file
  path). Teardown verified; disposition CLEAN; evaluator **`REJECTED`**.
  Copy not provisioned (infrastructure stop rule). Record:
  [`discovery/multi-application-lifecycle-validation.md`](discovery/multi-application-lifecycle-validation.md).
- Independent review: preserve Sort `b1b6a333`; correct prepare binding,
  owned-file cleanup, Sort/Copy acceptance oracles, and mandatory offline
  DisposableLifecycleAdapter e2e before any successor live attempt. Historical
  package under
  `discovery/fixtures/multi-application-lifecycle-validation/historical-sort-b1b6a333/`.
  Tolerance remains **64**. No new live target authorised by the review.
- Upstream FreeArgs PR: WDrijver/ApolloExplorer #15 (`3e59edd`) OPEN — leave
  acceptance to upstream maintainers.

**Under `MULTI_APPLICATION_LIFECYCLE_VALIDATION_R2` (authorised 2026-12-08;
ADR-0012; Sort closed / Copy not provisioned; review PR #55 merged):**

- PR #54 offline gate merged (squash `ab524bc`; reviewed tree
  `2230a9728ce5abcbf5a2e7a2dbee65beca19327e`). Historical Sort `b1b6a333`
  preserved. Execution revision `65d8c8a`.
- Live Sort on `amigaos31-a4000-r2-sort` :16821: functional PASS / CLEAN /
  teardown verified; acceptance **REJECTED** because durable destination
  evidence bound the consumer workload id instead of the registered machine
  id. Evidence-integrity stop rule applied; Copy not provisioned. Record:
  [`discovery/multi-application-lifecycle-validation-r2.md`](discovery/multi-application-lifecycle-validation-r2.md).
- PR #55 merged (squash `1addea5`; reviewed tree
  `8d7ac2861b76ef04e009ee784524136c108dc4fe`): coherent registered-machine
  lifecycle identity contract and distinct-identity offline gate. Historical
  R2 Sort evidence and REJECTED acceptance preserved without rewrite.
  Tolerance remains **64**.

**Under `MULTI_APPLICATION_LIFECYCLE_VALIDATION_R3_COPY` (authorised
2026-12-08; ADR-0012; Copy closed FUNCTIONAL_PASS; PR #56 merged):**

- Execution revision `1a8c727`. One fresh ADR-0015 disposable
  `amigaos31-a4000-r3-copy` :16822; sealed `C:Copy` only (Sort not authorised).
- Live Copy run `5da95ea3`: functional PASS / CLEAN / teardown verified;
  independent acceptance **FUNCTIONAL_PASS** with destination evidence bound to
  the registered machine id (nine lifecycle stages; thirteen durable artefacts;
  application-ready/final memory 9,555,040; reclaim Δ 0). Record:
  [`discovery/multi-application-lifecycle-validation-r3-copy.md`](discovery/multi-application-lifecycle-validation-r3-copy.md).
- PR #56 merged (squash `485e9e1`; reviewed tree
  `84a4f5db99f7fe32b90797ff395941c806e04f9a`). Preservation closeout:
  [`discovery/multi-application-lifecycle-validation-r3-copy-closeout.md`](discovery/multi-application-lifecycle-validation-r3-copy-closeout.md).
- Historical Sort results preserved without rewrite. Tolerance remains **64**.
- Formal Sort acceptance remains outstanding separately. R3_COPY closed;
  registered-machine identity correction demonstrated live.

**Portable Compatibility Readiness (closed 2026-12-08 as completed
investigation; genuine physical Echo BLOCKED):**

- Closeout:
  [`discovery/portable-compatibility-readiness.md`](discovery/portable-compatibility-readiness.md).
- Offline common Echo functionality was demonstrated on controlled transports.
  Physical refusal gates were demonstrated within tested scope.
- Complete disposable lifecycle integration and complete physical lifecycle
  integration remain **outstanding**. Positive runner records are
  `CLEANUP_NOT_REQUIRED`, not verified Stage 8 `CLEAN`. The disposable
  regression does not establish that the production registered entry point
  accepts the common definition. The retained `excess_reclaim_rejected` record
  (baseline and final both 7,500,000) was rejected for unrelated run identity,
  not as demonstrated excess reclamation.
- Genuine physical Echo authority remains **BLOCKED** until a later live
  objective. ADR-0016 is ratified as contract design only:
  [`adr/0016-confined-echo-physical-execution-contract.md`](adr/0016-confined-echo-physical-execution-contract.md).
  Contact stays refused even if the operation name is added to the permitted
  list. The WARN-class capture is not exact return code zero.
  `PHYSICAL_ECHO_EXECUTION_CONTRACT_IMPLEMENTATION` is **BLOCKED**. The
  partial implementation remains on
  `feature/physical-echo-execution-contract-implementation` at `0a66fa6`
  and was not merged
  ([`discovery/physical-echo-execution-contract-implementation-closeout.md`](discovery/physical-echo-execution-contract-implementation-closeout.md)).
- Live cross-platform compatibility was **not** demonstrated.
- Physical inspection: `apollo-v4-sa-phys-1` contact-disabled; CLEAN is not
  authorisation and is not an active recovery hold.
- Tolerance remains **64**. Do not assume ADR-0015 applies to ApolloOS.

**Remaining in Phase 5:**
- Exit criteria are the revised ones in the 2026-12-13 reassessment note
  above. Phase 5 is **not** complete: no application session under that
  policy has yet separated a functional result from reclamation on a fresh
  disposable and verified teardown.
- The next application question is ApolloExplorer 1.4.5. Upstream
  `7e19dee` (2026-11-24) frees the directory-list buffer and the file-send
  context that the 1.3.0U run `289d6efd` left unfreed. Upstream
  [PR #15](https://github.com/WDrijver/ApolloExplorer/pull/15) (unreachable
  `FreeArgs`) is still open. A session was not started: the server binds
  `INADDR_ANY` through WinUAE `bsdsocket_emu`, and the existing containment
  gate is unavailable on this host without firewall changes, which are not
  authorised.
- Formal Sort, common Echo live acceptance, physical Echo, further Shell
  diagnostics, catalogue expansion and release publication are deferred
  until a concrete workload needs them. Pull Request #66 stays unmerged.
  Published preview `v0.1.0rc3` is unchanged.

---

## Deferred Capabilities (Unscheduled)

Unchanged in intent ([`DP-12`](DESIGN-PRINCIPLES.md#dp-12-deferral-of-remote-power-control-video-capture-and-unattended-recovery),
[`ADR-0005`](adr/0005-physical-recovery-and-deferred-automation.md)):

- Remote power control; independent video capture; unattended recovery.
- Controlled persistent-filesystem / boot-configuration testing.
- Alternative non-MCP target adapters.
- Concurrent single-target and parallel multi-target orchestration.
