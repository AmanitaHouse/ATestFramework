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
- Acceptance verdict: **REJECTED** (`qualified_environment`)
  - evidence problems: destination/fixture `target_id` bound the consumer
    workload id `consumer-amigaos31-qualified-avail-workload` instead of the
    registered machine id `amigaos31-a4000-r2-sort`
  - teardown verified; protected records unchanged; zero WinUAE after session
- Host artefacts under
  `.atestframework/host-state/independent-disposable/multi-application-lifecycle-r2/`
  and the target disposition tree.

## Decision branch applied

Evidence-integrity failure after Sort → **stop**. Copy was not provisioned and
was not used as a retry for a shared binding defect.

## Narrow binding correction retained on the review branch

`DisposableLifecycleAdapter.bind_lifecycle_run_context` now prefers the
registered `expected_machine_id` for durable artefact `target_id` when the
runner supplies a `consumer-*` workload id. Offline regressions remain green.
This correction was **not** used to re-run Sort or to consume the second target.

## Preservation

- Authority anchor, historical registrations (including `multi-sort` and
  `qualified-3`), release tags and 64-byte tolerance unchanged.
- No physical ApolloOS contact, firewall changes, hold clearance or authority
  re-establishment.
