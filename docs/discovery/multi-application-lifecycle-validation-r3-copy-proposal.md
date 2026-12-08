# Successor proposal — one-target Copy-only validation (post R2)

Status: **proposal only** — **not authorised** for live execution by the
PR #55 independent review instruction.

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
- Formal Sort acceptance remains outstanding and may be considered separately;
  this proposal does **not** automatically repeat Sort or consume another
  target for Sort.
- Stopping before Copy on R2 was correct (evidence-integrity).

## Proposed objective (exact id reserved until authorised)

- Suggested id: `MULTI_APPLICATION_LIFECYCLE_VALIDATION_R3_COPY`
- Workload: sealed `C:Copy` only (one disposable target)
- Profile: ADR-0015 `Q-amigaos31-a4000-workbench-newshell`
- Reclaim tolerance: **64** bytes (unchanged)
- Identity: consumer logical workload id distinct from registered
  `machine_id`; lifecycle seal/bind/evidence/acceptance use the registered
  machine identity
- Targets: at most **one fresh** disposable; **do not** reuse
  `amigaos31-a4000-multi-sort` or `amigaos31-a4000-r2-sort`

## Explicitly out of scope until separately authorised

- Any live execution, provisioning, emulator launch or target contact
- Merge of PR #55 into `main`
- Automatic Sort re-run or formal Sort acceptance demonstration
- Historical recovery / hold clearance, firewall changes, physical ApolloOS
  contact, unrestricted EXEC

## Success criteria (when later authorised)

1. Copy `FUNCTIONAL_PASS` with independent binary oracle, CLEAN disposition and
   verified teardown
2. Independent acceptance and framework lifecycle validator both accept
   evidence bound to the registered machine identity
3. Or authentic reclaim-only failure with complete evidence and correct TAINTED
   disposition under the existing post-taint verify-prelaunch gate
