# AmigaOS 3.1 Reclamation Diagnosis (A4000)

> **Status:** **Closed** (2026-12-07). Diagnosis executed under `AMIGAOS31_RECLAMATION_DIAGNOSIS` ([`ADR-0012`](../adr/0012-objective-level-operator-authorisation.md), [`ADR-0014`](../adr/0014-independent-disposable-target-registration-and-admission.md)); merged as `98370ab` (PR #46, reviewed head `afead2a`). The 120-byte framework cleanup defect is accepted as identified and corrected; the structural identity and legitimacy of the remaining 1,360 bytes remain unresolved. Run `c16114d2` keeps its actual outcome (`CLEANUP_FAILED`) and `indep-7` remains held `TAINTED`. Successor: `AMIGAOS31_EXECUTION_ENVIRONMENT_QUALIFICATION`. Sections 1 to 3 (offline findings, corrections and the pre-registered plan) were committed and pushed as `f1faaea` **before** any emulator launch under this objective and are not revised after execution. Results are in section 4. Section 5 supersedes the acquisition behaviour described in section 2.1 for future runs; the live evidence in section 4 is unchanged.
> **Base revision:** `main` `1c9d85f` (PR #45, which closed `FRESH_DISPOSABLE_LIVE_ACCEPTANCE` with outcome `REJECTED`).
> **Diagnostic only:** nothing in this record is an application acceptance result.

The objective is to determine which operations and retained resources produce the 1,480-byte reclamation shortfall, reproduced consistently on `indep-4`, `indep-5` and `indep-6` (run `3f9056f2`: baseline 9,556,400, final 9,554,920). The 64-byte acceptance tolerance stays unchanged.

---

## 1. Offline investigation

Each finding is labelled as **verified** (read in the code or measured in retained evidence) or **inference**.

### 1.1 Measurement path

| Point | Implementation | Observation |
| --- | --- | --- |
| Runtime verification | `DisposableLifecycleAdapter.capture_baseline` → `verify_disposable_runtime_environment` | Reads `sysinfo`, `volumes`, screen text, the UI tree, the `RAM:` listing and `tasks`, with the **screen link open** (verified). |
| Stage 3 baseline | `read_resources()` → `measure_via_channel` | A fresh connection; `free_bytes = sysinfo.total_free`, read after the screen link has closed (verified). |
| Stage 4 prepare | `prepare()` | Returns `self.free_bytes`, the cached Stage 3 value. No fresh read is taken (verified). |
| Stage 5 execute | `execute()` → `_run_route` → `run_echo_shell_route` | Observes health, filesystem and termination, then takes a fresh read (verified). |
| Stage 8 cleanup | `cleanup()` → `read_resources()`; `verify_cleanup(baseline)` | A fresh read compared with the Stage 3 value, \(|\Delta| \le\) the sealed tolerance (verified). |

**Why the Stage 4 value is cached (verified):** `prepare` reports `free_bytes` from adapter state, which was last set by the Stage 3 read. Preparation never read resources. The value is a cached copy, not an observation, and the diagnostic plan below takes fresh readings instead without changing the Stage 4 payload semantics.

**How `sysinfo` measures (verified, from the amigentd audit):** `chip_free`, `fast_free`, `total_free` and the two `*_largest` values come from `AvailMem` without `Forbid()`. `fast_free` and `total_free` are read after the reply buffer (`AllocVec(4096)`, 4,104 bytes) exists, so every reading includes it equally. Each connection is served by a new "amigentd channel" process (16 KB stack, its own `bsdsocket` opening), released asynchronously when the connection closes.

### 1.2 Resources created by the framework and AmiGent

| Resource | Created by | Removed by | Owner |
| --- | --- | --- | --- |
| `RAM:atest` (workspace parent) | `prepare` (AmigaDOS `MakeDir` is not `mkdir -p`) | **never**, before this objective (verified defect) | Framework, only when observed absent and created by the run |
| `RAM:atest/lifecycle-disposable/` | `prepare` | `cleanup` | Framework (session-owned) |
| `RAM:atest/lifecycle-disposable/owned-marker` (20 bytes) | `prepare` | `cleanup` | Framework (session-owned) |
| `RAM:atest-apollo-behav/` with `script`, `stdout`, `rc` | Echo Shell route `S1`/`S2`, and the Shell's redirection | Route `C1`, verified absent at `C2` | Framework (route-owned; a pre-existing drawer is refused) |
| A Shell process and console window | Workbench menu "Execute Command" / `NewShell`, inside the route | `EndShell`, verified by task observation | Framework-initiated, OS-owned |
| `amigentd-<n>.tmp` | amigentd `WRITE` (temporary name, then renamed) | amigentd | AmiGent, transient |
| Channel processes, reply buffers, screen-picture buffers, the "amigentd probe" helper | amigentd per connection | amigentd at close (asynchronous) | AmiGent, transient |

No executable or helper tool is uploaded by this route (verified: the only `put_bytes` writes are the marker and the route script). amigentd itself is started by `S:UserStartup` before the baseline and is system-owned for this purpose.

### 1.3 Findings

1. **Workspace parent left behind (verified framework cleanup defect).** `RAM:atest` is created after the Stage 3 baseline and never removed. Its allocation is therefore inside the reclamation requirement, but no framework path ever releases it. The earlier investigation (`7239dc09`) measured a residual of about 120 bytes for it. That is an inference for this configuration until measured (H1).
2. **Persistent framework resources in the requirement (verified).** The parent is the only persistent framework resource created after the baseline. It is not a legitimate persistent resource: nothing needs it after cleanup. It is corrected by removal (section 2), not by exclusion from the calculation.
3. **Temporary tools (verified by code).** The route removes its staging drawer and verifies its absence; no tools are uploaded. Whether OS-created files remain (for example in `RAM:T` or `ENV:`) is not visible offline and is measured by inventory (H4).
4. **Boot settling and the screen link (inference).** The 82,072-byte difference between runtime verification and the Stage 3 baseline on `indep-5` and `indep-6` equals the drop between the RAM fixture and the Shell-cycle reading in investigation `7239dc09`. Runtime verification reads `sysinfo` with the screen link open; the baseline is read after it closes. The screen link's per-client buffers are the likely cause, released before the baseline (H7).
5. **Historical zero delta (verified, not reclassified).** The `ba06198e` run that recorded Δ 0 took its baseline **after** the RAM fixture, a Shell cycle and an `Echo` in a Shell, all in the same boot. It is consistent with one-time first-Shell allocations, but it does not establish them.
6. **Observation influence (verified by code; magnitude unmeasured).** Every helper call opens its own connection. Per-connection resources are released asynchronously, so a reading can include a predecessor's channel process. The audit found no amigentd allocation that outlives a command in this workload. Its one lazy case (hook retry) would be visible as `text`/`debug` flags changing in `sysinfo` (H6).
7. **Test-harness race (separate defect, not fixed here).** `_free_port()` in `tests/unit/test_independent_disposable_admission.py` binds port 0, releases it and returns the number. `_fake_emulator.py` then binds without `SO_REUSEADDR`, so another process or a `TIME_WAIT` socket can take the port first. This explains the intermittent WSL `EADDRINUSE` failure. It is recorded here as a separate test-harness defect and is outside this objective.

### 1.4 Hypotheses

None is assumed. Each names the classification it would support.

| Id | Hypothesis | Classification if supported |
| --- | --- | --- |
| H1 | The `RAM:atest` parent accounts for part of the shortfall | Incomplete framework cleanup |
| H2 | The first Shell (console, `NewShell`/Execute, CLI slot tables) makes one-time allocations that persist after `EndShell` | OS allocations or caching |
| H3 | Disk-loaded libraries, devices or handlers stay loaded after the route | OS allocations or caching |
| H4 | Files remain in `RAM:` (`RAM:T`, `ENV:`, staging) after the route | Incomplete framework or application cleanup, or OS, by ownership |
| H5 | DOS resident segments are added | OS caching |
| H6 | Observation connections themselves change the readings | Measurement interference |
| H7 | Boot settling or the screen link changes free memory around the baseline | Measurement interference |
| H8 | Memory is lost with no retained structure that explains it, on every route | Actual leak (application or Shell) |
| H9 | A task, process or message port remains | Incomplete application cleanup or OS, by ownership |

---

## 2. Framework corrections (offline, with regression coverage)

### 2.1 Workspace parent ownership

`DisposableLifecycleAdapter` now records the parent's ownership and lifecycle:

- **Acquisition:** list `RAM:` before `MakeDir`.
  - Present → `pre_existing_not_owned`; never removed.
  - Absent, then created → `created_owned`.
  - Listing failed, then created → `created_ownership_unestablished`; never removed.
  - `MakeDir` failed → `mkdir_failed_not_owned`.
- **Release:** on every `cleanup` path (completion, refusal, exception), in a `finally`, and only when no session-owned path remains. The parent is listed first; non-empty → `retained_not_empty` (contents recorded, nothing deleted); listing failure → `retained_listing_failed`; delete failure → `retained_delete_failed`; empty → `removed`.
- **Verification:** `verify_cleanup` fails while an owned parent remains. The reclaim calculation, baseline and 64-byte tolerance are unchanged. Every acquisition and release event is reported in the prepare and cleanup payloads.

Regression coverage (`tests/unit/test_reclamation_diagnostic.py`): created and removed; pre-existing never claimed or removed; unestablished ownership never removed; non-empty retained with failed verification; released on the cleanup refusal path; retained when the leaf cleanup fails; the 1,480-byte delta still fails at tolerance 64.

### 2.2 Narrow diagnostic capability

`diagnose_reclamation` (capability `diag.reclamation`) is a new execute operation:

- **Validation:** execute only; the single argument `command` must be `C:Avail`; it must be the only execute operation; it cannot be part of a `lifecycle.application` test.
- **Admission:** the objective grant must list `diagnose_reclamation`, `C:Avail` and `diag.reclamation`; the run must hold a genuine registered loopback binding inside a live `ManagedSession`; Stage 1 admits it only on the disposable lifecycle adapter (`_verified_reclamation_diagnostic_ownership`). No admission or disposition gate is bypassed.
- **Observations (read-only):** `SYSINFO`, `TREE RAM:`, `VOLUMES`, `TASKS`, `LOADED`, and `PEEK` of exec's `PortList`, the DOS root node, resident segment list, task array and CLI tables, and the exec free lists. No `EXEC`, no `POKE`, no writes.
- **Free-list walk:** `PEEK` is limited to memory inside a `MemHeader`'s `mh_Lower`–`mh_Upper` range, ROM, and the first 1 KB. A `MemHeader` placed just below its own `mh_Lower` (as for Fast RAM at `0x07800000` on this target) is therefore probably refused. The walk then records `unsupported`, and the `sysinfo` largest-block figures remain the fragmentation indicators. Where the walk does work, the 4,104-byte reply buffer carved by each `PEEK` is identified by its `AllocVec` size field and corrected, never hidden.
- **Retention:** each stage's new observations are durably retained (domain `reclamation_diagnostic`, semantic `diagnostic_only: true`, `acceptance_result: false`) **before** the Stage 8 reclaim verification can hold the target.
- **Tolerance:** the grant's tolerance, capped at 64, exactly as for a lifecycle run.

Regression coverage: free-list walk, reply-buffer host correction, inconsistency retries, refused `PEEK`, misaligned chunks, interval diffs, ports, DOS residents and CLI tables, secret redaction, observation diffs, the timeline, recorder error recording, validation refusals, the Stage 1 gate, grant-scope binding and refusals, route checkpoints (observational only; failures noted), retention before the verdict, and the outside-session refusal reaching the managed-session gate only when the grant names the operation (`test_independent_disposable_admission.py`).

### 2.3 Provisioning

`tools/provision_amigaos31_disposable_target.py --permit-reclamation-diagnosis` adds `diag.reclamation` and `diagnose_reclamation` to the new target's grant. The default grant is unchanged.

### 2.4 Implementation paths

| Path | Change |
| --- | --- |
| `src/atestframework/adapt/amigent/reclamation_diagnostic.py` | New: observations, diffs, recorder |
| `src/atestframework/adapt/amigent/disposable_lifecycle_adapter.py` | Parent ownership; instrumented prepare, execute and cleanup |
| `src/atestframework/adapt/amigent/echo_shell_route_runner.py` | Optional `checkpoint` callback at quiescent steps; no behavioural change |
| `src/atestframework/admit/gates.py`, `extensions/registry.py`, `model/types.py`, `validate/validate.py`, `lifecycle/runner.py` | Operation, capability, validation, Stage 1 gate, payload allowlist |
| `examples/amigaos31-independent-consumer/diagnose_reclamation.py`, `specs/reclamation_diagnosis.json` | Diagnostic harness and definition |
| `tools/provision_amigaos31_disposable_target.py` | Opt-in diagnostic grant |

---

## 3. Pre-registered diagnostic plan

### 3.1 Target and limits

| Item | Value |
| --- | --- |
| Target | One fresh `amigaos31-a4000-indep-7`, `127.0.0.1:16808` (unused before provisioning), provisioned from the clean Commodore AmigaOS 3.1 tree like `indep-6`, with `--permit-reclamation-diagnosis` |
| Grant | Objective `AMIGAOS31_RECLAMATION_DIAGNOSIS`; capabilities `lifecycle.application`, `obs.amiga_dos_command`, `diag.reclamation`, `sim.*`; commands `C:Avail`, `C:Echo ATEST_ORACLE_OK`; execute ops `observe_application_lifecycle` (probe validation only, never run), `diagnose_reclamation`; tolerance 64 |
| Package | Non-editable wheel built with `git -c core.autocrlf=false archive` from the pushed commit containing this plan; fresh consumer venv; provenance verified as for `FRESH_DISPOSABLE_LIVE_ACCEPTANCE` |
| Launches | Exactly one `ManagedSession` (maximum 900 s); exactly one diagnostic run |
| Invocation | `diagnose_reclamation.py --target amigaos31-a4000-indep-7 --objective AMIGAOS31_RECLAMATION_DIAGNOSIS --protected <legacy, indep-2 … indep-6>` |

No acceptance run is made under this objective. The diagnostic run itself cycles a Shell twice, so any later run in the same boot would be pre-warmed, and a second target is not authorised. A functional acceptance claim is therefore not possible here and is not made.

### 3.2 Pre-launch checks (no emulator running)

1. Wheel provenance as in `workflow.py`.
2. `verify-prelaunch` for `indep-7`: admissible, disposition `CLEAN`.
3. **Corrected outside-session probe:** `avail_lifecycle_pass.json` with the objective named, outside any session. It must be `PREREQUISITE_BLOCKED` / `NOT_EXECUTED` with "managed session verification failed", before contact.
4. The diagnostic definition outside any session: the same refusal.
5. Endpoint free; no `winuae*` process.

Any failure stops the harness before launch.

### 3.3 Measurement sequence

Stages 1 to 3 (capability probe, resources, runtime verification and the Stage 3 baseline) are unchanged. Every diagnostic reading is fresh, on its own connection, and labelled; the cached Stage 4 value is never used as a measurement.

| Label | Operation distinguished | Kind |
| --- | --- | --- |
| `P0_after_baseline` | Initial inventory (after the Stage 3 baseline) | full |
| `P1_settling#1–3` | Boot settling and repeated observation without execution (5 s apart) | light |
| `P2_after_parent` | Parent creation (or its pre-existence) | light |
| `P3_after_leaf_mkdir` | Workspace directory creation | light |
| `P4_after_marker_put` | Workspace marker creation | light |
| `P5_after_prepare` | Inventory after preparation | full |
| `E0_interference#1–3` | Repeated observation without execution (back to back) | light |
| `E1_observation_only` | A full observation alone | full |
| `E2_after_observation_only` | Its after-effect | light |
| `cold:R0_screen_link_open` | Screen link opened for the route | light |
| `cold:S1_staging_dir`, `cold:S2_script` | Helper and script staging | light |
| `cold:U0_shell_ready` | Shell creation | light |
| `cold:I0_cd` | Shell `cd RAM:` | light |
| `cold:O3_results_read` | `C:Avail` executed; results read | light |
| `cold:R1_shell_terminated` | Orderly Shell termination | light |
| `cold:C1_deleted:<path>` | Removal of each staged file and the drawer | light |
| `cold:C2_listed` | Staging absence verified | light |
| `E3_after_cold_route` | Inventory after the first route | full |
| `warm:…`, `E3_after_warm_route` | The identical route again, recorded the same way | light, full |
| `K1_after_marker_delete`, `K2_after_leaf_delete` | Workspace cleanup | light |
| `K3_after_parent_release` | Parent removal, where owned | light |
| `K4_final_observation` | Final inventory | full |
| `K5_comparisons` | Structural comparisons and leading bytes of retained blocks (secrets redacted) | derived |
| Stage 8 read | The unchanged final resource observation and reclaim verification | existing |

A **light** sample is one `sysinfo`: Chip, Fast and total free, Chip and Fast largest block, public ports and task names, and the hook flags. A **full** observation adds the `RAM:` tree with sizes and dates, volumes, tasks, loaded libraries, devices and resources with open counts, hunks and resident modules, public ports, DOS residents, the task array and CLI tables, and the free-list map where readable, bracketed by `sysinfo` before and after.

The route checkpoints are taken with the route's screen link open; `cold:R0_screen_link_open` is their reference.

Comparisons computed offline from the retained evidence (and in `K5`): post-baseline to final; observation only; preparation; cold route; warm route; cleanup.

### 3.4 Expected discriminating observations

| Hypothesis | Supported if | Weakened if |
| --- | --- | --- |
| H1 parent | `P2 − P1#3` is negative and `K3 − K2` restores about the same amount | `P2` ≈ `P1`, or `K3` restores nothing |
| H2 first Shell | Cold route retains (`E3_cold − E1` < 0) and the warm route retains about 0; `cli_tables` or `task_array` grow, or console/handler segments appear | Both routes retain the same amount |
| H3 loaded modules | New `L`/`D`/`R` entries (open count 0) between `E1` and `E3_cold` | No `LOADED` change |
| H4 `RAM:` files | Inventory additions after the route (for example `RAM:T`, `ENV:`), with sizes | Inventory unchanged apart from framework paths |
| H5 residents | New DOS resident segments | Resident list unchanged |
| H6 interference | `E0`/`P1` samples differ, or `E2` ≠ `E1`'s bracketing `sysinfo` | Repeated samples identical |
| H7 settling | `P1#1–3` change over time | `P1` stable |
| H8 leak | Both routes retain similar amounts with no structural change that accounts for them | Retention explained by H1 to H5 or H9 |
| H9 tasks/ports | Tasks or ports present at `K4` that were absent at `P0` | None |

Contributions are reported as measured differences between labelled readings. Attributions that go beyond a measured difference are labelled as inference.

### 3.5 Ownership rules

- **Framework-owned:** `RAM:atest/lifecycle-disposable/`, its marker, the route staging drawer and files, and `RAM:atest` only if this run observed it absent and created it.
- **System or pre-existing:** everything present at `P0`, amigentd, Workbench, and every task present before the route.
- **Unestablished:** anything else created during the run (for example in `RAM:T` or `ENV:`). It is recorded and never deleted.
- Only framework-owned resources are removed, and only by the existing cleanup paths and the parent correction.

### 3.6 Permitted operations

- Target contact only through the admitted adapter inside the one `ManagedSession`.
- The existing prepare (`mkdir`), cleanup (`rmdir`) and Echo Shell route with `C:Avail`, run twice inside the single `diagnose_reclamation` operation.
- Read-only AmiGent requests: `SYSINFO`, `TREE`, `VOLUMES`, `TASKS`, `LOADED`, `PEEK`.
- Not permitted: `EXEC`, `POKE`, any write outside the framework-owned paths, deleting any resource not framework-owned, a second run, a second session, recovery or hold clearance.

### 3.7 Stopping conditions

- Any pre-launch check fails: no launch.
- The workload fails or is incomplete: the run fails with its normal disposition (the runner's cleanup or taint rules unchanged); evidence already retained stays retained.
- The target becomes `TAINTED` or `RECOVERY_REQUIRED`: no further contact. No recovery, no hold clearance, no further target under this objective.
- After the one session, no further launch regardless of outcome.
- Teardown failure is reported as a failure.

**Expected disposition (stated in advance, not a target):** the Stage 8 verification compares the final reading with the Stage 3 baseline at 64 bytes, after two Shell routes and the diagnostic observations. Unless the corrections and the run's own effects net to within 64 bytes, the run will record `CLEANUP_FAILED` and the target will be held `TAINTED`. That result is retained as it is.

### 3.8 Evidence retention

- **Durable on the host:** the run's evidence and the `reclamation_diagnostic` artefacts under the target's authoritative disposition directory (retained at prepare, execute and cleanup, before the Stage 8 verdict); the session envelope; a write-once harness summary.
- **In the repository:** byte-for-byte copies under `docs/discovery/fixtures/amigaos31-reclamation-diagnosis/`, marked `-text`; host-side captures have the user-profile path replaced with `%USERPROFILE%`; the per-target key is redacted from captured memory.
- **Unchanged:** the installed authority anchor, every protected record (legacy, preserved copy, `indep-2` to `indep-6`), the release tags and `ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES = 64`.

---

## 4. Results

Each statement is labelled as **measured** (read directly from the retained evidence) or **inference**. All figures are bytes. One diagnostic run was made; "reproduced consistently" refers only to the historical runs on `indep-4`, `indep-5` and `indep-6`.

### 4.1 Provenance and identifiers

| Item | Value |
| --- | --- |
| Merged base | `main` `1c9d85f` (PR #45) |
| Plan and implementation commit | `f1faaea506b8320081c02d02a863b7944a55d025`, pushed before launch |
| Package | `atestframework-0.1.0rc3.dev0-py3-none-any.whl`, SHA-256 `e05970aed320171e7b0b6db457857caa748debac080f8439cf3d7ec7f52c7f74`, built with `git -c core.autocrlf=false archive` from `f1faaea`; non-editable install into the fresh venv `venv-consumer-f1faaea-lf`; 128 `RECORD` hashes verified; 119 of 119 package modules identical to the commit |
| Target | `amigaos31-a4000-indep-7`, `127.0.0.1:16808`, provisioned 11:39:31Z with `--permit-reclamation-diagnosis`; UAE configuration SHA-256 `97cd2903…d555`; WinUAE SHA-256 `f3e55700fd811cd543fdfebf6c3221cfaa3d385828f110c6d3eb534c64503123` |
| Pre-launch | `verify-prelaunch` admissible, disposition `CLEAN`; endpoint free; no `winuae*` process |
| Harness invocation | `3b46479e45714a27ae6fe9664414d32d` (11:39:55Z to 11:41:32Z) |
| Managed session | `disposable-amigaos31-a4000-indep-7-f52e8b581a47`, PID 15300 (one launch) |
| Diagnostic run | `c16114d2-21bd-4904-8ac3-b03c48d7455b` (11:40:13Z to 11:41:31Z) |
| Probe runs | `blocked-965e3be5-0809-402d-9061-57611bc5f20a` (consumer), `blocked-54316cd4-8b03-473d-8576-27c8c8c6df9a` (diagnostic definition) |
| Retained diagnostic artefacts | prepare `art-reclamation_diagnostic-f0faa7f676d6bd11` (`4c53d347…`), execute `…-4fd1b29788e5a4f5` (`9bbc272d…`), cleanup `…-329e76974606835f` (`3bec60d0…`) |

### 4.2 Outside-session probe validation (measured)

Both probes ran outside any session with the objective named, after provisioning and before launch. Both reached the managed-session gate and were refused there, before any contact: `PREREQUISITE_BLOCKED` / `NOT_EXECUTED`, "managed session verification failed for 'amigaos31-a4000-indep-7': ATEST_MANAGED_SESSION_RECORD not set". The disposition stayed `CLEAN` after both, and the diagnostic run was then admitted normally inside the session.

### 4.3 Run outcome (measured)

| Item | Result |
| --- | --- |
| Functional | `PASS` (`C:Avail` return code 0; "Type  Available" present). Diagnostic only; not an acceptance result |
| Infrastructure | `COMPLETED`; evidence `COMPLETE` |
| Stage 8 | `failed`: "free_bytes variation unexplained: final=9555040 baseline=9556400 delta=1360 tolerance=64" |
| Cleanup | `CLEANUP_FAILED`; tainted |
| Disposition | `CLEAN` → `TAINTED` ("cleanup verification failed", taint run `c16114d2`). The target is held; it was not contacted again, recovered or cleared |

The disposition was predicted in section 3.7 and is retained as it is.

### 4.4 Per-operation breakdown (measured)

The Stage 3 baseline is Chip 2,027,528, Fast 7,528,872, total 9,556,400; Chip largest 2,027,040, Fast largest 7,512,024. Each row is the difference from the previous labelled reading. The route rows are read with the route's screen link open; `R0` is their reference.

| Reading | Operation | Δ Chip | Δ Fast | Δ total | Total vs baseline |
| --- | --- | ---: | ---: | ---: | ---: |
| Runtime verification (Stage 3, screen link open) | — | 0 | −82,072 | −82,072 | −82,072 |
| `P0`, `P1#1–3` (10 s) | Baseline, settling | 0 | 0 | 0 | 0 |
| `P2_after_parent` | Prepare's screen link opened; `RAM:atest` created | 0 | −82,192 | −82,192 | −82,192 |
| `P3_after_leaf_mkdir` | `RAM:atest/lifecycle-disposable/` | 0 | −120 | −120 | −82,312 |
| `P4_after_marker_put` | 20-byte marker | 0 | −152 | −152 | −82,464 |
| `P5_after_prepare` | Screen link closed | 0 | +82,072 | +82,072 | −392 |
| `E0#1–3`, `E1`, `E2` | Observation only | 0 | 0 | 0 | −392 |
| cold `R0` | Route screen link opened | 0 | −82,072 | −82,072 | −82,464 |
| cold `S1`, `S2` | Staging drawer; script | 0 | −120, −264 | −384 | −82,848 |
| cold `U0_shell_ready` | Execute Command requester, `NewShell` | **−5,144** | **−31,248** | **−36,392** | −119,240 |
| cold `I0_cd` | `cd RAM:` | 0 | 0 | 0 | −119,240 |
| cold `O3_results_read` | `C:Avail` executed; `stdout`, `rc` written | 0 | −456 | −456 | −119,696 |
| cold `R1_shell_terminated` | `EndShell` | +4,104 | +30,928 | +35,032 | −84,664 |
| cold `C1` (×4), `C2` | `stdout`, `rc`, script, drawer removed; absence listed | 0 | +320, +136, +264, +120 | +840 | −83,824 |
| `E3_after_cold_route` | Screen link closed | 0 | +82,072 | +82,072 | **−1,752** |
| warm `R0` | Route screen link opened | 0 | −82,072 | −82,072 | −83,824 |
| warm `S1`, `S2` | Staging | 0 | −384 | −384 | −84,208 |
| warm `U0_shell_ready` | Execute Command requester, `NewShell` | **−4,104** | **−30,928** | **−35,032** | −119,240 |
| warm `I0`, `O3` | `cd`; `C:Avail` | 0 | 0, −456 | −456 | −119,696 |
| warm `R1_shell_terminated` | `EndShell` | +4,104 | +30,928 | +35,032 | −84,664 |
| warm `C1` (×4), `C2` | Staging removed | 0 | +840 | +840 | −83,824 |
| `E3_after_warm_route` | Screen link closed | 0 | +82,072 | +82,072 | **−1,752** |
| `K1_after_marker_delete` | Cleanup's screen link opened; marker removed | 0 | −81,920 | −81,920 | −83,672 |
| `K2_after_leaf_delete` | Workspace directory removed | 0 | +120 | +120 | −83,552 |
| `K3_after_parent_release` | `RAM:atest` removed (`created_owned` → `removed`) | 0 | +120 | +120 | −83,432 |
| `K4_final_observation` | Screen link closed | 0 | +82,072 | +82,072 | **−1,360** |
| Stage 8 read | Unchanged reclaim verification | — | — | — | −1,360 |

Final: Chip 2,026,488 (−1,040), Fast 7,528,552 (−320), total 9,555,040 (−1,360).

**Fragmentation (measured):** the Fast largest block is 7,512,024 at the baseline and at `K4`, with each screen-link opening lowering it to 7,430,088 temporarily. The Chip largest block falls from 2,027,040 to 2,025,992 (−1,048) across the cold route and ends at 2,026,288 (−752). During the routes the Chip largest block also changes by ±296 at `S1`, `I0` and `R1` while Chip free is unchanged. That fluctuation is not explained (section 4.7). The exec free-list map could not be read (section 4.6).

### 4.5 Inventories, ownership and structural comparisons (measured)

| Comparison | `RAM:` inventory (names, sizes, dates, protection) | Tasks | Loaded libraries, devices, resources (with open counts) | Public ports | DOS residents, task array, CLI tables |
| --- | --- | --- | --- | --- | --- |
| `P0` (after baseline) → `P5` (after preparation) | +`atest`, +`atest/lifecycle-disposable`, +`owned-marker` (20 bytes) | unchanged | unchanged | unchanged | unchanged |
| `E1` → `E3_after_cold_route` | unchanged (staging created and removed inside the route) | unchanged | unchanged | unchanged | unchanged |
| `E3_after_cold_route` → `E3_after_warm_route` | unchanged | unchanged | unchanged | unchanged | unchanged |
| `P0` → `K4` (final) | **identical** | identical set | identical | identical (`AMIGENT`, `ConClip.rendezvous`) | identical (20-slot task array, 2 used; no residents read) |

- **Inventory at the four points:** before preparation (`P0`): 48 entries (`ENV` with its 45 files and drawers, `Clipboards`, `T`), all pre-existing and system-owned. After preparation (`P5`): 51, the three framework entries added. After execution (`E3`, both routes): 51, unchanged. After cleanup (`K4`): 48, identical to `P0` in every recorded field. Nothing was created in `RAM:T`, `ENV:` or `Clipboards` by the routes. No resource of unestablished ownership appeared, so nothing was retained, deleted or refused on ownership grounds.
- **Ownership events:** the parent was observed absent and created (`created_owned`, 11:40:37Z) and removed by the corrected release path (`removed`, 11:41:28Z). The route staging drawer and its three files were created and removed on both routes and listed absent.
- **Tasks:** 16 entries at every full observation; the sets are identical. Raw lines differ only in order. The "amigentd channel" process is per connection and is present in every observation.
- **Volumes:** `Ram Disk:` usage is 93,184 at `P0` and `K4`. `System:` and `Work:` are host-backed directories whose free space follows the host disk; their changes are not target memory.
- **Allocation versus file size:** framework file sizes are not their allocation. The 20-byte marker cost 152 bytes and the empty directories 120 bytes each; `stdout` (184 bytes read) and `rc` cost 320 and 136 bytes. Every framework allocation was returned in full (P3/P4 against K1/K2; S1/S2/O3 against C1).
- **Observation effects:** every full observation's bracketing `sysinfo` readings are equal before and after (`P0`, `P5`, `E1`, `E3` ×2, `K4`). Three back-to-back light samples (`E0`) and three settling samples 5 s apart (`P1`) are identical. The hook flags (`text`, `debug`, `note`) are `1` at every reading. The screen link costs 82,072 bytes of Fast memory whenever it is open, and the amount is returned in full each time it closes.

### 4.6 Hypotheses

| Id | Verdict | Evidence for | Evidence against | Basis |
| --- | --- | --- | --- | --- |
| H1 parent | **Supported: 120 bytes; corrected** | `P2` includes −120 beyond the screen link; `K3` restores +120 after the parent is removed | — | Measured |
| H2 first Shell | **Supported: 1,360 bytes (Chip 1,040, Fast 320)** | Cold `U0` takes 1,360 more than warm `U0`; both `R1` return exactly 35,032; the cold route retains −1,360 and the warm route 0 | No CLI-table, task-array, task, port, library or resident change explains the amount | Measured amount; attribution to a one-time allocation in the first Shell creation path is inference |
| H3 loaded modules | Not supported | — | `LOADED` identical, open counts included | Measured |
| H4 `RAM:` files | Not supported | — | Inventory identical at `P0` and `K4`; no `RAM:T`, `ENV:` or `Clipboards` change after either route | Measured |
| H5 residents | Not supported, under the implemented read | — | Resident list, task array and CLI tables identical | Measured; the resident list read as empty throughout and is not independently cross-checked (section 4.7) |
| H6 observation interference | Not supported | — | `E0`, `E1`/`E2` and every full observation's bracket identical | Measured at `sysinfo` granularity |
| H7 settling or screen link | **Settling: not supported. Screen link: confirmed as the 82,072-byte runtime-verification difference; no effect on the reclaim figure** | Runtime verification (link open) reads 9,474,328; `R0`, `P2` and `K1` each show the same 82,072 Fast decrease, released in full | `P1` stable; the baseline and the final reading are both taken with the link closed | Measured |
| H8 actual leak | Weakened | — | The warm route retains 0; the shortfall occurs once, not per execution | Measured. A one-time loss inside the OS cannot be distinguished from a cache without the free list (section 4.7) |
| H9 tasks or ports | Not supported | — | Task set and public ports identical at `P0` and `K4` | Measured |

### 4.7 Attribution and classification

**The historical 1,480 bytes (inference from measured parts).** Under the same Echo Shell route with `C:Avail`, run once with the parent left in place, the measured components are:

- 120 bytes: the `RAM:atest` parent. **Incomplete framework cleanup.** Measured on `indep-7`, corrected in section 2.1 and verified live (`K3`).
- 1,360 bytes: the first Shell creation (Workbench "Execute Command" requester, then `NewShell`), Chip 1,040 and Fast 320. **OS allocations or caching**, by inference. It is retained after `EndShell`, is not repeated by a second identical Shell in the same boot, and corresponds to no framework-owned, application-owned or other observable structure.

\(120 + 1{,}360 = 1{,}480\), the historical figure. That the historical runs had the same composition is an inference; only `indep-7` was measured at this granularity.

**Not supported by the evidence:**

- **Incomplete application cleanup:** `C:Avail`'s only footprint is its redirected output, returned in full.
- **Measurement interference:** none detected.
- **Legitimately retained framework resources:** none remain.
- **Actual leak per execution:** the warm route retains 0.

**Remaining unexplained difference.** The structural identity of the 1,360 bytes (Chip 1,040, Fast 320) is not established. Its allocation occurs during `U0` on first use. The extra is visible before `C:Avail` runs and it outlives `EndShell`. The available observations cannot say which component owns it: the Execute Command requester, the console window, `NewShell`, the console handler or something else. Specific limitations:

- **The free-list walk was refused, as predicted.** "only RAM exec manages and the Kickstart ROM, at most 64 KB", `unsupported` at every full observation. No block address, size or contents were obtained.
- **The DOS resident list read as empty.** On AmigaOS 3.1 the `Resident` command would normally show internal entries. The read (`rn_Info` → `di_ResList`) is consistent across the run but not independently cross-checked, so H5 is "no change under the implemented read".
- **Chip largest-block fluctuation:** the ±296-byte changes with Chip free unchanged are not explained. `sysinfo` reads `AvailMem` without `Forbid()`.
- **A single run:** cold and warm routes once each. Whether a third Shell also retains 0 bytes was not measured.

Discriminating further between "OS cache" and "one-time OS loss" needs either an exec free-list read that `PEEK` currently refuses, or Shell-opening variations such as `NewShell` without the requester. Neither is within this objective's grant, and neither is proposed here.

### 4.8 Separately recorded defects (not corrected under this objective)

- **`_free_port` race** in `tests/unit/test_independent_disposable_admission.py` (section 1.3, finding 7). No change in this pull request.
- **Baseline evidence labelled `fictional: true`.** The disposable lifecycle adapter provides no `public_baseline_metadata`, so the runner's Stage 3 evidence (`03_baseline.json`) falls back to its default `fictional: true`. The 9,556,400 figure is a live `sysinfo` reading. The same label is in `indep-6` run `3f9056f2`. It does not change any measured figure or verdict. It is recorded here and not corrected, because correcting it would alter evidence semantics outside this objective.

### 4.9 Teardown and preservation (measured)

- **Teardown:** `COMPLETED_TEARDOWN_VERIFIED`. Graceful `window_close`, not forced; exit code 0; process and descendants gone; endpoint released with no listeners; session record persisted. 0 `winuae*` processes after the run (11:45:03Z).
- **Unchanged after the run** (`protected-after.json`):
  - the installed authority anchor (`d4fa3f88…3577`);
  - all 13 protected records: legacy, preserved copy, the `indep-2` to `indep-6` dispositions and the `indep-1` to `indep-6` registry entries;
  - local and remote tags `v0.1.0rc1` (`a2c483e` → `43efdd7`) and `v0.1.0rc2` (`6c5259a` → `468cf49`);
  - `ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES = 64`.
- **Not done:** no hold cleared, no historical target modified or recovered, no physical ApolloOS contact, no `EXEC`, no parallel orchestration, no authority re-establishment and no release.

### 4.10 Retained evidence

`docs/discovery/fixtures/amigaos31-reclamation-diagnosis/` (`-text`):

- **Normalised:** `install-provenance.json` and `admission-after-provision.json`, with the user-profile path replaced by `%USERPROFILE%`.
- **Byte-for-byte copies:**
  - `provision-stdout.json`, `protected-before.json` and `protected-after.json`;
  - `summary-diagnosis.json` (SHA-256 `f53e2603…8077`);
  - the invocation's session envelope, inner report and target configurations;
  - the `indep-7` disposition evidence for both probe runs and run `c16114d2`, including the three diagnostic artefacts.
- **Not included:** the per-target key; captured memory has it redacted.

### 4.11 Conclusion

The 1,480-byte shortfall reproduced consistently on earlier targets decomposes, on `indep-7`, into 120 bytes of incomplete framework cleanup (corrected) and 1,360 bytes retained once by the first Shell creation (OS allocation or caching, by inference; structure unidentified). With the correction, this workload still exceeds the unchanged 64-byte tolerance by the first-Shell amount whenever the route is the first Shell after the baseline. This record makes no functional acceptance claim. Any acceptance run needs a separately authorised target and objective. How to treat a one-time OS allocation made by the route itself is a requirements question for the operator. It is not resolved here, and the tolerance and baseline remain unchanged.

---

## 5. Post-review workspace ownership corrections (offline only)

An independent source review of PR #46 raised two workspace ownership questions. Both are corrected in `DisposableLifecycleAdapter`. The corrections were verified offline only. No emulator was launched and no target was contacted, so the live evidence in section 4 was produced by the earlier behaviour and is unchanged.

### 5.1 Findings (verified in the code at `fc821ce`)

1. **Creation without established ownership.** When the `RAM:` listing failed, `_acquire_workspace_parent` still ran `MakeDir RAM:atest`. If that succeeded, the parent was recorded as `created_ownership_unestablished` and deliberately retained. The framework could therefore create a resource it could never take responsibility for removing.
2. **Leaf tracked late.** The leaf directory was registered as owned only after the marker write succeeded. If that write failed, the leaf this run had created was not registered. The runner's declared `rmdir` was then refused as "unowned", and the parent was retained as non-empty. In addition, neither the leaf `MakeDir` nor the marker write converted target errors, so a raw exception left Stage 4 without any cleanup (`INTERRUPTED`). A target refusal when deleting the owned leaf also escaped as a raw exception rather than a cleanup failure.

### 5.2 Corrections

| Point | Behaviour now |
| --- | --- |
| Parent acquisition | `RAM:` is listed first. If the listing fails, contains an entry without a name, or shows `atest` as something other than a directory, preparation is **refused before any mutation** (`refused_ownership_unavailable`). Present → `pre_existing_not_owned`. Absent → `MakeDir`; on success it is tracked **immediately** (`created_owned`). If `MakeDir` fails, its effect is unknown: the outcome is `mkdir_failed_ownership_unestablished`, the parent is never removed, and preparation stops |
| Leaf acquisition | When the parent was created by this run, the leaf is absent by construction. When the parent pre-existed, it is listed first: a failed or ambiguous listing, or an existing leaf, refuses preparation before mutation (`refused_ownership_unavailable`, `refused_pre_existing`). On successful `MakeDir`, the leaf is tracked as owned **immediately**, before the marker is written. A failed `MakeDir` is recorded as `mkdir_failed_ownership_unestablished` and the leaf is never removed |
| Marker write failure | Converted to `AdapterError`, so the runner's Stage 4 handling runs the declared, authorised cleanup of exactly what was acquired |
| Declared cleanup of a never-created leaf | Skipped and recorded (`not_acquired_skipped`) when this run never created it, for example after a refusal before mutation or with a pre-existing leaf. Any other unowned path is still refused with "refusing cleanup of unowned path" |
| Owned leaf deletion refused by the target | Raised as `CleanupError`, so the run records `CLEANUP_FAILED` and taints the target. Contents are never removed recursively. Communications errors keep their existing path |
| Verification | `verify_cleanup` fails while any path whose creation had an unknown effect is recorded ("workspace ownership unestablished after failed creation"). The reclaim calculation, baseline and 64-byte tolerance are unchanged |

Every acquisition and release outcome is reported in the `workspace_parent` payload (`events`, `leaf_events`, `ownership_unestablished`). There are no application-specific exceptions.

### 5.3 Regression coverage (`tests/unit/test_reclamation_diagnostic.py`)

The partial-preparation tests drive the runner's own Stage 4 failure path: `prepare` raises, then `LifecycleRunner._attempt_cleanup` runs the declared `rmdir` from the diagnostic specification and the cleanup verification. Each test asserts the resulting cleanup disposition and taint.

| Case | Asserted outcome |
| --- | --- |
| `RAM:` listing fails; malformed listing; `RAM:atest` is a file | No mutation at all; `refused_ownership_unavailable`; the foreign file is preserved; cleanup `CLEAN`, not tainted |
| Pre-existing parent whose contents cannot be listed | No mutation; parent preserved; `CLEAN` |
| Pre-existing parent and leaf, with foreign content | Refused (`refused_pre_existing`); nothing deleted; `CLEAN` |
| Marker write fails after the parent and leaf are created | Leaf tracked at creation; leaf, then parent, removed; `CLEAN` |
| Marker write fails under a pre-existing parent | Only the owned leaf is removed; the pre-existing parent and its file are preserved; `CLEAN` |
| Marker write fails leaving a temporary file in the leaf | Failed cleanup: nothing removed recursively; leaf and parent remain owned; `CLEANUP_FAILED`, tainted |
| Leaf `MakeDir` fails, without effect or after creating | Leaf never removed; `CLEANUP_FAILED`, tainted |
| Parent `MakeDir` fails after creating | Parent never removed; `CLEANUP_FAILED`, tainted |
| Undeclared unowned path in cleanup | Still refused; nothing deleted |
| Existing cases | Unchanged: created and removed; pre-existing never claimed; non-empty owned parent retained and failing; released on the cleanup refusal path; owned leaf retained (now `CleanupError`) when not empty; the 1,480-byte delta still fails at tolerance 64 |

The full suite passes on Windows (git-identity bash tests deselected for environmental reasons) and under WSL. CI results are recorded in PR #46.

---

## 6. Operator review outcome and reclamation policy direction

**Accepted (operator, 2026-12-07):**

- The measured contributions: 120 bytes from the retained `RAM:atest` parent, a genuine framework cleanup defect, and 1,360 bytes localised to the first Shell-opening sequence, before `C:Avail` executes.
- The distinction between measured behaviour and inferred ownership or cause is retained.

**Not concluded:**

- The structural identity of the 1,360 bytes remains unresolved.
- It is **not** classified conclusively as benign caching. Section 4.7's "OS allocations or caching" remains an inference about likely category, not a finding of legitimacy.

**Unchanged:**

- The historical 1,480-byte results.
- All target dispositions, including `indep-7` held `TAINTED`.
- The 64-byte tolerance.

**Not authorised:** a fixed 1,360-byte allowance, a platform-specific numerical exception, or a retrospective baseline adjustment.

**Proposed architectural direction (operator; not authorised for implementation).** Distinguish execution environment initialisation from application lifecycle resource accounting. If an environment needs a first-use initialisation operation, that operation must be explicit, pre-authorised, independently measured and durably recorded. A future application-ready baseline may be appropriate only if all of the following hold:

- the original cold-boot baseline is retained;
- every initialisation operation and allocation is recorded;
- the initialisation phase has its own acceptance and stability requirements;
- any unexplained retained allocation remains visible;
- application lifecycle reclamation keeps the unchanged 64-byte tolerance;
- the policy cannot conceal an application leak, a repeated operating-system loss or a framework cleanup defect;
- cold-start behaviour remains independently testable.

The proposed successor objective, `AMIGAOS31_EXECUTION_ENVIRONMENT_QUALIFICATION`, is set out in [`amigaos31-execution-environment-qualification-proposal.md`](amigaos31-execution-environment-qualification-proposal.md). It is not authorised.
