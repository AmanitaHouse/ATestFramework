# Proposal — confined Echo physical execution contract

Status: **ratified as contract design** in
[`../adr/0016-confined-echo-physical-execution-contract.md`](../adr/0016-confined-echo-physical-execution-contract.md),
with the clarifications in
[`physical-echo-execution-contract-review.md`](physical-echo-execution-contract-review.md).
Ratification does not authorise issuance, admission enablement or live contact,
and it does not establish that the production observations are available.
Adding `confined_echo_oracle` to `PERMITTED_OPERATIONS` still does not enable
contact. The WARN-class capture is not the exact return code.

## Why this is required

`physical_authorisation.PERMITTED_OPERATIONS` currently admits only:

- `amiga_baseline`
- `amiga_list`
- `amiga_screen_text`

Phase 3 `formal_observation` binds a digest-sealed test specification to
**`amiga_list`**, not confined Echo Shell-route execution. A nonempty
`test_specification_digest` is therefore **not** permission for
`C:Echo ATEST_ORACLE_OK`.

`SessionAuthorisation` refuses any other `permitted_operation` at construction.
Genuine `require_issued_approval_for_nonfictional` / durable claim /
`AdmittedExecutionOwnership` machinery cannot bind confined Echo until this
contract is separately ratified.

## Narrow extension (indicative)

| Field | Proposed value |
| --- | --- |
| `permitted_operation` | `confined_echo_oracle` |
| `operation_class` | new class **or** carefully extended autonomous class distinct from list-only `formal_observation` |
| Command | absolute `C:Echo ATEST_ORACLE_OK` only |
| Test specification | digest of `examples/tests/amiga_dos_echo_oracle_formal.json` |
| Shell | dedicated **ATEST-FW** only — no `NewShell` / `EndShell` |
| Contact mode | `physical` with `fictional=False`, `simulated_issuance=False`, `path_verification=False`, `unit_test_nominal_only=False` |

Reuse existing issuance validation, complete contract validation, durable claim,
single-use provider-launch consumption and admitted execution ownership. Do
**not** introduce a parallel approval system.

## Out of scope

- Expanding to general EXEC, Copy, Sort, or unrestricted Shell
- Treating offline controlled transports or simulated issuance as real contact
- Issuing real approval or enabling physical admission under
  `PORTABLE_COMPATIBILITY_READINESS`
