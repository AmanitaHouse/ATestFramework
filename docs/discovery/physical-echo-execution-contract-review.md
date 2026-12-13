# `PHYSICAL_ECHO_EXECUTION_CONTRACT_REVIEW`

> **Status:** Proposal returned for independent review and operator
> ratification. Not ratified. Not implemented. Physical contact remains
> refused, including if `confined_echo_oracle` is later added to
> `PERMITTED_OPERATIONS`.
>
> Proposed decision: [`../adr/0016-confined-echo-physical-execution-contract.md`](../adr/0016-confined-echo-physical-execution-contract.md).

## 1. What this review is

This completes the short proposal in
[`portable-compatibility-echo-execution-contract-proposal.md`](portable-compatibility-echo-execution-contract-proposal.md).
It is a contract-design and governance review. It does not issue an approval,
enable admission, or contact `apollo-v4-sa-phys-1`.

Disposable common Echo production integration is established offline. Its live
acceptance is outstanding. Run `0277f5b2` is `REJECTED` and is not portability
evidence. This review does not propose repeating that qualification.

## 2. Mapping onto the existing authority path

| Requirement | Existing mechanism | Extension proposed |
| --- | --- | --- |
| Registered machine and endpoint | `SessionAuthorisation.assert_matches_binding` against `PhysicalTargetBinding` (`framework_target_id`, roster, machine selector, `network_endpoint`) | Bind `confined_echo_oracle` on that same binding. No new registration store |
| TLS identity | `tls_certificate_fingerprint` matched to `tls_peer_identity` | Unchanged match |
| Genuine operator approval | `require_issued_approval_for_nonfictional` refuses fictional, `simulated_issuance`, `path_verification` and `unit_test_nominal_only` records | Same function. The approval's contract digest must include the new operation and class |
| Objective and workload digest | `test_specification_digest` is already part of the contract digest, the issued-approval match, the durable claim and `AdmittedExecutionOwnership` | Bind the canonical digest of `examples/tests/amiga_dos_echo_oracle_formal.json`, currently `2e4f2f48c37cdf401f8f85446edfb71109fca499c8ac531c2fc1a435ac136669` |
| Exact command | `require_admitted_oracle_command` already admits only `C:Echo ATEST_ORACLE_OK` for the non-disposable oracle | Put that command in `permitted_arguments`. Do not admit resident `Echo`, `C:Avail`, Sort or Copy on this operation |
| Managed-session lifetime | ADR-0011 provider wall 120 seconds, operation limit 60 seconds, enforced by `SessionAuthorisation` maxima | Reuse those maxima. Do not add a longer Echo budget |
| Durable claim and exclusive ownership | `claim_authorisation_durably`, exclusion `in_progress` for one run, `seal_admitted_execution_ownership` | Unchanged. A forged or duck-typed ownership object stays refused |
| Single-use admission | Claim file created with `O_EXCL`; `mark_provider_launch_consumed` refuses a second launch | Unchanged |
| Revocation | `load_issued_approval` refuses a status other than `issued` or `claimed` | Revoke by writing another status on the existing approval file before it is claimed. No new store |
| Contact gate | `physical_contact_allowed` is false for non-loopback Echo. `CONFINED_ECHO_REAL_CONTACT_ENABLED` is false. `physical_admission_enabled` on `apollo-v4-sa-phys-1` is false | All three stay false in the implementation that follows ratification. Contact needs a further explicit authorisation |

`formal_observation` stays list-only. ADR-0012 still authorises objectives,
not individual routine steps. This review is the objective
`PHYSICAL_ECHO_EXECUTION_CONTRACT_REVIEW`. It is not
`PHYSICAL_CONFINED_ECHO_ORACLE`, which is only the name proposed for a future
live objective.

## 3. Permitted operation

| Field | Value |
| --- | --- |
| `permitted_operation` | `confined_echo_oracle` |
| `operation_class` | `confined_echo_execution` |
| Application command | `C:Echo ATEST_ORACLE_OK` |
| Workload | `formal.amiga_dos_echo_oracle` in `examples/tests/amiga_dos_echo_oracle_formal.json` |
| Functional result | Normalised stdout exactly `ATEST_ORACLE_OK`, and the captured return code `0` |
| Shell | Existing window titled `ATEST-FW` only |
| Owned staging | `RAM:atest-apollo-behav`, `run`, `stdout`, `rc` |
| Script | The existing oracle script: the application command redirected to the owned stdout file, then `IF WARN` / `Echo` writing `10` or `0` to the owned rc file |
| Invoke | `C:Execute` of that owned script, Shell current directory `RAM:` |

