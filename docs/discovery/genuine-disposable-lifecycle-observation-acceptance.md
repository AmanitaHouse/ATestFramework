# Acceptance evidence — genuine disposable WinUAE lifecycle observation

> **Status:** Mechanism demonstrated after command-delivery fix; **PR #35 merge held**  
> **Objective:** `GENUINE_DISPOSABLE_LIFECYCLE_OBSERVATION`  
> **Target:** Disposable WinUAE AmigaOS 3.1 (shell-route AmiGent loopback)

## Preserved tainted run (unreliable delivery era)

| Field | Value |
| --- | --- |
| Run id | `e0186352-c5d0-41d6-8fac-dd9729bf9ca2` |
| Disposition | **TAINTED** (preserved; not deleted) |
| Reclaim Δ | 360 B > clamp 64 |
| Attribution | **Not** AmigaOS — command delivery was unreliable (`EndShellEndShell`) |

## Post-fix demonstration

See [`genuine-disposable-reclaim-investigation.md`](genuine-disposable-reclaim-investigation.md).

| Field | Value |
| --- | --- |
| Investigation | `20261206T024704Z-7239dc09` |
| Lifecycle run | `ba06198e-7acc-4757-a566-409f243ba4e1` |
| Session ownership | Verified (identity + ctime + UAE + endpoint) |
| Shell / Echo delivery | Verified empty line, exact command, Return, task termination |
| Echo evidence | File capture (typed `ATEST_ORACLE_OK` ≠ execution proof) |
| Functional | **PASS** |
| Cleanup | CLEAN |
| Reclaim Δ | **0** (clamp 64, not relaxed) |
| Main disposition | Still **TAINTED** for `e0186352` |
| Merge | **Held** on PR #35 |

## Explicit exclusions

No AE resume; no physical ApolloOS; no unrestricted EXEC; `v0.1.0rc1` unmoved.
