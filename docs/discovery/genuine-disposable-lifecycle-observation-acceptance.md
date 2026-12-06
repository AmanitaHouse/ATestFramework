# Acceptance evidence — genuine disposable WinUAE lifecycle observation

> **Status:** **Blocked** — evidence-quality corrections on `ff29403` accepted;
> empirical reclaim investigation shows measured limitation (Δ 360 B > clamp 64).  
> **Objective:** `GENUINE_DISPOSABLE_LIFECYCLE_OBSERVATION`  
> **Target:** Disposable WinUAE AmigaOS 3.1 (shell-route AmiGent loopback).  
> **Not claimed:** Accepted lifecycle PASS; physical ApolloOS; ApolloExplorer;
> long-running application lifecycle support.

## Provisional run (retained)

| Field | Value |
| --- | --- |
| Run id | `d21072d1-9b6c-4df1-963a-ba6a452b2efb` |
| Epistemic status | Provisional observation evidence only |
| Accepted lifecycle PASS | **No** |

## Empirical investigation (post-`ff29403`)

See [`genuine-disposable-reclaim-investigation.md`](genuine-disposable-reclaim-investigation.md).

| Field | Value |
| --- | --- |
| Investigation id | `20261206T023804Z-7cbdb10e` |
| Lifecycle run id | `e0186352-c5d0-41d6-8fac-dd9729bf9ca2` |
| Session ownership | Verified (identity + ctime + UAE config + `127.0.0.1:16801`) |
| Idle / observation overhead | Δ **0** |
| RAM fixture create/delete | Fully restored; path confirmed absent |
| Lifecycle reclaim Δ | **360 B** (baseline 9 467 992 → final 9 467 632) |
| Framework clamp | **64** (not relaxed) |
| Durable artefacts | 9 verified post-exit |
| Disposition | TAINTED (history preserved) |
| Acceptance | **blocked** |

## Precise blocking limitation

Post-cleanup absolute free_bytes reclaim exceeds the sealed 64-byte clamp
(`|Δ| = 360`). Observation mechanism (raw artefacts, health/termination/filesystem
entailment) operated; acceptance is refused honestly rather than synthesised.

## Workload note

Echo Shell-route is an **observation-mechanism demonstration** only.

## Explicit exclusions

- FakeAmiga / offline ≠ genuine acceptance
- No ApolloExplorer; no physical ApolloOS; no unrestricted EXEC
- `v0.1.0rc1` unmoved; no catalogue expansion
