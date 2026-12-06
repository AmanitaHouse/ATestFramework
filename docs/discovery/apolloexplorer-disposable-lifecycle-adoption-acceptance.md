# Acceptance — ApolloExplorer disposable lifecycle adoption

> **Status:** Objective **closed** — successful independent framework adoption
> and genuine defect detection  
> **Objective:** `APOLLOEXPLORER_DISPOSABLE_LIFECYCLE_ADOPTION`
> ([objective](apolloexplorer-disposable-lifecycle-adoption-objective.md))  
> **Date:** 2026-12-06  
> **Target:** Disposable WinUAE AmigaOS 3.1 (`disposable-amigaos-a4000`,
> shell-route AmiGent loopback `127.0.0.1:16801`)  
> **Framework:** ATestFramework PR #36, squash-merged as
> `36c762aac816e14d08d8d6472b1ff74d22253e71`  
> **Consumer:** AmanitaHouse/ApolloExplorer PR #2, squash-merged as
> `d6b85835022412310aa33d293f4f7ea6f3f0e0c8`  
> **Not claimed:** An ApolloExplorer lifecycle PASS; disposition recovery of
> `disposable-amigaos-a4000`; any ApolloExplorer product fix.

## Outcome

ApolloExplorer adopted ATestFramework as an **independent consumer**. The
consumer pins a non-editable installed package at `36c762a`, and all
ApolloExplorer-specific logic (protocol, fixtures, launcher and adapter) lives
in the consumer repository. The accepted lifecycle mechanisms observed the real
`ApolloExplorerSrv` server end to end on the disposable target. They then
**detected a genuine product defect**: application memory was not reclaimed
after an otherwise clean lifecycle. The framework failed closed, recorded
`FAIL` / `CLEANUP_FAILED` and tainted the target, and claimed no PASS.

The operator accepted this reclaim failure as a **valid defect-detection
outcome**. The objective closes on that basis.

## Authoritative run `289d6efd` (independently verified)

| Field | Value |
| --- | --- |
| Run id | `289d6efd-47ce-4180-87c8-0d5f14abb998` |
| Test | `lifecycle.ae.disposable.minimal` |
| Framework at execution | `efae401eadb2113c0fa0c635186d8c4b2c927add` |
| Server binary SHA-256 | `12b837d0d83ad696153d9714e86e862e0ddc4be9676b305d966bcc26509d929d` |
| Lifecycle checks passed | Launcher start; TCP `30302` ready (`1.3.0U`); DIR fixture; `PMT_SHUTDOWN_SERVER` → `PMT_CLOSING` + EOF; task and port termination; target health `verified_healthy`; filesystem cleanup `confirmed_absent`; durable artefacts verified |
| Reclaim | Baseline `9,468,088`, final `9,258,360`, **deficit `209,728` bytes** (clamp `64`, unchanged) |
| Result | `FAIL`, `CLEANUP_FAILED`, `tainted: true` |

Run `20d9365e` measured a consistent deficit (`209,848` bytes) before
`289d6efd`. The workload was not repeated after `289d6efd`.

## Defect record (consumer)

The product defect is recorded separately in ApolloExplorer:
`atest/docs/ae-server-memory-reclaim-defect-289d6efd.md` and
`atest/evidence/review/AE_RECLAIM_DEFECT_289d6efd.json`
(`AE-RECLAIM-289d6efd`, status `open_recorded_only`). Source inspection
attributes `208,896` bytes to three unfreed allocations (`DirectoryList.c`
`dirListMsg`, `SendFile.c` send context, `ApolloExplorerServerAmiga.c`
`FreeArgs`), leaving `832` bytes unattributed. That attribution is **inference**,
not measurement. ApolloExplorer product code (`Amiga/`) was not modified under
this objective.

## Required outcomes

| Outcome | Result |
| --- | --- |
| Verified recovery before re-admission | Met under the criteria then in force (tasks, health, filesystem, resources). These criteria were later strengthened (see disposition) |
| SystemTags `SYS_Asynch` handle-ownership correction | Corrected in the consumer launcher; no `#80000008` recurred |
| Integration with `lifecycle.application` / sealed authorisation | Met; consumer reuses the framework's fail-closed observations |
| Genuine startup, readiness, fixture protocol, orderly termination, target health | Met (`289d6efd`) |
| Filesystem and memory reclaim within the 64-byte clamp | **Not met**. A genuine product defect was detected (the accepted outcome) |
| Preserve `b70adab4` rejected-run evidence and disposition history | Met |

## Framework capabilities delivered (PR #36)

- **Harness-owned emulator sessions** (`atestframework.session.ManagedSession`,
  `tools/disposable_winuae_session.py`). These provide:
  - mandatory verified teardown on success, failure, timeout, exception and
    cancellation;
  - Windows in-job process creation, so there is no gap before the
    kill-on-close job applies;
  - positive verification that descendants have terminated;
  - an endpoint that must be entirely free;
  - teardown that still runs if the session record cannot be written;
  - unrelated instances never terminated.

  `AGENTS.md` Section 4 makes this a standing requirement.
- **Reclaim-gated recovery bound to the tainting run.** Recovery requires
  `reclaim_verified` against the tainting run's own stage-3 baseline within the
  64-byte clamp. The store supplies that baseline, so no unrelated historical
  baseline can satisfy recovery. Application exit plus absent RAM paths does
  not qualify.
- Shell `Execute` delivery state classification (`efae401`). This resolved the
  earlier `UNCERTAIN-HALT` attempts (`8f4b56ab`, `d1110de2`, `c40470c9`,
  `9e3a4563`), which were attributed to test infrastructure, not to the target
  or application.

## Consumer capabilities delivered (ApolloExplorer PR #2)

- Pinned, non-editable framework install verified through `direct_url.json`.
- WinUAE launched only through `ManagedSession`; acceptance requires
  `teardown_verified`; a TAINTED target is refused before any launch.
- Write-once consumer evidence (`atest/evidence_output.py`). Diagnostic tools
  cannot overwrite historical acceptance evidence.
- Legacy executable adapter disabled fail-closed; `b70adab4` review pack
  preserved.

## Disposition at close-out (authoritative)

| Field | Value |
| --- | --- |
| Target | `disposable-amigaos-a4000` |
| Disposition | **TAINTED** |
| Reason | `free memory not restored to baseline (baseline=9468088, final=9258360) [run 289d6efd-…]` |
| `recovery_verified` | `false`. The earlier post-run verification was invalidated by the reclaim gate |
| `recovery_requirements` | `["reclaim_verified"]` |
| Tainting-run binding | Resolves uniquely to `289d6efd` |
| Historic TAINTED run | `e0186352` retained in `incomplete_run_ids` |

No recovery was attempted at close-out. `verify_disposable_target_recovery.py
--confirm` was not run. Clearing the taint requires measured free memory
restored to `9,468,088` bytes within 64 bytes, plus explicit operator
confirmation.

## Preserved

- Run `289d6efd` and all earlier run, session and recovery records.
- Rejected `b70adab4` evidence and the consumer review pack.
- Superseded branches: ApolloExplorer `atest/genuine-disposable-adoption`
  (PR #1) and ATestFramework `docs/application-adoption-proposal` (PR #32).
- `v0.1.0rc1` and the catalogue, unmoved.

## Exclusions

No physical ApolloOS contact, no unrestricted `EXEC`, no manufactured recovery
evidence, no reclaim-clamp change, no catalogue expansion and no release change.
No live execution or WinUAE launch took place for this close-out.
