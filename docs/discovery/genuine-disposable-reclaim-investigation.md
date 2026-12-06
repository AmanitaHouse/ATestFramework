# Disposable AmigaOS reclaim investigation (sanitised)

> **Status:** Command-delivery infrastructure corrected; controlled investigation repeated  
> **Objective:** `GENUINE_DISPOSABLE_LIFECYCLE_OBSERVATION`  
> **Evidence-quality baseline:** `ff29403` (accepted)  
> **Prior tainted run (preserved):** `e0186352-c5d0-41d6-8fac-dd9729bf9ca2`  
> **Post-fix investigation:** `20261206T024704Z-7239dc09`  
> **Post-fix lifecycle run:** `ba06198e-7acc-4757-a566-409f243ba4e1`  
> **Clamp:** `ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES = 64` (**not** relaxed)  
> **PR #35:** merge **held**

## 0. Test-infrastructure failure (operator observation)

First `EndShell` was typed but **Return was not submitted**. A second `EndShell`
was appended → `EndShellEndShell`. Classified as **test-infrastructure failure**,
not an AmigaOS reclaim defect.

### Corrections

| Requirement | Implementation |
| --- | --- |
| Active Shell + empty command line before type | `deliver_shell_command` focuses Shell, clears or refuses unsubmitted line |
| Verify exact command before Return | Pending prompt body must equal intended command |
| Confirm execution / resulting state | Lost-Return detected if command still pending; EndShell requires window **and** interactive Shell task gone |
| Never append onto unsubmitted line | Concatenation (`EndShellEndShell`) refused |
| Echo execution evidence | File capture / retained stdout — **not** OCR of typed `ATEST_ORACLE_OK` |
| Abort dependents | Echo/lifecycle aborted if Shell phase postcondition fails |
| Echo Shell-route | Same delivery helper; removed blind EndShell append retry |

Regressions: `tests/unit/test_shell_command_delivery.py` (lost Return, concatenation,
stale output, amigentd Background CLI excluded from Shell-task checks).

## 1. Session ownership (pre-contact)

Verified via process identity, creation time, disposable UAE config association,
and `127.0.0.1:16801` ownership — not saved PID alone.

## 2. Preserved evidence

| Item | Status |
| --- | --- |
| `e0186352` | Preserved |
| Main disposition | **TAINTED** (reason: baseline reclaim Δ 360 under unreliable delivery) |
| Clamp | Still 64; prior 360 **not** attributed to AmigaOS |

Mechanism-demo disposition uses a **sibling** store
(`disposition-investigation/`) so the TAINTED record is never deleted.

## 3. Post-fix differentials (`20261206T024704Z-7239dc09`)

| Phase | Result | Measured |
| --- | --- | --- |
| Idle / observation-only | OK | Δ **0** |
| RAM fixture create/delete | Path confirmed absent | create ≈−2.4 KiB; delete restores most; residual ≈−120 B |
| NewShell → EndShell | OK; window+task terminated | Open ≈−0.6 KiB; close releases ≈+35 KiB |
| Echo in established Shell | OK; **file capture** oracle satisfied | Echo Δ ≈−152 B while Shell open; close restores |
| Complete lifecycle | **PASS** / CLEAN | **reclaim Δ = 0** (within clamp 64) |

## 4. Classification

| Class | Finding |
| --- | --- |
| Transient | Idle/obs Δ0; Echo delivery verified |
| Retained infrastructure | Shell holds ≈35 KiB while open; released on EndShell |
| Allocator/measurement residual | RAM fixture ≈120 B with path absent |
| Lifecycle reclaim | **Δ = 0** after delivery fix |
| Prior Δ 360 (`e0186352`) | Retained TAINTED; infrastructure-era evidence — **not** AmigaOS attribution |

## 5. Acceptance posture

- Observation mechanism demonstrated on genuine disposable AmigaOS with reliable
  command delivery.
- Lifecycle run `ba06198e`: functional PASS, cleanup CLEAN, reclaim Δ 0, durable
  artefacts verified; main `e0186352` TAINTED disposition preserved.
- **PR #35 merge remains held** pending operator review.
- Memory tolerance **not** relaxed.

## 6. Explicit exclusions

No ApolloExplorer resume; no physical ApolloOS; no unrestricted EXEC; no release
or catalogue changes; no speculative architecture expansion.
