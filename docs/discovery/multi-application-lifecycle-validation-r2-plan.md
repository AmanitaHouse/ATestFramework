# Multi-application lifecycle validation R2 plan

Status: **authorised under ADR-0012** (`MULTI_APPLICATION_LIFECYCLE_VALIDATION_R2`).
PR #54 offline gate merged at squash `ab524bc` (reviewed tree
`2230a9728ce5abcbf5a2e7a2dbee65beca19327e`).

## 1. Identity

- Objective: `MULTI_APPLICATION_LIFECYCLE_VALIDATION_R2`
- Profile: `Q-amigaos31-a4000-workbench-newshell` (ADR-0015)
- Reclaim tolerance: **64** bytes (unchanged)
- Target budget: at most **two** fresh AmigaOS 3.1 A4000 disposables
  (Sort then Copy), sequential, one `ManagedSession` and one boot each
- Do **not** reuse `amigaos31-a4000-multi-sort`

Historical Sort run `b1b6a333` remains SETUP_FAILED / NOT_EXECUTED / REJECTED /
CLEAN and must not be overwritten.

## 2. Workloads (unchanged)

| Workload | Command | Oracle |
| --- | --- | --- |
| Sort | `C:Sort FROM RAM:atest/lifecycle-disposable/unsorted.txt TO RAM:atest/lifecycle-disposable/sorted.txt` | sealed sorted text bytes |
| Copy | `C:Copy FROM RAM:atest/lifecycle-disposable/source.bin TO RAM:atest/lifecycle-disposable/dest.bin` | sealed binary fixture bytes |

Evidence contract: `qualified_file_utility`.

## 3. Mandatory offline preflight gate (this revision)

Before any provisioning:

- Qualified post-taint follow-up requires actual `verify-prelaunch` exit ≠ 0,
  payload `status=refused`, disposition TAINTED and non-admissible, and exact
  target / run / disposition-reason binding.
- Successful, malformed or unrelated admission responses cannot satisfy
  `DEFECT_DETECTION_DEMONSTRATED`.
- Host-side refusal is exercised against controlled offline authoritative
  records (not mocked refusal-only stubs).
- Historical Avail cold-start evidence compatibility is preserved.

## 4. Live sequence

1. Protected-state snapshot (before).
2. Non-editable install of the pushed R2 execution revision; AmiGent and
   helper/command contracts verified.
3. Target A (Sort): qualify; sealed application-ready; run; assess; verified
   teardown; zero WinUAE.
4. Proceed to Target B (Copy) only on Sort `FUNCTIONAL_PASS`, or authentic
   reclaim-only `DEFECT_DETECTION_DEMONSTRATED` with complete evidence.
5. Shared infrastructure / admission / qualification / ownership / evidence /
   teardown failure stops without consuming Copy as a retry.
6. Protected-state snapshot (after); focused review PR; update STATE/roadmap.
   Do not merge the review PR without explicit authorisation.

## 5. Preservation and safety

Preserve authority anchor, historical registrations and dispositions, prior
evidence, release tags, `qualified-3` CLEAN control, and the 64-byte tolerance.
No physical ApolloOS contact, firewall changes, unrestricted EXEC, hold
clearance or authority re-establishment.
