# ADR-0016: Confined Echo Physical Execution Contract

- **Status:** Proposed
- **Decision Basis:** Proposal
- **Date:** 2026-12-13

This record is a proposal for operator ratification. It does not amend
ADR-0011, does not admit a new operation in code, and does not authorise
issuance, admission enablement or physical contact.

## Context

ADR-0011 permits exactly one contracted tool: `amiga_baseline`, `amiga_list`
with `path=RAM:` and `recursive=False`, or defaults-only `amiga_screen_text`.
`SessionAuthorisation` refuses any other `permitted_operation`.
`formal_observation` additionally requires a test-specification digest and
authorises only `amiga_list`. A nonempty digest is not permission to run
`C:Echo ATEST_ORACLE_OK`.

The common Echo workload is
`examples/tests/amiga_dos_echo_oracle_formal.json`. Its canonical digest,
from `test_specification_digest` of the loaded definition, is
`2e4f2f48c37cdf401f8f85446edfb71109fca499c8ac531c2fc1a435ac136669`.
The functional contract is exact normalised stdout `ATEST_ORACLE_OK` and
observed return code zero. Classic `amiga_exec` remains refused.

Disposable live acceptance of that workload is outstanding. Run
`0277f5b2-6da1-4996-8e60-32b85c3db8c5` halted at qualification before Echo
executed, and `amigaos31-a4000-echo-1` remains `TAINTED`. That rejection is
not portability evidence. Offline controlled-transport success is not
physical evidence.

`PhysicalEchoShellAdapter.physical_contact_allowed` returns false for every
non-loopback target. `CONFINED_ECHO_REAL_CONTACT_ENABLED` is false. Adding
the operation name to `PERMITTED_OPERATIONS` does not change that refusal.
`apollo-v4-sa-phys-1` remains contact-disabled.

The registered physical path already has issuance, a durable claim, single-use
provider-launch consumption and sealed `AdmittedExecutionOwnership`. Those
mechanisms match a registered machine, endpoint and TLS identity, and they
refuse fictional, simulated, path-verification and unit-test-nominal records.
The missing piece is a ratified binding for this one workload. A second
approval store is not required.

## Decision

The following is proposed. It is not accepted.

Add one permitted operation, `confined_echo_oracle`, and one operation class,
`confined_echo_execution`. Do not extend `formal_observation`. Do not add a
general EXEC authority. Do not add a parallel approval mechanism.

An eventual non-fictional approval, after ratification and a later
implementation, would have to bind all of the following through the existing
`SessionAuthorisation` contract digest:

| Binding | Proposed value |
| --- | --- |
| Registered machine | The approval's `framework_target_id`, roster, machine selector and endpoint must match the registered physical binding, initially `apollo-v4-sa-phys-1` |
| TLS identity | `tls_certificate_fingerprint` must match the registered peer identity |
| Issuance | `fictional=False`, `simulated_issuance=False`, `path_verification=False`, `unit_test_nominal_only=False`, loaded by `require_issued_approval_for_nonfictional` |
| Objective | The future live objective identifier, proposed as `PHYSICAL_CONFINED_ECHO_ORACLE`. This review does not authorise that objective |
| Workload digest | `test_specification_digest` equal to the canonical digest of `examples/tests/amiga_dos_echo_oracle_formal.json` |
| Operation | `permitted_operation=confined_echo_oracle`, `operation_class=confined_echo_execution` |
| Command | Exactly `C:Echo ATEST_ORACLE_OK` |
| Shell | An existing dedicated Shell whose window title is `ATEST-FW`. The contract does not include `NewShell`, `NewCLI`, `EndShell` or `EndCLI` |
| Staging | Only `RAM:atest-apollo-behav` and its `run`, `stdout` and `rc` children, removed before session closure |
| Lifetime | The existing ADR-0011 provider wall of 120 seconds and operation limit of 60 seconds |
| Ownership | One durable claim, one exclusive in-progress run, and one `mark_provider_launch_consumed` |

