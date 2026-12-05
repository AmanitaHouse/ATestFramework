# Phase 3 — ApolloOS native warm-state residual investigation (close-out)

> **Status:** Functional warm results **74/74 × 3 accepted**. Cleanup and
> memory recovery were left unresolved here; staging-lock root cause and
> verified cleanup recovery are in
> [`phase3-apolloos-native-cleanup-rootcause-closeout.md`](phase3-apolloos-native-cleanup-rootcause-closeout.md).
> ADR-0012 Shell-route only. Reclaim tolerances were **not** inflated.

## 1. Acceptance retained

| Baseline | Status |
| --- | --- |
| AmigaDOS regression 25/25 | Retained |
| Native coverage 48/48 dual-run | Retained |
| Sustained campaign 71/71 × 5 | **Accepted / retained** |
| This warm residual investigation | Complete (metrics separated) |

Catalogue for this investigation: **74** cases (prior 71 plus ARexx script
write / `rx` exec / `ATEST_REXX_OK` assertion).

## 2. Separated metrics (warm × 3, no mid-campaign reboot)

| Class | Result |
| --- | --- |
| Functional success | **3/3** (rate **1.0**) — 74/74 each run; Shell `$RC`=`process_rc`=`0` |
| Normal cleanup success | **0/3** (rate **0.0**) — empty drawer remains “object in use” after Delete |
| Reboot-assisted recovery required | **0/3** (rate **0.0**) — rename quarantine frees the live staging name |
| Intervening reboots | **0** |

Local evidence:
`.atestframework/host-state/physical-enablement/physical-standalone-execution-2026-12-05/warm-residual/`
(`WARM_RESIDUAL_SUMMARY.json`, `ATTEMPT_*.json`, `LOCK_DIAGNOSIS_LIVE.json`,
`CRASH_ALERT_PASS2_NOTE.txt`, preserved earlier passes).

Fixture:
[`fixtures/phase3-apolloos-native-coverage/warm_residual_summary.json`](fixtures/phase3-apolloos-native-coverage/warm_residual_summary.json).

## 3. Per-subsystem memory (AvailMem deltas, suite-run averages)

| Batch | Avg Δ free bytes | Notes |
| --- | --- | --- |
| exec / dos / graphics | ~0 | No lasting AvailMem impact |
| intuition | ≈ −414 KiB | Stable across warm runs |
| workbench | ≈ +337 KiB | Partial reclaim after AppWindow / `CloseWorkbenchObject` |
| timer | ≈ 0 | Honest close-reclaim after excluding RAM: `.out` block growth |
| asyncio | ≈ 0 | |
| arexx | ≈ −16 KiB avg | **−48 KiB on first warm run only** (RexxMast); ≈ −320 B thereafter |
| apps | ≈ −42 KiB | Ephemeral window + System Echo path |

Host free vs baseline after three warm runs: ≈ **−322 KiB** (includes RexxMast
resident + quarantined empty drawers). Reported; not masked by slack.

## 4. RexxMast: one-time vs cumulative

| Warm run | `rexxmast.before_start`→`after_start` |
| --- | --- |
| 1 | **−48104** (RexxMast started; REXX was absent) |
| 2 | **null** (REXX already present — no restart samples) |
| 3 | **null** |

One-time startup cost ≈ 48 KiB. Subsequent warm suites do **not** repeat that
allocation. Remaining free-bytes drift is not explained as cumulative RexxMast
restart leakage.

## 5. Staging-directory lock

- All staging **files** delete successfully after EndShell.
- Empty `RAM:atest-apollo-cov` then refuses Delete (“object in use”).
- Live probe: **Rename succeeds** while Delete fails
  (`LOCK_DIAGNOSIS_LIVE.json`).
- Shell-route now quarantines to `RAM:atest-apollo-cov.locked.<session>` so
  warm runs continue without reboot. Quarantine is **not** scored as normal
  cleanup; reboot still clears the quarantined drawers (RAM-volatile).
- Matches disposable WinUAE separation: lock residual ≠ suite functional
  verdict.

## 6. ARexx script execution

Harness writes `atest_ping.rexx`, runs `C:rx`, asserts `ATEST_REXX_OK` in
output. All three warm functional runs passed these cases.

## 7. Framework defects found and fixed during investigation

| Item | Classification | Resolution |
| --- | --- | --- |
| `FreeVec(wa_Name)` after AppWindow drop | Framework defect | Caused Recoverable Alert `0x0100000F` (Memory header not located). Removed; retain `UnLock(wa_Lock)` + `CloseWorkbenchObject("RAM:")`. |
| Reclaim scored against RAM: `.out` growth | Measurement defect | Reclaim windows exclude intervening case-file writes; **−512 B** slack unchanged. |
| Empty staging lock blocks warm multi-run | Operational cleanup | Quarantine rename; report separately from functional / normal cleanup / reboot-assisted. |

## 8. Outstanding limitations

- Normal Delete of empty staging still fails without reboot (or quarantine).
- Classic / general EXEC still blocked; `resource_safe_ready` false.
- Physical evidence remains under `.atestframework/` (gitexcluded).
