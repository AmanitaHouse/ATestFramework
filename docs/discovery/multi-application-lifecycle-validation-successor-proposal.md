# Successor proposal — multi-application Sort/Copy (post PR #54 offline gate)

Status: **proposal only**. Not authorised. Do not provision, contact, or launch
emulators under this document.

## Context

- Historical Sort run `b1b6a333-5c5c-4df8-8686-b53f33547ad1` remains the
  authoritative failed attempt: qualification ACCEPT; application
  `SETUP_FAILED` / `NOT_EXECUTED`; acceptance REJECTED; disposition CLEAN;
  verified teardown; Copy not provisioned.
- Independent review accepted the stop decision. Offline corrections address
  prepare-path binding, owned-file cleanup, Sort/Copy independent oracles, and
  mandatory DisposableLifecycleAdapter end-to-end offline integration.
- Upstream ApolloExplorer FreeArgs PR #15 remains OPEN; leave acceptance to
  upstream maintainers.

## Proposed successor objective (requires explicit authorisation)

- Objective id (exact): `MULTI_APPLICATION_LIFECYCLE_VALIDATION_R2`
- Workloads (unchanged substantive pair): sealed `C:Sort` then sealed `C:Copy`
- Profile: ADR-0015 `Q-amigaos31-a4000-workbench-newshell`
- Reclaim tolerance: **64** bytes (unchanged)
- Targets: at most **two fresh** disposables; **do not** reuse
  `amigaos31-a4000-multi-sort`
- Admission / provisioning / consumer entry points: offline-confirmed for this
  exact identifier alongside `MULTI_APPLICATION_LIFECYCLE_VALIDATION` (same
  Sort/Copy grant shape; see `tools/provision_amigaos31_disposable_target.py`
  and `examples/amigaos31-independent-consumer/qualified_application_lifecycle.py`)
- Preconditions: PR #54 offline/CI gate green; non-editable install of the
  corrected revision; AmiGent helper/binary provenance and command contracts
  verified as in the offline gate

## Explicitly out of scope until separately authorised

- Merge of PR #54 into `main` without operator authorisation
- Historical recovery / hold clearance of unrelated tainted targets
- Firewall changes, physical ApolloOS contact, unrestricted EXEC
- Replacing the preserved Sort result with a retrospective PASS

## Success criteria (when authorised)

1. Sort `FUNCTIONAL_PASS` with independent destination-byte oracle and CLEAN
2. Copy `FUNCTIONAL_PASS` with independent binary oracle and CLEAN
3. Or authentic reclaim-only failure with complete evidence and correct
   disposition — without consuming the second target as a retry for shared
   infrastructure failure
