# `AMIGAOS31_EXECUTION_ENVIRONMENT_QUALIFICATION` — pre-registered plan

> **Status:** Pre-registered. Committed and pushed before any live execution, as the authorisation requires (§6). The commit is recorded in section 3 of the [objective record](amigaos31-execution-environment-qualification.md).
> **Objective record:** [`amigaos31-execution-environment-qualification.md`](amigaos31-execution-environment-qualification.md).
> **Draft ADR:** [`ADR-0015`](../adr/0015-execution-environment-initialisation-and-qualification.md) (**Proposed**, not ratified).

This plan fixes, before any target is launched:

- the sequences and the exact text each may type;
- the measurement points;
- the order of sequences on each target;
- the decision branches that choose the next target's plan;
- the halt and stop rules.

Results are **diagnostic only**. No step produces an application acceptance result, a `FUNCTIONAL_PASS` or an approved baseline. Stability never establishes legitimacy.

A change to anything below after the first launch is a **plan amendment**. It must be committed and pushed before the next target is launched, and it is reported in the PR.

---

## 1. Admitted operations

The operation is `qualify_execution_environment` with the single argument `plan`, and capability `diag.environment_qualification`. It is admitted only:

- on a fresh disposable target provisioned with `--permit-environment-qualification`;
- inside the target's `ManagedSession`, through the registered loopback binding (Stage 1 gate `_verified_environment_qualification_ownership`);
- as the only execute operation of the definition;
- when every command text the plan types is in the objective grant's `allowed_commands`. This is checked on the host before contact (`enforce_objective_grant_scope`) and again when the adapter binds the run scope (`require_admitted_plan`).

| Sequence | What it does | Exact text typed |
| --- | --- | --- |
| **A** (requester isolation) | Opens Workbench's `Execute command...` requester and cancels it with the gadget labelled exactly "Cancel" | Nothing |
| **B** (console isolation) | Runs one read-only command through the requester. No interactive Shell is opened. Only a window that appeared during the step may be closed, through its close gadget | `C:Avail >NIL:` |
| **C** (`newshell`) | The existing route, unchanged: requester, `NewShell`, `cd RAM:`, `C:Execute` of the sealed script running `C:Avail`, `EndShell`, staging deleted | `NewShell`, `C:Avail` (inside the sealed script) |
| **C** (`newcli`) | As above, opening the Shell with `NewCLI` | `NewCLI` |
| **C** (`newshell_from_nil`) | As above, opening the Shell with no startup script | `NewShell FROM NIL:` |
| **R** (resident cross-check) | One `newshell` route cycle whose script runs `C:Resident` with no arguments under `FailAt 21`. The return code and the Shell window text are recorded, not enforced | `C:Resident` |

Every requester call goes through a guard (`guarded_requester_ui`) that refuses:

- any other menu path;
- any other typed text;
- keys other than Backspace and Return;
- anything but a single left click.

`EXEC`, confined or unrestricted, is never used. No other command can be typed.

---

## 2. Measurement points

Every reading uses a fresh AmiGent connection, as in [`AMIGAOS31_RECLAMATION_DIAGNOSIS`](amigaos31-reclamation-diagnosis.md).

| Point | Content |
| --- | --- |
| Stage 3 baseline | Live `sysinfo` reading, retained as a `baseline_observation` artefact and published as `fictional: false` with current-run provenance only after host-side verification (objective record, section 3) |
| `P0`–`P5`, `K0`–`K5` | The diagnosis's existing prepare and cleanup observations and comparisons, unchanged |
| `E0_interference` | Three back-to-back light readings (observation interference check) |
| `E1_observation_only` | Full observation before the first step |
| `Q<n><kind>[<cycle>]:<mark>` | Light readings at each requester mark (`requester_open`, `command_typed`, `after_command`, `after_cancel`, `after_close`) and each route checkpoint (`R0`, `S1`, `S2`, `U0_requester_open`, `U0_command_typed`, `U0_shell_window`, `U0_shell_ready`, `I0`, `O3`, `R1`, `C1`, `C2`) |
| `Q<n>..._settle` | Three light readings two seconds apart after every unit |
| `Q<n>..._after` | Full observation after every unit (each requester step, each Shell cycle, `R`) |

A **full observation** records:

- Chip, Fast and total free memory, and the largest Chip and Fast blocks, before and after the observation itself;
- the `RAM:` tree and volumes;
- tasks, loaded modules and exec public ports;
- the DOS CLI tables and task array, the resident list, and the new `rn_Info`, `di_McName`, `di_DevInfo` and `DosList` chain reads.

