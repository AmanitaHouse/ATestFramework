# Native Shell return-code capture — diagnostic preparation

> **Status:** proposed disposable budget. Not live authorisation.
> The disposable Shell route is connected. The live AmiGent channel stays
> disabled. This preparation does not launch an emulator, register a target,
> issue an active grant, or enable admission. A controlled transport is not
> native Shell. ADR-0015 is unchanged. ADR-0016 does not authorise this
> diagnostic, and it does not authorise a later physical resident-Shell
> diagnostic.

The question is whether a Commodore AmigaOS 3.1 Shell expands `$RC` to the
preceding command's numeric return code. The three admitted values are 0, 7
and 20. This is not an Echo application acceptance attempt, and it does not
explain the unidentified AmigaOS 3.1 initialisation allocation.

## Historical ApolloOS evidence

The retained ApolloOS native-coverage closeout
(`docs/discovery/fixtures/phase3-apolloos-native-coverage/physical_closeout_summary.json`)
records `process_rc` 0, `shell_rc` 0 and `suite_rc` 0, with
`shell_rc_captured` true. The route that produced `shell_rc` opened a Shell
with `C:NewShell` (or `C:NewShell CON:0/40/720/180/` plus the framework title)
and, after the harness, typed:

```
Echo >RAM:atest-apollo-cov/shell.rc $RC
```

`process_rc` came from the harness file `RAM:atest-apollo-cov/suite.rc`, not
from that Shell expansion. The version-controlled fixture stores the parsed
integer 0. It does not store the raw `shell.rc` bytes. That record shows
expansion to the decimal integer 0 on that NewShell route after a successful
harness. It does not show that an arbitrary numeric code is preserved, and it
does not establish the resident `ATEST-FW` Shell contract. The confined Echo
contract does not use `NewShell`.

The candidate two-line capture script and strict parser on Pull Request #66
remain on `feature/physical-echo-execution-contract-implementation` at
`0a66fa6ce7b80b66417543c27afab508ac7e3593`. They were not adopted. The
disposable Echo route still records `IF WARN` as 0 or 10. That route is
unchanged.

## Command semantics consulted

