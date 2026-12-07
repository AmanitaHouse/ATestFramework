# ADR-0015: Execution Environment Initialisation and Qualification

- **Status:** **Bounded adoption approved** (2026-12-08) for the initial
  AmigaOS 3.1 disposable A4000 qualification profile only. Not a general
  ratification across other operating systems or execution routes.
- **Decision Basis:** Operator merge authorisation and ADR-0015 bounded
  adoption of 2026-12-08 under
  [`ADR-0012`](0012-objective-level-operator-authorisation.md), following
  `AMIGAOS31_EXECUTION_ENVIRONMENT_QUALIFICATION` (PR #47, merge `b40d514`,
  reviewed tree `003c949`)
- **Date:** 2026-12-08
- **Amends (within the bounded profile, once implemented):**
  [`ADR-0013`](0013-application-lifecycle-acceptance-contract.md) (which
  baseline a qualified-environment application phase is measured against);
  [`ADR-0006`](0006-common-test-lifecycle.md) (an optional qualification phase
  before the application Stage 3)
- **Does not change:** `ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES = 64`; the existing
  ADR-0013 and ADR-0014 verdict and disposition rules for cold-start lifecycle
  runs; any historical record, hold or release tag

> **Bounded adoption.** The architectural direction of this ADR is approved for
> **implementation and validation** within the initial AmigaOS 3.1 disposable
> A4000 qualification profile (Workbench Execute Command requester → `NewShell`
> → `C:Avail` → `EndShell`), under the authorised objective
> `QUALIFIED_APPLICATION_LIFECYCLE_ACCEPTANCE`. An unidentified first-use
> allocation may support an application-ready baseline when the environment has
> been explicitly initialised, independently measured and successfully
> qualified under that approved profile. That does **not** establish that the
> allocation is legitimate or benign. General adoption across other operating
> systems and execution routes remains subject to their own qualification
> evidence. Until the profile is implemented and a run qualifies under it,
> application lifecycle reclamation remains measured against the cold Stage 3
> baseline. No qualified execution environment has yet been demonstrated.

## Context

On independently provisioned disposable AmigaOS 3.1 targets, the first Shell
opened through Workbench's "Execute Command…" requester retains 1,360 bytes
(Chip 1,040, Fast 320) after `EndShell`. The loss is reproducible (`indep-7`
run `c16114d2`; `indep-9` run `048cb735`). It is further localised to Chip 288
bytes at the first opening of the requester and Chip 752 bytes at the first
Shell creation. Cycles after the first were stable within 24 bytes on
`indep-9` (four measured post-initialisation cycles). The owning structure has
not been identified. Legitimacy is not established. Stability does not make
the allocation benign.

Under the current contract, every application lifecycle run measures
reclamation against the cold Stage 3 baseline. A first-use operating-system
allocation that the application workload triggers but does not own therefore
counts against the application and fails the 64-byte gate. The obvious remedies
are both unacceptable:

- **A fixed allowance** (for example 1,360 bytes) would conceal an application
  leak of the same size, and has no basis beyond observation.
- **Hidden pre-warming** (opening a Shell before the baseline) would conceal
  the allocation and any repeated loss. The ApolloOS case shows why: each
  `NewShell`/`EndShell` cycle on physical ApolloOS lost about 53,208 bytes,
  repeatedly
  ([`phase3-apolloos-newshell-reclaim-defect.md`](../discovery/phase3-apolloos-newshell-reclaim-defect.md)).

The operator's direction (2026-12-07 and 2026-12-08) is to account separately
for cold-start, execution environment qualification and application lifecycle
resource accounting, without weakening any of them. An unidentified first-use
allocation need not permanently prevent application testing, but permitting
testing within an explicitly qualified environment does **not** establish that
its initialisation allocation is benign.

## Decision (proposed)

### 1. Independent results

Every report that uses a qualified environment must present, as separately
identifiable results:

| Result | Meaning |
| --- | --- |
| Cold-start reclamation | Measurement against the cold Stage 3 baseline |
| Initialisation resource accounting | Measurement of the declared initialisation cycle |
| Execution environment qualification | Stability of the post-initialisation cycles |
| Application lifecycle acceptance | Measurement against the application-ready baseline |

A qualified-environment application `PASS` must never overwrite, suppress or
reclassify a cold-start failure. A combined report must not claim unconditional
resource-reclamation success while a cold-start discrepancy remains unresolved.
The cold-start result remains visible even when the application phase passes.

### 2. Initialisation and qualification are explicit phases

1. **Environment initialisation** is a declared sequence of operations, each
   pre-authorised by name and arguments. Every operation is measured and
   durably recorded. There is no unrecorded warm-up.
2. **Qualification** is a measurement phase after initialisation. It repeats a
   declared cycle and evaluates stability against the criteria in section 4.
3. Initialisation and qualification are **not application tests**. Their
   results never count as an application verdict, and an application verdict
   never counts as qualification.

### 3. Cold-start and qualified-environment testing

