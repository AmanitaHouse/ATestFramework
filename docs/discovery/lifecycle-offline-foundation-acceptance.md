# Acceptance — offline application-lifecycle foundation

> **Status:** **Accepted** (2026-12-06).  
> **Merge:** PR #33 → `main` at `2faa5f3373fb41eb1161b3383c4c3b13a773f02e`.  
> **Post-merge Host CI:** success —
> https://github.com/AmanitaHouse/ATestFramework/actions/runs/47595329280  
> **ADR:** [`ADR-0013`](../adr/0013-application-lifecycle-acceptance-contract.md)
> (offline foundation accepted; genuine-target execution remains disabled).

## What was accepted

| Deliverable | Evidence class |
| --- | --- |
| Sealed `LifecycleObjectiveAuthorisation` (prepare/execute/cleanup binding) | Independently verified (offline regressions) |
| Runner `SessionOwnershipLedger` from verified acquisitions only | Independently verified |
| Retained observation artefacts + SHA-256 re-verification (no placeholder digests) | Independently verified (`ReferenceLifecycleFixture`) |
| Declared/authorised cleanup only (no synthesised `rmdir` from unverified ownership) | Independently verified |
| Post-cleanup final evidence must be durably persisted | Independently verified |
| Negatives: nonexistent artefact, wrong digest, stale observation, unowned path | Independently verified |
| Non-fictional `lifecycle.application` remains disabled | Independently verified |

## Explicitly not accepted by this milestone

- Genuine disposable-target lifecycle observation.
- Physical ApolloOS lifecycle observation.
- ApolloExplorer resume or genuine disposable AE PASS.
- Any claim that offline PASS substitutes for target-observed health,
  termination or reclaim.

## Preserved assets

- Published tag / package `v0.1.0rc1` / `0.1.0rc1` (unmoved).
- 138-case ApolloOS catalogue baseline (expansion still suspended).
- Rejected-run evidence for AE disposable `b70adab4` (Software Failure
  `#80000008`).

## Next objective

[`genuine-disposable-lifecycle-observation-objective.md`](genuine-disposable-lifecycle-observation-objective.md)
(`GENUINE_DISPOSABLE_LIFECYCLE_OBSERVATION`).
