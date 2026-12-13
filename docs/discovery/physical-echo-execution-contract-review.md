# `PHYSICAL_ECHO_EXECUTION_CONTRACT_REVIEW`

> **Status:** **Ratified** as contract design on 2026-12-13 after the
> clarifications below. Not implemented. Ratification does not establish that
> the required production observations are available. Physical contact remains
> refused, including if `confined_echo_oracle` is later added to
> `PERMITTED_OPERATIONS`.
>
> Decision: [`../adr/0016-confined-echo-physical-execution-contract.md`](../adr/0016-confined-echo-physical-execution-contract.md).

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
| TLS identity | `tls_certificate_fingerprint` matched to `tls_peer_identity` | The same match, checked on the admitted transport at each contact, not only at construction |
| Genuine operator approval | `require_issued_approval_for_nonfictional` refuses fictional, `simulated_issuance`, `path_verification` and `unit_test_nominal_only` records | Same function. The approval's contract digest must include the new operation and class |
| Objective and both definition digests | `test_specification_digest` is already part of the contract digest. `objective_id` is not | Add `objective_id` to the digest and propagate it through issuance, claim and ownership. Bind the functional digest `2e4f2f48c37cdf401f8f85446edfb71109fca499c8ac531c2fc1a435ac136669` and a separate production-lifecycle digest. A caller-supplied objective label is not authority |
| Exact command | `require_admitted_oracle_command` already admits only `C:Echo ATEST_ORACLE_OK` for the non-disposable oracle | Put that command in `permitted_arguments`. Do not admit resident `Echo`, `C:Avail`, Sort or Copy on this operation |
| Managed-session lifetime | ADR-0011 provider wall 120 seconds, operation limit 60 seconds, enforced by `SessionAuthorisation` maxima | Reuse those maxima. Do not add a longer Echo budget |
| Durable claim and exclusive ownership | `claim_authorisation_durably`, exclusion `in_progress` for one run, `seal_admitted_execution_ownership` | Unchanged. A forged or duck-typed ownership object stays refused |
| Single-use admission | Claim file created with `O_EXCL`; `mark_provider_launch_consumed` refuses a second launch | Unchanged |
| Revocation | `load_issued_approval` refuses a status other than `issued` or `claimed` | Same approval file. Before claim, only `issued` admits. During execution, revoked, expired, completed, foreign or otherwise inadmissible authority cannot start another transmission. No new store |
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
| Functional result | Normalised stdout exactly `ATEST_ORACLE_OK`, and the actual command return code `0` |
| Shell | One unambiguously identified resident `ATEST-FW` Shell, same identity throughout, with focus, idle prompt and the bound current directory. The title alone is not sufficient |
| Owned staging | `RAM:atest-apollo-behav`, `run`, `stdout` and `rc`, proved by a successful `RAM:` enumeration before acquisition and after cleanup |
| Script | Exact approved script bytes and digest. The existing `IF WARN` script writes a class of `0` or `10` and is not the return-code oracle |
| Invoke | `C:Execute` of that owned script. Current directory is the bound value, never the staging drawer |
| Lifecycle | A separate production-lifecycle digest requiring `lifecycle.application` and Stage 8. `CLEANUP_NOT_REQUIRED` cannot accept this workload |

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
- one unambiguously identified `ATEST-FW` Shell, the same identity throughout,
  with input focus, an idle prompt and the bound current directory;
- a successful `RAM:` enumeration showing owned staging absent before the command.

Revocation and refusal, all on the existing records:

- approval status other than `issued` before claim;
- during execution, revoked, expired, completed, foreign or otherwise
  inadmissible authority, which cannot start another transmission;
- claim file already present;
- provider launch already consumed;
- exclusion or run marker not `in_progress`, or held by another run;
- any mismatch of target, endpoint, TLS fingerprint, digest, command or class.

## 5. Production lifecycle evidence

The eventual live lifecycle, which this review does not run, has to record
observations. An assertion without the observation is not success.

