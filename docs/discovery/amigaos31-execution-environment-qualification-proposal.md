# Proposal: `AMIGAOS31_EXECUTION_ENVIRONMENT_QUALIFICATION`

> **Status:** **Proposal**, pending operator ratification. Nothing here is authorised. No work under this objective has started.
> **Predecessor:** [`AMIGAOS31_RECLAMATION_DIAGNOSIS`](amigaos31-reclamation-diagnosis.md) (PR #46).
> **Governance:** [`ADR-0012`](../adr/0012-objective-level-operator-authorisation.md) objective-level authorisation; [`ADR-0014`](../adr/0014-independent-disposable-target-registration-and-admission.md) registered disposable targets.

The aim is to understand the execution environment's first-use behaviour well enough to define a reusable, explicit and independently measured **execution environment qualification**. Application lifecycle reclamation would then be accounted separately, at the unchanged 64-byte tolerance. The objective must distinguish **observed stability** from **proof that an allocation is legitimate**. A stable allocation is not thereby shown to be benign.

---

## 1. Starting point

| Statement | Category |
| --- | --- |
| On `indep-7`, the first Shell-opening sequence (Workbench "Execute Command…" requester, then `NewShell`) retained 1,360 bytes (Chip 1,040, Fast 320) after `EndShell`, before `C:Avail` ran | Independently verified observation (run `c16114d2`) |
| An identical second sequence in the same boot retained 0 bytes | Independently verified observation; one repetition only |
| No `RAM:` file, task, loaded module, public port, CLI table or DOS resident change accounts for the 1,360 bytes | Independently verified observation, under the implemented reads |
| The 1,360 bytes are an OS first-use allocation or cache | **Inference**; not concluded (operator review, 2026-12-07) |
| The DOS resident list reads as empty on AmigaOS 3.1 | Observation, **not cross-checked** |
| The exec free list is unreadable through `PEEK` | Verified (refused: "only RAM exec manages and the Kickstart ROM, at most 64 KB") |
| Earlier AmigaOS 3.1 `NewShell`/`EndShell` cycles measured −512, +48 and −24 bytes; on physical ApolloOS each cycle lost about 53,208 bytes, repeatedly | Historical observations ([`phase3-apolloos-newshell-reclaim-defect.md`](phase3-apolloos-newshell-reclaim-defect.md)), under different routes and baselines; not directly comparable |
| The live Stage 3 baseline evidence is labelled `fictional: true` | Verified. The public baseline contract admits `fictional: false` only for retained formal-observation baselines, so the label is forced |

---

## 2. Proposed investigation (in priority order)

### 2.1 Which component triggers the retained allocation

**Question:** is the allocation made by the Execute Command requester, by `NewShell`, by console (`CON:`) window creation, by DOS or Shell initialisation, or by something else?

**Proposed discriminating sequences.** Each sequence runs as the **first** use in a fresh boot. Every sequence needs its own fresh boot, so each one costs a disposable target or an authorised reboot.

- **A. Requester only:** open "Execute Command…", then cancel. Measures the requester alone.
- **B. Requester and a non-Shell command:** "Execute Command…" with a command that opens an output `CON:` window but no interactive Shell. Measures the requester plus console creation. That Workbench 3.1 runs such a command with an output `CON:` window is an **assumption** to verify against the reference library first.
- **C. The current route,** with additional checkpoints:
  - requester open;
  - command text typed (before Return);
  - Shell window present;
  - Shell prompt ready.
- **D. Reversed order:** sequence B, then the current route in the same boot. If the route then retains nothing, the allocation is shared with B.

**Measurements:** light readings at every checkpoint (Chip, Fast, total, Chip largest, Fast largest) and full observations before and after each sequence.

**Interpretation:** the first sequence whose readings carry the retained amount localises it. That remains a localisation, not an identification of the owning structure.

### 2.2 Supported alternative routes

**Question:** does any supported route that starts an application avoid the retained allocation? Candidates, each subject to separate design evaluation:

- `NewShell` or `NewCLI` started differently;
- Workbench "Execute Command…" running the application directly;
- a pre-existing Shell provisioned before the baseline, under its own qualification;
- AmiGent confined execution.

**Constraint:** unrestricted `EXEC` stays excluded. Confined `EXEC`, or any new route, needs explicit operator authorisation and its own admission design. No implementation technology is selected in this proposal.

### 2.3 Stability across further Shell cycles

**Question:** are cycles 2 to N stable, separately for Chip and Fast memory?

**Proposal:** run at least 5 cycles of the same route in one boot, pre-registering N. For each cycle, record:

- the net Chip, Fast and total change;
- the largest-block indicators.

**Pre-registered stability criterion (proposal):** every cycle after the first has \(|\Delta_{chip}| \le 64\) and \(|\Delta_{fast}| \le 64\), and there is no monotonic drift across cycles.

**Interpretation:** a stable result shows **repeatability only**. It does not show the first-cycle allocation is legitimate.

### 2.4 Identification through supported observations

**Question:** can the retained allocation be identified without weakening AmiGent's memory-access protections?

**Constraints:**

- `PEEK` limits stay as they are;
- no `POKE`;
- no daemon change is assumed.

Candidate supported observations to evaluate:

- **System lists in exec-managed RAM.** Walk the lists that live inside exec-managed RAM, which `PEEK` already admits:
  - Intuition's screen and window lists;
  - DOS device and assign lists;
  - the console unit list, if reachable;
  - the Workbench message port's queue.
- **Snapshot comparison.** Compare those structures between sequences A to D.
- **`AvailMem` probes:** largest-block probing at finer intervals, to bracket the retained block sizes.
- **A future AmiGent memory-list request.** An AmiGent-side read-only free-list or allocation-map request would be a separate **AmiGent** change, decided in that project. It is listed as a dependency to raise, not assumed.

**Expected limitation:** the owning structure may remain unidentified. The record must then say so, and the allocation remains visible in every qualification report.

### 2.5 Cross-check of the DOS resident list

**Question:** is the empty resident-list reading correct?

**Proposal:**

- **Reference:** verify the `RootNode` and `DosInfo` offsets against the AmigaOS 3.1 `dos/dosextens.h` in the operator's reference library.
- **Independent read:** compare with an independent read-only source, such as `C:Resident` output captured through the admitted Shell route.
  - `C:Resident` is not currently in any grant and would need adding explicitly.
  - Running it would itself allocate, so it would be measured, not pre-warmed.

**Interpretation:** if the two disagree, H5 in the diagnosis record is reopened.

### 2.6 A reusable execution environment qualification contract

The contract would follow the operator's direction (see [diagnosis, section 6](amigaos31-reclamation-diagnosis.md#6-operator-review-outcome-and-reclamation-policy-direction)).

**Phases:**

1. **Cold-boot baseline:** retained unchanged in every record.
2. **Environment initialisation:** explicit, pre-authorised operations only, each measured and durably recorded. These are not hidden warm-up.
3. **Qualification measurement:** stability over repeated cycles, with its own acceptance criteria. Any unexplained retained allocation stays visible.
4. **Application-ready baseline:** taken only after a qualification pass, and recorded alongside the cold-boot baseline, never replacing it.
5. **Application lifecycle:** unchanged 64-byte reclamation against the application-ready baseline.

**Required properties:**

- **Separate profiles:** per-platform qualification profiles for AmigaOS 3.1 and ApolloOS, with no assumption that one platform's behaviour applies to the other. The ApolloOS `NewShell` defect candidate (a repeated loss of about 53 KiB per cycle) is exactly what qualification must **fail on**, not absorb.
- **No concealment:** the contract cannot conceal an application leak, a repeated OS loss or a framework cleanup defect. Repeated per-cycle loss fails qualification, and framework cleanup is verified independently of qualification.
- **Cold start stays testable:** cold-start behaviour remains independently testable as a separate, unchanged test.
- **Records:** every qualification record carries the operations, allocations, stability verdict and the explicit statement "stable, not shown legitimate", where that applies.

An ADR would be drafted for operator ratification before any implementation.

### 2.7 Correcting the live baseline label

The diagnosis record (section 4.8) recorded the mislabel as a separate defect.

**Current state (verified):** the public baseline contract (`build_public_baseline_payload`) admits `fictional: false` only for retained, historical, formal-observation baselines. A current-run live reading therefore has no admitted representation, and is forced to `fictional: true`.

**Proposal:** add a narrowly admitted **current-run live observation** provenance. It would be:

- admitted only with a genuine registered loopback binding inside a verified `ManagedSession`;
- carrying the observation time, source (`sysinfo.total_free`) and session identifier;
- validated as strictly as the existing retained markers.

**Regression coverage:**

- refusal outside a session;
- refusal with fabricated markers;
- simulated runs remain `fictional: true`.

**Historical evidence:** all historical evidence, including `3f9056f2` and `c16114d2`, stays byte-for-byte unchanged. A correction note explains how to read the old label. Old records are never rewritten.

---

## 3. Proposed limits (for operator decision)

| Item | Proposal |
| --- | --- |
| Targets | Fresh disposable AmigaOS 3.1 A4000 targets only, provisioned like `indep-7`. The count is an operator decision; sections 2.1 and 2.3 need at least one fresh boot per first-use sequence |
| Sessions | One `ManagedSession` per target, with verified teardown and no parallel orchestration |
| Capabilities | The existing `diag.reclamation` read-only observations; new grant entries only as listed and approved (for example `C:Resident`, and an alternative route) |
| Stopping | A `TAINTED` or `RECOVERY_REQUIRED` target is not contacted again, recovered or cleared |
| Pre-registration | Each sequence, measurement point and criterion is committed and pushed before launch |
| ApolloOS | No physical ApolloOS contact under this objective. An ApolloOS profile is a separate, later objective |

## 4. Invariants

- The 64-byte tolerance stays unchanged.
- No fixed allowance, no platform-specific numerical exception and no retrospective baseline adjustment.
- No hidden Shell pre-warming and no unrecorded preliminary executions.
- No weakening of `PEEK` restrictions and no unrestricted `EXEC`.
- No hold clearance, no recovery or modification of historical targets (including `indep-7`), and no authority re-establishment or release publication.
- The installed authority anchor, all historical disposition records, the diagnostic evidence and the release tags stay unchanged.

## 5. Questions for the operator

1. Approve the investigation scope in section 2, or narrow it.
2. How many fresh targets, or authorised reboots, may be used for the first-use sequences?
3. Which alternative routes in section 2.2, if any, may be evaluated, and whether confined `EXEC` is in scope.
4. Whether `C:Resident` may be added to a diagnostic grant for the cross-check in section 2.5.
5. Whether the qualification contract in section 2.6 should be drafted as an ADR before any live work.
6. Whether the baseline label correction in section 2.7 may proceed offline, ahead of the live work.