1. **Cold-start testing stays independently available and unchanged.** A
   cold-start run measures reclamation against the cold Stage 3 baseline,
   exactly as today, and keeps reporting any first-use allocation as a
   reclamation failure under ADR-0013.
2. **Qualified-environment testing** is a separate test mode. Its application
   lifecycle phase is measured against an application-ready baseline
   (section 6), at the unchanged 64-byte tolerance.
3. A qualified-environment result **never replaces or conceals** the cold-start
   result. Reports present both (section 1).

### 4. Qualification stability

A qualification passes only if every one of these holds:

1. **Separately recorded initialisation.** One complete initialisation cycle is
   measured and recorded before the qualification series begins. Its retained
   amount is never counted as a qualification cycle.
2. **Minimum length.** At least **five complete measured cycles after** that
   separately recorded initialisation cycle.
3. **Per cycle:** absolute total variation ≤ 64 bytes, and absolute Chip and
   Fast variation each ≤ 64 bytes, between fresh readings at the same quiescent
   point of consecutive cycles.
4. **Cumulative:** the variation from the start of the post-initialisation
   series stays within those same limits for total, Chip and Fast.
5. **No drift:** there is no systematic downward drift. As a minimum, not every
   cycle may show a decrease.
6. **No accumulating framework resources:** no framework-owned file, directory,
   task, port, CLI slot or window remains after any cycle.
7. **Complete durable evidence** for every cycle before any verdict.

These are diagnostic criteria. **Stability does not establish legitimacy.** The
repeated ApolloOS `NewShell`/`EndShell` loss of about 53,208 bytes per cycle
remains the negative qualification reference case: under these criteria it
fails at the first post-initialisation cycle.

### 5. Initialisation policy

1. An unidentified initialisation allocation may support a future
   application-ready baseline **only** under an explicitly approved, bounded
   qualification profile.
2. The profile must define its permitted operations, resource-accounting
   requirements, expected initialisation behaviour and stopping conditions.
3. A stable allocation is **not** automatically acceptable merely because it
   occurs once.
4. There is **no** unrestricted initialisation allowance, and no silent
   acceptance of an arbitrary first-cycle loss.
5. There is **no** hard-coded 1,360-byte reclamation exception, and no other
   platform-specific numerical exception.
6. Every initialisation measurement remains visible and retains the
   classification:

   > owner unidentified; stability demonstrated where supported; legitimacy
   > not established

### 6. Application-ready baseline integrity

An application-ready baseline, if ever approved, must be:

1. a **fresh live reading** taken after a passing qualification, in the same
   boot and the same `ManagedSession`;
2. bound to the actual qualification evidence;
3. bound to the same target, operating system, route, boot and managed session;
4. recorded **alongside** the original cold baseline, never replacing it;
5. established **only once** for the qualified state.

Further constraints:

- It is never derived arithmetically (for example "cold baseline minus 1,360").
- Successive application runs must not silently absorb cumulative losses into
  new baselines. One qualification per boot; no chaining of application-ready
  baselines; each later reading in the same boot still reports its distance
  from the cold baseline.
- An invalidated qualification cannot be restored by merely taking another
  reading. A new qualification in a fresh boot is required.

Invalidation includes: reboot or emulator restart; end of the
`ManagedSession`; a verdict or disposition that requires contact to cease; any
unrecorded contact; any initialisation operation outside the declared sequence;
a free-memory reading below the application-ready baseline by more than 64
bytes before the application phase starts; a change of target, operating
system, execution route or AmiGent daemon.

### 7. Disposition compatibility (ADR-0013 / ADR-0014)

1. A failed cold-start lifecycle run continues to taint the target under the
   existing ADR-0013 and ADR-0014 rules. Qualification does not weaken those
   rules.
2. The qualification workflow must **not** continue after a mandatory hold, and
   must not use an application-ready baseline to bypass a failed lifecycle
   verdict.
3. Qualification initialisation is a distinct, pre-authorised phase with its
   own explicit resource-accounting and acceptance requirements.
4. Mandatory disposition decisions are never deferred merely to allow further
   experimentation. `TAINTED` or `RECOVERY_REQUIRED` means contact ceases.

### 8. Separate accounting responsibilities

| Account | Measured between | Owner of any retained memory | Gate |
| --- | --- | --- | --- |
| Cold start | Cold Stage 3 baseline → after the run | The run as a whole | 64 bytes (unchanged) |
| Initialisation | Cold baseline → after the initialisation cycle | The declared operations, reported per operation | Reported; never absorbed silently; never an allowance |
| Qualification | Start → end of the five-or-more post-initialisation cycles | The environment | Stability criteria (section 4) |
| Application lifecycle | Application-ready baseline → after cleanup | The application and the framework's own workspace | 64 bytes (unchanged) |
| Framework cleanup | Before preparation → after cleanup | The framework | Verified independently (section 9) |

Every retained amount is attributed to exactly one account. If attribution is
uncertain, the amount is reported against the **narrower** account: the
application, or the framework where the framework owns the resource. It is
never reported against the environment.

### 9. Independent verification of framework-owned cleanup

