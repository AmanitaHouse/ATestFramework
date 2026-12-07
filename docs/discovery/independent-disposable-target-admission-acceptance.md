# Phase 5 — Independent Disposable Target Admission and Genuine AmigaOS 3.1 Demonstration

> **Status:** Closed (2026-12-07). `INDEPENDENT_DISPOSABLE_TARGET_ADMISSION` ([`ADR-0012`](../adr/0012-objective-level-operator-authorisation.md)) was completed after a bounded admission-integrity and acceptance correction pass, a narrow final correction pass, and two host-authority establishment verifications. PR #42 was squash-merged into `main` as `c09bac75a3a9e663729846ed05e23c63a0a6de7b`, whose tree is identical to the reviewed head `16c11ab`. The host admission authority is installed (section 7).  
> **Architectural decision:** [`ADR-0014`](../adr/0014-independent-disposable-target-registration-and-admission.md), including admission-integrity amendments 9–13  
> **Target provisioning guide:** [`../targets/amigaos31-independent-disposable-provisioning.md`](../targets/amigaos31-independent-disposable-provisioning.md)  
> **Consumer workflow:** [`../../examples/amigaos31-independent-consumer/`](../../examples/amigaos31-independent-consumer/README.md)  
> **Genuine execution revision:** `fafc378141e578ea79b583a02677c41466e625d2` (`0.1.0rc3.dev0`, wheel SHA-256 `2f2286479662006043ca17160dd716826e15b92c3c9de29932145ac47b400461`; distinct from published `0.1.0rc2` wheel SHA-256 `65b247e7c2daa5bdd6a02981bbb46407cd696cfcac0bde86723c1c805aa28225`)  
> **Retained evidence and reassessment:** [`fixtures/independent-disposable-target-admission/`](fixtures/independent-disposable-target-admission/)

---

## 1. Outcome

**Acceptance verdict: `DEFECT_DETECTION_DEMONSTRATED`, not a functional application PASS.**

On the independently provisioned Commodore AmigaOS 3.1 target `amigaos31-a4000-indep-5`, run `3134c1b5-f02f-4e1f-94c0-1ecff770e535` executed `C:Avail` with an actual recorded return code of `0`. The independent `Avail` oracle and the Stage 6 assertions were satisfied, and all 9 durable artefacts were retained and digest-verified. Post-cleanup reclamation then failed: free memory was `9,556,400` bytes at baseline and `9,554,920` bytes after cleanup, a shortfall of `1,480` bytes against the unchanged 64-byte clamp. The framework tainted the target, bound the taint to this run, and refused the follow-up run before contact. That is a correct detection of a reclamation discrepancy. It is not evidence that the workload passed.

Every other provisioned target's execution is `REJECTED` (section 4).

The correction pass changed the admission implementation after these executions (section 2). The corrected implementation has been verified offline only, against the retained evidence and fixtures. No target was provisioned, no `Avail` execution was repeated, and no hold was cleared.

Two results are distinct and must not be merged:

- **Implementation acceptance.** The corrected admission layer (section 2) was accepted in the operator's independent merge review and merged as `c09bac7`. Its host admission authority is installed and verified (section 7). This acceptance rests on regression tests, CI, offline reassessment and read-only host checks, not on a new execution.
- **Historical execution result.** Run `3134c1b5` remains `DEFECT_DETECTION_DEMONSTRATED`. That verdict was derived from evidence retained before the corrections, and it is unchanged by them. It is not a functional application PASS, and the corrected implementation has not yet executed a workload on a live target.

---

## 2. Delivered Admission Layer

1. **Host-registered target authority (`atestframework.admit.disposable_registry`)** binds:
   - a stable `machine_id`;
   - verified emulator executable and configuration digests;
   - the complete writable storage inventory and read-only media;
   - explicit provisioning provenance;
   - a fixed `authoritative_disposition_dir`;
   - a dedicated loopback endpoint;
   - `ManagedSession` ownership;
   - explicit `ObjectiveAuthorisationGrant` records.
2. **WinUAE configuration and live-process verification (`atestframework.session.winuae`, `atestframework.session.cli`):**
   - extracts all writable mounts and refuses automount, GUI and debugger flags, relative paths, undeclared mounts, aliases and nested link escapes;
   - verifies the live session's PID, OS creation token, endpoint listener and command-line `.uae` identity before contact.
