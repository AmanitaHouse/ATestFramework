# `AMIGAOS31_EXECUTION_ENVIRONMENT_QUALIFICATION`

> **Status:** **Closed** (2026-12-08). Completed but **incomplete** diagnostic
> investigation. Merged as `b40d514` (PR #47; reviewed tree `003c949`). Does
> **not** demonstrate a qualified execution environment. Historical verdicts and
> the held dispositions of `indep-8`, `indep-9` and `indep-10` are preserved.
> Successor: [`QUALIFIED_APPLICATION_LIFECYCLE_ACCEPTANCE`](qualified-application-lifecycle-acceptance-proposal.md).
> **Predecessor:** [`AMIGAOS31_RECLAMATION_DIAGNOSIS`](amigaos31-reclamation-diagnosis.md) (closed; merged as `98370ab`, PR #46).
> **Proposal followed:** [`amigaos31-execution-environment-qualification-proposal.md`](amigaos31-execution-environment-qualification-proposal.md).
> **Draft ADR:** [`ADR-0015`](../adr/0015-execution-environment-initialisation-and-qualification.md) (**Proposed**, not ratified).
> **Pre-registered plan:** [`amigaos31-execution-environment-qualification-plan.md`](amigaos31-execution-environment-qualification-plan.md).

This objective localises, and where possible identifies, the 1,360-byte first-use allocation (Chip 1,040, Fast 320) measured on `indep-7`. It also measures the stability of repeated Shell cycles, and drafts how execution environment qualification would be accounted separately from cold-start testing and from application lifecycle reclamation. It does **not** implement or approve an application-ready baseline, and it claims no `FUNCTIONAL_PASS`.

---

## 1. Operator decisions (2026-12-07)

| Decision | Category |
| --- | --- |
| Merge PR #46 at head `afead2a` once CI is green; close `AMIGAOS31_RECLAMATION_DIAGNOSIS`. Merged as `98370ab`; feature branches retained | Operator-confirmed; verified (merge commit `98370ab`) |
| Run `c16114d2` keeps its actual outcome (`CLEANUP_FAILED`); `indep-7` stays `TAINTED` | Accepted decision |
| The measured 120-byte framework cleanup defect is accepted as identified and corrected. The structural identity and legitimacy of the remaining 1,360-byte allocation remain unresolved | Accepted decision |
| Separate resource accounting for (1) cold-start execution and initialisation, (2) environment qualification, and (3) application lifecycle execution and cleanup | Accepted architectural direction |
| Cold-start testing stays independently available. A qualified environment may eventually provide an application-ready baseline, but never replaces or conceals cold-boot measurements | Accepted architectural direction |
| The 64-byte requirement is unchanged. There is no allowance for the 1,360 bytes. Stability does not establish legitimacy | Accepted decision |
| Draft an ADR before live investigation. Do not implement an alternative application reclamation baseline or ratify the proposed policy | Accepted decision |
| Correct the live baseline `fictional: true` label before live investigation, through a narrowly admitted current-run live provenance. Preserve all historical evidence byte for byte | Accepted decision |
| Offline investigation first. Do not weaken AmiGent's memory-access protections, and do not modify AmiGent's daemon or protocol. Record any needed AmiGent capability as a separate dependency | Accepted decision |
| Approved operations: requester open and cancel; one explicitly admitted read-only diagnostic command through the requester; the existing `NewShell`/`EndShell` route; supported `NewShell`/`NewCLI` alternatives with narrowly defined commands and arguments; repeated Shell creation and termination; existing read-only observations; the exact command `C:Resident` without arguments | Accepted decision |
| Confined and unrestricted `EXEC` are excluded. No arbitrary command execution as an alternative route | Accepted decision |
| At most three fresh, independently provisioned disposable AmigaOS 3.1 A4000 targets; fewer if sufficient. One `ManagedSession` per target, verified teardown, no parallel orchestration, no additional reboots | Accepted decision |
| Sequences A (requester isolation), B (console and alternative-route isolation) and C (existing route and stability, five Shell cycles in the same boot), chosen adaptively from a plan committed and pushed before live execution | Accepted decision |
| No repeat after a verdict or disposition requires contact to cease. `TAINTED` or `RECOVERY_REQUIRED` means no further contact, recovery, hold clearance or baseline adjustment | Accepted decision |
| Keep the ApolloOS `NewShell`/`EndShell` repeated loss (−53,208 bytes per cycle) as a negative reference case; no physical ApolloOS contact | Accepted decision |
| Return a focused PR for merge review; do not merge or start application acceptance without authorisation | Accepted decision |

---

## 2. Offline investigation (§4 of the authorisation)

No target, emulator or AmiGent daemon was contacted for this section. Sources were:

- the operator's read-only reference library (`N:\Amiga\Development\Books`; see [`../reference/amiga-dev-library-inventory.md`](../reference/amiga-dev-library-inventory.md)):
  - the *Amiga ROM Kernel Reference Manual: Includes and Autodocs* (RKRM-IA);
  - *The AmigaDOS Manual*, 3rd edition (ADOS-M);
- the ApolloKnowledgeBase search;
- the clean Commodore AmigaOS 3.1 host tree from which every disposable target is provisioned (`D:\Development\per\amiga\A4000Test\DH0`), read on the host only;
- the retained `indep-7` diagnostic evidence.

### 2.1 DOS `RootNode` and `DosInfo` offsets

| Finding | Category |
| --- | --- |
| The implemented reads use `dl_Root` at +34 (after the 34-byte `Library`), `rn_TaskArray` +0, `rn_Info` +24, `rn_CliList` +32, `di_McName` +0, and `Segment` `seg_Next` +0, `seg_UC` +4, `seg_Seg` +8, name BSTR at +12 | Verified in code (`reclamation_diagnostic.py`) |
| RKRM-IA gives `rn_Info` at +0x18 (24) and `di_McName` at +0 of `DosInfo`, followed by `di_DevInfo` +4, `di_Devices` +8, `di_Handlers` +0xC and `di_NetHand` +0x10. `DosList` has `dol_Next` +0, `dol_Type` +4 and `dol_Name` at +0x28 (40) | Verified against the reference |
| RKRM-IA's 1.3-era comment calls `di_McName` the "network name of this machine; currently 0". ADOS-M's 2.0 technical reference calls it the "pointer to the resident list" | Verified against the reference; the two editions differ |
| On `indep-7`, `root_node` was `0780ef8c` and `rn_TaskArray` equalled the first `rn_CliList` table's array (`07802ad4`). That shows `dl_Root` and the `RootNode` reads are internally consistent | Independently verified observation (run `c16114d2`) |
| The retained record does not include the `rn_Info` address or the raw `di_McName` value. An empty list cannot therefore be told apart from a mis-resolved `DosInfo` pointer using the retained evidence | Verified (retained record inspected) |

**Conclusion:** the offsets match the documented layout. The pointer chain beyond `rn_Info` is not yet independently validated.

### 2.2 The empty DOS resident list

| Finding | Category |
| --- | --- |
| ADOS-M (`FindSegment`) documents that the resident list carries ordinary entries (`seg_UC` ≥ 0) and system entries: −1 "system module, such as a filesystem or shell", −2 "resident shell command", −999 "disabled internal command" | Verified against the reference |
| ADOS-M (`RESIDENT`): "If RESIDENT is invoked with no options, it lists the programs on the resident list"; "To list SYSTEM files on the RESIDENT list, you must specify the SYSTEM option" | Verified against the reference |
| The clean 3.1 `Startup-Sequence` makes `C:Assign` and `C:Execute` resident and removes both (`Resident Execute REMOVE`, `Resident Assign REMOVE`) before `LoadWB`. The provisioned `S:UserStartup` only starts `amigentd` | Verified on the host tree and in the provisioning tool |
| No **user** resident entry is therefore expected at the baseline | Inference from the startup scripts |
| The implemented walk does not filter by `seg_UC`. If system entries are kept on the same list, as `FindSegment` documents, a correct read on a booted system would be expected to show at least one of them | Inference from the reference |
| The empty reading is therefore **not explained**. It is either a read defect beyond `rn_Info`, or system entries are kept elsewhere on 3.1 (undocumented in the available references) | Open; both hypotheses remain |

**Offline action taken:** the DOS state read now also records the raw `rn_Info`, `di_McName` and `di_DevInfo` values and the `rn_ShellSegment` BPTR, plus a bounded walk of the `di_DevInfo` `DosList` chain (type and name only). It uses the same admitted `PEEK` reads; no protection is weakened. A device and volume list that matches the independently observed `volumes()` result validates the `DosInfo` pointer. In that case `di_McName` = 0 would be a genuine read rather than a defect. Regression tests cover the new reads.

### 2.3 The exact command `C:Resident`

| Finding | Category |
| --- | --- |
| The clean 3.1 `SYS:C` contains no `Resident`, `Echo`, `NewShell` or `NewCLI` file. ADOS-M lists `RESIDENT`, `ECHO` and `NEWCLI` as "Path: Internal" | Verified on the host tree and against the reference |
| Whether the 3.1 Shell resolves the path-qualified name `C:Resident` to its internal command is not documented in the available references | Open |
| Expected outcome: `C:Resident` fails with a Shell "unknown command" or "object not found" error, at a return code that may abort an `Execute` script at the default fail level | **Assumption**, to be observed |

**Decision (routine, within the authorised scope):**

- run the authorised command exactly as `C:Resident`, and do not substitute the internal `Resident`;
- give it a dedicated, narrowly admitted script that raises the fail level (`FailAt 21`), so a failure is captured as a return code rather than aborting the script and leaving the Shell open;
- record the Shell window text as evidence.

If it fails, the resident cross-check through `C:Resident` is recorded as **not achievable as authorised**. Admitting the unqualified internal `Resident` would then be an operator decision. The `di_DevInfo` validation in section 2.2 still applies.

### 2.4 The Workbench Execute Command requester

| Finding | Category |
| --- | --- |
| None of the available references (RKRM-IA, ADOS-M, ApolloKnowledgeBase) documents Workbench 3.1's "Execute Command…" requester or its output window | Verified (searched) |
| The existing route opens it by the menu `Workbench/Execute command...` and types into its string gadget. On `indep-7` it then produced an `AmigaShell` window for `NewShell` | Independently verified observation (run `c16114d2`) |
| AmiGent's UI tree reports windows and their gadgets with labels (`kind: gadget`, `label`) | Verified in AmiGent's client source (read only) |
| The requester has a gadget labelled "Cancel"; Workbench runs a requester command through `System()` with an output console that opens only on first output | **Assumptions**, to be observed |

**Design consequence:**

- the requester is cancelled only by clicking a gadget labelled exactly "Cancel" (case-insensitive) in the window that appeared after the menu selection;
- if no such gadget exists, the sequence halts and records the UI tree, without guessing other gadgets;
- the read-only command for sequence B is `C:Avail >NIL:`, with output redirected so that an output console is opened but, if it opens only on first output, has nothing to show. Any window that appears is recorded. Only a window that appeared during that step may be closed, through its close gadget, and the step halts if it does not close.

### 2.5 `NewShell`, `NewCLI` and console creation

| Finding | Category |
| --- | --- |
| ADOS-M: `NEWCLI` "is the same as using the NEWSHELL command"; `NEWSHELL [WINDOW] [FROM <file>]`; the default startup file is `S:Shell-Startup` | Verified against the reference |
| The clean `S:Shell-Startup` sets `Prompt "%N.%S> "` and defines two aliases (`Clear`, `XCopy`) | Verified on the host tree |
| Shell creation therefore involves the requester, a `System()` Shell, the console handler and window, the Shell process and CLI slot, and the startup script. Any of these could hold a first-use allocation | Inference |

**Narrowly admitted alternatives for the plan:**

- `NewCLI` (no arguments);
- `NewShell FROM NIL:` (no startup script).

No other command text is admitted in the requester.

### 2.6 Alternative routes that could avoid the allocation

| Finding | Category |
| --- | --- |
| Without a pre-existing Shell, the only admitted way to start a process under this objective is the Workbench requester. `EXEC` is excluded, and Workbench icon launches are not authorised | Verified against the authorisation |
| Every Shell route admitted here therefore starts with the requester. A route can avoid the allocation only if the allocation belongs to a later component (console window, Shell process or startup script) | Inference |

### 2.7 Read-only observations available

| Observation | Status |
| --- | --- |
| `sysinfo` Chip, Fast and total free, and largest blocks | Available (fresh connection per reading) |
| `RAM:` tree, volumes, tasks, loaded modules, exec public ports, DOS CLI tables and task array, DOS resident list | Available (existing `diag.reclamation` reads) |
| `rn_Info`, `di_McName`, `di_DevInfo` and the `DosList` chain | Added offline (section 2.2) |
| Intuition windows and gadgets (UI tree) | Available through the existing screen link; recorded at each sequence step |
| The exec free list | **Refused** by AmiGent's `PEEK` limits; not weakened |

**AmiGent dependency AD-1 (recorded, not raised under this objective):** identifying the owner of a retained allocation needs a read-only allocation or free-list view, which AmiGent's `PEEK` limits deliberately exclude. Such a capability would be an AmiGent design decision in that project. It is not assumed, and nothing here depends on it.

---

## 3. Live baseline provenance correction (§3 of the authorisation)

*Completed offline before any live investigation, in the same commit as the pre-registered plan (section 3.4).*

### 3.1 The historical defect

| Finding | Category |
| --- | --- |
| The public baseline contract (`build_public_baseline_payload`) admitted `fictional: false` only for retained historical formal-observation baselines. A current-run live reading had no admitted representation, so the runner's Stage 3 evidence fell back to `fictional: true` | Verified in code |
| Three historical runs carry the label on a live `sysinfo` reading of 9,556,400 bytes: `indep-5` run `3134c1b5`, `indep-6` run `3f9056f2` and `indep-7` run `c16114d2` | Verified in the retained fixtures |
| Their `03_baseline.json` files are byte-identical (SHA-256 `1ccc4125f63e8acc…0c090b`) and unchanged by this objective | Verified (digest and `git status`) |
| The label never changed a measured figure or verdict. It misdescribes the reading's provenance only | Verified (the Stage 8 comparison uses the reading, not the label) |

The historical records are **not** rewritten or relabelled. They keep `fictional: true` byte for byte. This section is the record of the defect.

### 3.2 The correction

A Stage 3 reading is published as `fictional: false` only with **current-run live provenance** (`src/atestframework/adapt/live_baseline.py`):

- **Retention:** the disposable lifecycle adapter retains the raw `sysinfo` reply as a durable `baseline_observation` artefact (`atestframework.live_baseline.v1`) in the run's artefact store. The artefact binds the run, session, target and objective, and records the observer and UTC timestamp. The adapter does this only when it holds a genuine registered loopback binding attached to that run.
- **Markers:** it offers ten public markers (`live_current_run_observation`, tier `observed`, source `registered_disposable_current_run`, run, session and target ids, observer, timestamp, artefact id and digest).
- **Verification:** the runner verifies the claim on the host side before publishing it (`verify_live_baseline`). Every check must hold:
  - the binding is genuine and attached to this run;
  - the run, session and target ids match the binding;
  - a fresh ManagedSession receipt matches the session id, PID and creation token;
  - the timestamp lies between the run start and now;
  - the artefact store root is the binding's authoritative `artefacts/<run_id>` directory;
  - the artefact loads, its digest verifies, and its domain, schema, binding, observer, timestamp and reading match;
  - the retained raw `sysinfo` entails the published reading under the named observer.
- **Admission token:** only then does a process-local admission token exist. `build_public_baseline_payload` publishes live markers only with a genuine token whose markers and reading match. An unverifiable claim fails Stage 3 (`BaselineError`); it is never silently relabelled.
- **Simulated runs**, and live adapters without verified provenance, remain `fictional: true`.

### 3.3 Regressions

`tests/unit/test_live_baseline_provenance.py` (30 tests) covers:

- simulated readings staying fictional, and verified live readings being published;
- forged, mismatched or missing admissions, and malformed markers;
- revoked, forged or unattached bindings, and unbound ids;
- an outside or mismatched session receipt, and a foreign session;
- a foreign artefact root, and a tampered or missing artefact;
- a reading that the retained `sysinfo` does not entail, and timestamps out of bounds;
- adapter retention and artefact store reuse;
- the runner refusing an unverifiable claim, and leaving runs without metadata fictional.

### 3.4 Registration

| Commit | Content | Category |
| --- | --- | --- |
| `da3b7b4` | This correction, the qualification instrumentation, draft ADR-0015 and the pre-registered plan; pushed before any launch | Verified (`git ls-remote`) |
| `5d21c2f` | Pre-launch hardening only: the host-side grant scope check also refuses a plan whose command texts are not granted. The sequences, plans, branches and halt rules are unchanged; pushed before any launch | Verified (`git ls-remote`) |

No target was provisioned or launched before both commits were pushed.

---

## 4. Live investigation

### 4.1 Package and preservation before launch

| Item | Value | Category |
| --- | --- | --- |
| Wheel | `atestframework-0.1.0rc3.dev0-py3-none-any.whl`, SHA-256 `46d2f465…6499`, built from an LF archive of `5d21c2f` (zip SHA-256 `effdc903…c525`) | Verified |
| Consumer install | Fresh venv `venv-consumer-5d21c2f-lf`, non-editable; 131 `RECORD` hashes verified; 122 of 122 package modules identical to `5d21c2f` | Verified |
| Protected records before | Anchor `d4fa3f88…3577`; the 13 records of the previous objective unchanged; `indep-7`'s two records added (disposition `2cd1d99a…`); tags `v0.1.0rc1` `a2c483e`→`43efdd7`, `v0.1.0rc2` `6c5259a`→`468cf49`; no WinUAE process | Verified |

### 4.2 Target 1: `amigaos31-a4000-indep-8`, plan `P1`

| Item | Value | Category |
| --- | --- | --- |
| Provisioning | 13:16:22Z, `127.0.0.1:16809`, grant `AMIGAOS31_EXECUTION_ENVIRONMENT_QUALIFICATION` (op `qualify_execution_environment`; commands `C:Avail >NIL:`, `C:Resident`, `NewShell`, `NewCLI`, `NewShell FROM NIL:` added to the standing two); `CLEAN` and admissible; held targets refused before launch | Verified |
| Outside-session probes | Consumer probe `blocked-f591c9d7…` and the qualification definition probe were both refused at the managed-session gate before contact | Verified |
| Session | `disposable-amigaos31-a4000-indep-8-a488477cfede`, PID 47964; `COMPLETED_TEARDOWN_VERIFIED` (window close, process and descendants gone, endpoint released); no WinUAE process afterwards | Verified |
| Run | `d0134671-8bf0-43f2-a873-b6f948b962e7`, 13:16:45–13:17:44Z | Verified |
| Stage 3 | `fictional: false` with current-run live provenance (artefact `art-baseline_observation-44f07b60…`, observed 13:17:12Z); 9,556,400 bytes, the same reading as `indep-5` to `indep-7` | Verified (first live use of the correction) |
| Outcome | Stage 5 failed: `Q1A: UNCERTAIN-HALT requester Cancel gadget not uniquely identified (0 found)`. Infrastructure `SETUP_FAILED`, functional `NOT_EXECUTED`, cleanup `UNCERTAIN`; **`indep-8` TAINTED and held**. No further contact | Verified |
| Requester UI tree | Window "Execute a File" (400×67 at 0,11) with system gadgets `depth` and `drag`, a text gadget "Enter Command and its Arguments:", the string gadget "Command:", and two `button` gadgets **with empty labels** at x=8 and x=332 (60×14, y=58) | Verified |
| Requester open | −2,592 bytes total (Chip −288, Fast −2,304) with the requester still open. An open window, not a retained allocation, so not comparable with the 1,360 bytes | Verified measurement; interpretation is inference |

**Findings:**

- The assumption that the requester has a gadget labelled "Cancel" is refuted for AmiGent's UI tree. Sequence A is not achievable as pre-registered. Identifying "Cancel" by position (the right-hand button) would be a guess, so it was not done.
- **AmiGent dependency AD-2** (recorded, not raised): AmiGent's UI tree reports GadTools button gadgets without their text. Reliable requester cancellation would need the label, or an admitted key such as Escape. This is a separate AmiGent or authorisation matter.
- The runner's fail-closed handling taints the target without cleanup when a halt reason contains `UNCERTAIN`. The plan's original halt description was wrong and is corrected in amendment 1 of the plan.

### 4.3 Amendment 1

The pre-registered branch for "A halted" is followed: target 2 runs `P2-route-first`. Amendment 1 (plan, section 8) adds `P3-requester-command` for a third target only if target 2 reproduces a first-cycle loss. It was committed and pushed (`8d90b67`) before target 2 was provisioned.

### 4.4 Target 2: `amigaos31-a4000-indep-9`, plan `P2-route-first`

| Item | Value | Category |
| --- | --- | --- |
| Package | The verified `5d21c2f` wheel (the plan it ran is unchanged in `8d90b67`) | Verified |
| Provisioning | 13:20:47Z, `127.0.0.1:16810`, same grant; `CLEAN` and admissible; `indep-6`, `indep-7` and `indep-8` refused before launch | Verified |
| Run | `048cb735-3277-4599-9888-e330d3721aab`, 13:21:00–13:24:17Z; all five cycles `PASS` (`C:Avail` rc 0, oracle satisfied) | Verified |
| Stage 3 | 9,556,400 bytes, `fictional: false`, current-run provenance | Verified |
| Outcome | Functional `PASS` (diagnostic workload only; not an acceptance result). Stage 8: final 9,555,040, Δ 1,360 > 64, `CLEANUP_FAILED`; **`indep-9` TAINTED and held** | Verified |
| Teardown | `COMPLETED_TEARDOWN_VERIFIED`; no WinUAE process; protected records unchanged | Verified |

**Per-cycle deltas (bytes, settled full observation after each cycle):**

| Cycle | Total | Chip | Fast | Largest Chip block |
| --- | --- | --- | --- | --- |
| 1 | −1,360 | −1,040 | −320 | −1,048 |
| 2 | +24 | 0 | +24 | +296 |
| 3 | 0 | 0 | 0 | −296 |
| 4 | −24 | 0 | −24 | +296 |
| 5 | 0 | 0 | 0 | −296 |

- **Stability (diagnostic):** `UNSTABLE` over all five cycles, from cycle 1 alone. `STABLE` over cycles 2–5 relative to the end of cycle 1 (largest per-cycle change 24 bytes; no drift). Stability shows repeatability, not legitimacy.
- **Cleanup:** the run's own workspace was fully released (`K3` to `K4`). The final shortfall equals the cycle 1 loss.

**Localisation within the first cycle.** Each cycle's light checkpoints are compared with the same checkpoints in cycle 2, relative to each cycle's start. The screen link is open at every checkpoint, so it cancels out.

| Interval | Cycle 1 | Cycle 2 | Cycle 1 − cycle 2 |
| --- | --- | --- | --- |
| Opening the requester (`S2` → `U0_requester_open`) | −2,544 (Chip −288, Fast −2,256) | −2,192 (Chip 0, Fast −2,192) | −352 (Chip −288, Fast −64) |
| Typing the command | −48 (Fast) | 0 | −48 (Fast) |
| Return until the Shell window exists (`U0_command_typed` → `U0_shell_window`) | −33,800 (Chip −4,856, Fast −28,944) | −32,864 (Chip −4,104, Fast −28,760) | −936 (Chip −752, Fast −184) |
| Shell use (`U0_shell_window` → `O3`) | −456 | −456 | 0 |
| `EndShell` (`O3` → `R1`) | +35,032 (Chip +4,104) | +35,080 (Chip +4,104) | −48 (Fast) |
| Start of cycle → after `EndShell` | −1,816 (Chip −1,040) | −432 (Chip 0) | −1,384 (Chip −1,040) |

**Findings (measured, derived from the readings above):**

- The Chip part (1,040) splits into 288 bytes retained by the **first opening of the Execute Command requester** and 752 bytes retained by the **first Shell creation** (between pressing Return in the requester and the Shell window existing).
- On later cycles, opening the requester costs no Chip at all, and Shell creation costs 752 fewer Chip bytes. Both are consistent with first-use state being kept and then reused, not leaked.
- The Fast part (320) is spread over the same two points and the typing step, within a few dozen bytes per point.
- Target 1's open requester also cost Chip −288 (measured with the window open), consistent with the 288 bytes here.
- What the retained blocks are (for example font, layer, console or window state) is **not identified**. Calling them a cache is inference.

**DOS reads.**

- The `DosInfo` pointer (`07802a1c`) is validated: the `di_DevInfo` chain lists every device (CON, RAW, SER, PAR, PRT, RAM, DF0, DH0, DH1, CD0, PIPE), the volumes System, Work and Ram Disk (matching `volumes()`), and the assigns.
- `di_McName` is therefore genuinely 0. The empty resident list read on `indep-7` was a correct read, not a defect. `rn_ShellSegment` is `00fc5940`.
- None of these change across the cycles.

### 4.5 Amendment 2

Target 3 runs `P3-requester-command-resident` (B, five `newshell` cycles, R last), so the authorised `C:Resident` cross-check runs once. R is placed after every measured unit. Committed and pushed as `b8ae297` before target 3 was provisioned (plan, section 8).

### 4.6 Target 3: `amigaos31-a4000-indep-10`, plan `P3-requester-command-resident`

| Item | Value | Category |
| --- | --- | --- |
| Package | `atestframework-0.1.0rc3.dev0-py3-none-any.whl`, SHA-256 `748e1e16…e7dd`, built from an LF archive of `b8ae297` (zip SHA-256 `1590d29a…d2ea`); fresh venv; 131 `RECORD` hashes and 122 of 122 package modules verified | Verified |
| Provisioning | 13:27:15Z, `127.0.0.1:16811`, same grant; `CLEAN` and admissible; `indep-7`, `indep-8` and `indep-9` refused before launch | Verified |
| Outside-session probes | Both refused at the managed-session gate before contact | Verified |
| Session | `disposable-amigaos31-a4000-indep-10-e2d66adbbb5f`, PID 30448; `COMPLETED_TEARDOWN_VERIFIED`; no WinUAE process afterwards | Verified |
| Run | `ddfe2bac-e726-4bbc-85cb-4ea48812b0e0`, 13:28:16–13:28:19Z | Verified |
| Outcome | `runner error: No module named 'amigent'` after Stage 1. Infrastructure `INTERRUPTED`, functional `NOT_EXECUTED`, cleanup `CLEANUP_NOT_REQUIRED`, evidence completeness `NONE`; **`indep-10` TAINTED and held** (fail-closed). No further contact | Verified |
| Target contact | None at the protocol level: the run failed while importing the AmiGent client, before any channel was opened. The emulator booted and was torn down | Verified (no evidence or artefacts recorded; stages 2 to 8 absent) |

**Cause.** The harness was invoked with `--amigent D:\Development\per\amigent` (the AmiGent checkout root) instead of `D:\Development\per\amigent\src` (the source root used for targets 1 and 2). This was an **operator-side invocation error by the agent**, not a target or framework measurement. The disposable adapter factory checked only that `amigent_src` was a directory, so the wrong path passed the pre-launch probes and failed only at the first client import, inside the session.

**Consequences.**

- `indep-10` is the third and last target. B, the five `newshell` cycles of target 3 and the `C:Resident` cross-check (R) were **not run**. The limit of three targets is not exceeded to repeat them, and `indep-10` is not recovered.
- The `C:Resident` cross-check is therefore **not achieved** under this objective. The resident-list question is settled independently by the `di_DevInfo` validation on target 2 (section 4.4).
- The split between the requester's command path (B) and Shell creation remains inferred from target 2's checkpoints only. It is not confirmed by a separate B unit.

**Pre-launch hardening (after target 3).** `_factory_disposable_lifecycle` now also requires `amigent_src/amigent/__init__.py`. A wrong source root is refused as a target configuration error while the configuration is loaded, so the harness's outside-session probes no longer reach the session gate and the harness refuses to launch. Regression test: `test_disposable_factory_refuses_amigent_root_without_package`. No live run used this change.

### 4.7 Preservation after the live work

| Item | Value | Category |
| --- | --- | --- |
| Anchor | `d4fa3f88…3577`, unchanged | Verified |
| Protected records | All 15 records captured before target 1 unchanged (the 13 of the previous objective and `indep-7`'s two) | Verified (`protected-after.json`) |
| Tags | `v0.1.0rc1` `a2c483e`→`43efdd7` and `v0.1.0rc2` `6c5259a`→`468cf49`, local and remote, unchanged | Verified |
| Tolerance | `ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES = 64` | Verified |
| WinUAE | No process running | Verified |
| New holds | `indep-8`, `indep-9` and `indep-10` are `TAINTED` and refused before launch; none recovered or cleared | Verified |

---

## 5. Results

| Question | Result | Category |
| --- | --- | --- |
| Is the first-use loss reproducible? | Yes. `indep-9` lost exactly 1,360 bytes (Chip 1,040, Fast 320) in its first Shell cycle, the same figures as `indep-7` (run `c16114d2`), on two independently provisioned targets | Independently verified observation |
| Where is it retained? | Chip 288 at the **first opening of the Workbench Execute Command requester**; Chip 752 at the **first Shell creation** (Return in the requester until the Shell window exists). Fast 320 spread over the same points | Verified measurement (target 2 checkpoints); not confirmed by a separate B unit |
| What owns it? | **Not identified.** No admitted observation names the owner. AmiGent dependency AD-1 records what identification would need | Open |
| Is it legitimate? | **Not shown.** Stability does not establish legitimacy | Accepted decision; open |
| Are later cycles stable? | Yes on `indep-9`: cycles 2–5 within 24 bytes per cycle and cumulatively, no drift (four cycles after initialisation) | Verified (diagnostic) |
| Repeated loss? | No (contrast ApolloOS, −53,208 bytes per cycle) | Verified |
| Does an admitted route avoid it? | None found. Requester isolation (A) is not achievable as authorised (AD-2), so `NewCLI` and `NewShell FROM NIL:` were not tested. Every admitted route opens the requester, whose first opening alone retains 288 Chip bytes, so no admitted route could avoid all of it | Verified for A; inference for the rest |
| Is the DOS resident list empty? | Yes, genuinely: the `DosInfo` pointer is validated by the device list, and `di_McName` = 0 | Verified |
| `C:Resident` cross-check | Not achieved (target 3 failed before contact) | Verified |
| Live baseline provenance | `fictional: false` with current-run provenance on targets 1 and 2; historical records untouched | Verified |

**Verdicts (unchanged, negative results kept):**

| Target | Run | Result | Disposition |
| --- | --- | --- | --- |
| `indep-8` | `d0134671` | `SETUP_FAILED`, cleanup `UNCERTAIN` (Sequence A halted) | `TAINTED`, held |
| `indep-9` | `048cb735` | Diagnostic workload `PASS`; `CLEANUP_FAILED` (Δ 1,360 > 64) | `TAINTED`, held |
| `indep-10` | `ddfe2bac` | `INTERRUPTED`, `NOT_EXECUTED` (invocation error) | `TAINTED`, held |

No result is a `FUNCTIONAL_PASS` or an approved baseline.

---

## 6. Recommended route (candidate, not approved)

The **existing route** (Workbench Execute Command requester → `NewShell` → `C:Avail` → `EndShell`), used as follows:

1. Take the cold Stage 3 reading and report cold-start results in full, including the 1,360-byte first-cycle shortfall.
2. Run **one initialisation cycle** of the route, recorded in the initialisation account.
3. Run **at least five qualification cycles** of the same route, evaluated under ADR-0015 section 4.

Reasons: it is the only route measured; its first-use cost was reproduced exactly; its later cycles were stable within the measured window; and it uses only operations already admitted. It is a **documented candidate**. It is not an avoiding route, and it does not make the 1,360 bytes legitimate.

**Incomplete against the proposed contract:** `indep-9` demonstrated four stable post-initialisation cycles, not the five required by ADR-0015. Untested alternatives (`NewCLI`, `NewShell FROM NIL:`) are not disproved.

---

## 7. Proposed qualification policy (proposal only; ADR-0015 remains Proposed)

Operator policy direction of 2026-12-08 revises ADR-0015. Separation of cold-start, qualification and application accounting is accepted in principle. An unidentified first-use allocation need not permanently prevent application testing, but a qualified environment does **not** establish that the allocation is benign. Summary:

| Element | Proposal |
| --- | --- |
| Independent results | Cold-start, initialisation, qualification and application results are separately identifiable. A qualified application PASS never overwrites, suppresses or reclassifies a cold-start failure |
| Initialisation | Allowed to support a future application-ready baseline only under an explicitly approved, bounded profile. No unrestricted allowance; no hard-coded 1,360-byte exception. Every measurement retains: *"owner unidentified; stability demonstrated where supported; legitimacy not established"* |
| Qualification | At least five complete cycles **after** the separately recorded initialisation cycle; absolute per-cycle and cumulative total/Chip/Fast ≤ 64; no drift; no accumulating framework resources; complete durable evidence. ApolloOS repeated loss remains the negative reference |
| Disposition | Failed cold-start lifecycle runs still taint under ADR-0013/ADR-0014. Qualification must not continue after a mandatory hold or use an application-ready baseline to bypass a failed lifecycle verdict |
| Application-ready baseline | Fresh live reading; bound to qualification evidence, target, OS, route, boot and session; beside the cold baseline; established once; no successive absorption of losses |
| Cold-start | Always reported independently |

**Next practical objective (proposal only):**
[`qualified-application-lifecycle-acceptance-proposal.md`](qualified-application-lifecycle-acceptance-proposal.md).
Implementation and live validation remain subject to separate authorisation.

---

## 8. Dependencies, deferred investigations and limitations

Do not open a standalone reverse-engineering objective solely to identify the
1,360 bytes. Retain as open findings or dependencies (to be investigated later
only where they materially improve application testing):

| Item | Status |
| --- | --- |
| Structural identity of the retained allocation | Open; AmiGent dependency **AD-1** (read-only allocation or free-list view) recorded, not raised |
| Requester cancellation support | Open; AmiGent dependency **AD-2** recorded, not raised. Sequence A not achievable as authorised |
| Alternative Shell-opening routes | Not tested; **not disproved** |
| Independent `C:Resident` cross-check | Unperformed (target 3 lost to invocation error). The validated `DosInfo` pointer supports the empty resident-list reading, but the command cross-check remains open |
| Sequence B as a separate unit | Not measured on its own target |
| Only four post-initialisation cycles measured | Incomplete against the five-cycle qualification contract |
| Target 3 consumed by an invocation error | Recorded in section 4.6; pre-launch `amigent_src` check added and verified against the installed package |

---

## 9. Offline evidence-contract correction (2026-12-08)

Independent source review identified an incompatibility between current-run live
baseline provenance and the independent consumer acceptance evaluator.

**Reproduction (offline, no emulator):** historical application lifecycle
evidence retains nine durable artefacts and is still accepted
(`DEFECT_DETECTION_DEMONSTRATED` on indep-5). The disposable adapter now also
retains one `baseline_observation` at Stage 3. Adding that artefact through the
actual `build_live_baseline_artefact` / `DurableRetainedArtefactStore.retain`
path produced ten verified artefacts; the evaluator with
`EXPECTED_DURABLE_ARTEFACTS = 9` then rejected otherwise valid evidence.

**Correction:** `examples/amigaos31-independent-consumer/acceptance.py`
distinguishes the historical nine-artefact contract from the current
ten-artefact contract. The current contract requires exactly one
`baseline_observation` whose digest, schema, measurement, run/session/target
binding and Stage 3 markers agree, and whose raw `sysinfo` entails the Stage 3
reading. Missing, duplicate, inconsistent, fabricated or foreign-domain
artefacts are refused. Historical fixtures and verdicts are preserved byte for
byte. Integration regressions cover current-format defect detection and
`FUNCTIONAL_PASS`.

**Preflight (installed package, no launch):** a wheel built from the branch head
was installed non-editable; package provenance verified (122/122 modules, 131
`RECORD` hashes). The disposable factory refuses an AmiGent checkout root
(`amigent_src` without `amigent/__init__.py`) as a `TargetConfigError` before
any emulator launch. The correct source root passes that check.

---

## 10. Evidence

Fixtures: [`fixtures/amigaos31-execution-environment-qualification/`](fixtures/amigaos31-execution-environment-qualification/) (marked `-text`; `MANIFEST.json` lists the source and fixture SHA-256 of each file):

- the three write-once harness summaries and their invocation directories (plan definition, target configurations, session envelope, inner session report);
- `host-records/`: provisioning output, admission captures, install provenance for `5d21c2f` and `b8ae297`, and `protected-before.json` and `protected-after.json` (the user profile path normalised to `%USERPROFILE%`);
- `retained-evidence/<target>/disposition/`: each target's runs, artefacts and disposition record, byte for byte.

Per-target keys are not included. The copy was checked for every key of the three targets and for the user profile path.
