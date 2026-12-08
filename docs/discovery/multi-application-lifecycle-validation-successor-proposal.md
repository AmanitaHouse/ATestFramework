# Successor proposal — multi-application Sort/Copy (post PR #54 offline gate)

Status: **executed as R2** (`MULTI_APPLICATION_LIFECYCLE_VALIDATION_R2`);
live Sort completed with acceptance REJECTED; Copy not provisioned. Record:
[`multi-application-lifecycle-validation-r2.md`](multi-application-lifecycle-validation-r2.md).
Next proposal (Copy-only, not live-authorised):
[`multi-application-lifecycle-validation-r3-copy-proposal.md`](multi-application-lifecycle-validation-r3-copy-proposal.md).

## Context

- Historical Sort run `b1b6a333-5c5c-4df8-8686-b53f33547ad1` remains the
  authoritative failed attempt: qualification ACCEPT; application
  `SETUP_FAILED` / `NOT_EXECUTED`; acceptance REJECTED; disposition CLEAN;
  verified teardown; Copy not provisioned.
- PR #54 offline/CI gate merged (squash `ab524bc`; reviewed head
  `2230a9728ce5abcbf5a2e7a2dbee65beca19327e`). Retained qualified-environment
  offline evidence: Sort/Copy `FUNCTIONAL_PASS` and reclaim-only
  `DEFECT_DETECTION_DEMONSTRATED`.
- Upstream ApolloExplorer FreeArgs PR #15 remains OPEN; leave acceptance to
  upstream maintainers.

## Authorised successor objective

- Objective id (exact): `MULTI_APPLICATION_LIFECYCLE_VALIDATION_R2`
- Workloads (unchanged substantive pair): sealed `C:Sort` then sealed `C:Copy`
- Profile: ADR-0015 `Q-amigaos31-a4000-workbench-newshell`
- Reclaim tolerance: **64** bytes (unchanged)
- Targets: at most **two fresh** disposables; **do not** reuse
  `amigaos31-a4000-multi-sort`
- Preconditions: non-editable install of the R2 execution revision; AmiGent
  helper/binary provenance and command contracts verified; strict post-taint
  verify-prelaunch refusal gate green offline

## Explicitly out of scope until separately authorised

- Merge of the R2 review PR into `main`
- Historical recovery / hold clearance of unrelated tainted targets
- Firewall changes, physical ApolloOS contact, unrestricted EXEC
- Replacing the preserved Sort result with a retrospective PASS

## Success criteria

1. Sort `FUNCTIONAL_PASS` with independent destination-byte oracle and CLEAN
2. Copy `FUNCTIONAL_PASS` with independent binary oracle and CLEAN
3. Or authentic reclaim-only failure with complete evidence, correct TAINTED
   disposition and host-side admission refusal — without consuming the second
   target as a retry for shared infrastructure failure
