# Phase 5 — Independent Disposable Target Admission and Genuine AmigaOS 3.1 Demonstration

> **Status:** Returned for operator merge review under `INDEPENDENT_DISPOSABLE_TARGET_ADMISSION` ([`ADR-0012`](../adr/0012-objective-level-operator-authorisation.md)).  
> **Architectural decision:** [`ADR-0014`](../adr/0014-independent-disposable-target-registration-and-admission.md)  
> **Target provisioning guide:** [`../targets/amigaos31-independent-disposable-provisioning.md`](../targets/amigaos31-independent-disposable-provisioning.md)  
> **Consumer workflow:** [`../../examples/amigaos31-independent-consumer/`](../../examples/amigaos31-independent-consumer/README.md)  
> **Code revision built and executed:** `fafc378141e578ea79b583a02677c41466e625d2` (`0.1.0rc3.dev0`, wheel SHA-256 `2f2286479662006043ca17160dd716826e15b92c3c9de29932145ac47b400461`; distinct from published `0.1.0rc2` wheel SHA-256 `65b247e7c2daa5bdd6a02981bbb46407cd696cfcac0bde86723c1c805aa28225`)  
> **Retained acceptance fixture:** [`fixtures/independent-disposable-target-admission/genuine-demo-fafc3781.json`](fixtures/independent-disposable-target-admission/genuine-demo-fafc3781.json)

---

## 1. Summary of Achieved Outcome

The single-disposable-machine architectural restriction demonstrated during `AMIGAOS_REFERENCE_CONSUMER_WORKFLOW` (`disposable-amigaos-a4000` hardcoded on `127.0.0.1:16801`) has been removed through a reusable, fail-closed host-side target registration and admission layer ([`ADR-0014`](../adr/0014-independent-disposable-target-registration-and-admission.md)):

1. **Host-registered target authority (`atestframework.admit.disposable_registry`):**
   - Binds stable `machine_id`, verified emulator executable (`SHA-256`), verified emulator configuration (`SHA-256`), complete writable storage mount inventory, read-only media inventory, explicit provisioning provenance (`cloned_from_held_target == False`), fixed `authoritative_disposition_dir`, dedicated loopback endpoint, `ManagedSession` process/endpoint ownership, and explicit objective authorisation grants (`ObjectiveAuthorisationGrant`).
   - Consumer `TargetConfig` selects `registered_target` and cannot supply its own admission authority (`objective_authorised`), loopback port overrides, or `--state-dir` disposition bypass directories.
   - Loopback bypass guards (`require_registered_disposable_for_loopback`) close alternative real-target adapters (`confined_echo_shell`, `PhysicalDosRegressionAdapter`, `PhysicalNativeCoverageAdapter`) against unverified loopback contact.
2. **WinUAE configuration and live-process verification (`atestframework.session.winuae`, `atestframework.session.cli`):**
   - Extracts all writable mounts (`filesystem2`, `filesystem`, `uaehf*`, `hardfile2`, `hardfile`, non-write-protected `floppy0..3`, `statefile*`, `flash_file`, `rtc_file`, `tape0`, `sd0`) and rejects host automount flags, GUI/debugger flags, relative paths, undeclared mounts, symbolic links, Windows NTFS junctions/reparse points (`FILE_ATTRIBUTE_REPARSE_POINT`), nested directory link escapes, and storage overlap against any registered target or protected sentinel.
   - Verifies live `ManagedSession` PID, OS `creation_token`, endpoint listener ownership, and OS command-line `.uae` configuration identity before contact.
3. **Independent AmigaOS 3.1 provisioning (`tools/provision_amigaos31_disposable_target.py`):**
   - Provisions a dedicated disposable AmigaOS 3.1 A4000 environment (`amigaos31-a4000-indep-5` on `127.0.0.1:16806`) using standalone 64-bit WinUAE 6.0.3.0 (`D:\Program Files\WinUAE\winuae64.exe`), shared read-only Kickstart 40.68 ROM (`amiga-os-310-a4000.rom`), clean Commodore AmigaOS 3.1 system files (363 files copied from read-only `A4000Test\DH0` with workstation customisations `S/UserStartup`, `S/sasc`, and `WBStartup/StormScreenManager*` excluded), `C:amigentd`, a fresh per-target 128-bit key, and pure Amiga LF (`\n`) `S:UserStartup` (no pre-opened interactive Shell).