1. Framework-owned paths are verified absent after cleanup, independently of
   any memory figure (ADR-0013 cleanup verification).
2. The framework's own workspace (for example `RAM:atest`) is created only when
   ownership can be established, and released on every cleanup path.
3. A framework cleanup defect is a framework defect. It is never reclassified
   as an environment effect.

### 10. Binding

1. **Target and operating system:** every qualification record binds the
   registered `machine_id`, the operating system and Kickstart identity
   observed at runtime, and the provisioning provenance (ADR-0014).
2. **Route:** the record binds the exact initialisation route (every operation
   and its arguments). A baseline qualified on one route is not valid for
   another.
3. **Boot and session:** the record binds the `ManagedSession` identifier,
   process identifier and creation token, and the run identifier. Current-run
   live observation provenance is admitted only with a genuine registered
   target binding attached to the current run, a verified active
   `ManagedSession`, the actual observation source and timestamp, and a
   durable raw artefact whose digest and contents the runner verifies.

### 11. Platform profiles without platform-specific numerical exceptions

1. Each platform has its own **qualification profile**: permitted operations,
   resource-accounting requirements, expected initialisation behaviour and
   stopping conditions.
2. Profiles may differ in operations and observations. They may **not** differ
   in thresholds: the 64-byte tolerance and the stability criteria in
   section 4 are the same for every platform.
3. No profile assumes another platform's behaviour. AmigaOS 3.1 observations do
   not apply to ApolloOS.
4. Platform-specific observations are recorded as observations in the profile,
   never as numerical exceptions.

## Rationale

- **Separate identifiable results** keep cold-start failures visible when a
  qualified-environment application phase passes.
- **Bounded profiles** allow application testing despite an unidentified
  first-use allocation without claiming the allocation is benign.
- **Readings, not arithmetic,** keep the baseline auditable and prevent a
  fixed allowance from appearing in disguise.
- **Disposition compatibility** prevents qualification from becoming a path
  around ADR-0013 and ADR-0014 holds.
- **Rejected:** a fixed allowance; hidden pre-warming; raising the tolerance;
  hard-coded 1,360-byte exceptions; successive baseline absorption; deferring
  mandatory disposition decisions.

## Consequences

### Positive

- Application lifecycle reclamation can, in future, be tested at 64 bytes
  within an explicitly qualified environment without counting the operating
  system's recorded first-use allocation against the application.
- Cold-start discrepancies remain first-class results.
- First-use allocations and repeated losses are recorded instead of being
  absorbed or misattributed.

### Negative and Trade-Offs

- A qualified-environment run costs more operations and more evidence than a
  cold run.
- An unidentified allocation stays labelled as such in every report.
- Every qualification needs a fresh boot.
- Four post-initialisation cycles have been demonstrated on AmigaOS 3.1; the
  five required by section 4 remain to be shown under a future authorised
  objective.

### Operational Implications

- Qualification needs its own pre-authorised profile per platform.
- Reports gain cold, initialisation, qualification and application sections.
- Implementation and live validation of this policy require a separate
  authorised objective (proposed as `QUALIFIED_APPLICATION_LIFECYCLE_ACCEPTANCE`).

## Assumptions

- Fresh `sysinfo` readings at quiescent points are representative of retained
  memory. Shown for total free memory; assumed for Chip and Fast separately.
- First-use allocations of the operating system are bounded and occur once per
  boot under a given profile. Observed for the AmigaOS 3.1 disposable A4000
  route under investigation; not established in general.

## Unresolved Matters

1. Structural identity of the AmigaOS 3.1 first-use allocation (localised, not
   identified; AmiGent dependency AD-1).
2. Requester cancellation support (AmiGent dependency AD-2); alternative
   Shell-opening routes; an independent `C:Resident` cross-check. Untested
   alternatives are not disproved.
3. The ApolloOS qualification profile, which needs a separate objective.
4. General ratification beyond the AmigaOS 3.1 disposable A4000 profile.
5. Live demonstration of a qualified environment and application-ready baseline
   under `QUALIFIED_APPLICATION_LIFECYCLE_ACCEPTANCE` (authorised; not yet
   completed).

## Related Documents

- [`ADR-0006`](0006-common-test-lifecycle.md),
  [`ADR-0012`](0012-objective-level-operator-authorisation.md),
  [`ADR-0013`](0013-application-lifecycle-acceptance-contract.md),
  [`ADR-0014`](0014-independent-disposable-target-registration-and-admission.md)
- [`discovery/amigaos31-reclamation-diagnosis.md`](../discovery/amigaos31-reclamation-diagnosis.md)
- [`discovery/amigaos31-execution-environment-qualification.md`](../discovery/amigaos31-execution-environment-qualification.md)
- [`discovery/qualified-application-lifecycle-acceptance-proposal.md`](../discovery/qualified-application-lifecycle-acceptance-proposal.md)
- [`discovery/phase3-apolloos-newshell-reclaim-defect.md`](../discovery/phase3-apolloos-newshell-reclaim-defect.md)
