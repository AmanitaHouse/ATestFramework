# ADR-0015: Execution Environment Initialisation and Qualification

- **Status:** Proposed (draft; **not ratified**)
- **Decision Basis:** Proposal, drafted under `AMIGAOS31_EXECUTION_ENVIRONMENT_QUALIFICATION` ([`ADR-0012`](0012-objective-level-operator-authorisation.md)) from the operator's architectural direction of 2026-12-07
- **Date:** 2026-12-07
- **Amends (if ratified):** [`ADR-0013`](0013-application-lifecycle-acceptance-contract.md) (which baseline application lifecycle reclamation is measured against); [`ADR-0006`](0006-common-test-lifecycle.md) (an optional qualification phase before Stage 3)
- **Does not change:** `ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES = 64`, the verdict and disposition rules of ADR-0013 and ADR-0014, or any historical record

> **Not in force.** Nothing in this ADR is implemented as policy. No application-ready baseline exists or is approved. Application lifecycle reclamation is still measured against the cold Stage 3 baseline. Ratification is reserved for the operator.

## Context

On a fresh disposable AmigaOS 3.1 target (`indep-7`, run `c16114d2`), the first Shell opened through Workbench's "Execute Command…" requester retained 1,360 bytes (Chip 1,040, Fast 320) after `EndShell`. An identical second Shell in the same boot retained nothing. The owning structure has not been identified, and AmiGent's `PEEK` limits deliberately prevent reading the exec free list.

Under the current contract, every application lifecycle run measures reclamation against the cold Stage 3 baseline. A first-use operating-system allocation that the application workload triggers but does not own therefore counts against the application, and fails the 64-byte gate. The obvious remedies are both unacceptable:

- **A fixed allowance** (for example 1,360 bytes) would conceal an application leak of the same size, and has no basis beyond one observation.
- **Hidden pre-warming** (opening a Shell before the baseline) would conceal the allocation and any repeated loss. The ApolloOS case shows why: each `NewShell`/`EndShell` cycle on physical ApolloOS lost about 53,208 bytes, repeatedly ([`phase3-apolloos-newshell-reclaim-defect.md`](../discovery/phase3-apolloos-newshell-reclaim-defect.md)).

The operator's direction (2026-12-07) is to account separately for three things, without weakening any of them:

1. cold-start execution and initialisation;
2. environment qualification;
3. application lifecycle execution and cleanup.

## Decision (proposed)

### 1. Initialisation and qualification are explicit phases

1. **Environment initialisation** is a declared sequence of operations, each pre-authorised by name and arguments (for example "open the Execute Command requester, run `NewShell`, run `EndShell`"). Every operation is measured and durably recorded. There is no unrecorded warm-up.
2. **Qualification** is a measurement phase after initialisation. It repeats a declared cycle and evaluates stability against pre-registered criteria (section 4).
3. Initialisation and qualification are **not application tests**. Their results never count as an application verdict, and an application verdict never counts as qualification.

### 2. Cold-start and qualified-environment testing

1. **Cold-start testing stays independently available and unchanged.** A cold-start run measures reclamation against the cold Stage 3 baseline, exactly as today, and keeps reporting any first-use allocation as a reclamation failure.
2. **Qualified-environment testing** would be a separate test mode. Its application lifecycle phase is measured against an application-ready baseline (section 5), at the unchanged 64-byte tolerance.
3. A qualified-environment result **never replaces or conceals** the cold-start result. Reports present both. The cold-boot baseline, the initialisation delta and the qualification result are always reported alongside any application result.

### 3. Separate accounting responsibilities

| Account | Measured between | Owner of any retained memory | Gate |
| --- | --- | --- | --- |
| Cold start | Cold Stage 3 baseline → after the run | The run as a whole | 64 bytes (unchanged) |
| Initialisation | Cold baseline → after initialisation | The declared operations, reported per operation | Reported. Never absorbed silently; never an allowance |
| Qualification | Start → end of the declared cycles | The environment | Stability criteria (section 4) |
| Application lifecycle | Application-ready baseline → after cleanup | The application and the framework's own workspace | 64 bytes (unchanged) |
| Framework cleanup | Before preparation → after cleanup | The framework | Verified independently (section 9) |

