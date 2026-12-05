# Phase 3 — small ApolloOS AmigaDOS regression suite (close-out)

> **Status:** Suite **PASS** (5/5). Confined Shell-route + LifecycleRunner.
> Classic / general EXEC remains **blocked**.

## 1. Consolidated result

| Field | Value |
| --- | --- |
| Functional | PASS |
| Infrastructure | COMPLETED |
| Suite token | `ATEST_DOS_SUITE_PASS` |
| Suite rc | `0` |
| Route | menu Execute → `C:NewShell` → cwd `RAM:` → per-case `C:Execute` → `EndShell` → staging delete |
| Staging after | absent |
| General EXEC | not used |
| ADR | ADR-0012 |

## 2. Cases

| Case | Independent expectation | Result |
| --- | --- | --- |
| `echo_output_rc` | `C:Echo ATEST_ORACLE_OK` → stdout `ATEST_ORACLE_OK`, rc 0 | PASS |
| `file_create_read_copy` | create/read/copy body `ATEST_FILE_BODY` on both files, rc 0 | PASS |
| `file_rename_delete` | rename then delete; neither name remains, rc 0 | PASS |
| `dir_create_enumerate` | MakeDir + file; enumeration contains `f.txt`; body match; rc 0 | PASS |
| `missing_object_error` | `C:Delete` missing object → non-zero WARN/ERROR class (rc 10) | PASS |

## 3. ApolloOS defects

None observed against the independent oracles above.

## 4. Test-design notes (not OS defects)

- Missing-object negative case uses **`C:Delete`** of a missing path. An earlier
  draft used `C:Type`, which risked interactive requesters / script hang under
  Shell `Execute`; that was a harness design issue, not scored as an ApolloOS
  behavioural failure.
- Host TLS fail-closed noise occurred on interrupted attempts; resume + owned
  staging clear recovered. Not attributed to AmigaDOS command behaviour.

## 5. Host Simulated

LifecycleRunner Simulated PASS and bad-rc FAIL cases exercised before physical.
