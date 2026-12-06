# Disposable AmigaOS reclaim investigation (sanitised)

> **Status:** Independently measured on genuine disposable WinUAE AmigaOS 3.1  
> **Objective:** `GENUINE_DISPOSABLE_LIFECYCLE_OBSERVATION`  
> **Evidence-quality baseline:** commit `ff29403` (accepted)  
> **Investigation id:** `20261206T023804Z-7cbdb10e`  
> **Lifecycle run id:** `e0186352-c5d0-41d6-8fac-dd9729bf9ca2`  
> **Clamp:** `ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES = 64` (not relaxed)  
> **Accepted lifecycle PASS:** **No**

Local full report (excluded from VCS):
`.atestframework/host-state/disposable-lifecycle-acceptance/investigation-runs/reclaim-investigation-20261206T023804Z-7cbdb10e.json`

Prior provisional run `d21072d1` and disposition history remain preserved.

## 1. Session ownership (pre-contact)

Ownership was verified using process identity, creation time, disposable UAE
configuration association, and loopback endpoint binding — not a saved PID or
machine identifier alone.

| Check | Result |
| --- | --- |
| Process | `winuae.exe` (AmiKit RabbitHole path) |
| Creation time | `2026-12-06T10:37:38+08:00` |
| Command line | References `A4000Test-shell-route-disposable.uae` |
| UAE config | `bsdsocket_emu=true`; disposable DH0/DH1 tree present |
| Endpoint | `127.0.0.1:16801` accepting; owning PID matches process |
| Verdict | **owned** (single candidate) |

## 2. Differential measurements

Instrument: AmiGent `sysinfo.total_free` via channel (verified snapshot).

| Phase | Δ free_bytes | Notes |
| --- | --- | --- |
| Idle (5 samples / 1 s) | span **0** | Stable at 9 433 112 |
| Observation-only (list + tasks + screen_text) | **0** | No mutation |
| RAM fixture create (1152 B marker) | **−2320** | Allocation observed |
| RAM fixture delete | **+2320** vs create; **0** vs pre-create | Path **confirmed_absent** |
| NewShell/EndShell probe | inconclusive this run | Pre-existing Shell still present; EndShell did not clear window |
| Echo in established Shell | **0** while Shell open | Oracle text observed |
| EndShell after Echo | **+34 928** | Free bytes *increased* (Shell infrastructure released) |
| Complete lifecycle (corrected mechanism) | **−360** (baseline 9 467 992 → final 9 467 632) | Exceeds clamp 64 |

## 3. Classification

| Class | Finding |
| --- | --- |
| Transient / noise | Idle span 0; observation-only 0; Echo-in-Shell 0 while open |
| Fully reclaimed fixture | RAM create/delete restored free_bytes exactly; absence confirmed |
| Retained infrastructure | Shell window holds tens of KB while open; EndShell releases ≈35 KiB |
| Genuinely unexplained vs clamp | Lifecycle absolute reclaim **Δ = 360 B > 64 B** |

Echo Shell-route remains an **observation-mechanism demonstration**, not proof of
long-running application lifecycle support.

## 4. Corrected lifecycle demonstration (actual outcomes)

| Field | Value |
| --- | --- |
| Functional | **FAIL** |
| Infrastructure | COMPLETED |
| Cleanup disposition | CLEANUP_FAILED (reclaim evidence) |
| Tainted | true |
| Taint reason | free memory not restored to baseline (Δ 360 B) |
| Durable artefacts post-exit | **ok** (9 artefacts; digests verified) |
| Disposition after run | **TAINTED** (prior CLEAN preserved in history; not deleted) |
| Accepted PASS | **false** |

Observation domains (health / termination / filesystem raw→semantic) produced
durable artefacts; acceptance is blocked by the measured reclaim delta under the
unrelaxed clamp.

## 5. Precise blocking limitation

**Acceptance remains blocked** because post-cleanup
`|final_free − baseline_free| = 360` exceeds the sealed framework clamp of
**64 bytes**. The clamp was not relaxed. The run was not repeated to obtain PASS.

This is consistent with Shell-route / NewShell infrastructure cost being larger
than the absolute free_bytes clamp, while RAM fixture reclaim and idle/observation
overhead are honest and small.

## 6. Explicit exclusions

- No ApolloExplorer resume
- No physical ApolloOS contact
- No unrestricted EXEC
- No release / catalogue changes
- No speculative architecture expansion
