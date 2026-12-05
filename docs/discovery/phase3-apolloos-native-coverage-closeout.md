# Phase 3 — ApolloOS native behavioural coverage (close-out)

> **Status:** Physical **PASS** (**48/48** cases across 5 batches) under sustained
> dual-run ADR-0012 automation. Strengthened 43/43 accepted and retained as the
> prior baseline; catalogue expanded with concurrent/reclaim, OS IDCMP, and
> OS AppWindow drop. AmigaDOS **25/25** baseline retained. Classic / general
> EXEC remains **blocked**. Failed attempts preserved locally (not masked).

## 1. Consolidated result

| Field | Value |
| --- | --- |
| Functional | PASS |
| Cases | **48/48** (dual run both PASS; Shell `$RC`=`process_rc`=`0`) |
| Batches | exec, dos, intuition, graphics, workbench (all PASS) |
| Suite token | `ATEST_NATIVE_SUITE_PASS` |
| Suite / process / Shell rc | `0` / `0` / `0` (formal PASS requires Shell `$RC` agreement) |
| Repeated runs | 2× PASS with measured free-bytes recovery |
| Route | menu Execute → `C:NewShell` → verify full command text in active Shell → cwd `RAM:` → stage harness → invoke `all` → host OS input for gadget/menu/AppWindow → capture `$RC` → `cd SYS:` → Delete **session-owned** staging → `EndShell` |
| Staging after | absent (**normal cleanup**; `session.owned` + host ledger) |
| Event classes | SYNTHETIC AppMessage PutMsg retained; OS_GENERATED close-gadget, MENUPICK, AppWindow drop |
| General EXEC | not used |
| ADR | ADR-0012 |
| Harness | `native/apolloos-coverage/` → `atest_apolloos_cov` (ApolloCrossDev `-m68080`, `-Werror`) |
| Prior baselines | AmigaDOS **25/25**; native **29/29** then **43/43** strengthened (accepted) |

Local evidence (not version-controlled):
`.atestframework/host-state/physical-enablement/physical-standalone-execution-2026-12-05/`
(`NATIVE_COVERAGE_PHYSICAL_RESULT.json`, `NATIVE_COVERAGE_FAILED_ATTEMPT_*.json`, run logs).

Fixture summary:
[`fixtures/phase3-apolloos-native-coverage/physical_closeout_summary.json`](fixtures/phase3-apolloos-native-coverage/physical_closeout_summary.json).

## 2. Batches and oracles

| Batch | Cases | Independent oracle basis |
| --- | --- | --- |
| `exec` (11) | … + concurrent worker Signals; repeated AllocMem/FreeMem AvailMem recovery | AmigaOS Exec |
| `dos` (8) | … + competing locks → ERROR_OBJECT_IN_USE; Delete-under-exclusive → IoErr 202 | dos.library |
| `intuition` (11) | … + OS close-gadget `IDCMP_CLOSEWINDOW`; OS `IDCMP_MENUPICK` | intuition.library |
| `graphics` (9) | … + clipped interior/exterior; Layers + ClipRect | graphics/layers |
| `workbench` (9) | SYNTHETIC AppMessage baseline **and** OS AppWindow drop (`am_NumArgs>=1`) | Workbench/icon.library |

## 3. Staging-lock tracking (separate from suite verdict)

| Run | Suite | Staging cleanup class | Reboot-assisted? |
| --- | --- | --- | --- |
| AmigaDOS regression 25/25 (accepted) | PASS | residual lock after Shell Delete | **Yes** — authorised RAM-volatile reboot |
| Native coverage 43/43 (accepted) | PASS | normal cleanup | No on accepted final |
| Native coverage 48/48 dual (this) | PASS | normal cleanup; session-owned delete only | No |

## 4. Triage

| Classification | This run |
| --- | --- |
| `pass` | 48 |
| `os_defect_candidate` | 0 in accepted dual-run final |
| `os_defect_confirmed` | 0 |
| `framework_defect` | 0 in accepted final |

### Preserved failed attempts (not masked)

Local `NATIVE_COVERAGE_FAILED_ATTEMPT_*.json` retains earlier misses (bool-gadget hit testing, close-gadget wrong side, AppWindow icon not visible / drop miss, SSL digest/record-layer interruptions, write_file str/bytes). Subsequent PASS does not delete those artefacts.

## 5. Outstanding limitations

- Classic / general `amiga_exec` and `resource_safe_ready` remain **false** / blocked.
- Layers clip oracle remains InstallClipRegion handshake (not RTG ReadPixel proof).
- Binary built locally with ApolloCrossDev; `native/**/out/` gitignored.
- Physical evidence remains local under `.atestframework/` (gitexcluded).

## 6. Host Simulated

LifecycleRunner Simulated PASS and bad-rc FAIL exercised before physical.