The AmigaDOS command reference
(<https://wiki.amigaos.net/wiki/AmigaOS_Manual:_AmigaDOS_Command_Reference>)
describes the commands used here. It is not an ApolloOS document and it is
not a Commodore 3.1 execution record.

- `ECHO` is Internal. Redirection `Echo >file` is the form already used by
  the historical capture, rather than the `TO` keyword. The clean AmigaOS 3.1
  environment has no disk-resident `C:Echo`. The diagnostic uses the resident
  `Echo` command and does not install a substitute.
- `EXECUTE` is located in `C:` and is described as generally made resident
  during startup-sequence. The clean Commodore AmigaOS 3.1 host tree used by
  this workstation contains `C:Execute` and does not contain `C:Echo`.
  Startup-Sequence makes `C:Execute` resident and later runs
  `Resident Execute REMOVE` before `LoadWB`. After Workbench is up, the
  established disposable route invokes scripts with absolute `C:Execute`.
  The diagnostic uses that invocation. It does not rely on unqualified
  resident `Execute`, and it does not install a substitute. Script lines run
  as if they had been typed at a Shell prompt. The manual does not say that
  `QUIT`'s code becomes the parent Shell's `$RC`. That propagation is the
  hypothesis under test. An unexpected integer is kept as that integer.
- `QUIT` is Internal, template `RC/N`. It exits a script with the given
  return code. The default is 0. The manual recommends 5, 10 and 20. It does
  not say that 7 is rejected or clamped. `Quit` is only inside an owned
  script. It is not typed into the interactive Shell.
- `FAILAT` is Internal, template `RCLIM/N`. The initial fail limit is 10. A
  return code greater than or equal to that limit ends a non-interactive
  sequence. The manual's example uses `FAILAT 21` so a return code of 20 does
  not abort the script. The fail limit resets to 10 when the sequence exits.
  `FailAt 21` appears only in the owned case 7 and case 20 scripts. It does
  not change the interactive Shell's persistent fail level.

If `C:Execute` is absent from the booted image, the route stops. It does not
fall back to resident `Execute` and it does not install `Execute`.

## Exact cases

Owned drawer: `RAM:atest-shell-rc`. Capture files must be absent before the
sequence and read afterwards. One file per observation.

Case 0, expected return code 0, expected stdout `ATEST_SHELL_RC_0`:

```
Echo ATEST_SHELL_RC_0 >RAM:atest-shell-rc/case0.stdout
Echo >RAM:atest-shell-rc/case0.rc $RC
```

Case 7, expected return code 7. Nested script:

```
Quit 7
```

Parent script:

```
FailAt 21
C:Execute RAM:atest-shell-rc/quit7.script
Echo >RAM:atest-shell-rc/case7.rc $RC
```

Case 20, expected return code 20. Nested script:

```
Quit 20
```

Parent script:

```
FailAt 21
C:Execute RAM:atest-shell-rc/quit20.script
Echo >RAM:atest-shell-rc/case20.rc $RC
```

The only interactive commands in the sequence are:

```
C:Execute RAM:atest-shell-rc/case0.script
C:Execute RAM:atest-shell-rc/case7.script
C:Execute RAM:atest-shell-rc/case20.script
```

A captured 7 stays 7. The parser rejects a missing file, an empty file, a
literal `$RC`, a malformed token, a leading zero, an extra line, and a
severity word such as `WARN`. An `IF WARN` classification mechanism is
rejected even when the file contains a digit. An unexpected integer is
reported as that integer. The preparation does not infer its cause.

Opening a Shell with `NewShell` or `C:NewShell` on a future disposable boot
is infrastructure for reaching a CLI. It is not a fourth return-code case
and it is not an ADR-0015 qualification cycle.

## Admission scope

The operation is `diagnose_shell_return_code` with sequence
`native_shell_rc_three_cases`. It is admitted only for objective
`NATIVE_SHELL_RETURN_CODE_CAPTURE_DIAGNOSTIC`, authority
`NATIVE_SHELL_RETURN_CODE_CAPTURE_DIAGNOSTIC_PREPARATION`, the three
`C:Execute` lines above, and reclaim tolerance 64. The inactive preparation
grant is not executable admission. An active grant of the same shape is
usable only inside a genuine registered-target binding and a managed-session
receipt. The provisioner does not issue that active grant.
`SHELL_RC_DIAGNOSTIC_LIVE_CHANNEL_ENABLED` stays false, so the adapter
refuses to open an AmiGent channel before contact. A controlled transport
runs the same route through the existing channel helpers.

Any other objective, including the common Echo objective, is refused. The
tainted target `amigaos31-a4000-echo-1` is refused. The only proposed machine
id is `amigaos31-a4000-shell-rc-diag-1`, and this preparation does not
register it.

The example specification
`examples/amigaos31-independent-consumer/specs/shell_rc_diagnostic.json`
asserts `SHELL_RC_NUMERIC_OBSERVED`. The retained artefact records
`diagnostic_only` and `acceptance_result: false`. A functional pass of that
assertion is the numeric observation. It is not application acceptance.
Reclamation, cleanup and the authoritative disposition store stay separate.
The route does not write a disposition label of its own.

## Resource accounting

Retain the cold Stage 3 free-byte reading, the execution reading, and the
cleanup reading. The reclamation delta is cleanup minus the cold Stage 3
reading. The historical 1360-byte initialisation signature is not subtracted.
The tolerance stays 64 bytes. A delta whose absolute value is greater than 64
is `RECLAMATION_REJECTED`.

A valid numeric observation can answer the diagnostic question while
reclamation is rejected. The numeric verdict, the infrastructure outcome,
the cleanup outcome and the disposition-store record stay separate. A
controlled run is not a live pass and not application qualification.

Managed-session teardown is required whatever the numeric and reclamation
outcomes are. An unverified teardown is `TEARDOWN_UNVERIFIED`.

## What the controlled route shows

The channel regression runs `LifecycleRunner` through
`DisposableLifecycleAdapter` and the existing controlled transport. The
transport stores and returns bytes when an admitted `C:Execute` is delivered.
The tests check ordered retrieval of 0, 7 and 20, an unexpected case 7
capture stopping case 20, missing and malformed captures, removal of owned
staging, a measured reclamation shortfall beside a valid numeric
observation, refusal before contact when the session or the objective is
wrong, and verified managed-session teardown. Resource deltas come from
`read_resources` during that run. The 1360-byte signature is not subtracted.

The controlled guest is not native Shell. `Quit` propagation remains a
hypothesis until the later live diagnostic.

## Bounded live plan

This section is the plan for a later objective. It is not permission to run.

| Item | Requirement |
| --- | --- |
| Execution revision | The independently reviewed head of this correction on `feature/native-shell-rc-diagnostic-preparation`. Do not run against any other tree, including current `main` `61f66d1146b694579a35119061c6e6819fcfdf3a` or the earlier preparation head `8e1c8ba48ceaea6848c9b3df6ab8578eea96f915`, until that head has been reviewed and recorded. |
| Package | Non-editable install of that revision. `atestframework.__version__` is `0.1.0rc4.dev0`. Record the wheel digest of that install. Do not reuse an earlier wheel digest. |
| Anchor | The host admission authority file is unchanged. |
| Target | One fresh Commodore AmigaOS 3.1 disposable registration, proposed id `amigaos31-a4000-shell-rc-diag-1`. Not `amigaos31-a4000-echo-1`. A new listener-free loopback port, not `127.0.0.1:16823`. |
| Session | One managed session. One sequence. No retry, no replacement target, and no historical target. |
| Sequence | The three `C:Execute` commands above, in order, and no other return-code command. |
| Stop | Missing `C:Execute`; a capture that is missing, empty, literal `$RC`, or malformed; an unexpected integer (record the value, do not explain it, do not continue); an uncertain Shell identity; the existing operation deadline. |
| Evidence | Cold Stage 3, execution and cleanup free-byte readings; raw deltas; each capture file's bytes; the disposition below. Do not subtract 1360. |
| Disposition | Numeric outcome and reclamation outcome recorded separately. Reclamation uses tolerance 64. Neither outcome is ADR-0015 qualification. |
| Teardown | Verified managed-session teardown whether the numbers match, the captures fail, or reclamation is rejected. Confirm zero WinUAE afterwards. |

Before that later objective: zero WinUAE, a clean tree equal to the reviewed
revision, the outside-managed-session probe refused, and no change to the
admission anchor, firewall, AmiGent, published tags, or the tainted Echo
disposition.

## Unsupported in this preparation

- The AmiGent channel stays closed.
  `SHELL_RC_DIAGNOSTIC_LIVE_CHANNEL_ENABLED` is false. The route is the
  disposable Shell route; opening that channel is the remaining live blocker.
- Parent-Shell `$RC` after `C:Execute` of `Quit 7` or `Quit 20` is not proven.
  An unexpected integer is not given a cause.
- The ApolloOS resident `ATEST-FW` Shell is outside this objective. A
  physical resident-Shell diagnostic needs its own authority. ADR-0016's
  confined Echo contract does not grant it.
- This preparation does not issue a real approval, enable the live channel,
  register `amigaos31-a4000-shell-rc-diag-1`, or change ADR-0015.

## Preservation

Echo run `0277f5b2` remains `REJECTED`. `amigaos31-a4000-echo-1` remains
`TAINTED`. Formal Sort, FreeArgs and genuine cross-platform acceptance remain
outstanding. Phase 5 remains in progress. Published tags and assets stay as
they are. `PHYSICAL_ECHO_EXECUTION_CONTRACT_IMPLEMENTATION` remains
**BLOCKED**, with the partial implementation preserved unmerged at Pull
Request #66.
