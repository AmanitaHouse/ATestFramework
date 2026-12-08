# AmigaOS 3.1 disposable A4000 qualification profile

> **Status:** Implemented offline under the bounded adoption in
> [ADR-0015](../adr/0015-execution-environment-initialisation-and-qualification.md).
> No live qualified environment or application-ready baseline has yet been
> demonstrated.

## Identity and scope

The profile identifier is
`amigaos31-a4000-disposable-workbench-newshell-avail`. It applies only to a
registered disposable A4000 target running AmigaOS 3.1 in one boot and one
managed session. It does not apply to ApolloOS, physical hardware, another
AmigaOS configuration or another execution route.

The exact pre-registered route is:

1. open Workbench's `Execute Command...` requester;
2. enter exactly `NewShell`;
3. in the resulting Shell, run exactly `C:Avail`;
4. close the Shell with exactly `EndShell`.

The pre-registered plan
`Q-amigaos31-a4000-workbench-newshell` expands to:

```text
I:newshell
C:newshell:5
```

`I` is exactly one separately measured initialisation cycle. `C` is five
separate post-initialisation qualification cycles. An `I` cycle never counts
towards the five-cycle minimum.

## Initialisation accounting

Every initialisation assessment records fresh total, Chip and Fast free-memory
readings before and after the declared cycle. The accepted branches are
pre-registered:

- the evidence-based reference signature: total 1,360 bytes retained, made up
  of 1,040 Chip and 320 Fast, reproducible within 64 bytes for each criterion;
- explicit zero retention, within the same 64-byte measurement tolerance.

The reference signature is a detection signature. It is not a reclaim
allowance, a memory budget or a subtraction applied to a later application
result. Any unexpected or incomplete initialisation result is rejected.

The retained allocation keeps this classification:

> Owner unidentified; stability demonstrated where supported; legitimacy not
> established.

## Qualification criteria

A qualification passes only when all of the following hold:

- at least five complete cycles are measured after `I`;
- absolute per-cycle total, Chip and Fast variation is at most 64 bytes;
- cumulative total, Chip and Fast variation from the after-`I` reading remains
  within 64 bytes;
- not every cycle decreases total free memory;
- complete observations exist for each cycle;
- no framework-owned file, directory, task, port, CLI slot or window remains
  after any cycle.

The framework cleanup result is independent of memory stability. A retained
framework-owned resource is a framework defect and cannot be reclassified as
environment initialisation.

The repeated ApolloOS Shell loss of about 53,208 bytes per cycle is retained
as a negative offline regression. No ApolloOS execution forms part of this
profile.

## Application-ready baseline

A passing qualification can admit one application-ready baseline for its boot
and managed session. The baseline record must:

- contain a fresh reading taken after qualification;
- bind the qualification evidence identifier and digest;
- bind run, objective, target, operating system, route, boot and session;
- be recorded beside the cold Stage 3 baseline;
- be established only once for that boot and session.

The admission refuses fabricated or altered evidence, identity mismatches,
replacement, reuse and arithmetic derivation such as `cold − 1360`.

Invalidation includes reboot or emulator restart, managed-session end, a
mandatory hold, unrecorded contact, an undeclared initialisation operation,
identity or route change, AmiGent daemon change, and a pre-application reading
more than 64 bytes below the admitted baseline. An invalidated qualification
requires a fresh boot and a new qualification; another reading cannot restore
it.

## Application and reporting

Application reclamation is measured directly from the sealed application-ready
reading to the post-cleanup reading. Total, Chip and Fast must each remain
within 64 bytes. The initialisation signature is never subtracted or excused.

The combined report keeps these accounts separate:

1. cold-start comparison;
2. initialisation accounting;
3. qualification and framework-resource cleanup;
4. application lifecycle reclamation;
5. disposition;
6. managed-session teardown.

A qualified application success does not overwrite or reclassify a cold-start
failure and does not support an unconditional reclamation claim.

## Stops and dispositions

Unexpected or incomplete initialisation, short or unstable qualification,
retained framework resources, invalid evidence, application reclamation
failure or unverified teardown is an objective failure. `TAINTED` and
`RECOVERY_REQUIRED` are mandatory holds: no further target contact is
permitted. This profile does not clear or weaken any historical hold,
including the holds on `indep-8`, `indep-9` and `indep-10`.
