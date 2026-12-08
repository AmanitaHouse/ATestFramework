# Multi-application lifecycle validation R3 Copy plan

Status: **executed** under ADR-0012
(`MULTI_APPLICATION_LIFECYCLE_VALIDATION_R3_COPY`). Live record:
[`multi-application-lifecycle-validation-r3-copy.md`](multi-application-lifecycle-validation-r3-copy.md).

PR #55 identity-contract review merged at squash `1addea5` (reviewed tree
`8d7ac2861b76ef04e009ee784524136c108dc4fe`).

## 1. Identity

- Objective: `MULTI_APPLICATION_LIFECYCLE_VALIDATION_R3_COPY`
- Profile: `Q-amigaos31-a4000-workbench-newshell` (ADR-0015)
- Reclaim tolerance: **64** bytes (unchanged)
- Target budget: at most **one** fresh AmigaOS 3.1 A4000 disposable
- One `ManagedSession` and one boot
- Do **not** reuse `amigaos31-a4000-multi-sort` or `amigaos31-a4000-r2-sort`
- Shared identity contract: sealed lifecycle evidence binds the registered
  machine identity; logical consumer workload id remains distinct

Historical Sort runs remain preserved without rewrite:

- `b1b6a333` — SETUP_FAILED / NOT_EXECUTED / REJECTED / CLEAN
- `0f2dd259` — functional PASS / CLEAN / teardown verified / acceptance REJECTED

## 2. Workload (Copy only)

| Workload | Command | Oracle |
| --- | --- | --- |
| Copy | `C:Copy FROM RAM:atest/lifecycle-disposable/source.bin TO RAM:atest/lifecycle-disposable/dest.bin` | sealed binary fixture bytes |

Evidence contract: `qualified_file_utility`.

Sort is **not** authorised under this objective. Qualification and supporting
ADR-0015 operations remain permitted.

## 3. Mandatory offline preflight gate (this revision)

Before any provisioning:

- Exact R3_COPY objective enabled in provisioner, admission contracts and
  qualified consumer entry points with Copy-only command grant.
- Distinct logical workload vs registered machine identity exercised through
  CLI seal, runner binding, durable evidence and independent acceptance.
- Distinct-identity offline regressions green (Sort/Copy PASS, reclaim DEFECT,
  foreign REJECTED) plus R3_COPY admission/offline gates.
- Non-editable installed package of the pushed execution revision; AmiGent
  helper/binary provenance, Copy command contract and byte-preserving helpers
  verified.
- Host CI green on the execution revision.

## 4. Live sequence

1. Protected-state snapshot (before), including registrations, dispositions,
   authority anchor, historical evidence and release-tag identities.
2. Provision one fresh disposable; qualify under ADR-0015; retain cold baseline,
   measured initialisation, five stable qualification cycles and sealed
   application-ready baseline.
3. Run sealed Copy once; assess with both framework lifecycle validator and
   independent acceptance.
4. Accept `FUNCTIONAL_PASS` only when both succeed with correctly bound
   identities; or record authentic reclaim-only `DEFECT_DETECTION_DEMONSTRATED`
   / preserve any rejection without retry.
5. Protected-state snapshot (after); verified teardown; zero WinUAE.
6. Focused review PR; update STATE/roadmap. Do not merge without further
   authorisation.

## 5. Preservation and safety

Preserve authority anchor, historical registrations and dispositions, both
historical Sort packages, `qualified-3`, ApolloExplorer results, existing holds,
release tags and the 64-byte tolerance. No physical ApolloOS contact, firewall
changes, unrestricted EXEC, hold clearance, authority re-establishment or
release publication.