Every retained amount is attributed to exactly one account. If attribution is uncertain, the amount is reported against the **narrower** account: the application, or the framework where the framework owns the resource. It is never reported against the environment.

### 4. Qualification evidence and stability requirements

A qualification passes only if every one of these holds:

1. **Per cycle:** \(|\Delta_{total}| \le 64\), \(|\Delta_{chip}| \le 64\) and \(|\Delta_{fast}| \le 64\) bytes, each measured between fresh readings at the same quiescent point of consecutive cycles.
2. **Cumulative:** the variation from the start of the series stays within the same limits for total, Chip and Fast.
3. **No drift:** there is no systematic downward drift. As a minimum, not every cycle may show a decrease.
4. **No accumulating framework resources:** no framework-owned file, directory, task, port, CLI slot or window remains after any cycle.
5. **Complete evidence:** every cycle has before and after readings, inventories and termination evidence, all durably retained before any verdict.
6. **Minimum length:** at least five cycles (pre-registered; a profile may require more).

These are diagnostic criteria. **Stability does not establish legitimacy.** A stable series shows repeatability only; it does not show that the initialisation allocation is benign. Every qualification record states, where it applies:

> Initialisation retained N bytes (Chip c, Fast f); the owning structure is unidentified. Stable, not shown legitimate.

### 5. Application-ready baseline provenance

An application-ready baseline, if ever approved, would:

1. be a fresh, current-run live reading taken **after** a passing qualification, in the same boot and the same `ManagedSession`;
2. carry the current-run live observation provenance (section 7.3), plus references to the qualification record and the cold baseline it follows;
3. be recorded **alongside** the cold baseline, never replacing it;
4. never be derived arithmetically (for example "cold baseline minus 1,360"); it is always a reading.

### 6. Validity and invalidation

An application-ready baseline is valid only for the boot and the session in which it was qualified. It is invalidated by any of the following:

- a reboot or emulator restart;
- the end of the `ManagedSession`;
- a verdict or disposition that requires contact to cease;
- any unrecorded contact;
- any initialisation operation outside the declared sequence;
- a free-memory reading below the baseline by more than 64 bytes before the application phase starts;
- a change of target, operating system, execution route or AmiGent daemon.

An invalidated baseline cannot be reused, repaired or adjusted. A new qualification is required.

### 7. Binding

1. **Target and operating system:** every qualification record binds the registered `machine_id`, the operating system and Kickstart identity observed at runtime, and the provisioning provenance (ADR-0014).
2. **Route:** the record binds the exact initialisation route (every operation and its arguments). A baseline qualified on one route is not valid for another.
3. **Boot and session:** the record binds the `ManagedSession` identifier, process identifier and creation token, and the run identifier. The current-run live observation provenance (implemented under this objective for the cold baseline label) is the mechanism. It is admitted only with:
   - a genuine registered target binding attached to the current run;
   - a verified active `ManagedSession`;
   - the actual observation source and timestamp;
   - a durable raw artefact holding the reading, whose digest and contents the runner verifies.

### 8. Preventing repeated loss from being absorbed into successive baselines

1. **One qualification per boot.** A target may not be re-qualified in the same boot to obtain a new baseline. Re-qualification needs a fresh boot, which is itself a separately authorised operation.
2. **The cold baseline anchors every report.** Each application-ready baseline records its distance from the cold baseline. A later run in the same boot reports its own distance from the same cold baseline, so a series of small losses appears as a growing distance even when each run passes against its own application-ready baseline.
3. **Repeated loss fails qualification.** A per-cycle loss over 64 bytes, or systematic drift, fails qualification. It is never absorbed into a baseline. The ApolloOS `NewShell`/`EndShell` loss of about 53,208 bytes per cycle is the reference negative case: under section 4 it fails at cycle 1 of the series.
4. **No chaining.** An application-ready baseline is never computed from a previous application-ready baseline.