4. **Genuine bounded execution, independent `Avail` oracle, 9-artefact inspection, and honest Stage-8 reclaim finding:**
   - Executed from a **non-editable wheel installation** of exact commit `fafc378141e578ea79b583a02677c41466e625d2` (`0.1.0rc3.dev0`) with `PYTHONPATH` unset.
   - Verified live AmigaOS 3.1 runtime (`Kickstart 40.68`, `Exec 40.10`, `graphics.library 40.24`, `bsdsocket.library 4.1`, `68040`, 2 MiB Chip + 8 MiB Fast RAM, `amigentd` capabilities `sysinfo`, `volumes`, `tasks`, `list_dir`, `screen_text`, `ui_tree`, `verified_healthy` Workbench desktop, `interactive_shell_tasks: []`).
   - Executed bounded `C:Avail` (`avail 40.1`) through `Workbench / Execute command... -> NewShell -> C:Execute -> EndShell` (Kickstart 40.68 ROM-resident `NewShell` fallback when `C:NewShell` is absent from disk).
   - **Stage 6 (`evaluate_assertions`):** `avail_memory_table_valid` and `output_contains` **completed and satisfied** against live `C:Avail` output (`Chip: 2,022,384 + 70,672 = 2,093,056`; `Fast: 7,429,536 + 959,072 = 8,388,608`; `Total: 9,451,920 + 1,029,744 = 10,481,664`).
   - **Stage 7 & Stage 8 durable artefacts:** All **9 durable retained lifecycle artefacts** (`artefact_count: 9`, `verified_artefact_digests: 9`, `evidence_completeness: COMPLETE`) were persisted and independently verified (`target_health.healthy == true`, `process_termination.classification == ORDERLY`, `filesystem.presence_status == confirmed_absent` for `RAM:atest/lifecycle-disposable/`).
   - **Stage 8 (`cleanup_and_verify`) genuine reclaim observation:** Cold-boot baseline `sysinfo.total_free` was `9,556,400` bytes; transient active-Shell `Avail` total free was `9,451,920` bytes (~104.5 KiB transient Shell/console footprint); post-`EndShell` and `RAM:` cleanup `sysinfo.total_free` returned to `9,554,920` bytes (`reclaim_delta_bytes = 1,480` bytes). Because the sealed `ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES = 64` clamp is preserved unweakened (`ADR-0013`, `ADR-0014`), Stage 8 recorded `CLEANUP_FAILED` and overall `FunctionalVerdict.FAIL`, durably tainted `amigaos31-a4000-indep-5`, and immediately blocked the subsequent invocation with `PREREQUISITE_BLOCKED` before target contact.
   - **Verified `ManagedSession` teardown:** `winuae64.exe` (`pid=28480`) exited cleanly (`WM_CLOSE`, `exit_code=0`, `process_gone=true`, `descendants_gone=true`, `endpoint_released=true`, `TeardownReport.verified == true`).

---

## 2. Epistemic Distinction and Comparison with ApolloOS (`AGENTS.md` §2)

| Observation / Category | Independently Verified Measurement | Epistemic Status |
| --- | --- | --- |
| Historical held target (`disposable-amigaos-a4000`, port `16801`) | Refused before launch (`TAINTED`, run `289d6efd`, `209,728`-byte `ApolloExplorerSrv` / ApolloOS `NewShell` reclaim failure); `disposable-amigaos-a4000.json` SHA-256 `6d56a4fd9cc734c021981e0c61e6873a97a7711481a4554705558dc956f7928b` identical before and after | **Independently verified observation** |
| Provisioning discovery (AmigaDOS LF line endings) | Initial boot check (`amigaos31-a4000-indep-1`) showed Windows CRLF (`\r\n`) in `S:UserStartup` caused AmigaDOS `ReadArgs` to reject `QUIET\r`; enforcing pure LF (`\n`) in `provision_amigaos31_disposable_target.py` brought `amigentd` up cleanly in ~3 seconds | **Independently verified observation** |
| Bounded capability limitation vs `C:Avail` | `observe_amiga_dos_command` remains locked to `C:Echo ATEST_ORACLE_OK` (refused `C:Avail` with exit `1`); `amiga_exec` remains blocked (exit `1`); `observe_application_lifecycle` admits only `{"C:Echo ATEST_ORACLE_OK", "C:Avail"}` | **Accepted decision (`ADR-0014`) & verified observation** |
| Commodore AmigaOS 3.1 `NewShell -> C:Avail -> EndShell` memory reclamation | Across two separate newly provisioned Commodore AmigaOS 3.1 targets (`indep-4` run `bae2f9cd` and `indep-5` run `3134c1b5`), cold-boot `baseline_free_bytes` was identically `9,556,400` and post-cleanup `final_free_bytes` was identically `9,554,920` (`Δ = 1,480` bytes; ~103.0 KiB of ~104.5 KiB transient Shell footprint reclaimed, vs `209,728`-byte per-run leak on ApolloOS R9.2) | **Independently verified observation** |
| Cause of the 1,480-byte retention on Commodore AmigaOS 3.1 | Consistent with one-time cold-boot resident state allocated on the first `Workbench / Execute a File` or `CON:` / `NewShell` invocation since boot, vs per-invocation retention; **not** assumed to be one or the other without a separate multi-invocation diagnostic objective, and **not** masked by pre-warming or widening the 64-byte clamp | **Explicitly surfaced open diagnostic distinction (not silently resolved)** |

