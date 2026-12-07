# Fresh Disposable Live Acceptance (AmigaOS 3.1 A4000)

> **Status:** Pre-registered. Live execution pending under `FRESH_DISPOSABLE_LIVE_ACCEPTANCE` ([`ADR-0012`](../adr/0012-objective-level-operator-authorisation.md), [`ADR-0014`](../adr/0014-independent-disposable-target-registration-and-admission.md)).
> **Framework revision:** `main` `0dfa9fc7530fa757ff8ca50dbd2921caec9b7a6c` (PR #44).

This section was committed before any emulator was launched under this objective. The workload, the expected results, the acceptance criteria and the measurement sequence below are fixed. They are not revised after execution, and they define the only basis on which a verdict is claimed.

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

Pending live execution.
