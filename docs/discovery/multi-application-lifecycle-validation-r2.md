# MULTI_APPLICATION_LIFECYCLE_VALIDATION_R2 — live record

Status: **Sort completed; Copy not provisioned** (evidence-integrity stop).

## Identity

- Objective: `MULTI_APPLICATION_LIFECYCLE_VALIDATION_R2`
- Execution revision: `65d8c8a8d5a11f4a26f3615efdbaf06fcfbef16a`
- Merged PR #54 baseline: squash `ab524bc` (reviewed tree `2230a97`)
- Profile: ADR-0015 `Q-amigaos31-a4000-workbench-newshell`
- Reclaim tolerance: 64 bytes
- Historical Sort `b1b6a333` preserved (SETUP_FAILED / NOT_EXECUTED / REJECTED / CLEAN)

## Target A — Sort (`amigaos31-a4000-r2-sort` :16821)

- Provisioned and prelaunch-verified; live preflight `ready=true`.
- Application run `0f2dd259-53ac-4793-86fa-05e29f567414`:
  - functional **PASS**, infrastructure COMPLETED, cleanup CLEAN, disposition CLEAN
  - destination bytes matched the independent Sort oracle
  - application-ready baseline: 9,555,040 bytes; final free: 9,555,040; reclamation delta: 0
- Acceptance verdict: **REJECTED** (`qualified_environment`) — **not** retrospectively
  promoted to `FUNCTIONAL_PASS`
  - evidence problems: destination/fixture `target_id` bound the consumer
    workload id `consumer-amigaos31-qualified-avail-workload` instead of the
    registered machine id `amigaos31-a4000-r2-sort`
  - teardown verified; protected records unchanged; zero WinUAE after session
- Host artefacts under
  `.atestframework/host-state/independent-disposable/multi-application-lifecycle-r2/`
  and the target disposition tree.
- Packaged historical evidence (identity fields preserved verbatim):
  [`fixtures/multi-application-lifecycle-validation-r2/historical-sort-0f2dd259/`](fixtures/multi-application-lifecycle-validation-r2/historical-sort-0f2dd259/)
  including destination bytes, fixture write, resource observations, sealed
  baseline admission, disposition, teardown/protected comparison, and source
  digests. Large local session summaries are digest-recorded rather than
  duplicated. Trimmed summary remains at
  [`fixtures/multi-application-lifecycle-validation-r2/summary-r2-sort.json`](fixtures/multi-application-lifecycle-validation-r2/summary-r2-sort.json).

## Decision branch applied

Evidence-integrity failure after Sort → **stop**. Copy was not provisioned and
was not used as a retry for a shared binding defect. That stop remains correct.

## Shared identity contract correction (review branch)

Lifecycle evidence binds the **verified registered machine identity**
(`ownership_id` / `reg.machine_id`) consistently across:

- sealed `LifecycleObjectiveAuthorisation.target_id`
- runner lifecycle evidence binding and admission
- disposable adapter `lifecycle_target_id` / artefacts
- application-ready admission and independent acceptance
- authoritative disposition ownership

The logical consumer workload id remains distinct on `RunResult` /
configuration `target_id`. Prefix-based `consumer-*` remapping was removed.
Offline distinct-identity gate:
[`fixtures/multi-application-lifecycle-validation/offline-integration/distinct-identity-gate/`](fixtures/multi-application-lifecycle-validation/offline-integration/distinct-identity-gate/).

This correction was **not** used to re-run Sort or to consume the second target.

## Preservation

- Authority anchor, historical registrations (including `multi-sort`,
  `qualified-3`, and `r2-sort`), release tags and 64-byte tolerance unchanged.
- Original incorrectly bound R2 artefacts are preserved without rewriting
  identity fields.
- No physical ApolloOS contact, firewall changes, hold clearance or authority
  re-establishment.