Each unit's delta is its `_after` reading minus the preceding `_after` (or `E1`) reading. Cleanup comparisons add one per unit (`unit:<label>`) and `qualification_cleanup` (last unit to `K4`).

---

## 3. Pre-registered plans

| Plan | Order |
| --- | --- |
| `P1` | A, B, C (`newshell`, 5 cycles), R |
| `P2-requester-repeat` | A, A, C (`newshell`, 5 cycles) |
| `P2-route-first` | C (`newshell`, 5 cycles) |
| `P2-newcli` | A, B, C (`newcli`, 5 cycles) |
| `P2-newshell-from-nil` | A, B, C (`newshell_from_nil`, 5 cycles) |
| `P3-requester-command` | B, C (`newshell`, 5 cycles). Added by amendment 1 (section 8) |
| `P3-requester-command-resident` | B, C (`newshell`, 5 cycles), R. Added by amendment 2 (section 8) |

All Shell cycles of a plan run in the same boot. Each target runs exactly one plan, in one run.

---

## 4. Targets and limits

- At most **three** fresh disposable AmigaOS 3.1 A4000 targets, provisioned in order and only when the branches below call for one:
  - `amigaos31-a4000-indep-8` on `127.0.0.1:16809`;
  - `amigaos31-a4000-indep-9` on `127.0.0.1:16810`;
  - `amigaos31-a4000-indep-10` on `127.0.0.1:16811`.
- Provisioning: the existing tool, `--objective-id AMIGAOS31_EXECUTION_ENVIRONMENT_QUALIFICATION --permit-environment-qualification`, tolerance 64.
- One `ManagedSession` per target, launched by the harness `examples/amigaos31-independent-consumer/qualify_execution_environment.py`, with verified teardown. No parallel orchestration and no additional reboots.
- Package: a non-editable wheel built from the pushed commit, with provenance verified by the harness.
- Every target receives exactly one run and is then never contacted again, whatever its disposition.

---

## 5. Localisation and classification rules

| Rule | Definition |
| --- | --- |
| Loss | A unit delta below −64 bytes in total, Chip or Fast free memory |
| Localisation | The first unit, in plan order, with a loss |
| Stability (diagnostic) | For a C step: per-cycle \|total\|, \|Chip\| and \|Fast\| ≤ 64; cumulative variation from the step start within the same limits; no systematic downward drift (not every cycle decreasing total free memory) |
| Initialisation cycle | Stability is evaluated over all five cycles and, separately, over cycles 2–5 relative to the end of cycle 1 |
| Repeated loss | A C step that is unstable over cycles 2–5 |
| Stable but unidentified | A loss at one unit, with cycles 2–5 stable, and no structural identification from the observations |
| Candidate route | A route whose first cycle and later cycles show no loss, on a target where `P1` localised the loss to Shell creation |

Classifications are reported with their evidence category. Labelling an allocation as an operating system cache or initialisation state is inference unless an observation identifies it structurally.

---

## 6. Decision branches

**Target 1 (`indep-8`) always runs `P1`.** The plan for each later target depends on what `P1` localised:

| `P1` result | Target 2 | Target 3 |
| --- | --- | --- |
| Loss at **A** (requester open and cancel) | `P2-requester-repeat` | Only if target 2 does not reproduce the loss at its first A: `P1` (reproduction) |
| Loss at **B** (requester command) | `P2-route-first` | Only if target 2's first cycle does not show a comparable loss: `P1` (reproduction) |
| Loss at **C1** (first Shell creation), none at A or B | `P2-newshell-from-nil` | If target 2's first cycle also loses: `P2-newcli`. If it does not: `P2-newshell-from-nil` (candidate reproduction) |
| Loss at a later C cycle or at R | `P2-route-first` | None |
| No loss anywhere | `P2-route-first` (the original `indep-7` order) | None |
| Repeated loss in C (route rejected) | `P2-newshell-from-nil` | `P2-newcli` |
| A halted (for example no unique Cancel gadget) | `P2-route-first` | None |
| B halted, A passed | `P2-requester-repeat` | None |

Stop early when a branch says "None" or "only if" does not apply. Fewer targets are preferred when they are sufficient.

---

## 7. Halt and stop rules

**Within a run:**

