# AmigaOS 3.1 Reclamation Diagnosis (A4000)

> **Status:** In progress under `AMIGAOS31_RECLAMATION_DIAGNOSIS` ([`ADR-0012`](../adr/0012-objective-level-operator-authorisation.md), [`ADR-0014`](../adr/0014-independent-disposable-target-registration-and-admission.md)). Sections 1 to 3 (offline findings, corrections and the pre-registered plan) are committed and pushed **before** any emulator launch under this objective, and are not revised after execution. Results are added in section 4.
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

To be added after execution.
