# Acceptance evidence — genuine disposable WinUAE lifecycle observation

> **Status:** Observation-mechanism evidence **accepted** (`ba06198e`); ready for
> final merge review on PR #35  
> **Objective:** `GENUINE_DISPOSABLE_LIFECYCLE_OBSERVATION`  
> **Target:** Disposable WinUAE AmigaOS 3.1 (shell-route AmiGent loopback)  
> **Not claimed:** Long-running application / daemon lifecycle support

## Accepted observation-mechanism run

| Field | Value |
| --- | --- |
| Run id | `ba06198e-7acc-4757-a566-409f243ba4e1` |
| Investigation | `20261206T024704Z-7239dc09` |
| Epistemic status | **Accepted** disposable observation-mechanism evidence |
| Functional | PASS |
| Cleanup | CLEAN |
| Reclaim Δ | **0** bytes (clamp 64; not relaxed; not re-run for another PASS) |
| Durable artefacts | Verified post-exit |
| Echo | Mechanism demonstration (file-capture evidence) |

## Historical TAINTED result (preserved)

| Field | Value |
| --- | --- |
| Run id | `e0186352-c5d0-41d6-8fac-dd9729bf9ca2` |
| Disposition at failure | TAINTED (Δ 360 under unreliable command delivery) |
| Attribution | Test-infrastructure failure era — **not** AmigaOS |
| Preservation | Retained in authoritative store `incomplete_run_ids` and recovery evidence |

## Disposition reconciliation (authoritative store)

| Step | Result |
| --- | --- |
| Store | `.atestframework/.../disposition` only (**no sibling bypass**) |
| Documented verified recovery | Evidence recorded from accepted `ba06198e` (no workload re-execution) |
| Operator confirmation | Recorded |
| `clear_taint` | Target **CLEAN**; historic `e0186352` retained in incomplete history |
| Tool | `tools/reconcile_disposable_disposition_recovery.py` |

## Shell task-termination capability

| Route | Requirement |
| --- | --- |
| Confined physical Echo / app Shell-route | Window absence after EndShell (prior behaviour) |
| Disposable lifecycle observation | `require_shell_task_termination=True` + `tasks()` |
| Offline regressions | `tests/unit/test_shell_task_termination_capability.py` |

## Explicit exclusions

No ApolloExplorer resume; no physical ApolloOS contact for this close-out; no
unrestricted EXEC; no catalogue expansion; `v0.1.0rc1` unmoved.