### 9. Independent verification of framework-owned cleanup

Qualification never absorbs framework resources:

1. Framework-owned paths are verified absent after cleanup, independently of any memory figure (ADR-0013 cleanup verification).
2. The framework's own workspace (for example `RAM:atest`) is created only when ownership can be established, and released on every cleanup path (corrected under `AMIGAOS31_RECLAMATION_DIAGNOSIS`).
3. A framework cleanup defect is a framework defect. It is never reclassified as an environment effect.

### 10. Platform profiles without platform-specific numerical exceptions

1. Each platform (AmigaOS 3.1 on the disposable A4000 configuration, ApolloOS, and others) has its own **qualification profile**: the admitted initialisation route, the cycle definition and the observations available.
2. Profiles may differ in **operations and observations**. They may **not** differ in thresholds: the 64-byte tolerance and the stability criteria in section 4 are the same for every platform.
3. No profile assumes another platform's behaviour. AmigaOS 3.1 observations do not apply to ApolloOS.
4. Platform-specific observations (for example "the first Shell on AmigaOS 3.1 retains 1,360 bytes") are recorded as observations in the profile, never as numerical exceptions.

## Rationale

- **Separate accounts** make every retained byte visible in exactly one place, so nothing is hidden by subtraction.
- **Readings, not arithmetic,** keep the baseline auditable and prevent a fixed allowance from appearing in disguise.
- **Stability criteria with a "not shown legitimate" statement** let the environment be used without claiming more than the evidence supports.
- **Binding to boot and session** stops a qualified state from being carried into a different environment.
- **Rejected:** a fixed allowance; hidden pre-warming; raising the tolerance; per-platform thresholds.

## Consequences

### Positive

- Application lifecycle reclamation can, in future, be tested at 64 bytes without counting operating-system first-use allocations against the application.
- First-use allocations and repeated losses are recorded as first-class results instead of being absorbed or misattributed.

### Negative and Trade-Offs

- A qualified-environment run costs more operations and more evidence than a cold run.
- An unidentified allocation stays unresolved in every report until an identification method exists (see AmiGent dependency AD-1 in the objective record).
- Every qualification needs a fresh boot.

### Operational Implications

- Qualification needs its own pre-authorised initialisation route per platform.
- Reports gain cold, initialisation, qualification and application sections.

## Assumptions

- Fresh `sysinfo` readings at quiescent points are representative of retained memory. This was shown on `indep-7` for total free memory, and is assumed for Chip and Fast separately.
- First-use allocations of the operating system are bounded and occur once per boot. Observed once on AmigaOS 3.1; not established in general.

## Unresolved Matters

1. Which component holds the AmigaOS 3.1 first-use allocation. The live investigation localised it (Chip 288 bytes at the first opening of the Execute Command requester, Chip 752 at the first Shell creation) but did not identify the owner.
2. Whether an initialisation allocation that stays unidentified may ever back an approved application-ready baseline, or whether identification is a precondition. This is an operator decision.
3. How the cold-start and qualified-environment results are combined in a single report verdict.
4. The ApolloOS profile, which needs a separate objective.
5. Ratification of this ADR, and any implementation of section 5, both reserved for the operator.

## Related Documents

- [`ADR-0006`](0006-common-test-lifecycle.md), [`ADR-0012`](0012-objective-level-operator-authorisation.md), [`ADR-0013`](0013-application-lifecycle-acceptance-contract.md), [`ADR-0014`](0014-independent-disposable-target-registration-and-admission.md)
- [`discovery/amigaos31-reclamation-diagnosis.md`](../discovery/amigaos31-reclamation-diagnosis.md)
- [`discovery/amigaos31-execution-environment-qualification-proposal.md`](../discovery/amigaos31-execution-environment-qualification-proposal.md)
- [`discovery/amigaos31-execution-environment-qualification.md`](../discovery/amigaos31-execution-environment-qualification.md)
- [`discovery/phase3-apolloos-newshell-reclaim-defect.md`](../discovery/phase3-apolloos-newshell-reclaim-defect.md)
