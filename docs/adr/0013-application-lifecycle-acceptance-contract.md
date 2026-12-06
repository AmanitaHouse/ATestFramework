# ADR-0013: Application Lifecycle Acceptance Contract

- **Status:** Accepted (offline foundation); genuine disposable WinUAE
  observation-mechanism evidence accepted and closed (`ba06198e`, reclaim Δ=0;
  PR #35 `991766d`). Successor authorised: ApolloExplorer disposable lifecycle
  adoption (recovery before re-admission; AE logic remains consumer-owned;
  physical ApolloOS still blocked; Echo is not long-running lifecycle proof)
- **Decision Basis:** Agreed Requirement (operator-authorised post-`0.1.0rc1` objective)
- **Date:** 2026-12-06
- **Accepted on `main`:** PR #33 merge `2faa5f3373fb41eb1161b3383c4c3b13a773f02e`
- **Amends / clarifies:** [`ADR-0006`](0006-common-test-lifecycle.md),
  [`ADR-0012`](0012-objective-level-operator-authorisation.md)
- **Does not supersede:** published developer-preview `0.1.0rc1` catalogue or tag

## Context

Confined micro-app admission (`observe_confined_shell_app` / locked
`ATEST_APP_OK`) can honestly accept short-lived Shell-route binaries. It cannot
honestly accept stateful daemons or long-lived application sessions: adapter
success flags and protocol tokens do not prove orderly termination, target
health, filesystem cleanup, or baseline-relative reclaim.

An operator-rejected ApolloExplorer disposable run (`b70adab4`) demonstrated
that a functional PASS was recorded despite a Software Failure requester
(`#80000008`). The framework gap is recorded as
`DAEMON_LIFECYCLE_ACCEPTANCE_CONTRACT`.

## Decision

1. Introduce capability `lifecycle.application` and built-in operation
   `observe_application_lifecycle` as the framework demonstration vehicle for a
   **generic** application-lifecycle acceptance contract.
2. Bind lifecycle admission to a **sealed** `LifecycleObjectiveAuthorisation`
   covering objective id, target identity, session id, test id, and permitted
   **prepare / execute / cleanup** operations and arguments. Adapter opt-in
   flags are necessary but **never sufficient**. Non-fictional runs require
   **externally supplied** authorisation — adapters must not authorise
   themselves (fictional harness seal helpers remain offline-only).
3. Bind lifecycle evidence to the current `run_id` / objective / target /
   session. Distinguish `simulated` harness builders from `observed` target
   evidence. `observed` provenance requires **retained observation artefacts**
   whose content digests are re-verified by the framework against host-retained
   bytes — placeholder digests and label-only provenance are refused.
4. Maintain a **runner-controlled** `SessionOwnershipLedger` populated only from
   **independently verified acquisitions** (retained artefact + digest +
   authorised op). Reconcile filesystem claims against that ledger and resource
   measurements against the **framework-captured** baseline, with reclaim
   tolerance clamped by the sealed authorisation. Cleanup mutations must be
   **declared and authorised**; the runner must not synthesise `rmdir` (or other
   reclaim) operations from unverified adapter-reported ownership.
5. Require **post-cleanup** final verification of target-health, termination and
   reclamation before overall success is recorded. Mandatory final evidence
   must be **durably persisted**; persistence failure refuses overall success.
6. Strictly validate evidence types, completeness and consistency. Malformed,
   stale, contradictory, nonexistent, digest-mismatched or unbound evidence
   fails closed. Unowned-path mutation must refuse success.
7. Preserve separation of functional verdict, infrastructure outcome, cleanup
   disposition and durable target disposition.
8. Demonstrate the contract with a **controlled offline reference fixture**
   (`ReferenceLifecycleFixture`): observation → retained artefact → verified
   digest → framework validation → durable PASS, plus ownership acquisition /
   authorised mutation / verified cleanup. That offline chain is **accepted**.
   Non-fictional / genuine-target lifecycle execution remains **disabled**
   until a separate disposable-target objective is accepted.
9. Keep ApolloExplorer protocol and application knowledge in the consumer
   repository. Preserve the published `v0.1.0rc1` tag, the 138-case catalogue,
   and rejected-run evidence.
10. Trusted consumer extensions (`register_operation` /
    `register_assertion`) remain **outside any sandbox guarantee** — registration
    is a trust boundary, not a general-purpose security sandbox.

## Rationale

- Separates micro-app behavioural locking from daemon/session honesty.
- Sealed objective binding prevents PASS from adapter-local success flags or
  forged evidence bundles.
- Post-cleanup final verification closes the window where teardown faults
  (including Software Failure after protocol success) were previously invisible.

## Consequences

### Positive
- Automated positive/negative regressions can prove the contract offline.
- Future genuine daemon adoption has an honest framework gate.

### Negative and Trade-Offs
- Existing confined-shell paths remain; consumers must opt into the lifecycle
  capability deliberately and present a sealed authorisation.
- Next package version / catalogue expansion is a separate release decision.

## Assumptions

- Fictional `SimulatedAdapter` scenarios are sufficient to demonstrate the
  contract before any further physical ApolloOS contact.
- AmigaDOS `SystemTags` async handle ownership rules are documented separately
  for launcher authors; that note is not ApolloExplorer product logic.

## Unresolved Matters

- Whether the next developer preview is `0.1.0rc2` or another identifier.
- Genuine disposable-target lifecycle observation (next prepared objective).
- Physical wiring of Software Failure capture on ApolloOS (requires separate
  operator authorisation).
- ApolloExplorer resume (explicitly out of scope until separately authorised).

## Related Documents

- [`docs/discovery/lifecycle-offline-foundation-acceptance.md`](../discovery/lifecycle-offline-foundation-acceptance.md)
- [`docs/discovery/genuine-disposable-lifecycle-observation-objective.md`](../discovery/genuine-disposable-lifecycle-observation-objective.md)
- [`docs/discovery/systemtags-async-handle-ownership.md`](../discovery/systemtags-async-handle-ownership.md)
- [`ADR-0012`](0012-objective-level-operator-authorisation.md)
