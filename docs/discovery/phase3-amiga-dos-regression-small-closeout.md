# Phase 3 — ApolloOS AmigaDOS regression suite (close-out)

> **Status:** Expanded suite **PASS** (25/25) — **operator-accepted**. Confined
> Shell-route + LifecycleRunner under ADR-0012. Classic / general EXEC remains
> **blocked**. Expectations are independent AmigaDOS documentation oracles —
> not ApolloOS observation replay. Native library coverage continues in
> [`phase3-apolloos-native-coverage-closeout.md`](phase3-apolloos-native-coverage-closeout.md).

## 1. Consolidated result

| Field | Value |
| --- | --- |
| Functional | PASS |
| Cases | **25/25** |
| Suite token | `ATEST_DOS_SUITE_PASS` |
| Suite rc | `0` |
| Route | menu Execute → `C:NewShell` → cwd `RAM:` → per-case `C:Execute` → `cd SYS:` → Delete staging → `EndShell` |
| Staging after | absent (Shell delete and/or RAM-volatile reboot-clear) |
| General EXEC | not used |
| ADR | ADR-0012 |
| Severity | **rc 10 = ERROR** (0–4 OK, 5–9 WARN, 10–19 ERROR, 20+ FAILURE) |

Evidence:
`.atestframework/host-state/physical-enablement/physical-standalone-execution-2026-12-05/`
(`DOS_REGRESSION_PHYSICAL_RESULT.json`, `DOS_REGRESSION_HOST_TESTS.json`,
`DOS_REGRESSION_EXPANDED_CLOSEOUT.json`).

## 2. Batches

| Batch | Cases | Result |
| --- | --- | --- |
| `baseline` | Echo oracle, create/copy, rename/delete, MakeDir, missing Delete+Copy | PASS |
| `fs_edge` | empty file, binary copy, nested dirs, spaces in names, case-insensitive lookup, overwrite | PASS |
| `shell` | redirect, absolute `C:`, multi-arg Echo, quoting, local `Set`/`$var` | PASS |
| `script` | IF EXISTS true/false, FAILAT continuation, QUIT marker, IF/ELSE | PASS |
| `lifecycle` | repeated create/delete, directory lock release, script completion, RAM reclaim | PASS |

## 3. Severity correction

Prior text labelled missing-object rc 10 as “WARN/ERROR”. Documented AmigaDOS
classes assign **rc 10–19 to ERROR**. `severity_label(10) == "ERROR"`. The
`missing_object_error` case records `severity_rc10: ERROR` in evidence; final
run mapped missing Copy to rc 10 (ERROR).

## 4. Triage

| Classification | This run |
| --- | --- |
| `pass` | 25 |
| `os_defect` | 0 |
| `framework_defect` | 0 (interim races fixed before acceptance) |

Framework fixes applied during expansion (not scored as OS defects): per-case
completion markers; Echo keyword collision (`FIRST`); empty-file host seed;
staging write-lock residual cleared by Shell `cd SYS:` + Delete and reboot-clear
of volatile RAM staging when required.

## 5. Host Simulated

LifecycleRunner Simulated PASS and bad-rc FAIL exercised before physical.
