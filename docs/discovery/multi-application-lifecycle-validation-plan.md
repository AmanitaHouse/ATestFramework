# Multi-application lifecycle validation plan

Status: **live Sort attempt closed (`SETUP_FAILED` / CLEAN); independent review
corrections under offline-only gate on PR #54; no new live target authorised**.

## 1. Identity

- Objective: `MULTI_APPLICATION_LIFECYCLE_VALIDATION`
- Framework pin: `e8589aa5767e8c278d65e2e251120dd5b4fd276c` (PR #53 merge)
- Profile: `Q-amigaos31-a4000-workbench-newshell` (ADR-0015)
- Reclaim tolerance: **64** bytes (unchanged)
- Target budget: at most **two** fresh AmigaOS 3.1 A4000 disposables
  (one per workload), sequential, one `ManagedSession` and one boot each

This objective does **not** reopen ApolloExplorer FreeArgs runtime comparison,
modify the workstation firewall, install Hyper-V, or contact physical ApolloOS.

## 2. Workloads (offline-confirmed)

Clean Commodore base `D:\Development\per\amiga\A4000Test\DH0` contains:

| Utility | Path | Size | SHA-256 (prefix) | Provenance |
| --- | --- | --- | --- | --- |
| Sort | `C/Sort` | 1980 | `DF1E158E897AB6C0…` | Commodore AmigaOS 3.1 Workbench disk utility |
| Copy | `C/Copy` | 5580 | `930F081B7DBDCAE9…` | Commodore AmigaOS 3.1 Workbench disk utility |

Neither requires network listeners, discovery broadcasts or external
connectivity. AmiGent remains the existing loopback-only control channel.

### 2.1 Sort contract

- Exact admitted command:
  `C:Sort FROM RAM:atest/lifecycle-disposable/unsorted.txt TO RAM:atest/lifecycle-disposable/sorted.txt`
- Fixture (prepare `write`): lowercase Latin-1 lines
  `delta`, `alpha`, `charlie`, `bravo` separated by LF
- Independent oracle: lexicographic ascending order
  `alpha`, `bravo`, `charlie`, `delta` + trailing LF
- Functional assertion: destination file bytes equal the oracle

### 2.2 Copy contract

- Exact admitted command:
  `C:Copy FROM RAM:atest/lifecycle-disposable/source.bin TO RAM:atest/lifecycle-disposable/dest.bin`
- Fixture: 32 deterministic bytes `0x00..0x1f`
- Independent oracle: byte-identical destination
- Functional assertion: destination file bytes equal the source fixture

## 3. Framework extensions (narrow)

- Admit the two exact utility commands on the disposable lifecycle allowlist.
- Admit prepare `write` only under the owned session path
  `RAM:atest/lifecycle-disposable/`.
- Treat utility route success as `rc == 0` (stdout not an Echo/Avail oracle).
- Retain retrieved destination bytes for `file_bytes_equals` assertions.
- Objective grant for `MULTI_APPLICATION_LIFECYCLE_VALIDATION` includes
  qualification commands plus the two utility commands.

No unrestricted EXEC. No `C:Avail`-only substitute.

## 4. Offline gates before provisioning

- Non-editable install of framework pin `e8589aa`.
- Unit coverage for admission, prepare write refusal outside session path,
  defective/incorrect content assertions, cleanup and reclaim paths as
  exercised by the offline harness.
- Offline LifecycleRunner → inspect → assess regressions for:
  successful Sort; incorrect Sort output; failed cleanup; excess reclaim;
  admission refusal of an unlisted command.

## 5. Live sequence

1. Protected-state snapshot (before).
2. Provision target A (Sort); qualify; sealed app-ready; run Sort lifecycle;
   disposition; verified teardown; zero WinUAE; endpoint free.
3. If control outcome is `FUNCTIONAL_PASS` or authentic reclaim-only failure
   with complete evidence, provision target B (Copy) under the same rules.
4. Shared framework/admission/qualification/ownership/evidence/teardown
   failure stops without consuming the second target as a retry.
5. Protected-state snapshot (after); focused review PR; update STATE/roadmap.

## 6. Preservation

Preserve authority anchor, historical targets/holds/evidence, AE binaries,
release tags, `qualified-3` CLEAN control, and the 64-byte tolerance.
