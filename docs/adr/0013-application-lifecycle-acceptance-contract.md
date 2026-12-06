# ADR-0013: Application Lifecycle Acceptance Contract

- **Status:** Proposed
- **Decision Basis:** Agreed Requirement (operator-authorised post-`0.1.0rc1` objective)
- **Date:** 2026-12-06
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
2. Admit consumer-defined operations and assertions under that capability on an
   **objective-scoped** basis when the adapter opts into
   `application_lifecycle_contract` (and verified ownership / objective
   authorisation for non-fictional contact). Do **not** mint product-specific
   admission exceptions (ports, tokens, application names).
3. Require independently observed evidence for: startup, readiness, execution,
   shutdown, reclamation; target health (including Software Failure detection);
   process termination classification; filesystem cleanup; baseline-relative
   resource reclaim.
4. Treat stateful lifecycle workloads as mutated even when declarative cleanup
   lists are empty; the runner must still attempt cleanup verification.
5. Refuse PASS when lifecycle evidence fails validation, regardless of
   `adapter_declared_success` or protocol output assertions.
6. Persist durable `TAINTED` or `UNKNOWN` disposition when safety or lifecycle
   evidence is incomplete or indicates crash / Software Failure / failed reclaim.
7. Keep ApolloExplorer protocol and application knowledge in the consumer
   repository. Preserve the published `v0.1.0rc1` tag, the 138-case catalogue,
   and rejected-run evidence.

## Rationale

- Separates micro-app behavioural locking from daemon/session honesty.
- Keeps ownership generic so multiple consumers can register operations without
  core forks.
- Makes incomplete health evidence fail closed instead of silently PASSing.

## Consequences

### Positive
- Automated positive/negative regressions can prove the contract offline.
- Future genuine daemon adoption has an honest framework gate.

### Negative and Trade-Offs
- Existing confined-shell paths remain; consumers must opt into the lifecycle
  capability deliberately.
- Next package version / catalogue expansion is a separate release decision.

## Assumptions

- Fictional `SimulatedAdapter` scenarios are sufficient to demonstrate the
  contract before any further physical ApolloOS contact.
- AmigaDOS `SystemTags` async handle ownership rules are documented separately
  for launcher authors; that note is not ApolloExplorer product logic.

## Unresolved Matters

- Whether the next developer preview is `0.1.0rc2` or another identifier.
- Physical wiring of Software Failure capture on ApolloOS (requires separate
  operator authorisation).

## Related Documents

- [`docs/discovery/systemtags-async-handle-ownership.md`](../discovery/systemtags-async-handle-ownership.md)
- [`ADR-0012`](0012-objective-level-operator-authorisation.md)
