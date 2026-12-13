# Native Shell return-code capture — diagnostic preparation

> **Status:** closed `REJECTED` on 2026-12-13. The one-target budget is
> exhausted. Case 0 established resident Echo output and `$RC` expansion to
> 0. Case 7 produced no capture file and no numeric value. Case 20 was not
> executed. Successful zero capture is a partial observation. Reclamation
> remains `CLEANUP_FAILED` and the target remains `TAINTED`. A later,
> separate interactive session observed decimal 7 for one owned `Quit 7`
> script and one following `Echo`; that result is recorded in
> [`native-shell-interactive-return-code-diagnostic.md`](native-shell-interactive-return-code-diagnostic.md)
> and is not a result of this three-case run. ADR-0015 and ADR-0016 are
> unchanged.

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
grant is not executable admission. The provisioner issues an active grant
only when the machine is `amigaos31-a4000-shell-rc-diag-1`. Any other
machine stays inactive. The active grant is usable only inside a genuine
registered-target binding and a managed-session receipt.
`SHELL_RC_DIAGNOSTIC_LIVE_CHANNEL_ENABLED` is true for that pair. It does
not admit general script execution or any other objective. A controlled
transport runs the same route through the existing channel helpers.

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
Its Shell window and Shell task follow that session Shell: present after open,
absent after `EndShell`.
The tests check ordered retrieval of 0, 7 and 20, an unexpected case 7
capture stopping case 20, missing and malformed captures, removal of owned staging only after verified Shell termination, a
termination failure that retains staging, a failed or malformed final RAM
listing that is not treated as absence, a later execution failure that keeps
the earlier capture, a measured reclamation shortfall beside a valid numeric
observation, refusal before contact when the session, the objective or the
grant is wrong, and verified managed-session teardown. Resource deltas come
from `read_resources` during that run. The 1360-byte signature is not
subtracted. A matching memory reading does not clear an enumeration failure.

The controlled guest is not native Shell. `Quit` propagation remains a
hypothesis until the later live diagnostic.

## Shell release and evidence

The route refuses a Shell window that is already open. It opens one session
Shell, runs the admitted commands, and ends that Shell with the existing
`EndShell` delivery and `confirm_shell_terminated` check only after the
command line is quiescent. Uncertain delivery or a still-running command does
not end the Shell and does not delete staging. A failed or malformed directory
listing stays a failure. Staging is absent only when a successful listing does
not contain `atest-shell-rc`. Each completed case, including its capture bytes,
command and `get_bytes` provenance, is retained before the next case. An
incomplete sequence is not reported as `SHELL_RC_NUMERIC_OBSERVED`.

## Execution revision

Reviewed correction head `5b95ee2421d3863d7437c642cbd76f4eddaf5651`. Reviewed
tree `e2a11cfa1910cbed0e2308e00010b5f3c4f1545e`. Pull Request #68 squash on
`main`, and the revision that executed the diagnostic:
`5cf51f1525e2f3195b1e99d7c872d946059c7cc6`. The squash tree equals the
reviewed tree. Package `0.1.0rc4.dev0`. Wheel SHA-256
`61b823781cabdd9ebcc4d6df2fdbc2f560d761dbb73b742c7dd0bd01b3be0d36`.
The host admission authority file remained
`d4fa3f88a2c62d2eff4c67940595014360d172f228aea225e36c4df782373577`.

## Live diagnostic, 2026-12-13

One fresh registration, `amigaos31-a4000-shell-rc-diag-1`, endpoint
`127.0.0.1:16830`. One managed session
`disposable-amigaos31-a4000-shell-rc-diag-1-172728285a43`, WinUAE pid 8900.
Run `afee8dd7-27e0-46a8-8dbf-534acd817ac7`. The consumer recorded the
outside-session refusal before launch: infrastructure `PREREQUISITE_BLOCKED`,
functional `NOT_EXECUTED`, because `ATEST_MANAGED_SESSION_RECORD` was unset.
Protected historical records were unchanged. No second target was started.

The evidence is
`docs/discovery/fixtures/native-shell-return-code-diagnostic/`. Summary
SHA-256 `11243e5a9a4643f1bf0aa2fa3d825fc8ee64dde93baf1d92360c72282f3d77d9`.

| Reading | Free bytes |
| --- | --- |
| Cold Stage 3 baseline | 9556400 |
| Execution measurement | 9554648 |
| Fresh cleanup measurement | 9555040 |

