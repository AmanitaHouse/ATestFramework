# Multi-application lifecycle validation — live outcome

Status: **closed unsuccessful for this attempt** (infrastructure
`SETUP_FAILED` on first workload; second workload not provisioned).
Independent review: historical Sort preserved; offline prepare/cleanup/oracle
and DisposableLifecycleAdapter e2e corrections on PR #54; no new live target
authorised.

## Identity

| Field | Value |
| --- | --- |
| Objective | `MULTI_APPLICATION_LIFECYCLE_VALIDATION` |
| Framework HEAD at execution | `5a3d5a2092bc5018d2454d3b5654a38482d886e5` |
| Wheel | `atestframework-0.1.0rc3.dev0-py3-none-any.whl` (non-editable) |
| Profile | `Q-amigaos31-a4000-workbench-newshell` / ADR-0015 |
| Reclaim tolerance | 64 bytes (unchanged) |
| Upstream FreeArgs | WDrijver/ApolloExplorer #15 `3e59edd` OPEN (unrelated) |

## Workload 1 — C:Sort (`amigaos31-a4000-multi-sort` :16820)

- Qualification profile **ACCEPT** (init signature 1040/320/1360; five stable
  cycles); sealed application-ready baseline established.
- Application run `b1b6a333-5c5c-4df8-8686-b53f33547ad1`:
  **`infrastructure=SETUP_FAILED`**, `functional=NOT_EXECUTED`.
- Stage 4 detail: `prepare write failed for
  RAM:atest/lifecycle-disposable/unsorted.txt/: object not found`.
- Cause: disposable prepare `write` used directory `_norm()`, appending `/` to
  file paths. Corrected in-tree as `_norm_file()` (follow-up commit on this
  branch). Live Sort was **not** re-run (retry/replacement forbidden under the
  authorised budget).
- Disposition after attempt: **CLEAN**. Managed session
  **`COMPLETED_TEARDOWN_VERIFIED`**. Zero WinUAE processes after teardown.
- Acceptance evaluator verdict: **`REJECTED`** (`qualified_environment` scope).

## Workload 2 — C:Copy

**Not provisioned.** Shared infrastructure / prepare ownership failure on
workload 1 stops the objective under the authorised stop rule. Target budget
remaining unused: 1.

## Preservation

Historical protected registration digests for the eight named protected
targets were unchanged across the Sort attempt. `qualified-3` CLEAN control,
AE/RRC holds, release tags and the 64-byte tolerance are preserved. No
firewall, Hyper-V, physical ApolloOS or FreeArgs runtime contact.

## Historical package

Retained Sort evidence and preservation verification:
[`fixtures/multi-application-lifecycle-validation/historical-sort-b1b6a333/`](fixtures/multi-application-lifecycle-validation/historical-sort-b1b6a333/).
CLEAN is legitimate: owned workspace acquired; trailing-slash write failed
before fixture ownership; authorised cleanup emptied owned paths
(`cleanup_free_bytes=9555040`). Tolerance remains 64. Do not retrospectively
promote this run to application acceptance.

Simulated offline integration evidence (not live contact):
[`fixtures/multi-application-lifecycle-validation/offline-integration/`](fixtures/multi-application-lifecycle-validation/offline-integration/).

## Recommendation

See
[`multi-application-lifecycle-validation-successor-proposal.md`](multi-application-lifecycle-validation-successor-proposal.md).
Authorise a successor objective only after the PR #54 offline/CI gate is
accepted, for two fresh disposable targets (Sort then Copy), without reusing
`multi-sort`.
