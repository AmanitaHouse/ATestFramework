# Acceptance evidence — genuine disposable WinUAE lifecycle observation

> **Status:** **HOLD** — provisional observation evidence retained; **not** an
> accepted lifecycle PASS.  
> **Objective:** `GENUINE_DISPOSABLE_LIFECYCLE_OBSERVATION`  
> **Target:** Disposable WinUAE AmigaOS 3.1 (shell-route AmiGent loopback).  
> **Not claimed:** Physical ApolloOS; ApolloExplorer resume; FakeAmiga acceptance;
> long-running application lifecycle support.

## Provisional run (retained, not accepted)

| Field | Value |
| --- | --- |
| Run id | `d21072d1-9b6c-4df1-963a-ba6a452b2efb` |
| Epistemic status | **Provisional observation evidence only** |
| Accepted lifecycle PASS | **No** (merge held on PR #35) |
| Functional (as recorded) | PASS (superseded by evidence-quality findings) |
| Infrastructure | COMPLETED |
| Cleanup | CLEAN |
| Target disposition | CLEAN |
| Post-runner artefact reload | ok (9 artefacts; digests re-verified) |
| Harness | `tools/run_disposable_lifecycle_acceptance.py` |

Local (excluded) report path:
`.atestframework/host-state/disposable-lifecycle-acceptance/GENUINE_DISPOSABLE_LIFECYCLE_REPORT.json`

Prior run history and disposition under that tree are **preserved**. Disposition
must never be deleted to enable another run.

## Workload (observation-mechanism demonstration)

Echo Shell-route (`C:Echo ATEST_ORACLE_OK`) is retained as an
**observation-mechanism demonstration** only. It does **not** prove long-running
application / daemon lifecycle support.

1. Prepare: acquire `RAM:atest/lifecycle-disposable/` + owned marker (verified acquisition artefact).
2. Execute: locked Echo via confined Shell-route; retain raw artefacts for health,
   termination, filesystem, resources with run/target/stage binding; **semantic
   conclusions must be entailed by raw observation contents**.
3. Cleanup: authorised `rmdir` of owned path only.
4. Post-cleanup final verification with **fresh** termination evidence + durable persist.
5. After runner exit: reload durable artefact store from disk and re-verify digests.

## Evidence-quality requirements (post-hold)

| Domain | Requirement |
| --- | --- |
| Process termination | Task observation failure prevents ORDERLY; fresh final termination evidence required |
| Target health | Missing / empty / failed observations are not verified healthy |
| Filesystem | Confirmed absence ≠ empty listing ≠ communication/list failure |
| Semantics | Raw→semantic entailment; matching declarations alone are insufficient |
| Resources | Measured free_bytes variation investigated; clamp **not** globally relaxed |
| Endpoint | Verified disposable identity + loopback `127.0.0.1:16801` before contact |
| Emulator | Shutdown/recovery restricted to the **session-owned** WinUAE PID |

## Investigation notes (memory / reclaim)

Disposable Echo Shell-route (NewShell open/close + staging) has been observed to
produce **tens-of-KB** `free_bytes` variation versus the stage-3 baseline.

| Finding | Status |
| --- | --- |
| Owned-path reclaim | Verified by **confirmed filesystem absence**, not by free_bytes alone |
| Framework clamp | `ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES` remains **64**; unexplained variation must not be concealed by raising the global clamp |
| Epistemic treatment | Variation is an **open investigation**; not accepted as proof of reclaim honesty |

## Explicit exclusions

- FakeAmiga / offline fixtures did **not** satisfy genuine acceptance.
- No ApolloExplorer execution.
- No physical ApolloOS contact.
- No unrestricted EXEC; no catalogue expansion; `v0.1.0rc1` unmoved.
- Documentation overlap with PR #34 is reconciled onto this branch (PR #35);
  PR #34 is superseded for merge purposes.