3. **Independent AmigaOS 3.1 provisioning (`tools/provision_amigaos31_disposable_target.py`).** The tool builds a dedicated A4000 environment from:
   - standalone WinUAE 6.0.3.0 and the shared read-only Kickstart 40.68 ROM;
   - clean Commodore AmigaOS 3.1 system files, with workstation customisations excluded;
   - `C:amigentd`, a fresh per-target key and an LF-only `S:UserStartup`.
4. **Admission-integrity corrections (this pass, [`ADR-0014`](../adr/0014-independent-disposable-target-registration-and-admission.md) amendments 9–13):**
   - **One host admission authority.** A per-user anchor pins the authoritative registry root and verified protected-target declarations. Consumer-supplied registry locations (`registry_dir`, `--registry-dir`, `ATEST_TARGET_REGISTRY_DIR`) cannot establish alternative authority. A duplicate registration under another root is refused.
   - **Durable disposition initialisation.** Registration writes a bound `CLEAN` record and records `disposition_initialised_at`. Missing, corrupt, unbound or relocated established state refuses admission, and is never defaulted to `CLEAN` or recreated.
   - **Fail-closed protected storage.** The following are all refused:
     - unverifiable historical boundaries;
     - configuration includes;
     - aliased or hard-linked configurations and keys;
     - hard-linked files nested inside writable storage;
     - writable storage overlapping any target's configuration, key, registry or disposition records.
   - **Runner-level binding.** `LifecycleRunner` binds every real-target loopback adapter run to the authoritative disposition. It enforces the registered grant before contact: adapters, capabilities, prepare, execute and cleanup operations, and commands. An endpoint verification alone never admits contact.
   - **Run- and session-scoped admission (final correction).** Binding requires live `ManagedSession` admission and records that session's identity. The binding is attached to the run once it holds the execution exclusion. Every contact must occur inside that run, while it still holds the exclusion, under the same session. The runner revokes the binding when the run ends on every path (completion, refusal, interruption, exception), so a previously authorised adapter cannot contact the target outside its active run.
   - **Evidence-derived acceptance verdict.** See section 5.

---

## 3. Epistemic Distinctions (`AGENTS.md` §2)

| Observation | Measurement or statement | Status |
| --- | --- | --- |
| Historical held target `disposable-amigaos-a4000` | Disposable WinUAE **AmigaOS 3.1** target, `TAINTED` by ApolloExplorer run `289d6efd-47ce-4180-87c8-0d5f14abb998`: `209,728` bytes not reclaimed after `ApolloExplorerSrv` exited (baseline `9,468,088`, final `9,258,360`). Refused before launch in every invocation. Record SHA-256 `6d56a4fd9cc734c021981e0c61e6873a97a7711481a4554705558dc956f7928b`, unchanged. | Independently verified observation |
| Separate ApolloOS finding | The `NewShell` / `EndShell` reclaim defect candidate on physical ApolloOS V4-SA (about `53,208` bytes per cycle, [`phase3-apolloos-newshell-reclaim-defect.md`](phase3-apolloos-newshell-reclaim-defect.md)) is a different finding on a different operating system. It is unrelated to both the `209,728`-byte and the `1,480`-byte failures. | Preserved record |
| `1,480`-byte reclamation failure on Commodore AmigaOS 3.1 | `indep-4` run `bae2f9cd` and `indep-5` run `3134c1b5`, each on a newly provisioned target: baseline `9,556,400`, final `9,554,920`, `1,480` bytes not restored. The values were identical in both runs. | Independently verified observation |
| Cause of the `1,480`-byte failure | **Not determined.** No cause is assigned. The two identical observations do not establish whether the retention is one-time or per-invocation, or which component holds it. The 64-byte clamp is unchanged, and the Shell was not pre-warmed to conceal the discrepancy. | Open question |
| `indep-1` launch failure | The session failed to start (`SessionLaunchError`). `S:UserStartup` on that target was observed to contain CRLF line endings. Provisioning was then changed to write LF only, and later targets started. The causal link between the CRLF line endings and the launch failure is **an inference, not a verified finding**. | Assumption (unverified inference) |
| Bounded capability limitation | `observe_amiga_dos_command` remains locked to `C:Echo ATEST_ORACLE_OK`, and `amiga_exec` remains blocked. `observe_application_lifecycle` admits only `C:Echo ATEST_ORACLE_OK` and `C:Avail`. | Accepted decision and verified observation |

---

## 4. Accounting for Every Provisioned Target