The only application command is `C:Echo ATEST_ORACLE_OK`. The existing owned
script may still contain the `IF WARN` / `Echo` lines that write `0` or `10`
into the owned `rc` file. Those lines are capture statements inside that
script, not a second application and not general EXEC. The observed return
code is that captured value. A missing `rc` file is not return code zero.

Necessary supporting observations, and no others, are: a non-recursive
`RAM:` listing, creation and deletion of the owned staging objects,
`C:Execute` of the owned script with Shell current directory `RAM:`, typing
only into the existing `ATEST-FW` Shell, and reading the owned `stdout` and
`rc` files plus the UI tree used to identify that Shell.

Admission is single-use. A second claim for the same authorisation, a second
provider launch, a completed or foreign exclusion, or an approval status other
than `issued` before claim and `claimed` after claim, is refused by the
checks already implemented. Writing a status other than those two values is
the revocation action. It uses the existing approval file. It does not create
another store.

Ratification of this proposal does not set
`CONFINED_ECHO_REAL_CONTACT_ENABLED`, does not set
`physical_admission_enabled`, and does not make
`physical_contact_allowed` return true. Contact stays refused until a later
objective, separately authorised, both implements the contract and is
explicitly allowed to contact the physical target.

## Rationale

`formal_observation` is the list-only class. Extending it would make an Echo
digest look like list permission, which the current refusal is written to
prevent. A new class with one operation is the smaller change that keeps that
refusal intact.

The dedicated `ATEST-FW` Shell is the Shell the physical route already looks
up and is intended to leave resident, because ApolloOS
`NewShell`/`EndShell` does not reclaim the recorded 53,208-byte quantum
(`newshell_endshell_unreclaimed_53208`). This contract accounts for that
residency. It does not open or close a Shell, and it does not apply the
AmigaOS 3.1 ADR-0015 initialisation signature to ApolloOS. Application
reclamation remains the existing 64-byte limit against a baseline that
already includes the resident Shell.

ApolloKnowledgeBase `guides/testing-on-v4-hardware.md` shows `C:Echo` with an
argument writing that argument on a V4. That supports the command form. It
does not show `ATEST_ORACLE_OK` on `apollo-v4-sa-phys-1`, and this proposal
does not contact the target to establish that.

## Consequences

### Positive

- One existing authority path can carry this workload once ratified and
  implemented.
- List-only formal observation, general EXEC, and the fail-closed contact
  flag stay separate.

### Negative and Trade-Offs

- The captured return code is the script's warn-class `0` or `10`, not a
  process exit status read from the operating system.
- Shell identity depends on the UI-tree title `ATEST-FW`. If that observation
  cannot be made, the run has not established readiness.

### Operational Implications

- No physical contact, grant issuance or admission enablement follows from
  proposing or accepting this text alone.
- The disposable Echo qualification is unchanged and is not evidence that
  this physical contract has succeeded.

## Assumptions

- The production AmiGent already used for restricted physical sessions can
  list `RAM:`, read a UI tree, type into an existing Shell, and read and
  delete owned `RAM:` files. Where a required observation is absent, the
  lifecycle records the gap and does not pass.
- The resident `ATEST-FW` Shell is an intended long-lived Shell. This
  contract does not require it to exit.

## Unresolved Matters

- Operator ratification of this proposal.
- A later offline implementation, not started here.
- A later live objective, not authorised here.
- Whether a future interface can report a real process return code and the
  `ATEST-FW` task identity. Until it can, those items stay outstanding and
  the warn-class file plus the window title are the observations the
  contract accepts, labelled as such.

## Related Documents

- [ADR-0011](0011-initial-supervised-physical-operating-model.md)
- [ADR-0012](0012-objective-level-operator-authorisation.md)
- [ADR-0015](0015-execution-environment-initialisation-and-qualification.md) — AmigaOS 3.1 disposable qualification only; not applied to ApolloOS by this proposal
- [`../discovery/physical-echo-execution-contract-review.md`](../discovery/physical-echo-execution-contract-review.md)
- [`../discovery/portable-compatibility-echo-execution-contract-proposal.md`](../discovery/portable-compatibility-echo-execution-contract-proposal.md)