The cleanup delta from the cold baseline is 1360 bytes. Tolerance stayed 64.
The historical signature was not subtracted. Staging enumeration after cleanup
was `confirmed_absent`. `atest-shell-rc` was not in the RAM names
`atest`, `env`, `clipboards`, `t`.

### What the captures show

Case 0 command `C:Execute RAM:atest-shell-rc/case0.script`.

- `case0.stdout` is 17 bytes, hex `41544553545f5348454c4c5f52435f300a`,
  SHA-256 `133d821a1078fb6d200167e0ee6e28f5a5d1cc9ac080dc235d5d639aae134fc6`.
  The text is `ATEST_SHELL_RC_0` plus a newline. Status `observed`.
- `case0.rc` is 2 bytes, hex `300a`, SHA-256
  `9a271f2a916b0b6ee6cecb2426f0b3206ef074578be55d9bc94f6f3fe3ab86aa`.
  The text is `0` plus a newline. Parsed value 0. Status `observed`.

That pair shows resident `Echo` writing the admitted text, and the following
`Echo` of `$RC` writing 0, after that Echo. It is the return code of the
preceding Echo in the owned script.

Case 7 command `C:Execute RAM:atest-shell-rc/case7.script`. The owned script
is `FailAt 21`, then `C:Execute` of the owned `Quit 7` script, then
`Echo` of `$RC` into `case7.rc`. After the command became quiescent,
`case7.rc` was absent. Status `rejected`, value null, reason
`capture file missing`. The route stopped. Case 20 was not typed. No
substitute command was used. The harness records the absence and does not
assign a cause.

Commands typed: `cd RAM:`, the case 0 `C:Execute`, the case 7 `C:Execute`,
then `EndShell`. The session-created Shell window and Shell task were absent
after `EndShell`. Screen health was verified healthy before that termination.

### Separate outcomes

| Outcome | Result |
| --- | --- |
| Numeric | `REJECTED` |
| Functional | `FAIL` (Stage 6: output lacked `SHELL_RC_NUMERIC_OBSERVED`) |
| Infrastructure | `COMPLETED` |
| Cleanup | `CLEANUP_FAILED` |
| Authoritative disposition | `TAINTED` (`cleanup verification failed`) |
| Teardown | `TeardownReport.verified` true. Process and descendants gone. Endpoint `127.0.0.1:16830` released. Zero WinUAE processes afterwards. |

A later `atest` invocation of the same target, with no further managed
session, was refused before contact: infrastructure `PREREQUISITE_BLOCKED`,
functional `NOT_EXECUTED`, message that the target is blocked by
authoritative disposition `TAINTED`.

These outcomes are the diagnostic result. They are not application lifecycle
acceptance and they are not qualified-environment acceptance.

## Closeout

`NATIVE_SHELL_RETURN_CODE_CAPTURE_DIAGNOSTIC` is closed `REJECTED`. The
one-target budget is exhausted. No retry and no replacement target are
authorised.

Case 0 established native resident `Echo` output and a subsequent `$RC`
expansion to 0 on Commodore AmigaOS 3.1. The stdout bytes are
`ATEST_SHELL_RC_0` plus a newline. The return-code bytes are `0` plus a
newline. That zero is the return code recorded after the Echo in the owned
script.

Case 7 did not produce `RAM:atest-shell-rc/case7.rc`. No numeric value was
observed. The directory listing completed without that name, so `get_bytes`
was not called for it. The retained record says `present: false`, `hex: null`,
and reason `capture file missing`. The provenance string
`shell_route.get_bytes` and the step name `retrieved_case_7` are labels in
that original record. They are not a retrieved numeric observation. The
absence does not establish that `$RC` cannot represent 7.

Case 20 was not executed. The route stops after a rejected case.

No cause is assigned to nested `Execute`, `Quit`, `FailAt`, or whether the
owned script continued. Those remain unobserved.

| Boundary | Bytes |
| --- | --- |
| Cold baseline | 9556400 |
| Execution reading | 9554648 |
| Final cleanup reading | 9555040 |
| Execution to cleanup | 392 recovered |
| Cold baseline to cleanup | 1360 retained |

The 392-byte recovery and the 1360-byte retention match the magnitude of
previously observed framework-preparation and initialisation differences
(a 392-byte workspace footprint, and Chip 1040 / Fast 320 / total 1360).
This record is the arithmetic correspondence only. It does not assign those
bytes to an owner. The 1360-byte signature was not subtracted. Tolerance
stayed 64. `CLEANUP_FAILED` and authoritative `TAINTED` stay as recorded.

