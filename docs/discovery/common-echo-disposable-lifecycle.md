# Common Echo disposable lifecycle

This note records the production disposable route for the common Echo contract
and the bounded live plan that is **not authorised** by the offline objective.

The published developer preview remains `v0.1.0rc3`. This work uses development
identity `0.1.0rc4.dev0`. It does not create a release or a tag.

## Route

The common semantic contract is unchanged: normalised stdout exactly
`ATEST_ORACLE_OK`, return code 0.

Clean Commodore AmigaOS 3.1 `SYS:C` has no disk-resident `Echo`, `Resident`,
`NewShell` or `NewCLI`. `Echo` is an internal Shell command. Provisioning
refuses a synthetic disk `C:Echo`, and this integration does not add one.

| Route | Command | Entry |
| --- | --- | --- |
| Formal observation and confined Shell route | `C:Echo ATEST_ORACLE_OK` | `observe_amiga_dos_command` |
| AmigaOS 3.1 disposable application lifecycle | `Echo ATEST_ORACLE_OK` | `observe_application_lifecycle` on `DisposableLifecycleAdapter` |

Omitting the lifecycle command still selects `C:Echo ATEST_ORACLE_OK`. The
adapter does not rewrite that command into the resident form. On a `C:` listing
with no `Echo` file, path-qualified `C:Echo` is an observed command failure.

The disposable definition requires `lifecycle.application`, so the runner treats
the run as mutated and Stage 8 must verify cleanup. `CLEANUP_NOT_REQUIRED` is
not acceptance. Shell-route staging (`RAM:atest-apollo-behav`) is deleted by
the route and must be confirmed absent at Stage 8. A listing that still
contains that directory fails the route before a functional pass.

Command completion, Shell quiescence and process termination stay separate.
Termination is orderly only when the route completed and a fresh task list
shows no Shell or Echo task. A wrong stdout or a nonzero return code is a
functional failure even when the Shell process has ended.

## What the offline regression does and does not show

The regression uses the registered disposable adapter, objective grant,
externally sealed lifecycle authorisation, authoritative disposition store,
managed-session receipt and `LifecycleRunner`. The target channel is the
existing controlled-transport boundary. Screen text, directory listings, task
rows and free-memory readings are simulated. They are not live AmiGent
observations and they are not WinUAE evidence.

Reclamation in that regression is compared with the same run's Stage 3
baseline. It does not subtract a historical allocation from another run, and it
does not treat an unidentified initialisation allocation as reclaimed.
ADR-0015 qualification is not relaxed and is not re-executed here. A live run
must qualify first and measure the application against the sealed
application-ready baseline. The tolerance remains 64 bytes.

Physical Echo contact stays unconditionally refused. Adding an operation name
to the physical permit list does not enable it.

## Proposed live validation — not authorised

Budget: one fresh independently registered Commodore AmigaOS 3.1 disposable
target. No replacement target, no retry, no historical target, no parallel
execution, and no physical target.

Do not execute this plan under the offline objective.

### Prerequisites

- This integration has been reviewed and its reviewed head is the execution
  revision. Record that commit before contact. Do not run an unreviewed tree.
- The package identity of that revision is recorded. It is not `v0.1.0rc3`.
- The target is a new registration. Its disposition is `CLEAN`. Its endpoint,
  configuration digest and managed-session identity match the registration.
- The objective grant allows `Echo ATEST_ORACLE_OK`, `observe_application_lifecycle`,
  the session `mkdir` / `rmdir`, and a reclaim tolerance of 64 bytes.
- A listing of `C:` on that target shows no `Echo` file before the workload.
  Do not copy an Echo executable onto the disk.
- Zero unrelated WinUAE processes are confirmed before launch. The emulator is
  started only by a managed session and is torn down by that session.

### Qualification

Run the established ADR-0015 qualification on that fresh target before the
application. Keep its cold baseline, measured initialisation, qualification
cycles and fresh application-ready baseline distinct. Do not change the
qualification profile. Seal the application-ready baseline and measure the
Echo lifecycle against that reading only.

### Execution

One `observe_application_lifecycle` run of `Echo ATEST_ORACLE_OK` through
`DisposableLifecycleAdapter` and `LifecycleRunner`.

Accept only when the persisted runner result and retained observations show
all of the following:

- Functional `PASS` from the observed stdout and return code, not from an
  adapter success flag.
- Infrastructure `COMPLETED`.
- Stage 8 cleanup `CLEAN`.
- Normalised stdout exactly `ATEST_ORACLE_OK` and return code 0, retained as
  captured bytes.
- Shell-route staging and the owned session workspace confirmed absent.
- Command completion, Shell quiescence and process termination recorded as
  separate observations.
- Baseline and final resource measurements, with the final reading within
  64 bytes of the sealed application-ready baseline.
- Authoritative disposition remains consistent with that result.
- `TeardownReport.verified` is true and the endpoint is free.

Any admission, infrastructure, evidence-integrity or cleanup failure stops the
objective. Do not launch another target and do not retry the same one. A
reclaim shortfall outside 64 bytes is a defect detection, not a pass, and the
existing hold rules apply. Do not clear that hold in this plan.
