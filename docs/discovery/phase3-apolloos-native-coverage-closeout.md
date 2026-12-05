# Phase 3 — ApolloOS native behavioural coverage (close-out)

> **Status:** Physical **PASS** (29/29 cases across 5 batches). Confined
> Shell-route + native ApolloCrossDev harness under ADR-0012. Classic /
> general EXEC remains **blocked**. Expectations are independent AmigaOS API
> oracles — not ApolloOS observation replay.
>
> **Prior baseline accepted:** AmigaDOS Shell regression **25/25**
> ([`phase3-amiga-dos-regression-small-closeout.md`](phase3-amiga-dos-regression-small-closeout.md);
> acceptance note
> [`phase3-amiga-dos-regression-accepted.md`](phase3-amiga-dos-regression-accepted.md)).

## 1. Consolidated result

| Field | Value |
| --- | --- |
| Functional | PASS |
| Cases | **29/29** |
| Batches | exec, dos, intuition, graphics, workbench (all PASS) |
| Suite token | `ATEST_NATIVE_SUITE_PASS` |
| Suite rc | `0` |
| Route | menu Execute → `C:NewShell` → cwd `RAM:` → stage harness → invoke `all` → `cd SYS:` → Delete staging → `EndShell` |
| Staging after | absent (**normal cleanup**; no reboot-assisted recovery) |
| General EXEC | not used |
| ADR | ADR-0012 |
| Harness | `native/apolloos-coverage/` → `atest_apolloos_cov` (ApolloCrossDev `-m68080`, `-Werror`) |

Local evidence (not version-controlled):
`.atestframework/host-state/physical-enablement/physical-standalone-execution-2026-12-05/`
(`NATIVE_COVERAGE_PHYSICAL_RESULT.json`, `NATIVE_COVERAGE_DEBUG.json`,
`NATIVE_COVERAGE_HOST_TESTS.txt`, interim first-attempt record).

## 2. Batches and oracles

| Batch | Cases | Independent oracle basis |
| --- | --- | --- |
| `exec` | AllocMem/FreeMem reclaim, MEMF_CLEAR, CreateMsgPort, AllocSignal, CreateTask+Signal lifecycle, Forbid/Permit | AmigaOS Exec documentation |
| `dos` | Open/Write/Read/Close, Seek BEGINNING/CURRENT/END, SHARED Lock+Examine, EXCLUSIVE Lock, IoErr 205 on missing Open | dos.library / AmigaDOS error codes |
| `intuition` | OpenLibrary, OpenWindowTags, ActivateWindow, SizeWindow, IDCMP events, CloseWindow | intuition.library |
| `graphics` | OpenLibrary, AllocBitMap, WritePixel/ReadPixel, RectFill, clip-region fill, BltBitMap copy | graphics.library |
| `workbench` | RAM drawer CreateDir, file I/O, icon.library open, Put/GetDiskObject, enumerate note.txt, `.info` present | Workbench/icon.library + RAM: drawer semantics |

## 3. Staging-lock tracking (separate from suite verdict)

| Run | Suite | Staging cleanup class | Reboot-assisted? |
| --- | --- | --- | --- |
| AmigaDOS regression 25/25 (accepted) | PASS | residual lock after Shell Delete | **Yes** — authorised RAM-volatile reboot cleared `RAM:atest-apollo-regress` |
| Native coverage 29/29 | PASS | staging absent after Shell Delete + host delete | **No** — `cleanup_class=normal_cleanup` |

Staging-lock residual is **not** scored as an OS defect. Suite PASS/FAIL is
decided from batch oracles before cleanup classification. Reboot remains
ADR-0005 / ADR-0012 material scope (not routine recovery).

## 4. Triage

| Classification | This run |
| --- | --- |
| `pass` | 29 |
| `os_defect` | 0 |
| `framework_defect` | 0 in accepted final run |

### Preserved interim framework failure

First LifecycleRunner attempt (same objective, before the successful run)
ended `functional=NOT_EXECUTED`, `infrastructure=COMMUNICATIONS_LOST`,
`cleanup=CLEANUP_WITHHELD` with empty batches — **no SUT exercise**. Retained
as an interim framework/communications failure, not an OS defect. Direct
adapter invoke and a subsequent LifecycleRunner run both completed PASS with
normal staging cleanup.

## 5. Outstanding limitations

- Classic / general `amiga_exec` and `resource_safe_ready` remain **false** /
  blocked; this path is Shell-route + staged native binary only.
- Workbench coverage is RAM drawer + icon.library round-trip — not full
  AppWindow / drawer-open UI choreography beyond Shell establish.
- Graphics clip oracle uses explicit fill bounds (layer-less RastPort), not a
  full Layers clip-rect install.
- Intuition activation may be satisfied via `WFLG_WINDOWACTIVE` **or**
  `IDCMP_ACTIVEWINDOW` (documented alternate observation).
- Binary is built locally with ApolloCrossDev; `native/**/out/` is gitignored.
- Physical evidence remains local under `.atestframework/` (gitexcluded).

## 6. Host Simulated

LifecycleRunner Simulated PASS and bad-rc FAIL exercised before physical.
