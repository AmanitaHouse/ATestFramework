# `PHYSICAL_ECHO_EXECUTION_CONTRACT_IMPLEMENTATION`

> **Status:** Partial offline implementation, returned for review. Not merged.
> Not live. Resident-Shell return-code capture is **BLOCKED**. Genuine
> non-loopback contact remains refused.

The capture investigation is
[`physical-echo-shell-rc-capture.md`](physical-echo-shell-rc-capture.md).

## Implemented

`confined_echo_oracle` is admitted only under `confined_echo_execution`.
`objective_id`, the functional digest, the lifecycle digest and the approved
script bytes are inside `SessionAuthorisation.contract_digest`, and the
objective and lifecycle digest are copied into the durable claim and
`AdmittedExecutionOwnership`. A caller-supplied objective label is not that
field.

The approved script is the two-line `$RC` candidate. The disposable `IF WARN`
script is unchanged. The rc parser rejects empty text, a literal `$RC` and a
malformed decimal. A well-formed integer, including 0, stays **BLOCKED** and
is not stored as `last_rc`.

`CONFINED_ECHO_REAL_CONTACT_ENABLED` stays false.
`physical_contact_allowed` stays false for non-loopback Echo, including when
a controlled-test status field says `claimed`. Simulated issuance cannot mint
a non-fictional approval. The production adapter advertises `fictional=False`
and does not opt into `application_lifecycle_contract`. `LifecycleRunner`
therefore stops at stage 1 with prerequisite blocked, before `read_resources`.
Stage 8 is not reached. That is not acceptance of a staging workload.

Contract predicates for Shell identity, enumeration and health exist as pure
checks. They are not transport captures.

## Controlled-test inputs, not production authority

`controlled_test_approval_status` and `controlled_test_elapsed_s` are caller
inputs used to check that a revoked, expired, completed or overdue test value
refuses `read_resources` before the transport is called. They are not the
approval record, the claim, or a framework clock.

These production authority requirements are outstanding:

- revalidation of the authoritative approval record at the contact boundary;
- admitted execution ownership bound to the active runner and session;
- the durable claim and provider-launch consume state consulted by that same
  boundary;
- a framework-controlled monotonic operation deadline;
- endpoint and TLS identity taken from the transport rather than from an
  adapter field supplied beside it;
- execution of the exact command, the bound script and the supporting
  operations.

The endpoint and TLS checks in this change compare adapter fields with the
session contract. They are necessary refusals in tests. They are not yet a
transport-derived observation.

## Not established

The historical Shell route still stages the `IF WARN` script. This change
does not send the approved `$RC` script through that route, and it does not
substitute an observation dictionary for stdout, Shell readiness, staging or
memory.

Live readiness remains **BLOCKED**. A later session still needs a separate
authorisation of `PHYSICAL_CONFINED_ECHO_ORACLE`, admission enablement, a real
issued approval, the resident `ATEST-FW` Shell, the discriminating `$RC`
plan, and production confirmation of focus, idle prompt, current directory,
successful enumeration, failure-requester absence and the residency-inclusive
memory comparison within 64 bytes. The resident Shell is not terminated.

No emulator was launched. `amigaos31-a4000-echo-1` remains `TAINTED`.
