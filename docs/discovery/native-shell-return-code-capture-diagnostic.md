# Native Shell return-code capture — diagnostic preparation

> **Status:** proposed disposable budget. Not live authorisation.
> This preparation does not launch an emulator, register a target, mint a
> grant, or enable admission. A controlled fixture is not a native Shell
> result. ADR-0015 is unchanged. ADR-0016 does not authorise this diagnostic,
> and it does not authorise a later physical resident-Shell diagnostic.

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
  during startup-sequence. Script lines run as if they had been typed at a
  Shell prompt. The manual does not say that `QUIT`'s code becomes the parent
  Shell's `$RC`. That propagation is the hypothesis under test.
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

`Execute` is bound without a `C:` prefix so a missing disk file is not
assumed. If `Execute` is absent, that is a stop. It is not a reason to
install `Execute`.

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
Execute RAM:atest-shell-rc/quit7.script
Echo >RAM:atest-shell-rc/case7.rc $RC
```

Case 20, expected return code 20. Nested script:

```
Quit 20
```

Parent script:

```
FailAt 21
Execute RAM:atest-shell-rc/quit20.script
Echo >RAM:atest-shell-rc/case20.rc $RC
```

The only interactive commands in the sequence are:

```
Execute RAM:atest-shell-rc/case0.script
Execute RAM:atest-shell-rc/case7.script
Execute RAM:atest-shell-rc/case20.script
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
`NATIVE_SHELL_RETURN_CODE_CAPTURE_DIAGNOSTIC_PREPARATION`, the three Execute
lines above, reclaim tolerance 64, and an inactive grant. Any other
objective, including the common Echo objective, is refused. The tainted
target `amigaos31-a4000-echo-1` is refused. The only proposed machine id is
`amigaos31-a4000-shell-rc-diag-1`, and this preparation does not register it.

`SHELL_RC_DIAGNOSTIC_CONTACT_ENABLED` is false. The disposable adapter
refuses channel contact. It evaluates a controlled fixture only when a test
supplies one. The example specification
`examples/amigaos31-independent-consumer/specs/shell_rc_diagnostic.json`
uses `always_fail` so a runner completion cannot be reported as functional
acceptance.

## Resource accounting

Retain the cold Stage 3 free-byte reading, the execution reading, and the
cleanup reading. The reclamation delta is cleanup minus the cold Stage 3
reading. The historical 1360-byte initialisation signature is not subtracted.
The tolerance stays 64 bytes. A delta whose absolute value is greater than 64
is `RECLAMATION_REJECTED`.

A valid numeric observation can answer the diagnostic question while
reclamation is rejected. The result keeps `outcomes.numeric` and
`outcomes.reclamation` separate. `CONTROLLED_OBSERVATION_ONLY` means the
framework handled a fixture. It is not a live pass and not application
qualification.

Managed-session teardown is required whatever the numeric and reclamation
outcomes are. An unverified teardown is `TEARDOWN_UNVERIFIED`.

## What the offline fixtures show

The unit tests drive `run_controlled_shell_rc_diagnostic` and the disposable
adapter's admission branch. They check exact script bytes, grant and session
binding, parsing, rejection of missing, malformed, classified and incorrect
captures, staging cleanup, the raw cold-baseline delta, preservation of a
reclamation failure beside a numeric observation, refusal outside the
objective, and refusal of channel contact. They do not boot AmigaDOS.

## Bounded live plan

This section is the plan for a later objective. It is not permission to run.

| Item | Requirement |
| --- | --- |
| Execution revision | The independently reviewed head of `feature/native-shell-rc-diagnostic-preparation`. Do not run against any other tree, including current `main` `61f66d1146b694579a35119061c6e6819fcfdf3a`, until that head has been reviewed and recorded. |
| Package | Non-editable install of that revision. `atestframework.__version__` is `0.1.0rc4.dev0`. Record the wheel digest of that install. Do not reuse an earlier wheel digest. |
| Anchor | The host admission authority file is unchanged. |
| Target | One fresh Commodore AmigaOS 3.1 disposable registration, proposed id `amigaos31-a4000-shell-rc-diag-1`. Not `amigaos31-a4000-echo-1`. A new listener-free loopback port, not `127.0.0.1:16823`. |
| Session | One managed session. One sequence. No retry, no replacement target, and no historical target. |
| Sequence | The three Execute commands above, in order, and no other return-code command. |
| Stop | Missing `Execute`; a capture that is missing, empty, literal `$RC`, or malformed; an unexpected integer (record the value, do not explain it, do not continue); an uncertain Shell identity; the existing operation deadline. |
| Evidence | Cold Stage 3, execution and cleanup free-byte readings; raw deltas; each capture file's bytes; the disposition below. Do not subtract 1360. |
| Disposition | Numeric outcome and reclamation outcome recorded separately. Reclamation uses tolerance 64. Neither outcome is ADR-0015 qualification. |
| Teardown | Verified managed-session teardown whether the numbers match, the captures fail, or reclamation is rejected. Confirm zero WinUAE afterwards. |

Before that later objective: zero WinUAE, a clean tree equal to the reviewed
revision, the outside-managed-session probe refused, and no change to the
admission anchor, firewall, AmiGent, published tags, or the tainted Echo
disposition.

## Unsupported in this preparation

- No disposable channel transport is connected. Flipping a test flag does not
  authorise contact; the adapter still refuses when no controlled fixture is
  supplied, and production contact stays disabled.
- Parent-Shell `$RC` after `Execute` of `Quit 7` or `Quit 20` is not proven.
- Whether resident `Execute` exists on the clean AmigaOS 3.1 image is not
  proven.
- The ApolloOS resident `ATEST-FW` Shell is outside this objective. A
  physical resident-Shell diagnostic needs its own authority. ADR-0016's
  confined Echo contract does not grant it.
- This preparation does not issue a real approval, enable physical Echo
  contact, or change ADR-0015.

## Preservation

Echo run `0277f5b2` remains `REJECTED`. `amigaos31-a4000-echo-1` remains
`TAINTED`. Formal Sort, FreeArgs and genuine cross-platform acceptance remain
outstanding. Phase 5 remains in progress. Published tags and assets stay as
they are. `PHYSICAL_ECHO_EXECUTION_CONTRACT_IMPLEMENTATION` remains
**BLOCKED**, with the partial implementation preserved unmerged at Pull
Request #66.
