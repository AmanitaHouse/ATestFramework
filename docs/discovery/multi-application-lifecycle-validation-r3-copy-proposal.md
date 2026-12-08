# Successor proposal — one-target Copy-only validation (post R2)

Status: **executed** as `MULTI_APPLICATION_LIFECYCLE_VALIDATION_R3_COPY`
(operator authorisation 2026-12-08). Live record:
[`multi-application-lifecycle-validation-r3-copy.md`](multi-application-lifecycle-validation-r3-copy.md).
Execution plan:
[`multi-application-lifecycle-validation-r3-copy-plan.md`](multi-application-lifecycle-validation-r3-copy-plan.md).

## Purpose

Additional genuine native-application coverage under the corrected shared
identity contract (registered machine identity on sealed lifecycle evidence,
distinct logical consumer workload id), and validation of the corrected
evidence pipeline end-to-end.

## Context

- R2 Sort run `0f2dd259-53ac-4793-86fa-05e29f567414` remains a demonstrated
  functional PASS with CLEAN disposition, verified teardown and complete
  reclamation (delta 0). Independent acceptance remains **REJECTED** for the
  original identity binding defect. That result is **not** retrospectively
  promoted to `FUNCTIONAL_PASS` acceptance.
- PR #55 identity-contract correction merged (squash `1addea5`; reviewed tree
  `8d7ac2861b76ef04e009ee784524136c108dc4fe`).
- Formal Sort acceptance remains outstanding and may be considered separately;
  this objective does **not** repeat Sort or consume another target for Sort.
- Stopping before Copy on R2 was correct (evidence-integrity).

## Authorised objective

- Objective id (exact): `MULTI_APPLICATION_LIFECYCLE_VALIDATION_R3_COPY`
- Workload: sealed `C:Copy` only (one disposable target)
- Profile: ADR-0015 `Q-amigaos31-a4000-workbench-newshell`
- Reclaim tolerance: **64** bytes (unchanged)
- Identity: consumer logical workload id distinct from registered
  `machine_id`; lifecycle seal/bind/evidence/acceptance use the registered
  machine identity
- Targets: at most **one fresh** disposable; **do not** reuse
  `amigaos31-a4000-multi-sort` or `amigaos31-a4000-r2-sort`

## Explicitly out of scope until separately authorised

- Merge of the R3_COPY review PR into `main`
- Automatic Sort re-run or formal Sort acceptance demonstration
- Historical recovery / hold clearance, firewall changes, physical ApolloOS
  contact, unrestricted EXEC, release publication

## Success criteria

1. Copy `FUNCTIONAL_PASS` with independent binary oracle, CLEAN disposition and
   verified teardown, with both framework and independent acceptance succeeding
2. Or authentic reclaim-only failure with complete evidence and correct TAINTED
   disposition under the existing post-taint verify-prelaunch gate
3. Any actual rejection/failure preserved without retry
