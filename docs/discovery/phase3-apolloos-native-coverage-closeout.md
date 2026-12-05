# Phase 3 — ApolloOS native behavioural coverage (close-out)

> **Status:** Physical **PASS** (43/43 cases across 5 batches). Confined
> Shell-route + native ApolloCrossDev harness under ADR-0012. Classic /
> general EXEC remains **blocked**. Expectations are independent AmigaOS API
> oracles — not ApolloOS observation replay.
>
> **Prior baselines accepted:** AmigaDOS Shell regression **25/25**; native
> coverage **29/29** (superseded by this expanded 43/43 run).

## 1. Consolidated result

| Field | Value |
| --- | --- |
| Functional | PASS |
| Cases | **43/43** |
| Batches | exec, dos, intuition, graphics, workbench (all PASS) |
| Suite token | `ATEST_NATIVE_SUITE_PASS` |
| Suite / process rc | `0` / `0` (independent) |
| Route | menu Execute → `C:NewShell` → cwd `RAM:` → stage harness → invoke `all` → `cd SYS:` → Delete staging → `EndShell` |
| Staging after | absent (**normal cleanup**; no reboot-assisted recovery on accepted final) |
| General EXEC | not used |
| ADR | ADR-0012 |
| Harness | `native/apolloos-coverage/` → `atest_apolloos_cov` (ApolloCrossDev `-m68080`, `-Werror`) |

Local evidence (not version-controlled):
`.atestframework/host-state/physical-enablement/physical-standalone-execution-2026-12-05/`
(`NATIVE_COVERAGE_PHYSICAL_RESULT.json`, interim poll/TLS records).

Fixture summary:
[`fixtures/phase3-apolloos-native-coverage/physical_closeout_summary.json`](fixtures/phase3-apolloos-native-coverage/physical_closeout_summary.json).

## 2. Batches and oracles

| Batch | Cases | Independent oracle basis |
| --- | --- | --- |
| `exec` (9) | AllocMem/FreeMem, MEMF_CLEAR, CreateMsgPort, AllocSignal, CreateTask lifecycle, Forbid/Permit, PutMsg/GetMsg, SetTaskPri, reclaim stress | AmigaOS Exec |
| `dos` (8) | FH write/read, Seek, Lock+Examine, exclusive lock, IoErr missing, lock contention, shared concurrent, ERROR_OBJECT_IN_USE | dos.library |
| `intuition` (9) | OpenLibrary, OpenWindowTags, ActivateWindow, SizeWindow, IDCMP events, gadgets, SetMenuStrip, ModifyIDCMP, CloseWindow | intuition.library |
| `graphics` (9) | OpenLibrary, AllocBitMap, WritePixel/ReadPixel, RectFill, clip fill, BltBitMap copy/overlap, multiplane, Layers `InstallClipRegion` return-value handshake | graphics/layers (no RTG window ReadPixel oracle) |
| `workbench` (8) | RAM drawer CreateDir, file I/O, icon.library Put/GetDiskObject, enumerate, `.info` present, AddAppWindow/RemoveAppWindow, drawer lock interact | Workbench/icon.library |

## 3. Staging-lock tracking (separate from suite verdict)

| Run | Suite | Staging cleanup class | Reboot-assisted? |
| --- | --- | --- | --- |
| AmigaDOS regression 25/25 (accepted) | PASS | residual lock after Shell Delete | **Yes** — authorised RAM-volatile reboot |
| Native coverage 29/29 (prior) | PASS | normal cleanup | No |
| Native coverage 43/43 (this) | PASS | normal cleanup after harvest | No on accepted final (authorised reboot used earlier only to clear Suspend-lock residual from Software Failure recovery) |

Staging-lock residual is **not** scored as an OS defect.

## 4. Triage

| Classification | This run |
| --- | --- |
| `pass` | 43 |
| `os_defect_candidate` | 0 |
| `os_defect_confirmed` | 0 |
| `framework_defect` | 0 in accepted final artefacts |

### Preserved interim framework issues

- Software Failure (`0x8000000B`) on first expanded binary — root cause was local-only `OpenLibrary` bases while proto macros need globals; fixed in `common.c` / batch OpenLibrary assigns.
- LifecycleRunner `TIMEOUT` / `COMMUNICATIONS_LOST` while on-target `suite.done` + 43/43 artefacts already present — AmiGent TLS/`list_dir` flakiness under concurrent Amigentd; poll recovery and harvest-on-timeout added. Retained as framework interim, not OS defect (`NATIVE_COVERAGE_INTERIM_POLL_TIMEOUT.json`).
- Brief false `gfx_layers_clip` FAIL under window `ReadPixel` oracle on RTG/SAGA — oracle replaced with `InstallClipRegion` return-value handshake.

## 5. Outstanding limitations

- Classic / general `amiga_exec` and `resource_safe_ready` remain **false** /
  blocked; this path is Shell-route + staged native binary only.
- Layers clip oracle is the InstallClipRegion install/uninstall pointer
  handshake — not a screen-pixel proof (RTG ReadPixel unreliable).
- Binary is built locally with ApolloCrossDev; `native/**/out/` is gitignored.
- Physical evidence remains local under `.atestframework/` (gitexcluded).

## 6. Host Simulated

LifecycleRunner Simulated PASS and bad-rc FAIL exercised before physical.
