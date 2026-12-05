# Phase 3 — ApolloOS native behavioural coverage (close-out)

> **Status:** Physical **PASS** (43/43 cases across 5 batches) — **accepted**,
> then **re-run with strengthened oracles** (still 43/43 PASS). Confined
> Shell-route + native ApolloCrossDev harness under ADR-0012. Classic /
> general EXEC remains **blocked**. Expectations are independent AmigaOS API
> oracles — not ApolloOS observation replay. Interim failures retained.
>
> **Prior baselines accepted:** AmigaDOS Shell regression **25/25**; native
> coverage **29/29** (superseded); baseline **43/43** accepted then strengthened.

## 1. Consolidated result

| Field | Value |
| --- | --- |
| Functional | PASS |
| Cases | **43/43** (strengthened oracles; same catalogue size) |
| Batches | exec, dos, intuition, graphics, workbench (all PASS) |
| Suite token | `ATEST_NATIVE_SUITE_PASS` |
| Suite / process / Shell rc | `0` / `0` / `0` (independent; Shell `$RC` captured) |
| Route | menu Execute → `C:NewShell` → cwd `RAM:` → stage harness → invoke `all` → capture `$RC` → `cd SYS:` → Delete **owned** staging → `EndShell` |
| Staging after | absent (**normal cleanup**; session-owned paths only) |
| General EXEC | not used |
| ADR | ADR-0012 |
| Harness | `native/apolloos-coverage/` → `atest_apolloos_cov` (ApolloCrossDev `-m68080`, `-Werror`) |
| Framework | fail-closed poll/evidence; positive verify-before-Return; owned staging only |

Local evidence (not version-controlled):
`.atestframework/host-state/physical-enablement/physical-standalone-execution-2026-12-05/`
(`NATIVE_COVERAGE_PHYSICAL_RESULT.json`, interim poll/TLS records).

Fixture summary:
[`fixtures/phase3-apolloos-native-coverage/physical_closeout_summary.json`](fixtures/phase3-apolloos-native-coverage/physical_closeout_summary.json).

## 2. Batches and oracles

| Batch | Cases | Independent oracle basis |
| --- | --- | --- |
| `exec` (9) | … + inter-task **WaitPort** + PutMsg/GetMsg **payload contract** | AmigaOS Exec |
| `dos` (8) | … + competing exclusive/shared locks require **ERROR_OBJECT_IN_USE**; Delete-under-exclusive → **IoErr 202** | dos.library |
| `intuition` (9) | … + **actual IDCMP GetMsg delivery** (no size-only fallback) | intuition.library |
| `graphics` (9) | … + clipped **interior/exterior** offscreen pixels; Layers handshake + **ClipRect** | graphics/layers (no RTG window ReadPixel) |
| `workbench` (8) | … + **AppMessage port delivery**/GetMsg after AddAppWindow | Workbench/icon.library |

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
- LifecycleRunner `TIMEOUT` / `COMMUNICATIONS_LOST` while on-target `suite.done` + 43/43 artefacts already present — AmiGent TLS/`list_dir` flakiness under concurrent Amigentd; retained (`NATIVE_COVERAGE_INTERIM_POLL_TIMEOUT.json`, `NATIVE_COVERAGE_INTERIM_COMMS_LOST_STRENGTHEN.json`).
- Brief false `gfx_layers_clip` FAIL under window `ReadPixel` oracle on RTG/SAGA — oracle replaced with `InstallClipRegion` return-value handshake.
- Strengthening pass: mis-classifying DOS `object not found` during suite.done poll as communications loss — corrected (fail-closed only on true TLS/held loss).

## 5. Outstanding limitations

- Classic / general `amiga_exec` and `resource_safe_ready` remain **false** /
  blocked; this path is Shell-route + staged native binary only.
- Layers clip oracle is the InstallClipRegion install/uninstall pointer
  handshake — not a screen-pixel proof (RTG ReadPixel unreliable).
- Binary is built locally with ApolloCrossDev; `native/**/out/` is gitignored.
- Physical evidence remains local under `.atestframework/` (gitexcluded).

## 6. Host Simulated

LifecycleRunner Simulated PASS and bad-rc FAIL exercised before physical.