Shell termination, managed WinUAE teardown, descendant termination, endpoint
release and the later pre-contact refusal are accepted. The refusal is
infrastructure `PREREQUISITE_BLOCKED`, functional `NOT_EXECUTED`, because the
disposition is `TAINTED`.

## Evidence-binding limitation

The baseline artefact `art-baseline_observation-0a40f4191d5ceda5` binds run
`afee8dd7-27e0-46a8-8dbf-534acd817ac7`. The baseline path reads
`bound_run_id` from the active registration.

The individual case artefacts and the aggregate capture artefact bind
`objective_id`, `target_id` and `session_id`, and their `binding.run_id` is
empty:

- `art-filesystem-17514d591d77b3ca` (case 0)
- `art-filesystem-de365d1f3442ecdc` (case 7)
- `art-filesystem-413568ad57f033fe` (aggregate capture)
- `art-filesystem-9479871ddfcc513c` (lifecycle workspace marker)

Those observations are retained through `lifecycle_run_id`. The shell
return-code path does not copy the active `bound_run_id` into
`lifecycle_run_id` before retention. This is an evidence-integrity
limitation, separate from the numeric result.

The runner recorded `evidence_completeness: COMPLETE` for run
`afee8dd7-27e0-46a8-8dbf-534acd817ac7`. That status stays in the historical
result. It is not an independent verification that every artefact binding is
complete. The empty run IDs are preserved. They are not filled in after the
fact.

## Evidence preservation

Original artefact bodies, their sidecars, the artefact index, the run
evidence, both refusal results, the registration record, the provisioning
manifest, the managed-session record, the baseline admission and the
diagnostic definition are under
`docs/discovery/fixtures/native-shell-return-code-diagnostic/originals/`.
`evidence-manifest.json` records each file's original SHA-256. The per-target
AmiGent key is not included. Guest read-back bytes of the staged scripts were
not retained; the route recorded `scripts_verified` only. Screen text, the
Shell prompt and the per-poll directory listings were not retained.

The manifest verifies the case 0 capture hex against the recorded capture
digests, and each artefact `.bin` against the digest stored with the run.
Case 7 remains an absent name after enumeration.

### Comparisons

Contemporaneous with the run, inside `live-summary.json`:

- Disposition-record SHA-256 for each named historical machine, before launch
  and after teardown. Those pairs match. `amigaos31-a4000-indep-1` was null
  both times because that disposition file was absent.
- Outside-session refusal `blocked-99c2c180-9e63-4d12-bf17-9ad0b2b04103`.
- Post-taint refusal `blocked-6b9fafee-5571-47a4-8d54-b876a0225e7f`.

Captured before provision, and not previously published in the session
summary: registry-file SHA-256 for the nineteen historical registrations, and
authority-file SHA-256
`d4fa3f88a2c62d2eff4c67940595014360d172f228aea225e36c4df782373577`, in
`originals/contemporaneous/pre-provision-registry-snapshot.json`. Those
registry-file digests are a different comparison from the disposition-record
digests in the summary.

Not captured at teardown, and checked only while preserving this evidence:

- A fresh hash of those same historical registry files. It agrees with the
  pre-provision snapshot.
- A fresh hash of the authority file. It agrees with the pre-provision
  digest. The session summary has no authority-file field.
- A fresh hash of the historical disposition records named in the summary.
  It agrees with `protected_records_after`, including the null
  `amigaos31-a4000-indep-1` entry.

## Still not established

- Parent-Shell `$RC` after `C:Execute` of `Quit 7` was not observed. The
  capture file was absent. Parent-Shell `$RC` after `Quit 20` was not
  attempted, because the sequence stops on a rejected case.
- The unreclaimed 1360 bytes match the magnitude of the historical
  initialisation signature. This run does not identify that allocation, and
  the signature was not removed from the delta.
- The ApolloOS resident `ATEST-FW` Shell remains outside this objective. A
  physical resident-Shell diagnostic needs its own authority. ADR-0016 stays
  contract design only. ADR-0015 is unchanged.
- The one-target budget is spent. `amigaos31-a4000-shell-rc-diag-1` stays
  `TAINTED`. No retry and no replacement target are authorised by this run.

## Preservation

Echo run `0277f5b2` remains `REJECTED`. `amigaos31-a4000-echo-1` remains
`TAINTED`. Formal Sort, FreeArgs and genuine cross-platform acceptance remain
outstanding. Phase 5 remains in progress. Published tags and assets stay as
they are. `PHYSICAL_ECHO_EXECUTION_CONTRACT_IMPLEMENTATION` remains
**BLOCKED**, with the partial implementation preserved unmerged at Pull
Request #66.
