# `PHYSICAL_ECHO_EXECUTION_CONTRACT_IMPLEMENTATION` — blocked closeout

> **Status:** **BLOCKED.** Partial implementation preserved, not merged.
> ADR-0016 remains ratified contract design. This closeout adopts no
> executable authority change. Physical Echo contact and usable real approval
> issuance remain refused.

## Preserved implementation

Pull Request #66 is closed unmerged.

| Item | Identity |
| --- | --- |
| Branch | `feature/physical-echo-execution-contract-implementation` |
| Reviewed head | `0a66fa6ce7b80b66417543c27afab508ac7e3593` |
| Reviewed tree | `00c7e44c447ddc72f37b165ef1ea4a0d07dbee24` |
| Host CI | push `49070495747`, pull_request `49070499948`, eight jobs success |
| Earlier head on the same branch | `70895c2fb771a0752f55ac35e334450d8d42b85e`, CI push `49068060917`, pull_request `49068090295` |

The branch is retained at the reviewed head. It is not production adoption.
The shared physical-authorisation changes on that branch are not ready to
merge. In particular, `issue_real_session_approval` has no explicit
unconditional prohibition for real confined Echo issuance; operation and
class association is not yet enforced in both directions across every
operation class; and authoritative approval revalidation, runner-bound
ownership, provider-launch state, a monotonic deadline and transport-derived
TLS identity remain outstanding on that branch.

## Ratified policy, separate from the branch

ADR-0016 remains the ratified contract. It requires exact normalised stdout
`ATEST_ORACLE_OK` and the actual command return code zero. The `IF WARN`
severity band is not that return code. Ratification does not enable contact,
issuance or admission, and it does not establish that the production
observations exist.

The branch's code is an incomplete attempt to implement that policy. Closing
the Pull Request does not weaken the decision and does not make the branch's
checks into adopted authority.

## `$RC` investigation

Sources, with the limits of each:

- The AmigaOS documentation wiki's scripts chapter says the Shell maintains
  `PROCESS`, `RC` and `RESULT2`, that `RC` is the last command's return code,
  and that `$` replacement happens before the line is executed. It lists
  condition flags 0, 5, 10 and 20 as range thresholds and says applications
  may return other values. `IF WARN` tests a range. That page is not an
  ApolloOS document and not a Commodore 3.1 execution record. A later
  environment-variables page on the same wiki includes Shell variables that
  are not evidence for either of those systems.
- Apollo's `APeek` command reference labels results `Return Codes ($RC)` and
  lists 0, 10 and 20 for that command. It does not describe expansion timing
  or a code outside that set.
- `RESULT2` is the secondary error number. `PROCESS` is the CLI number.
  Prompt substitutions `%N`, `%S` and `%R` were not used. No physical prompt
  was changed.
- Retained ApolloOS native coverage issued `Echo >{staging}/shell.rc $RC`
  after a harness on a Shell opened with `C:NewShell`, and the fixture
  `docs/discovery/fixtures/phase3-apolloos-native-coverage/physical_closeout_summary.json`
  records `process_rc` 0, `shell_rc` 0 and `suite_rc` 0. That shows expansion
  to the integer 0 on that NewShell route after a successful harness. It does
  not show preservation of an arbitrary numeric code, and it is not the
  resident `ATEST-FW` Shell. The confined contract forbids `NewShell`.

The candidate capture script preserved with the investigation is:

```
C:Echo ATEST_ORACLE_OK >RAM:atest-apollo-behav/stdout
Echo >RAM:atest-apollo-behav/rc $RC
```

The preserved branch parses an rc file strictly: empty text, a literal `$RC`
and a malformed decimal are not zero. A well-formed integer, including 0, is
still recorded there as **BLOCKED** rather than as `last_rc`, because
resident-Shell expansion is not established. Those parser rules are on the
preserved branch only. They are not in this closeout's tree.

The discriminating proposal, not executed by this closeout, is: a success
capture of 0; a controlled failure whose file must contain 20 rather than 0,
5 or 10; and `Execute` of a one-line `Quit 7`, whose file must contain 7 if
`RC` keeps that code. `Quit` is not to be typed into the interactive Shell.
`FailAt`, if used, stays inside the owned script. The physical prompt stays
unchanged. Commodore 3.1 behaviour of this script was not executed here.
The rejected disposable Echo run observed no disk-resident `C:Echo` in that
clean environment; that observation is not a licence to install a substitute.

## What remains refused

No emulator was launched for this closeout. `amigaos31-a4000-echo-1` remains
`TAINTED`. Run `0277f5b2` remains `REJECTED`. ADR-0015 is unchanged. Formal
Sort, FreeArgs and genuine cross-platform acceptance remain outstanding.
Phase 5 remains in progress.

A later native return-code diagnostic is a separate objective. It is not
authorised by ADR-0016 and it is not authorised by preserving Pull Request #66.
