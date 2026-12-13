# Resident Shell `$RC` capture — feasibility

> **Status:** Investigation for the confined Echo contract. The candidate
> script is bound. Exact return-code capture on the resident `ATEST-FW`
> Shell remains **BLOCKED**. No prompt was changed. No target was contacted.

## What the manuals say

The AmigaOS documentation wiki's scripts chapter says the Shell maintains
local variables `PROCESS`, `RC` and `RESULT2`. It says `RC` holds the return
code of the last command. The standard condition flags are 0, 5, 10 and 20,
and the same chapter says other values may be returned by applications, with
those four numbers acting as the lower limits of no-error, warn, error and
failure. `IF WARN` tests a range. It does not store the command's code.

The same chapter says a `$` name is replaced by the variable's value and the
line is then executed. On that account, `Echo >file $RC` writes the previous
command's code, and Echo's own completion updates `RC` afterwards.

That wiki page is not an ApolloOS document and it is not a Commodore 3.1
execution record. The separate environment-variables page on the same wiki
includes later Shell variables (`_ShellVersion` and others). Those later
variables are not evidence for AmigaOS 3.1 or ApolloOS.

Apollo's command reference for `APeek` labels its results `Return Codes ($RC)`
and lists 0 (OK), 10 (ERROR) and 20 (FAIL) for that command. That shows the
Apollo command reference uses `$RC` for those numeric codes. It does not
describe expansion timing, aliases, resident commands, or a code outside
that set.

`RESULT2` is the secondary error number used by `WHY`. It is not the primary
return code. `PROCESS` is the CLI number. Shell prompt substitutions `%N`,
`%S` and `%R` are documented ways to display the process number, current
directory and return code. This objective does not change the physical Shell
prompt, so those substitutions are not an observation method here.

## What this repository has already recorded

`native_coverage_shell_route.py` issues `Echo >{staging}/shell.rc $RC` after
a harness on a Shell opened with `C:NewShell`. The retained ApolloOS coverage
fixture records `shell_rc` 0 agreeing with `process_rc` 0
(`docs/discovery/fixtures/phase3-apolloos-native-coverage/physical_closeout_summary.json`).
That is evidence that, on that NewShell route, `$RC` expanded to the decimal
integer 0 after a successful harness.

The confined contract forbids `NewShell`. The recorded route is not the
resident `ATEST-FW` Shell, and the recorded value is the success code. A
success code of 0 does not show whether a non-standard code such as 7 is
preserved or collapsed into a condition flag. The historical disposable Echo
script still uses `IF WARN` and is unchanged.

## Conclusion

`$RC` expansion is a documented Shell mechanism, and ApolloOS has expanded it
to `0` on a NewShell coverage route. That is enough to bind a candidate
script and a parser. It is not enough to record a command return code for
`C:Echo ATEST_ORACLE_OK` on the resident Shell.

The bound script is exactly:

```
C:Echo ATEST_ORACLE_OK >RAM:atest-apollo-behav/stdout
Echo >RAM:atest-apollo-behav/rc $RC
```

The parser rejects empty text, a literal `$RC`, and a malformed decimal.
It can interpret a single decimal integer, including 0 and 7. The production
observation stays **BLOCKED**, and the integer is not stored as `last_rc`.
An unsupported or missing value is therefore distinguishable from an
established zero. No native helper is added.

Commodore AmigaOS 3.1 support for this script was not executed from local OS
material in this investigation. It remains part of the validation plan.

## Discriminating validation plan

Do not run this plan under the current objective. It needs its own
authorisation, and it must not change the Shell prompt or any other
persistent configuration.

1. On a disposable AmigaOS 3.1 Shell, and separately on the resident ApolloOS
   `ATEST-FW` Shell, execute the bound script after creating the staging
   drawer from `RAM:` without entering it.
2. The stdout file must be `ATEST_ORACLE_OK`. The rc file must be the single
   integer `0`. Empty text or the literal `$RC` fails the capture.
3. Repeat with a built-in non-zero code that does not need a new helper:
   `FailAt 21`, then a command that returns 20, then `Echo >rc $RC`. The file
   must contain `20`. A file containing `0` means the capture command's own
   success was recorded. A file containing `5` or `10` means the code was
   classified.
4. Repeat with `Execute` of a one-line `Quit 7`, then the same capture line.
   The file must contain `7` if `RC` keeps an application code. `Quit` is a
   script command already documented in the scripts chapter.
5. Record whether the capture line resolved to resident `Echo` or `C:Echo`,
   without changing aliases or the resident list. One extra run may spell
   the capture command `C:Echo` so an alias cannot be the only result.
6. `PROCESS` and the existing prompt text may be recorded if they are already
   visible. They are not required, and the prompt must not be edited.

Until that plan has a retained result, live readiness stays **BLOCKED**.
A numeric reading on its own would still leave Shell identity, staging
observations, failure-requester absence and the residency-inclusive memory
comparison outstanding.
