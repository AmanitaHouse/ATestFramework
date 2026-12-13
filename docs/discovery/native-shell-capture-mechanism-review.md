# Native Shell capture mechanism — offline review

> **Status:** offline review of the closed `REJECTED` diagnostic. No emulator,
> no target contact, and no new registration. Further execution needs a
> separate authorisation. ADR-0015, ADR-0016 and the 64-byte tolerance are
> unchanged.

The live result is recorded in
[`native-shell-return-code-capture-diagnostic.md`](native-shell-return-code-capture-diagnostic.md).
Run `afee8dd7-27e0-46a8-8dbf-534acd817ac7` on
`amigaos31-a4000-shell-rc-diag-1` stays `REJECTED`. The target stays
`TAINTED`. This review does not repair that evidence.

## What the missing case 7 file shows

The interactive command that was typed was
`C:Execute RAM:atest-shell-rc/case7.script`. The owned script, as retained
from the execution revision, is:

```
FailAt 21
C:Execute RAM:atest-shell-rc/quit7.script
Echo >RAM:atest-shell-rc/case7.rc $RC
```

`quit7.script` is `Quit 7`.

After that command, a directory listing of `RAM:atest-shell-rc` completed.
`case7.rc` was not among the names. The route calls `get_bytes` only when the
name is listed, so `get_bytes` was not called. The retained record is
`present: false`, `hex: null`, parsed value null, reason
`capture file missing`. The labels `retrieved_case_7` and
`shell_route.get_bytes` are in that original record. They are not a numeric
retrieval.

Case 0, earlier in the same Shell, did produce both files. Resident `Echo`
wrote `ATEST_SHELL_RC_0` plus a newline, and the following `Echo` of `$RC`
wrote `0` plus a newline. That shows the capture form can create a file after
an Echo. It does not show what `Execute` of `Quit` leaves in `$RC`.

Case 20 was not typed.

## What was not recorded

The live route did not retain:

- the Shell screen text or the prompt line after case 7
- the directory listing from each poll, only the final RAM names after cleanup
- the guest read-back of the staged scripts (`scripts_verified` is a step name)
- a task listing while case 7 was in progress
- any indication of whether the `Echo` line inside `case7.script` ran

The Shell was later quiescent enough for screen-health verification and a
confirmed `EndShell`. That establishes termination of the session-created
Shell. It does not establish why `case7.rc` was absent.

## Semantics already consulted

The command notes in the diagnostic record come from the AmigaDOS command
reference. They are not a Commodore 3.1 execution of this script.

- `Quit` exits a script with the given return code. The reference does not
  say that this code becomes the parent Shell's `$RC`.
- A return code greater than or equal to the fail limit ends a non-interactive
  sequence. The initial limit is 10. `FailAt` resets to 10 when the sequence
  exits, and `FailAt 21` inside the owned script does not change the
  interactive Shell's persistent fail level.
- Return code 7 is below that initial limit. The consulted fail-limit rule
  therefore does not, by itself, predict that 7 ends a sequence. This is not
  an explanation of the missing file. No cause is assigned to nested
  `Execute`, `Quit`, `FailAt`, or script continuation.

## Separate-command alternative

The historical ApolloOS coverage route typed this after the harness command,
as its own interactive line:

```
Echo >RAM:atest-apollo-cov/shell.rc $RC
```

That record stores the integer 0 and does not store the raw bytes. It does
not establish 7 or 20.

The candidate for a later diagnostic, not run here, is two interactive
commands and nothing between them:

```
C:Execute RAM:atest-shell-rc/quit7.script
Echo >RAM:atest-shell-rc/case7.rc $RC
```

`Quit 7` stays inside the owned script. The `Echo` is typed only after that
`C:Execute` is observed complete.

Compared with the rejected route, the `Echo` is no longer a line of the script
that contains `Execute` of `Quit`. The nested route can miss the file if that
script ends before its last line. The separate command asks a different
question: what the interactive Shell expands `$RC` to after `C:Execute` of
the Quit script has returned. Case 0 already showed that this `Echo` form can
write a file. The alternative does not assume that removing the nesting makes
`Execute` propagate `Quit`'s code.

Three results would be distinct: a file containing 7, a file containing some
other integer, or an absent file. An unexpected integer would be kept as that
integer. An absent file would mean this separate `Echo` did not create
`case7.rc`, which is a different observation from the nested script's missing
line.

Return code 20 meets the consulted condition for ending a non-interactive
sequence under the initial fail limit of 10. This review does not add
`FailAt` to the interactive Shell and does not include 20 in the candidate.
A later objective would have to state that handling itself.

A native helper is not proposed. The question can be asked with `C:Execute`
and resident `Echo`, which case 0 already exercised for a preceding Echo.

## Prospective evidence binding

Case and aggregate artefacts from the live run keep an empty
`binding.run_id`. The baseline artefact used `bound_run_id`. Those empty
values are not filled in.

Future shell return-code artefacts, including the prepare acquisition marker
for this diagnostic, are retained only when `bound_run_id` is present and the
active run, session, registered machine and objective are the same identity.
A missing or different identity raises before the artefact is stored. The
controlled-route regression reads the persisted capture bodies and checks
that run id. An absent case 7 file remains `present: false` with no hex. A
mismatched objective is not stored as an unbound capture.

## Recommendation

One further live measurement is justified, and only in this form: a
separately authorised disposable session that types
`C:Execute` of an owned `Quit 7` script and then, after that command is
observed complete, `Echo` of `$RC` into an owned file, with no command
between them. That session is not authorised by this review. Code 20, a
helper, another simulated architecture, and any use of the tainted targets
are not part of it.

Until that authorisation exists, parent-Shell `$RC` after `Quit` stays
unresolved. The programme returns to the remaining Phase 5 priorities.
Formal Sort and FreeArgs stay deferred. Physical Echo stays blocked at the
preserved Pull Request #66 revision. Both tainted targets stay tainted.

## Subsequent authorisation

After this review, the operator authorised exactly one later objective,
`NATIVE_SHELL_INTERACTIVE_RETURN_CODE_DIAGNOSTIC`, on one fresh machine,
`amigaos31-a4000-shell-rc-interactive-1`. The admitted guest commands are
only `C:Execute RAM:atest-shell-rc/quit7.script` and
`Echo >RAM:atest-shell-rc/case7.rc $RC`. The exhausted three-case objective
cannot be provisioned for another live attempt. The live session is recorded
in
[`native-shell-interactive-return-code-diagnostic.md`](native-shell-interactive-return-code-diagnostic.md).
It observed the bytes of decimal 7 for this pair only. The target is
`TAINTED` because reclamation exceeded the 64-byte tolerance. That
observation is not an arbitrary return code and not ApolloOS behaviour.