`C:Echo` with an argument is the form ApolloKnowledgeBase
`guides/testing-on-v4-hardware.md` already uses on a V4 (`C:Echo up` prints
`up`). That is source-guide evidence for the command form. This repository has
no retained observation of `C:Echo ATEST_ORACLE_OK` completing on
`apollo-v4-sa-phys-1`. The rejected disposable run did not execute Echo. Disk
absence of `C:Echo` on the disposable host directory is not an ApolloOS
observation. Availability on the physical target is not established here.

## 4. Admission and revocation

Admission requires every row in the mapping table to match, plus:

- one in-progress exclusive exclusion for that run and target;
- the provider launch not yet consumed;
- the dedicated `ATEST-FW` window present, and no other Shell or CLI window
  making ownership ambiguous;
- owned staging absent before the command.

Revocation and refusal, all on the existing records:

- approval status other than `issued` (before claim) or `claimed` (after);
- claim file already present;
- provider launch already consumed;
- exclusion or run marker not `in_progress`, or held by another run;
- any mismatch of target, endpoint, TLS fingerprint, digest, command or class.

## 5. Production lifecycle evidence

The eventual live lifecycle, which this review does not run, has to record
observations. An assertion without the observation is not success.

| Step | What must be established | Existing interface | If the interface does not provide it |
| --- | --- | --- | --- |
| Shell identity and readiness | One window titled `ATEST-FW`, no other Shell or CLI window, Shell current directory not the staging drawer | UI tree lookup already used by `_find_framework_shell` | Readiness is outstanding. Do not create a Shell |
| Resource baseline | Chip, Fast and total free memory, with the resident Shell included | The sysinfo measurement the physical adapter already calls | The baseline is outstanding. Do not subtract an assumed Shell cost and do not apply the AmigaOS 3.1 signature Chip 1040 / Fast 320 / total 1360 |
| Command completion | Owned stdout file exists after `C:Execute` returns the Shell to a prompt | Owned-file read on the confined route | Completion is outstanding. Text of the typed command on screen is not completion |
| Stdout and return code | Normalised stdout `ATEST_ORACLE_OK`. Return code is the owned rc file | Those two files. The rc file is the warn-class capture `0` or `10`, not a process exit status | A missing file is a failure. Do not invent `0` |
| Shell quiescence | The same `ATEST-FW` window is still present and idle | UI tree after the command | Do not require the resident Shell to exit. Process-level proof needs `tasks()`, which the recorded NewShell investigation did not have on the physical path. Absence of that proof is named, not treated as quiescence failure of a Shell that is meant to stay |
| Owned staging absence | `RAM:atest-apollo-behav` gone | Non-recursive `RAM:` list | Cleanup is outstanding |
| Target health | The same sysinfo read still returns | That read | Health is outstanding. Do not substitute a host-side assumption |
| Final resources | The same memory fields after quiescence and staging absence | The same sysinfo read | Comparison is outstanding |
| Session closure | Provider process ended, launch consumed, exclusion released, resident Shell still present | Managed provider teardown and the claim's consumed marker | A closed provider with the Shell left resident is the intended disposition |

Application reclamation is the existing 64-byte limit on the change from the
residency-inclusive baseline to the final reading. The ApolloOS NewShell
defect `newshell_endshell_unreclaimed_53208` stays recorded. This contract
does not exercise `NewShell` or `EndShell`, so it neither confirms nor clears
that defect.

## 6. Negative regression cases the later implementation must keep

These are specified now and not added as tests in this review.

- Non-loopback Echo contact stays false when `confined_echo_oracle` is present
  in `PERMITTED_OPERATIONS` and `CONFINED_ECHO_REAL_CONTACT_ENABLED` is false.
- Fictional, simulated, path-verification and unit-test-nominal approvals are
  refused for this operation.
