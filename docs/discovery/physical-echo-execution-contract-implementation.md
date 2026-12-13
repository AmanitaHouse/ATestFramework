# `PHYSICAL_ECHO_EXECUTION_CONTRACT_IMPLEMENTATION`

> **Status:** Offline implementation returned for review. Not merged. Not live.
> Exact command return-code capture is **BLOCKED**. Genuine non-loopback
> contact remains refused.

## What the offline path does

`confined_echo_oracle` and `confined_echo_execution` are now a session
contract. `objective_id`, the functional digest and the production lifecycle
digest are inside `SessionAuthorisation.contract_digest` and are copied into
the durable claim and `AdmittedExecutionOwnership`. A caller-supplied
objective label that is not that field is refused.

The functional digest remains
`2e4f2f48c37cdf401f8f85446edfb71109fca499c8ac531c2fc1a435ac136669`.
The production lifecycle definition is
`examples/tests/confined_echo_physical_lifecycle.json`. It requires
`lifecycle.application`. A controlled `LifecycleRunner` execution does not
finish as `CLEANUP_NOT_REQUIRED`.

`CONFINED_ECHO_REAL_CONTACT_ENABLED` stays false.
`physical_contact_allowed` stays false for non-loopback Echo. Simulated
issuance cannot mint a non-fictional approval. Revoked, expired or completed
authority, and an elapsed operation deadline, raise before the controlled
transport is called.

The admitted transport must present the authorised endpoint and TLS
fingerprint before a read. A missing peer identity is a refusal. The approved
staging script is stdout redirection of `C:Echo ATEST_ORACLE_OK` and must be
presented exactly. The disposable `IF WARN` script is not that script.

## Return code

The shared disposable script and the historical confined route use `IF WARN`
to write `0` or `10`. That is a severity band. AmigaDOS script conditionals
and the Shell and file interfaces used by this repository do not provide the
command's numeric return code. The implementation therefore records
`return_code_capture.status = BLOCKED` and leaves `last_rc` unset. A
WARN-class `0` is not stored as return code zero. The controlled run captures
stdout `ATEST_ORACLE_OK` and still fails the exact return-code assertion.

Historical disposable, Avail, Sort, Copy and ApolloExplorer results are
unchanged. Their WARN-class files are not rewritten.

## Observations the controlled fixture can supply

The offline fixture can supply a consistent `ATEST-FW` identity, input focus,
an idle prompt, current directory `RAM:`, a successful `RAM:` name list, and
an explicit failure-requester observation. The production adapter refuses a
title-only Shell record, a failed enumeration, and sysinfo-only health.
Those checks are not evidence that the physical AmiGent interface returns the
same observations.

## Live readiness

Live readiness is **BLOCKED**.

Still required before any physical session:

- a separate authorisation of `PHYSICAL_CONFINED_ECHO_ORACLE`, including
  contact and a specific residual host-egress acknowledgement;
- admission enablement, which this implementation does not set;
- a real issued approval, which this implementation does not create;
- a resident `ATEST-FW` Shell, which this contract will not create;
- a supported native numeric return code, which is not available;
- production-interface confirmation of focus, idle prompt, current directory,
  successful enumeration, failure-requester absence and, separately, task
  identity.

No emulator was launched. `amigaos31-a4000-echo-1` remains `TAINTED`.
