# Proposal: `QUALIFIED_APPLICATION_LIFECYCLE_ACCEPTANCE`

> **Status:** **Closed** (2026-12-08). The authorised objective is complete,
> but the qualified-environment demonstration was unsuccessful and incomplete.
> Acceptance verdict: **`REJECTED`** with `qualified_environment` scope. See
> [`qualified-application-lifecycle-acceptance.md`](qualified-application-lifecycle-acceptance.md).
> Offline re-analysis for PR #48 subsequently confirmed a framework
> measurement-boundary defect and produced correction `c8d3629`; this does
> not change the live verdict or establish a qualified environment.
> Authorised under
> [`ADR-0012`](../adr/0012-objective-level-operator-authorisation.md).
> **Predecessor:** [`AMIGAOS31_EXECUTION_ENVIRONMENT_QUALIFICATION`](amigaos31-execution-environment-qualification.md)
> (closed; PR #47 merge `b40d514`).
> **Policy:** [`ADR-0015`](../adr/0015-execution-environment-initialisation-and-qualification.md)
> (**bounded adoption** for the AmigaOS 3.1 disposable A4000 profile).
> **Governance:** [`ADR-0013`](../adr/0013-application-lifecycle-acceptance-contract.md);
> [`ADR-0014`](../adr/0014-independent-disposable-target-registration-and-admission.md).

## Purpose

Demonstrate a genuine application lifecycle result within an **explicitly
qualified** AmigaOS 3.1 execution environment, while keeping the unresolved
cold-start first-use allocation visible and independently reported.

This objective would implement and validate the qualification policy proposed
in ADR-0015 for the AmigaOS 3.1 disposable A4000 profile. It does **not** claim
that the 1,360-byte initialisation allocation is benign. It does **not**
identify the owner. It does **not** replace cold-start testing.

## Starting point (accepted diagnostic evidence)

| Statement | Category |
| --- | --- |
| The first-use loss of 1,360 bytes (Chip 1,040, Fast 320) is reproducible on independently provisioned targets | Independently verified |
| It is localised to Chip 288 bytes at the first Execute Command requester opening and Chip 752 bytes at the first Shell creation | Independently verified |
| Four post-initialisation cycles were stable within 24 bytes on `indep-9`; the proposed contract requires five | Independently verified / open |
| Ownership and legitimacy remain unresolved | Open |
| No admitted avoiding route was demonstrated; untested alternatives are not disproved | Limitation |
| ADR-0015 bounded adoption is approved for this AmigaOS 3.1 disposable A4000 profile only | Operator-confirmed |

## Proposed scope

### Offline rehearsal (mandatory before any provisioning or launch)

1. Implement the AmigaOS 3.1 qualification profile and the qualified-environment
   application path against ADR-0015, offline only.
2. Prove, with regressions and without an emulator:
   - one recorded initialisation cycle and at least five post-initialisation
     qualification cycles under the stability criteria;
   - independent framework workspace cleanup verification;
   - current-run application-ready baseline provenance (fresh live reading,
     bound to qualification evidence, target, OS, route, boot and session;
     recorded beside the cold baseline; established once);
   - independent reporting of cold-start, initialisation, qualification and
     application results;
   - refusal to overwrite, suppress or reclassify a cold-start failure;
   - refusal to continue after a mandatory hold or to use an application-ready
     baseline to bypass a failed lifecycle verdict;
   - the incorrect AmiGent source path refused before launch;
   - package provenance and consumer harness preflight against the installed
     wheel.
3. Commit and push the offline work, including the pre-registered plan and
   halt/disposition rules, before any target is provisioned.

### Live validation (only after separate authorisation of this objective)

| Element | Proposal |
| --- | --- |
| Target budget | Bounded; proposed at most **two** fresh independently provisioned AmigaOS 3.1 A4000 targets (one primary; one only if a pre-registered branch requires reproduction). One `ManagedSession` each; verified teardown; no parallel orchestration; no additional reboots |
| Initialisation | Exactly one recorded initialisation cycle of the approved profile route |
| Qualification | At least five complete measured cycles after initialisation; absolute per-cycle and cumulative total/Chip/Fast ≤ 64 bytes; no drift; no accumulating framework resources; complete durable evidence |
| Application-ready baseline | Fresh current-run live reading after a passing qualification; verified provenance; beside the cold baseline; once only |
| Application workload | Meaningful ADR-0013 application lifecycle workload (the existing independent-consumer `C:Avail` lifecycle, or an equally bounded successor admitted under the same objective) |
| Reclamation | Unchanged 64-byte requirement against the application-ready baseline |
| Cold-start reporting | The unresolved cold-start allocation remains independently reported; a qualified application PASS never claims unconditional reclamation success |
| Dispositions | Failed cold-start lifecycle rules unchanged; `TAINTED` / `RECOVERY_REQUIRED` stop contact; no hold clearance or recovery under this objective |
| Teardown | Verified `ManagedSession` teardown; no WinUAE process left running |

### Out of scope

- Standalone reverse-engineering to identify the 1,360 bytes.
- AmiGent daemon or protocol changes; weakening `PEEK` protections.
- Requester cancellation (AD-2), alternative Shell routes, or the internal
  `Resident` command, except as later material improvements under a separate
  decision.
- Physical ApolloOS contact.
- Ratification beyond what the operator authorises for this objective; release
  publication; history rewrite; hold clearance.

## Proposed deliverables

- The AmigaOS 3.1 qualification profile and its regressions.
- Offline rehearsal evidence and an installed-package preflight record.
- Live run identifiers, measurements, qualification verdict, application
  verdict, disposition outcomes and teardown verification.
- A combined report that presents cold-start, initialisation, qualification and
  application results separately.
- Sanitised fixtures; preservation of the authority anchor, protected records,
  tags and the 64-byte tolerance.
- A focused PR for merge review. Final merge into `main` remains reserved.

## Risks and stopping conditions

- Qualification fails the five-cycle stability contract → no application-ready
  baseline; report the negative result; do not continue to application
  acceptance on that target.
- Any mandatory hold → contact ceases immediately.
- Framework cleanup defect → framework defect; not reclassified as environment.
- Any protected-record, anchor, tag or tolerance change → stop and report.

## Implementation and outcome

The offline foundation was implemented on
`feature/qualified-application-lifecycle-acceptance`:

- the [bounded profile contract](amigaos31-a4000-qualification-profile.md) and
  pure initialisation, qualification, framework-resource and
  application-reclamation assessments;
- an explicit `I:newshell` initialisation step followed by five `C:newshell`
  qualification cycles in
  `Q-amigaos31-a4000-workbench-newshell`;
- a digest-bound, once-only application-ready baseline schema and offline
  admission ledger with ADR-0015 invalidation rules;
- an offline rehearsal state machine using injectable observations and the
  fictional `SimulatedAdapter`, including the ApolloOS-like repeated-loss
  negative regression;
- separate combined-report sections for cold start, initialisation,
  qualification, application, disposition and teardown.

The sealed application-ready runner/harness path, qualified-scope acceptance
evaluator and host-only preflight were also implemented. The first live attempt
on `amigaos31-a4000-qualified-1` exposed a host package/preflight defect
(`No module named 'PIL'`) before application contact. Commit `2890000`
strengthened preflight to require Pillow and Capstone imports.

The corrected preflight passed before `amigaos31-a4000-qualified-2` launched.
Its explicit initialisation retained Chip `1,040`, Fast `688`, total `1,728`.
That matched neither the approved `1,040` / `320` / `1,360` signature at ±64
nor the zero-retention branch under the then-current live boundary. The live
implementation rejected the result and halted before qualification cycles,
application-ready baseline admission or application contact. Cleanup
verification failed, the target became `TAINTED`, and teardown was verified.

Both authorised targets were used. No qualified environment or
`FUNCTIONAL_PASS` was demonstrated. The 64-byte tolerance, historical holds,
protected `indep-8`/`indep-9`/`indep-10` records and release tags are
unchanged.

An authorised offline revision of PR #48 then re-read the retained
`d843fcbc` timeline at equivalent states. Prepare retained 392 Fast bytes:
`P0` → `P5` / `E1` was 0 Chip / −392 Fast / −392 total. Initialisation from
`E1` → the observation's `Q1I_after` reading was exactly −1,040 Chip /
−320 Fast / −1,360 total, and cleanup returned the 392-byte workspace
footprint. The live comparison had instead crossed from cold `P0` into the
workspace-retaining initialisation state; its reported 368-byte excess was not
a new OS observation once equivalent states were compared.

Commit `c8d3629` corrects the measurement boundary and halt behaviour offline.
The historical live **`REJECTED`** verdict remains authentic, both qualified
targets remain **`TAINTED`**, and no environment is now qualified. Another
live qualification attempt still requires a new authorised objective and
target budget.
