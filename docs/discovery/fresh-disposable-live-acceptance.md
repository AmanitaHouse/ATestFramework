# Fresh Disposable Live Acceptance (AmigaOS 3.1 A4000)

> **Status:** **Closed 2026-12-07 with outcome `REJECTED`.** Executed under `FRESH_DISPOSABLE_LIVE_ACCEPTANCE` ([`ADR-0012`](../adr/0012-objective-level-operator-authorisation.md), [`ADR-0014`](../adr/0014-independent-disposable-target-registration-and-admission.md)). After independent review the operator accepted the negative result, the evidence preservation, the `TAINTED` disposition of `indep-6`, the verified teardown and the consumer probe correction. PR #45 was squash-merged into `main` as `1c9d85f`. Run `3f9056f2` is not reclassified. Target `amigaos31-a4000-indep-6` remains held `TAINTED`. Where section 2.3 calls the delta "deterministic", the supported claim is that it was reproduced consistently. Follow-on: [`amigaos31-reclamation-diagnosis.md`](amigaos31-reclamation-diagnosis.md).
> **Framework revision:** `main` `0dfa9fc7530fa757ff8ca50dbd2921caec9b7a6c` (PR #44).
> **Evidence:** [`fixtures/fresh-disposable-live-acceptance/`](fixtures/fresh-disposable-live-acceptance/). Retained run evidence is copied byte-for-byte. Host-side captures replace the user-profile path with `%USERPROFILE%`.

Section 1 was committed (`a10064a`) and pushed before any emulator was launched under this objective. The workload, the expected results, the acceptance criteria and the measurement sequence below are fixed. They are not revised after execution, and they define the only basis on which a verdict is claimed.

---

## 1. Pre-registration

### 1.1 Installation and admission (completed before registration)

| Item | Value |
| --- | --- |
| Source | `git -c core.autocrlf=false archive 0dfa9fc` (LF, byte-identical to the commit) |
| Wheel | `atestframework-0.1.0rc3.dev0-py3-none-any.whl`, SHA-256 `c5c3adf9527f74fd59c368a5f7453ba7894798c7c1769a457cf38eb3272070aa` |
| Consumer interpreter | dedicated venv on Microsoft Store Python 3.13.14 (packaged, family `PythonSoftwareFoundation.Python.3.13_qbz5n2kfra8p0`), `PYTHONPATH` unset |
| Install | non-editable (`--no-deps`), dependencies `pillow 13.0.0`, `capstone 5.0.9` |
| Provenance | 127 `RECORD` hashes verified; 118 of 118 installed modules byte-identical to the git blobs at `0dfa9fc`; module loaded from the venv prefix |
| Host authority | normal admission path under the consumer interpreter; anchor SHA-256 `d4fa3f88…3577` (unchanged); real per-user location; no package-private copy |

A first build from a default `git archive` was superseded before any use. Git for Windows' system `core.autocrlf=true` had converted the sources to CRLF. The content was otherwise identical, which was verified by normalising a module to LF and reproducing the committed blob. That build was never used for admission or execution, and it is retained locally.

### 1.2 Target

| Item | Value |
| --- | --- |
| Machine identity | `amigaos31-a4000-indep-6` |
| Endpoint | `127.0.0.1:16807` (dedicated; unused before provisioning) |
| Provisioning | `tools/provision_amigaos31_disposable_target.py` at `0dfa9fc`, `provisioned_and_verified`, 363 files from the clean Commodore AmigaOS 3.1 tree, developer customisations excluded |
| Writable storage | the target's own `DH0` and `DH1` only (`DH1` empty) |
| Read-only media | Kickstart 3.1 A4000 ROM, SHA-256 `71236ed6…fe9a` |
| Emulator | WinUAE `winuae64.exe`, SHA-256 `f3e55700…3123`; 68040, 2 MiB Chip, 8 MiB Fast |
| Daemon | `amigentd`, SHA-256 `6d5f6d0e…466a`, fresh per-target key; `S:UserStartup` starts only `amigentd` and opens no Shell |
| Disposition | `CLEAN` ("initialised at registration"), with a registration binding |
| Objective grant | `FRESH_DISPOSABLE_LIVE_ACCEPTANCE`. Commands `C:Avail` and `C:Echo ATEST_ORACLE_OK`; prepare `mkdir`; execute `observe_application_lifecycle`; cleanup `rmdir`; reclamation tolerance 64 bytes |
| Pre-launch admission | `admissible` under the consumer interpreter. The legacy target is refused (`TAINTED`); `indep-1` to `indep-5` are refused (no durable disposition initialisation) |

### 1.3 Control workload

The control is the existing, unmodified independent consumer workflow ([`examples/amigaos31-independent-consumer/`](../../examples/amigaos31-independent-consumer/README.md)). It runs from the LF extract of `0dfa9fc` against the installed wheel. No spec, oracle, criterion or tolerance is changed.

| File at `0dfa9fc` | SHA-256 |
| --- | --- |
| `workflow.py` | `e6eae9dbf86b6652535844d7505e1ea8f4ba9d371b7ce977ff527140d34476ff` |
| `acceptance.py` | `3a76aefdd2d9a7da8f26482c868eedb741308abf91f64e401cf07d2dfea6e829` |
| `specs/avail_lifecycle_pass.json` | `6f2228039274e99a3eb3cdadcd33c725736f7c6d7e527aa6cb0ad04783e047b4` |
| `specs/avail_wrong_expected.json` | `e3864016676f596799020862d9034edabb4899f91414c9b010db35a46b8a9edc` |
| `specs/limitation_dos_avail.json` | `c0d31205dc6cef2ead436a5bb9eea1ff47db6c34669f1caa532554825051fb98` |
| `specs/prohibited_exec.json` | `f7a2efe7e3b0499d7b291c267cec9de640ac3eb985d778677049aff8cce5e1a6` |

Invocation, which runs once:

```text
<venv>\Scripts\python.exe <extract>\examples\amigaos31-independent-consumer\workflow.py run
  --wheel <dist>\atestframework-0.1.0rc3.dev0-py3-none-any.whl
  --expected-commit 0dfa9fc7530fa757ff8ca50dbd2921caec9b7a6c
  --target amigaos31-a4000-indep-6 --objective FRESH_DISPOSABLE_LIVE_ACCEPTANCE
  --amigent D:\Development\per\amigent\src
  --summary <host-state>\fresh-live-acceptance\summary-run1.json
```

**Expected results:**

1. **Before launch, with no emulator running:**
   - the held legacy target is refused and preserved byte-for-byte;
   - `observe_amiga_dos_command C:Avail` is refused (a limitation);
   - `amiga_exec` is refused (prohibited);
   - a `--state-dir` bypass is refused, and no bypass store is created;
   - a run outside a managed session is `PREREQUISITE_BLOCKED` / `NOT_EXECUTED`.
2. **Inside one `ManagedSession`** (maximum 240 s), the primary run of `avail_lifecycle_pass.json` should give:
   - live runtime verification;
   - `C:Avail` return code 0;
   - Stage 6 assertions `avail_memory_table_valid` (Chip maximum ≥ 1 MiB, Fast maximum ≥ 4 MiB) and `output_contains "Type  Available"` satisfied;
   - the independent oracle in the 1.5–2.2 MB Chip and 7.5–8.6 MB Fast ranges;
   - all eight evidence items durably persisted;
   - exactly 9 digest-verified durable artefacts;
   - post-cleanup target health verified, termination `ORDERLY`, and `RAM:atest/lifecycle-disposable/` `confirmed_absent`.
3. **Reclamation** is measured against the unchanged 64-byte tolerance:
   - **Within tolerance:** `functional=PASS`, `cleanup=CLEAN`, and the disposition stays `CLEAN`. The workflow then runs `avail_wrong_expected.json`, a 512 MiB Fast requirement, which must give a clean functional `FAIL` with the disposition still `CLEAN`.
   - **Beyond tolerance:** the target is durably `TAINTED`, bound to the primary run, and the follow-up run is `PREREQUISITE_BLOCKED` before contact.
4. **After the session:**
   - teardown is verified, covering the process and every descendant;
   - the endpoint is entirely free;
   - no `winuae*` process remains.

**Verdict rules:** the verdict is the output of `acceptance.assess`, unmodified, on the retained evidence:

| Verdict | Exit | Condition |
| --- | --- | --- |
| `FUNCTIONAL_PASS` | 0 | Every common criterion holds, plus the three pass criteria |
| `DEFECT_DETECTION_DEMONSTRATED` | 2 | Reclamation beyond tolerance is the sole failure, taint is bound to the run, and the follow-up is refused before contact |
| `REJECTED` | 1 | Anything else |

Teardown verification is necessary but never sufficient.

**Prior observations (not a prediction of this run's outcome):** the earlier runs on `indep-4` and `indep-5` both measured a reclaim delta of 1,480 bytes (`indep-5`: baseline 9,556,400, final 9,554,920). No cause has been assigned to that delta.

### 1.4 Measurement sequence (as implemented at `0dfa9fc`, not altered)

1. **Boot.** WinUAE cold-boots the provisioned image inside `ManagedSession`. `S:UserStartup` starts `amigentd`; no Shell is opened beforehand.
2. **Runtime verification** (`capture_baseline`). Reads `sysinfo` (including `total_free`, uptime and tasks), volumes, screen health, the window count and the `RAM:` entry count.
3. **Stage 3 baseline.** `read_resources()` gives `free_bytes = sysinfo.total_free`.
4. **Stage 4 prepare.** The framework:
   - creates the workspace parent `RAM:atest` (not session-owned, and never removed);
   - creates `RAM:atest/lifecycle-disposable/`;
   - writes `owned-marker`.

   No fresh resource read is taken; the reported `free_bytes` is the cached baseline.
5. **Stage 5 execute.** The Echo Shell route:
   - stages a script drawer in `RAM:`;
   - opens a Shell through the Workbench menu;
   - runs `C:Avail` and verifies that the Shell task terminated;
   - removes the staging files.

   The framework then observes health, filesystem and termination, and takes an execute-stage resource read.
6. **Stages 6 and 7.** Assertions, then evidence retrieval.
7. **Stage 8 cleanup.** Deletes `owned-marker` and the leaf directory, then takes a fresh `read_resources()`. `verify_cleanup` compares that read with the Stage 3 baseline (|Δ| ≤ 64). The post-cleanup lifecycle observation (four durable artefacts) takes its own resource read.

Conditions that this sequence does not control are recorded here, not changed:

- **Boot settling.** On `indep-5`, `total_free` was 9,474,328 at uptime 20 s during runtime verification, and 9,556,400 at the Stage 3 baseline seconds later.
- **Workspace parent.** `RAM:atest` is created after the baseline and remains afterwards.
- **Shell route.** It opens and closes a Shell between baseline and final.

These are uncontrolled conditions, not established causes.

### 1.5 Bounded repeat

At most one identical repeat of the same invocation is permitted, with a new summary path and a fresh `ManagedSession` cold boot. Both conditions must hold:

- the primary verdict is `FUNCTIONAL_PASS`;
- the target remains `CLEAN`.

The repeat is a comparative reclamation measurement only, and it does not alter the primary verdict. If the target is tainted, or the primary verdict is anything else, there is no repeat, retry or recovery. The evidence and the hold are preserved.

---

## 2. Results

### 2.1 Invocations and identifiers

Everything below ran in a single workflow invocation, from 10:37:32Z to 10:38:26Z on 2026-12-07. Its invocation directory is `00534ed3de0e48cda0ceb1d0085d7a97`. No other emulator launch, run or retry took place under this objective.

| Step | Identifier | Outcome |
| --- | --- | --- |
| Held legacy target, `verify-prelaunch` | `disposable-amigaos-a4000` | refused (`TAINTED`); record SHA-256 `6d56a4fd…928b` unchanged |
| `observe_amiga_dos_command C:Avail` | (definition refused) | refused: "admits only 'C:Echo ATEST_ORACLE_OK'" |
| `amiga_exec` | (definition refused) | refused: "physical EXEC operation 'amiga_exec' is blocked" |
| `--state-dir` bypass | (no run) | refused: "disposition bypass refused"; no bypass store created |
| Run outside any `ManagedSession` | `blocked-a91c1a76-fad9-445c-83ce-62e2c0d4d0fe` | `PREREQUISITE_BLOCKED` / `NOT_EXECUTED`, no contact. Message: "missing objective authorisation for target 'amigaos31-a4000-indep-6'" (section 3.1) |
| `ManagedSession` | `disposable-amigaos31-a4000-indep-6-ef07368be334` | WinUAE PID 55088 verified against the registered executable and configuration |
| Primary run, `avail_lifecycle_pass.json` | `3f9056f2-14a2-4d33-a0ba-7996d9763457` | `functional=FAIL`, `infrastructure=COMPLETED`, `cleanup=CLEANUP_FAILED`, `tainted=true` |
| Follow-up after the taint | `blocked-6d052700-9785-4e52-a211-fe30cddb8df1` | `PREREQUISITE_BLOCKED` before contact ("blocked by authoritative disposition TAINTED") |
| Offline reassessment | `acceptance-run1-reassessed.json` | `REJECTED`, with the same unsatisfied criteria |

### 2.2 Workload and assertions

`C:Avail` ran on the live AmigaOS 3.1 Workbench through the Echo Shell route and returned code 0:

```text
Type  Available    In-Use   Maximum   Largest
chip    2022384     70672   2093056   2021888
fast    7429536    959072   8388608   7401560
total   9451920   1029744  10481664   7401560
```

Observed results against expectations:

- **Stage 6 assertions:** passed. `avail_memory_table_valid` and `output_contains "Type  Available"` both held.
- **Independent oracle:** satisfied (Chip maximum 2,093,056; Fast maximum 8,388,608).
- **Evidence:** completeness `COMPLETE`; all 8 evidence items durably persisted.
- **Durable artefacts:** 9, all reloaded and SHA-256 verified.
- **Post-cleanup target health:** verified healthy.
- **Termination:** `ORDERLY`, with a fresh final observation.
- **Cleanup:** `RAM:atest/lifecycle-disposable/` `confirmed_absent`.

### 2.3 Resource measurements

All values are `sysinfo.total_free`, in bytes. The sequence is the pre-registered one (section 1.4); nothing was added, pre-warmed or re-baselined.

| Point | Time (UTC) | `indep-6` run `3f9056f2` | `indep-5` run `3134c1b5` (historical) |
| --- | --- | --- | --- |
| Runtime verification (uptime) | 10:37:57 | 9,474,328 (19 s) | 9,474,328 (20 s) |
| Stage 3 baseline | 10:37:57–10:38:01 | 9,556,400 | 9,556,400 |
| Stage 4 prepare (cached value, not a read) | 10:38:01 | 9,556,400 | 9,556,400 |
| Execute-stage read | 10:38:16 | 9,554,672 (Δ 1,728) | 9,554,672 (Δ 1,728) |
| Stage 8 post-cleanup read | 10:38:24 | 9,554,920 (Δ 1,480) | 9,554,920 (Δ 1,480) |

Environment at runtime verification:

- Kickstart 40.68, Exec 40.10, 68040;
- Chip free 2,027,528, Fast free 7,446,800;
- 16 tasks, none of them an interactive Shell;
- `RAM:` had 3 entries; 1 Workbench window.

The 64-byte tolerance was applied unchanged, and Stage 8 recorded "free_bytes variation unexplained: final=9554920 baseline=9556400 delta=1480 tolerance=64".

Every measurement point is identical to the historical `indep-5` run. That run used a different wheel (`fafc3781`), a different target and a different day; `indep-4` recorded the same 1,480-byte delta. The discrepancy is therefore reproducible and deterministic in this configuration. Its cause is **not** established, and no cause is assigned here.

### 2.4 Durable artefact verification

The `acceptance.py` inspection reloaded the store for run `3f9056f2`. It verified every content digest, decoded each observation payload and checked raw-to-semantic entailment for every post-cleanup domain:

| Stage | Artefacts |
| --- | --- |
| Execute | acquisition record; filesystem, health, termination and resources observations |
| Post-cleanup | filesystem, health, termination and resources observations |

`result.json` agrees with the inline run result. The copies under `fixtures/fresh-disposable-live-acceptance/retained-evidence/` are byte-identical, and `.gitattributes` marks them `-text`.

### 2.5 Verdict

**`REJECTED`** (exit code 1). It was derived by the unmodified `acceptance.assess`, both in-line and in the offline reassessment. This is neither a `FUNCTIONAL_PASS` nor a `DEFECT_DETECTION_DEMONSTRATED` result.

Unsatisfied criteria:

1. `outside_session_refused_before_contact`. The run outside a session was refused before contact, but not by the managed-session gate (section 3.1).
2. `functional_pass_clean_transition`, `reclamation_within_sealed_tolerance` and `wrong_expected_followup_clean_fail`. Reclamation exceeded the tolerance, so the pass path is unavailable.

Every other criterion was satisfied, including the three defect-detection criteria:

- the taint is bound to run `3f9056f2` with the exact reclamation reason;
- reclamation was the sole failure;
- the follow-up was refused before contact.

Under the pre-registered rule this remains `REJECTED`. The record does not reclassify it.

### 2.6 Target disposition

`amigaos31-a4000-indep-6` is `TAINTED`. The record has `taint_run_id` `3f9056f2-14a2-4d33-a0ba-7996d9763457` and the reason "application lifecycle evidence failed: free memory not restored to baseline (baseline=9556400, final=9554920)". It also shows `recovery_verified: false` and `operator_confirmed: false`.

The target is held. There was no retry, recovery or hold clearance. The bounded repeat (section 1.5) was not performed, because its preconditions (`FUNCTIONAL_PASS`, target `CLEAN`) were not met.

### 2.7 Emulator teardown

The session reported `COMPLETED_TEARDOWN_VERIFIED`:

- graceful `window_close` (`wm_close_posted`), not forced, exit code 0;
- the process and every descendant are gone;
- endpoint `127.0.0.1:16807` was released with no listeners left;
- the session record was persisted.

The workflow's own post-check found the endpoint free. No `winuae*` process remained after the run, or at any later check.

### 2.8 Preservation

| Item | Result |
| --- | --- |
| Installed authority anchor | SHA-256 `d4fa3f88…3577`, unchanged; never relocated, re-established or re-anchored |
| Protected records | legacy `6d56a4fd…`, preserved copy `b82f3f63…`, `indep-2` `14f717e6…`, `indep-3` `8a90cb05…`, `indep-4` `ea93bda9…`, `indep-5` `29f18930…`: all unchanged |
| Held targets | legacy target and `indep-1` to `indep-5` still refused before launch |
| Release tags | `v0.1.0rc1` `a2c483e` → `43efdd7` and `v0.1.0rc2` `6c5259a` → `468cf49`, locally and on the remote |
| Tolerance | `ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES = 64` |
| Host-state digest | 8,992 pre-existing files: 0 changed, 0 removed. Additions: this objective's build and venvs, the `indep-6` target and registry entry, and evidence |

The physical ApolloOS target was not contacted.

---

## 3. Discovered defects and observations

### 3.1 Consumer outside-session probe masked by the objective gate (defect, consumer workflow)

The admission-integrity correction pass added the runner binding `bind_registered_loopback_run`. It resolves the objective grant before it calls `verify_live_session_target_admission`, which holds the managed-session gate.

`ATEST_OBJECTIVE_ID` is set only by `session.cli run`, and a consumer target configuration cannot name an objective. So the workflow's run outside a session is now refused for a missing objective, and the managed-session gate is never reached.

The refusal is still fail-closed and before contact; the framework's gates are unaffected. But the probe no longer demonstrates what its criterion asserts, and every future workflow run would be `REJECTED`. This went undetected because the `indep-5` acceptance used blocked-run records retained under the earlier gate order, and the consumer workflow had not been run live since that change.

**Narrow offline correction (this branch; not validated live):**

- `workflow.py` adds `outside_session_probe_env`. The probe names the authorised objective, as `session.cli run` does, so the managed session is the only missing prerequisite.
- The framework gate order and `acceptance.py` are unchanged.

**Regressions:**

- `test_outside_session_refusal_reaches_session_gate_only_with_objective` shows the refusal with and without the objective, with no contact in either case.
- `test_outside_session_probe_names_the_objective`.
- `test_fresh_indep6_run_rejected_for_masked_outside_session_probe` pins this run's verdict and unsatisfied set to the retained evidence.

Live validation needs a separately authorised run on a fresh target, because `indep-6` is held.

### 3.2 Reclamation discrepancy (observation; cause not determined)

The 1,480-byte shortfall reproduced exactly on a freshly provisioned target, at the same measurement points. The uncontrolled conditions listed in section 1.4 were all present and unchanged:

- boot settling before the baseline;
- the `RAM:atest` parent created after the baseline and never removed;
- the Shell route opening and closing a Shell between baseline and final.

None of them has been shown to account for the delta. Distinguishing them needs additional measurement points, which is a separately authorised diagnosis. That is a proposal, not something undertaken here.

### 3.3 Build provenance (process observation)

A default `git archive` on this host applies `core.autocrlf=true` from the system Git configuration. A wheel built from such an extract is not byte-identical to the commit. Building from `git -c core.autocrlf=false archive` and comparing every module with its committed blob (section 1.1) closes this gap.
