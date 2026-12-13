# Common disposable Echo numeric capture

> **Status:** prospective offline correction. The resident disposable Echo
> script below has not been executed on a target. It is not live validation,
> not application acceptance, and not a change to ADR-0015 or ADR-0016.

## What changed

The common disposable workload `Echo ATEST_ORACLE_OK` now stages this
script at the existing paths `RAM:atest-apollo-behav/run`,
`RAM:atest-apollo-behav/stdout` and `RAM:atest-apollo-behav/rc`:

```
Echo ATEST_ORACLE_OK >RAM:atest-apollo-behav/stdout
Echo >RAM:atest-apollo-behav/rc $RC
```

The second line records `$RC` of the preceding resident Echo. It is not the
status of `C:Execute` and it is not the status of the capture command. The
staged bytes are read back with `get_bytes` before Execute. A mismatch
stops the route. Stdout and the return code are each retrieved once with
`get_bytes`. The normalised text and the parsed number come from those same
bytes, and those bytes are the retained evidence. A failed byte retrieval
does not borrow `read_text` output, and it does not satisfy the numeric
assertion. A partial retrieval is retained without inventing the missing side.

The shared `IF WARN` script remains the script for Avail, Sort, Copy,
qualification and the historical physical and path-qualified routes. Those
routes still write a classified `0` or `10`. This correction does not
reinterpret any historical return-code evidence or acceptance verdict.

## Oracle

The application oracle still requires exact normalised stdout
`ATEST_ORACLE_OK` and an actual numeric return code of zero. The original
stdout and return-code bytes are retained. Parsing requires one digit line
and a single trailing newline. Missing, empty, literal `$RC`, malformed and
ambiguous captures are refused. A non-zero value, including decimal 7, stays
that value and fails the zero-return-code oracle. It is not converted to a
severity band.

The retained artefact records the mechanism `resident_echo_dollar_rc`, the
parse reason, and the staged and read-back script bytes. Its binding must
match the active run, session, registered machine, objective and the execute
stage. The independent evaluator refuses a capture that disagrees with the
persisted execution result.

## Evidence this form relies on

Case 0 of the rejected three-case diagnostic established the in-script form
`Echo >[owned rc path] $RC` for resident Echo on this Commodore AmigaOS 3.1
disposable, with a captured numeric zero. The later interactive session
established numeric preservation for a separate command pair only:

```
C:Execute RAM:atest-shell-rc/quit7.script
Echo >RAM:atest-shell-rc/case7.rc $RC
```

That session retrieved `7` plus a newline. Independent review accepted that
observation. It does not establish an arbitrary numeric value, nested
Execute behaviour, or ApolloOS. The new production Echo route has not itself
been run live.

## Live authority retired

`NATIVE_SHELL_RETURN_CODE_CAPTURE_DIAGNOSTIC` and
`NATIVE_SHELL_INTERACTIVE_RETURN_CODE_DIAGNOSTIC` are both exhausted. Future
provisioning no longer activates a grant for either objective, and the live
channel is closed. A live attempt without a controlled transport is refused
before contact. Historical registrations, dispositions and artefact bindings
were not rewritten. Controlled offline regression remains available.

No further return-code diagnostic target is authorised.

## ADR-0016

The AmigaOS 3.1 case 0 in-script form and the separate-command decimal 7
observation are relevant feasibility information only. They do not establish
the resident ApolloOS ATEST-FW route. Pull Request #66 stays preserved and
unmerged. Authority, runtime deadline, ownership, transport identity and
production observation requirements remain outstanding. Physical contact is
not authorised.

## Remaining live-validation prerequisites

`COMMON_ECHO_DISPOSABLE_LIVE_VALIDATION` stays `REJECTED`.
`amigaos31-a4000-echo-1` stays `TAINTED`. Run `0277f5b2` stays rejected:
qualification did not seal an application-ready baseline, `Q2C5_after` is
absent, the profile is `REJECT`, and application Echo was not executed.

A later live validation of this script would need all of the following, and
none of them is authorised by this change:

- a fresh registered disposable, not one of the three `TAINTED` targets
- qualified-environment admission under the existing ADR-0015 boundaries
- the unchanged 64-byte reclamation tolerance and mandatory Stage 8
  verification
- a new explicit operator authorisation for that live objective

After this offline correction the programme returns to formal Sort
acceptance. The Shell capture investigation is closed.
