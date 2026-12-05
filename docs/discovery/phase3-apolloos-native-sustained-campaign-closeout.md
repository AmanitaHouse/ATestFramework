# Phase 3 — ApolloOS native sustained regression campaign (close-out)

> **Status:** Physical campaign **PASS** — **5/5 first-attempt** successes at
> **71/71** cases (Shell `$RC`=`process_rc`=`0`). Prior **48/48** dual-run and
> AmigaDOS **25/25** baselines accepted and retained. ADR-0012 Shell-route only.
> Every attempt preserved locally; first-attempt rates reported separately from
> eventual success.

## 1. Acceptance retained

| Baseline | Status |
| --- | --- |
| AmigaDOS regression 25/25 | Retained |
| Native coverage 48/48 dual-run | Accepted / retained |
| This campaign (71/71 × 5) | **Accepted** |

## 2. Campaign metrics

| Metric | Value |
| --- | --- |
| Catalogue | **71** cases / 9 batches |
| Campaign runs | 5 |
| First-attempt successes | **5/5** (rate **1.0**) |
| Eventual successes | **5/5** (rate **1.0**) |
| Retries required | 0 |
| Shell / process rc | `0` / `0` each first attempt |
| Free-bytes delta (typical) | ≈ −280 KiB after run (RexxMast start + staging-lock residual); reported, not masked |
| Staging cleanup | Often lock residual → autonomous reboot-clear between runs (not scored as OS defect) |

Local evidence:
`.atestframework/host-state/physical-enablement/physical-standalone-execution-2026-12-05/campaign/`
(`CAMPAIGN_SUMMARY.json`, `ATTEMPT_*.json`, `REPRODUCIBLE_DEFECT_REPORT.json`,
prior partial campaign preserved).

Fixture:
[`fixtures/phase3-apolloos-native-coverage/campaign_closeout_summary.json`](fixtures/phase3-apolloos-native-coverage/campaign_closeout_summary.json).

## 3. Catalogue expansion

| Batch | Cases | Notes |
| --- | --- | --- |
| Prior five batches | 48 | Concurrent/reclaim; OS IDCMP; OS AppWindow + **wa_Name identity** |
| `timer` | 6 | `timer.device` OpenDevice / TR_ADDREQUEST / reclaim |
| `asyncio` | 6 | SendIO / CheckIO / WaitIO / AbortIO / overlap |
| `arexx` | 6 | rexxsyslib; host MsgPort; RexxMast start if needed; reclaim before mast |
| `apps` | 5 | Ephemeral window; `System` Echo; AvailMem after window |

## 4. Framework hardening this campaign

- Empty leftover staging **without** `session.owned` is **COLLISION** (empty-drawer ownership exception removed).
- AppWindow OS drop asserts `am_NumArgs≥1` **and** `wa_Name` contains `atest_drop`.
- Formal PASS still requires Shell `$RC` agreement.
- Failed / partial campaigns preserved (`CAMPAIGN_SUMMARY_PRESERVED_*.json`).

## 5. Reproducible defects / operational notes

| Item | Classification | Comparison |
| --- | --- | --- |
| Staging drawer “object in use” after suite | Operational / cleanup | Known Shell-route residual; disposable WinUAE evidence similarly separates lock residual from suite verdict. Autonomous reboot-clear between campaign runs. |
| Consistent ≈280 KiB free-bytes drop | Measured leakage / residual | Correlates with RexxMast async start + lock residual; not an intermittent case fail. |
| Earlier partial campaign (empty leftover COLLISION) | Framework/ops | Confirmed empty-drawer ownership removal working; prep now fails closed if staging remains. |

No reproducible **case-oracle** failures in the accepted 5/5 first-attempt campaign.

## 6. Outstanding limitations

- Classic / general EXEC still blocked.
- Staging lock after Delete remains a cleanup-class issue (reboot-assisted), not an OS case defect.
- Physical evidence stays under `.atestframework/` (gitexcluded).

## 7. Follow-up

Warm-state residual investigation (no intervening reboots; separated functional /
normal cleanup / reboot-assisted metrics; ARexx script assertions; honest
reclaim): see
[`phase3-apolloos-native-warm-residual-closeout.md`](phase3-apolloos-native-warm-residual-closeout.md).