Every target from `indep-1` to `indep-5` is accounted for below. Every managed session's teardown was verified: process and descendants gone, endpoint released. Teardown success says nothing about the workload or the evidence. Verdicts are re-derived offline by `workflow.py reassess` from the retained evidence, and the reports are in [`fixtures/.../reassessment/`](fixtures/independent-disposable-target-admission/reassessment/).

| Target (endpoint) | Workflow summary (code revision) | Managed session | Primary run | Disposition afterwards (record SHA-256) | Verdict and principal reasons |
| --- | --- | --- | --- | --- | --- |
| `indep-1` (`:16802`) | `genuine-demo-287171bf-1` (`287171bf`) | `25415f9d2b4a`: `SESSION_FAILED` (`start_failed:SessionLaunchError`); PID 54132 torn down, verified | None (launch failed) | No record exists. Before the correction, this missing record was reported as `CLEAN`; that weakness is now closed (amendment 10). | `REJECTED`: no run. The limitation and `EXEC` "refusals" were argparse errors (`invalid choice: 'validate'`), **not** refusals for the stated reason (false positives). |
| `indep-2` (`:16803`) | `genuine-demo-2c59118b-1` (`2c59118b`) | `646fc9c1e1e2`: PID 20408, verified | `62dc38c8`: `INTERRUPTED` / `NOT_EXECUTED` (registry recheck refused under the run's own execution lock, a framework defect fixed in `3f9cc9be`) | `TAINTED` (runner error), `14f717e6…a864` | `REJECTED`: no execution and no evidence |
| `indep-3` (`:16804`), first invocation | `genuine-demo-3f9cc9be-1` (`3f9cc9be`) | `6fd304a07791`: verified | None (`adapter_options.amigent_src` was not a directory) | No run recorded by this invocation | `REJECTED`: no run. The outside-session refusal and the follow-up were **not demonstrated** (exit 1 with no result). |
| `indep-3` (`:16804`), second invocation | `genuine-demo-3f9cc9be-2` (`3f9cc9be`) | `0e4512ffe264`: verified | `a0c1fa3b`: `INTERRUPTED` / `NOT_EXECUTED` (`No module named 'PIL'` in the consumer environment) | `TAINTED` (runner error), `8a90cb05…5776` | `REJECTED`: no execution and no evidence |
| `indep-4` (`:16805`) | `genuine-demo-3f9cc9be-3` (`3f9cc9be`) | `b91ed15f6e26`: PID 50376, verified | `bae2f9cd`: `FAIL` / `CLEANUP_FAILED`, `1,480` bytes not restored. Post-cleanup collection was refused by the run's own admission lock (a framework defect fixed in `fafc3781`). Only 5 durable artefacts; `application_lifecycle_final` missing. | `TAINTED`, with the reason citing the lock refusal rather than reclamation; `ea93bda9…e723` | `REJECTED`: incomplete evidence, taint reason not a reclamation reason |
| `indep-5` (`:16806`) | `genuine-demo-fafc3781` (`fafc3781`) | `3794e1914bf3`: PID 28480, verified | `3134c1b5`: actual return code `0`, oracle satisfied, Stage 6 satisfied, 9 digest-verified artefacts, `COMPLETE`; `FAIL` / `CLEANUP_FAILED`, `1,480` bytes not restored | `TAINTED`, `taint_run_id` `3134c1b5`, reclamation reason; `29f18930…c6cc9` | `DEFECT_DETECTION_DEMONSTRATED`. The follow-up was refused before contact (`blocked-f394c43f`), and the outside-session attempt was refused (`blocked-1e157d70`). |

Every blocked-run record is preserved: `blocked-990302ee` (`indep-1`), `blocked-ce812b31` and `blocked-d0f54e3e` (`indep-2`), `blocked-7228c602` and `blocked-e9ed4642` (`indep-3`), `blocked-c610e062` and `blocked-e22b474b` (`indep-4`), and `blocked-1e157d70` and `blocked-f394c43f` (`indep-5`).

The fixtures contain the following, all copied read-only:

- the provisioning manifests;
- the disposition records, runs and durable artefacts for all five targets;
- all six workflow summaries.

The fixtures contain no keys, disk images or emulator configurations. The authoritative records remain in place, unchanged.

### 4.1 Disclosures

- During the original objective, the example's `run-state` working directory was deleted. That removed the per-invocation directories (session envelopes and inner reports) for the `287171bf`, `2c59118b` and `3f9cc9be` invocations. Their inner reports survive inside the corresponding workflow summaries. Only invocation `71fac5ac98494c22ad337b98361bc352` (`fafc3781`) survives in full. The authoritative disposition records, runs and artefacts were not affected.
- The original workflow reported success from verified teardown alone. It treated any non-zero exit as a refusal, and inferred the `Avail` return code from the presence of output rather than reading the recorded value. Those weaknesses produced the false positives listed above. They are corrected by the evidence-derived verdict in section 5.

---

## 5. Acceptance Verdict Rules

[`acceptance.py`](../../examples/amigaos31-independent-consumer/acceptance.py) derives one of three verdicts from retained evidence:

- `FUNCTIONAL_PASS`, exit code 0;
- `DEFECT_DETECTION_DEMONSTRATED`, exit code 2;
- `REJECTED`, exit code 1.

Both non-rejected verdicts require all of the following:

- a non-editable installation distinct from `0.1.0rc2`;
- each pre-launch refusal given **for its stated reason**;
- the held target refused and preserved byte for byte;
- the disposition was `CLEAN` before the run;
- every evidence index item durably persisted;
- 9 digest-verified durable artefacts;
- `COMPLETE` evidence, with the retained `result.json` matching the reported result;
- the **actual** return code recorded in `05_execute`, equal to 0, with the independent oracle satisfied;
- verified teardown.

Both also require the retained evidence to **mean** an orderly, healthy, cleaned-up run. Presence and digest integrity are not enough. Each post-cleanup observation's raw data must entail its semantic claim, and must agree with the final lifecycle evidence for the same run:

- the Stage 6 assertions were satisfied;
- the target was verified healthy, with no software failure;
- the application terminated in order;
- the owned files were confirmed absent;
- reclamation was measured consistently (delta equals baseline minus final) against the sealed tolerance, which may not exceed 64 bytes.

`FUNCTIONAL_PASS` additionally requires:

- reclamation within the sealed tolerance;
- no lifecycle issue, Stage 8 detail, failed stage or run message;
- the disposition remaining `CLEAN`;
- the wrong-expected follow-up producing a clean functional `FAIL`.

`DEFECT_DETECTION_DEMONSTRATED` additionally requires all of the following:

- the target moved from `CLEAN` to `TAINTED`, with `taint_run_id` equal to the run;
- reclamation beyond the sealed tolerance as the **only** failure: the single lifecycle issue, the Stage 8 detail (the only failed stage), the run message and the taint reason must each be exactly the reclamation failure for the measured values;
- the follow-up was refused before contact, citing that taint.

Any additional failure is `REJECTED`, so defect detection cannot mask it. Under these rules run `3134c1b5` remains `DEFECT_DETECTION_DEMONSTRATED` with every criterion satisfied, and every other run remains `REJECTED`. The reassessment reports were regenerated (schema `v2`) from the unchanged retained evidence.

---

## 6. Regression Coverage

- `tests/unit/test_independent_disposable_admission.py` contains the original 15 tests plus focused regressions for every demonstrated weakness:
  - cross-root and environment-variable registry bypass;
  - re-anchoring;
  - admission without an anchor;
  - duplicate configuration or disposition under a new identity;
  - durable initialisation and refusal of existing state;
  - missing, corrupt, unbound and relocated disposition, with no recreation;
  - pre-correction registrations;
  - unverifiable protected boundaries and configuration includes;
  - nested hard links;
  - writable overlap with another target's configuration, the registry, another target's disposition, protected storage or its own configuration;
  - configuration aliases;
  - runner binding against a consumer store;
  - grant capability, operation, command and adapter scope;
  - forged bindings;
  - binding revocation after a run that completes with an error, is refused after binding, or is cancelled by an exception propagating out of the run, with later contact through the adapter or a retained binding refused under the same live session;
  - contact through a binding not attached to a run, after its run released the exclusion, while a different run holds the exclusion, or under a replacement session;
  - verify-only preparation that writes nothing, refuses a missing registry root without creating it, and refuses undeclared or undeterminable configurations, colliding declarations, a registry root inside protected storage and a registered target reusing the protected port.
- `tests/unit/test_independent_consumer_acceptance.py` reassesses every retained summary to its expected verdict. It also checks that each of the following is rejected:
  - teardown-only success;
  - argparse false positives;
  - a missing or non-zero return code;
  - tampered artefacts, missing evidence items and inconsistent results;
  - a taint bound to another run;
  - an unexpected follow-up;
  - an outside-session refusal for the wrong reason.

  It also rejects digest-valid, re-sealed evidence that records an unhealthy target, a disorderly termination, unconfirmed or failed cleanup, an inconsistent reclaim measurement, a widened tolerance, or final lifecycle evidence that disagrees with the artefacts. For defect detection it rejects any additional lifecycle issue, Stage 8 detail, failed stage, run message or taint reason.

  It confirms that the `FUNCTIONAL_PASS` path is reachable only with semantically clean evidence: reclamation within 64 bytes, a clean transition and a clean wrong-expected `FAIL`. A PASS claim with a 1,480-byte or 65-byte shortfall is rejected. `reassess` is write-once and read-only.

---

## 7. Host Admission Authority (Installed)

The prepared host authority configuration was installed on the operator's host on 2026-12-07 (`established_at` `2026-12-07T02:24:57Z`). Cursor installed it as routine authorised configuration with `tools/establish_host_admission_authority.py --config`, from merged `main` `c09bac7`, immediately after a verify-only run. The prepared configuration was unchanged, and the installed anchor has SHA-256 `d4fa3f88a2c62d2eff4c67940595014360d172f228aea225e36c4df782373577`.

The verified configuration is:

- **Registry root:** the existing `.atestframework/host-state/target-registry`.
- **Protected target:** `disposable-amigaos-a4000` on port `16801`, with its authoritative disposition directory and all three configurations that mount its storage:
  - `A4000Test-shell-route-disposable.uae`;
  - `A4000Test-R92-disposable.uae`;
  - `A4000Test-R94-disposable.uae`.
  
  Its writable storage is `disposable-r92-a4000/DH0` and `DH1`.
- **Completeness:** `--verify-only` scanned all 16 WinUAE configurations under the ATestFramework host state, the `mindlink` configurations and the WinUAE `Configurations` folder. No undeclared configuration mounts the protected storage. Omitting any one of the three declared configurations is refused as an incomplete boundary.
- **Registered targets:** `indep-1` to `indep-5` were checked and are clear of the protected storage, configurations, disposition and port.
- **Pre-installation verify-only (merged `main`):** this repeated the checks for the registry root, the single protected target and port, the authoritative legacy store, the three configurations and the writable storage. It also scanned the framework host state and accounted for 6 held disposition records: the live legacy record, its preserved copy, and `indep-2` to `indep-5`.
- **Packaged-Python virtualisation:** the host's Python is the Microsoft Store (MSIX) build. Windows redirected the anchor write into that package's private `LocalCache`, where only processes of that package could see it. Cursor moved the tool-generated anchor byte-for-byte to the real per-user known-folder path, `%LOCALAPPDATA%\ATestFramework\host-admission-authority.json`, and removed the virtualised copy. The anchor is therefore the single per-user anchor for every interpreter, and any other interpreter is refused re-anchoring. The framework did not then detect packaged interpreters itself. This is addressed under `HOST_ADMISSION_AUTHORITY_PORTABILITY` ([`host-admission-authority-portability.md`](host-admission-authority-portability.md)).
- **Post-installation verification (normal admission path):** the anchor loads, its protected boundary re-verifies, and the registry opens at the anchored root. Pre-launch admission refuses:
  - `disposable-amigaos-a4000`, because of its authoritative `TAINTED` disposition;
  - `indep-1` to `indep-5`, because they were registered without durable disposition initialisation (disposition `UNKNOWN`).

  An alternative registry root, the `ATEST_TARGET_REGISTRY_DIR` override and re-anchoring to another root are all refused.
- **State:** a digest of 8,992 files covered the registry, the legacy store and preserved copy, the independent targets, the physical-enablement disposition, `DH0` and `DH1`, and the three configurations. It was identical before installation and after verification. The prepared configuration and the reports stay local under `.atestframework/host-authority/` and are not committed.

---

## 8. Preserved Assets and Governance Compliance

The following are untouched:

- the published tags and releases `v0.1.0rc1` and `v0.1.0rc2`;
- historical acceptance fixtures;
- the ApolloOS baseline;
- product defect records.

All `TAINTED` dispositions are preserved without reset, and no hold has been cleared: `disposable-amigaos-a4000` and `indep-2` to `indep-5`.

The correction passes involved no target provisioning, no live target execution, no repeated `Avail` execution, no recovery, no physical target contact, no unrestricted `EXEC`, no parallel orchestration and no release publication. The only processes launched were test-owned fake emulators inside `ManagedSession`, each with verified teardown. The 64-byte reclaim clamp is unchanged.

Installing and verifying the host admission authority likewise involved no emulator execution, provisioning, target contact, recovery, hold clearance or release publication. After installation, no WinUAE process was running.