- `formal_observation` plus the Echo digest is still not Echo permission.
- A command other than `C:Echo ATEST_ORACLE_OK`, including resident `Echo`,
  `NewShell`, `EndShell`, `C:Avail`, Sort and Copy, is refused.
- A different workload digest, target, endpoint or TLS fingerprint is refused.
- A second claim and a second provider launch are refused.
- An approval status other than `issued` or `claimed` is refused.
- An absent or ambiguous `ATEST-FW` Shell refuses the route and does not open
  a replacement.
- The route does not issue `NewShell` or `EndShell`.
- An ApolloOS memory reading is not accepted by comparing it with the
  AmigaOS 3.1 initialisation signature.
- A final reading more than 64 bytes from the residency-inclusive baseline
  fails the application reclamation check.
- A missing stdout or rc file is not reported as the oracle result.
- Screen text that merely contains `ATEST_ORACLE_OK` inside the typed command
  is not stdout.

## 7. Subsequent offline implementation plan

Not started. Requires ratification of ADR-0016 and a further implementation
authorisation. Still no physical contact.

1. Add `confined_echo_oracle` and `confined_echo_execution` to
   `SessionAuthorisation`, with an exact argument canonicaliser for the
   command, shell title, staging paths and the prohibition on opening or
   closing a Shell.
2. Require the Echo workload digest on that class only. Leave
   `formal_observation` bound to `amiga_list`.
3. Thread the same digest through the existing issued-approval, claim and
   ownership checks. Add revocation coverage for a non-usable approval status.
4. Keep `CONFINED_ECHO_REAL_CONTACT_ENABLED` false and keep
   `physical_contact_allowed` false for non-loopback Echo.
5. Add the negative cases in section 6. Do not add a live or emulator test.
6. Define the evidence record for section 5 as a schema that fails closed when
   a required observation is missing. Do not collect it from the physical
   target in that implementation.

## 8. Prerequisites before any live validation

All of the following remain unmet.

- Operator ratification of ADR-0016.
- The offline implementation above, reviewed and merged under its own
  authorisation.
- A separate ADR-0012 authorisation of `PHYSICAL_CONFINED_ECHO_ORACLE`,
  including physical contact and a one-session budget.
- Explicit admission enablement. `physical_admission_enabled: false` and a
  CLEAN disposition are not that enablement.
- A real issued approval for that objective. This review does not issue one.
- A dedicated `ATEST-FW` Shell already resident. This contract will not create
  one.
- Confirmation, at that later time, of which section 5 observations the
  production interface can actually return. Gaps stay outstanding.

## 9. Decisions that need ratification, and decisions that do not

**Requires operator ratification of ADR-0016:**

- the new operation and the new class;
- keeping `formal_observation` list-only;
- the exact command, script, staging scope and workload digest;
- treating the warn-class rc file as the observed return code;
- leaving the resident Shell in place and excluding `NewShell` / `EndShell`;
- the 64-byte application limit and the refusal to apply the AmigaOS 3.1
  signature to ApolloOS;
- revocation by the existing approval status, with no new store;
- ratification itself not enabling contact.

**Ordinary implementation choices after that ratification:**

- which module holds the argument canonicaliser;
- evidence file names;
- how the tests are grouped;
- calling the existing `_find_framework_shell` helper rather than a new finder.

## 10. Disposable qualification

No further identical disposable Echo qualification is proposed. Another run of
the same plan would meet the same initialisation rule: Fast retention 232
against the signature 320 is 88 bytes, outside the 64-byte tolerance. The
retained timeline already shows that arithmetic, zero framework-resource
counts, and no allocation owner. A repeat would not identify the owner and
would not justify accepting the discrepancy.

The accepted Avail, Sort, Copy and ApolloExplorer qualifications show 24-byte
variations inside the current tolerance. They support `PROFILE_UNCHANGED`.
They are not a reason to rerun Echo.

## 11. What this review does not change

Published tags and assets, the host admission anchor, historical evidence,
registrations, dispositions, the Echo `TAINTED` target, the ADR-0015 profile,
the 64-byte tolerance, the five-cycle rule, formal Sort, FreeArgs, and
upstream ApolloExplorer PR #15. Phase 5 remains in progress. No emulator is
launched and no WinUAE process is started.