- A halted step (`UNCERTAIN-HALT`, `ADMISSION_REFUSED`, route failure, or a C cycle whose `C:Avail` return code or oracle fails) stops the remaining steps. The runner then assesses the run immediately; assessment is never deferred:
  - a halt whose reason contains `UNCERTAIN` or `CLEANUP-FAIL` leaves the target's state unknown. The runner does **not** attempt cleanup; it records cleanup `UNCERTAIN` or `CLEANUP_FAILED` and taints the target (fail-closed);
  - any other halt proceeds to cleanup and the Stage 8 verification.

  *Corrected by amendment 1: the original text said every halt proceeds to cleanup and Stage 8, which misdescribed the runner's existing fail-closed handling.*
- Free memory below the Stage 3 baseline minus 1 MiB after any unit stops the remaining steps.

**Expected verdicts.** The unchanged Stage 8 verification compares the final reading with the Stage 3 baseline at a 64-byte tolerance. A retained first-use allocation therefore gives `CLEANUP_FAILED` and a `TAINTED` target. This is the expected, accepted negative result. The target is held and receives no further contact, recovery, hold clearance or baseline adjustment.

**Across targets, live work stops entirely when:**

- a pre-launch probe is not refused at the managed-session gate;
- the live baseline provenance cannot be verified (Stage 3 refused);
- teardown is not verified, or any WinUAE process remains;
- a protected record, the anchor, a tag or the tolerance changes;
- a framework defect is found. A fix then needs a plan amendment, committed and pushed, before the next target;
- a disposition outside `CLEAN`/`TAINTED` (for example `RECOVERY_REQUIRED` or `UNKNOWN`) arises.

---

## 8. Amendment 1 (after target 1, before target 2)

Committed and pushed before target 2 was provisioned.

**What target 1 showed.** `P1` on `indep-8` halted at its first step (A). The requester window ("Execute a File") reported two `button` gadgets with **empty labels**, so no gadget labelled "Cancel" existed. The pre-registered rule halted without guessing. The assumption in section 2.4 of the objective record is therefore refuted for AmiGent's UI tree. Sequence A is **not achievable as pre-registered**.

**Branch followed, unchanged.** The table in section 6 gives `P2-route-first` for target 2 when A halts.

**Addition.** Sequence B needs no gadget labels: it types into the string gadget and presses Return. A new plan, `P3-requester-command` (B, then five `newshell` cycles), uses only admitted operations and command texts. It is used only as follows:

| Target 2 (`P2-route-first`) result | Target 3 |
| --- | --- |
| Loss at its first cycle (first use reproduced) | `P3-requester-command`, to separate the requester's command path from Shell creation |
| Repeated loss (route rejected) | None. Both alternative-route plans (`P2-newcli`, `P2-newshell-from-nil`) start with A, which would halt. The alternative routes are reported as not tested |
| No loss | None |

**Correction.** Section 7's description of halt handling is corrected; see the note there.

### Amendment 2 (after target 2, before target 3)

Committed and pushed before target 3 was provisioned.

**What target 2 showed.** `P2-route-first` on `indep-9` reproduced the first-cycle loss (−1,360 bytes) with cycles 2–5 stable. Under amendment 1, target 3 runs the requester-command plan.

**Change.** Target 3 runs `P3-requester-command-resident` (B, five `newshell` cycles, then R) instead of `P3-requester-command`. R appears only in `P1`, which halted before reaching it, so without this change the authorised `C:Resident` cross-check would not run at all. R runs last, after every measured B and C unit, so it cannot affect their deltas or the stability evaluation. No other plan, branch or rule changes. Target 3 is the last target under the limit of three.

**Outcome (recorded after execution; the plan above is unchanged).** Target 3 failed before any protocol contact because the harness was given the AmiGent checkout root instead of its source root. B, the cycles and R did not run, and no further target was provisioned. See section 4.6 of the objective record.

## 9. `C:Resident` expectations

- The clean 3.1 `SYS:C` has no `Resident` file. The expected outcome is a Shell error and a return code of 10 or more, recorded through `FailAt 21`. This is an assumption to be observed.
- If `C:Resident` fails, the resident cross-check through `C:Resident` is reported as **not achievable as authorised**. The internal `Resident` is not substituted. Admitting it would be an operator decision.
- The `di_DevInfo` device-list read is compared with the `volumes()` result whatever `C:Resident` does.

---

## 10. Records

- Summaries: `.atestframework/environment-qualification/summary-<target>.json` (write-once), with invocation directories beside them.
- Sanitised copies (per-target key redacted) and retained evidence: `docs/discovery/fixtures/amigaos31-execution-environment-qualification/`, marked `-text`.
- Every run, session, artefact and protected-record digest is listed in section 4 of the objective record.