---

## 3. Pre-Launch Negatives and Automated Regression Coverage

### 3.1 Live Consumer Workflow Pre-Launch & Post-Hold Checks (`genuine-demo-fafc3781.json`)

| Check | Observed Result |
| --- | --- |
| Non-editable wheel verification (`0.1.0rc3.dev0` vs `0.1.0rc2`) | `editable: false`, `wheel_sha256: 2f228647...` != `65b247e7...` (`distinct_from_rc2: true`), loaded from consumer venv `site-packages` with `PYTHONPATH` unset |
| Historical `disposable-amigaos-a4000` (`TAINTED`) | Refused pre-launch (`exit_code: 1`, `admissible: false`); file SHA-256 preserved byte-for-byte |
| Existing `observe_amiga_dos_command` with `C:Avail` (`limitation_dos_avail.json`) | Refused (`exit_code: 1`: admits only `C:Echo ATEST_ORACLE_OK`) |
| Prohibited general `EXEC` (`prohibited_exec.json`) | Refused (`exit_code: 1`: physical `EXEC` operation `amiga_exec` is blocked) |
| Disposition bypass via `--state-dir` (`state_dir_bypass_attempt`) | Refused (`exit_code: 1`, `bypass_targets_created: false`) |
| Execution outside `ManagedSession` (`outside_managed_session_attempt`) | Refused (`exit_code: 1`, `infrastructure: PREREQUISITE_BLOCKED`, `functional: NOT_EXECUTED`) |
| Follow-up execution after Stage-8 `TAINTED` (`post_taint_prerequisite_blocked_check`) | Refused before contact (`exit_code: 1`, `infrastructure: PREREQUISITE_BLOCKED`, `functional: NOT_EXECUTED`) |

### 3.2 Automated Host Regression Suite (`tests/unit/test_independent_disposable_admission.py`)

15 automated tests exercise the real admission, WinUAE configuration parser, filesystem alias detector, `ManagedSession` ownership verifier, loopback adapter guards, and `Avail` oracle across:

1. Correctly registered independent environment (pre-launch + live session + CLI selection).
2. Unknown, conflicting, and protected-sentinel target identities.
3. Existing `TAINTED` target refusal before launch (`disposable-amigaos-a4000` protection).
4. Attempted disposition bypass through `--state-dir`, consumer `TargetConfig`, `LifecycleRunner`, or workload renaming.
5. Shared, parent/child overlapping, symbolic-linked, Windows junction/reparse-point aliased, or nested-link-escaping writable storage, plus cloned-provenance refusal (while allowing shared read-only Kickstart ROMs).
6. Missing, modified, or unverifiable `.uae` / emulator binaries (`use_gui!=no`, `bsdsocket_emu!=true`, `automount_*=true`, `use_debugger=true`, undeclared hardfiles/floppies/savestates, relative paths).
7. Wrong loopback host/port or occupied endpoint (refused without terminating foreign listeners).
8. Missing, stale, dead-PID, mismatched `creation_token`, or mismatched `.uae` command-line `ManagedSession` records, plus active self-lock vs prior-taint isolation.
9. Missing objective authorisation, consumer `objective_authorised` self-grant refusal, unpermitted capability/command refusal, and loopback bypass refusal on `confined_echo_shell`, `PhysicalDosRegressionAdapter`, and `PhysicalNativeCoverageAdapter`.
10. Session-record and disposition persistence failures failing closed while still completing verified process teardown.
11. Verified `ManagedSession` teardown across completion and failure while preserving unrelated processes.
12. Deterministic `C:Avail` table conservation oracle (`parse_amigaos_avail_output`, `evaluate_avail_oracle`, `avail_memory_table_valid`).

---

## 4. Preserved Assets and Governance Compliance

- Published tags and releases `v0.1.0rc1` and `v0.1.0rc2` are untouched.
- Historical acceptance fixtures, ApolloOS 138-case baseline, and product defect records (`phase3-apolloos-newshell-reclaim-defect.md`, ApolloExplorer run `289d6efd`) are untouched.
- Authoritative `TAINTED` disposition for `disposable-amigaos-a4000` (`6d56a4fd9cc734c021981e0c61e6873a97a7711481a4554705558dc956f7928b`) and the newly tainted `amigaos31-a4000-indep-5` disposition record are preserved untouched without reset.
- Zero physical target contact, zero unrestricted `EXEC`, zero parallel orchestration, and zero lingering `winuae*` processes.