| Step | What must be established | Existing interface | If the interface does not provide it |
| --- | --- | --- | --- |
| Shell identity and readiness | The same dedicated Shell throughout: unambiguous identity, input focus, idle prompt, bound current directory, never the staging drawer. The title alone is not enough | UI tree, screen text and a bound directory observation | Readiness is **BLOCKED**. Do not create a Shell |
| Resource baseline | Chip, Fast and total free memory, with the resident Shell included | The sysinfo measurement the physical adapter already calls | The baseline is outstanding. Do not subtract an assumed Shell cost and do not apply the AmigaOS 3.1 signature Chip 1040 / Fast 320 / total 1360 |
| Command completion | Owned stdout file exists after `C:Execute` returns the Shell to a prompt | Owned-file read on the confined route | Completion is outstanding. Text of the typed command on screen is not completion |
| Stdout and return code | Normalised stdout `ATEST_ORACLE_OK`. Return code is the actual command code and must be `0` | Stdout file. Return code only from a supported native capture established by the implementation | The `IF WARN` file is not that code. If no supported capture exists, the requirement is **BLOCKED**. Do not invent `0` |
| Shell quiescence | Window-level: the same Shell is present, focused only as required, idle, with no pending input. Task-level or process-level identity is a separate observation | UI tree and screen text. `tasks()` where the production channel actually returns it | Do not require the resident Shell to exit. A missing task observation is **BLOCKED** for the process-level claim. It is not window-level failure of a Shell that is meant to stay |
| Owned staging absence | `RAM:atest-apollo-behav` absent on a successful enumeration | Non-recursive `RAM:` list that completed | An empty or failed enumeration is not absence. Adapter defaults and controlled-transport state are not absence on the real path. Cleanup is **BLOCKED** |
| Target health | Responsive, and no observable failure requester | Sysinfo plus screen text | Sysinfo success alone is not health. A missing requester observation is **BLOCKED** |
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
- A WARN-class `0` or `10` is not reported as the command return code.
- A missing stdout file, or a missing exact return-code capture, is not the oracle result.
- `CLEANUP_NOT_REQUIRED` is not acceptance of this staging-mutating workload.
- A caller-supplied objective label that is absent from the contract digest is refused.
- An empty or failed `RAM:` enumeration is not staging absence.
- Wrong input focus, pending input, or a current directory inside the staging drawer is refused.
- Screen text that merely contains `ATEST_ORACLE_OK` inside the typed command
  is not stdout.

## 7. Subsequent offline implementation plan

Authorised as `PHYSICAL_ECHO_EXECUTION_CONTRACT_IMPLEMENTATION` after this
ratification is merged. It is not part of this pull request. Still no
physical contact.

1. Add `confined_echo_oracle` and `confined_echo_execution` to
   `SessionAuthorisation`, with an exact argument canonicaliser for the
   command, shell title, staging paths and the prohibition on opening or
   closing a Shell.
2. Require the functional Echo digest and a separate production-lifecycle
   digest on that class only. Put `objective_id` in the contract digest.
   Leave `formal_observation` bound to `amiga_list`.
3. Thread both digests and the objective through issued approval, claim and
   ownership. Revocation before claim and during execution uses the existing
   approval record and must stop further transmissions.
4. Keep `CONFINED_ECHO_REAL_CONTACT_ENABLED` false and keep
   `physical_contact_allowed` false for non-loopback Echo.
5. Add the negative cases in section 6. Do not add a live or emulator test.
6. Define the evidence record for section 5 as a schema that fails closed when
   a required observation is missing. Do not collect it from the physical
   target in that implementation.

## 8. Prerequisites before any live validation

All of the following remain unmet.

- This ratification is contract design. It does not show that section 5
  observations are available.
- The offline implementation, reviewed and merged under its own authorisation.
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

**Ratified with this record:**

- the new operation and the new autonomous class, without continuous supervision;
- keeping `formal_observation` list-only;
- the exact command, a separately digested lifecycle definition, and staging
  that cannot pass as `CLEANUP_NOT_REQUIRED`;
- exact return code zero, with the WARN-class file excluded from that oracle;
- Shell identity beyond the window title, and a successful `RAM:` enumeration
  for staging absence;
- leaving the resident Shell in place and excluding `NewShell` / `EndShell`;
- the 64-byte application limit and the refusal to apply the AmigaOS 3.1
  signature to ApolloOS;
- `objective_id` inside the authoritative digest;
- revocation on the existing approval record, including during execution;
- ratification itself not enabling contact and not asserting that the
  production observations already exist.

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
