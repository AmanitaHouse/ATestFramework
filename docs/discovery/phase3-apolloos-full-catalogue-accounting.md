# Full-catalogue accounting campaign (131 cases)

> **Status:** Productive campaign after accepted **127-case** milestone  
> **Route:** ADR-0012 Shell-route  
> **Evidence:** local `full-catalogue/RESULT.json`; fixture
> [`fixtures/phase3-apolloos-native-coverage/full_catalogue_accounting.json`](fixtures/phase3-apolloos-native-coverage/full_catalogue_accounting.json)

## Strict catalogue buckets (must sum to catalogue size)

| Bucket | Count | Notes |
| --- | --- | --- |
| **PASS** | **129** | Strict pass (excludes INCONCLUSIVE) |
| **known FAIL** | **1** | `gfx_scroll_raster` (retained ScrollRaster defect) |
| **FAIL** | **0** | Unexpected OS defect candidates |
| **INCONCLUSIVE** | **1** | `gfx_win_direct_readback` (classic pen N/A at BMA_DEPTH=24) |
| **NOT_RUN** | **0** | — |
| **Sum** | **131** | Equals `catalogue_expected` |

Outside this catalogue (retained, not reopened): NewShell reclaim defect
`newshell_endshell_unreclaimed_53208` (separate oracle / report).

## By subsystem

| Subsystem | PASS | known FAIL | FAIL | INCONCLUSIVE | NOT_RUN |
| --- | --- | --- | --- | --- | --- |
| exec | 14 | 0 | 0 | 0 | 0 |
| dos | 24 | 0 | 0 | 0 | 0 |
| intuition | 16 | 0 | 0 | 0 | 0 |
| graphics | 25 | 1 | 0 | 1 | 0 |
| workbench | 11 | 0 | 0 | 0 | 0 |
| timer | 10 | 0 | 0 | 0 | 0 |
| asyncio | 8 | 0 | 0 | 0 | 0 |
| arexx | 13 | 0 | 0 | 0 | 0 |
| apps | 8 | 0 | 0 | 0 | 0 |

## This wave (oracle strength)

- **AbortIO:** `timer_abortio` / `async_abortio` assert pending `CheckIO==NULL`,
  `WaitIO`/`io_Error==IOERR_ABORTED`, and elapsed ≪ scheduled duration
- **Device error / concurrent:** `timer_iocmd_nocmd` (`IOERR_NOCMD`);
  `async_abort_peer_overlap` (abort one request while peer completes)
- **AllocMem fail:** reserve-safe on unexpected success; **INCONCLUSIVE** when no
  safe failure-inducing request (wrap or free ≤ reserve+slack)
- **ARexx IPC:** `arexx_host_cmd_exchange` / `arexx_host_cmd_result` —
  genuine `RexxMsg` ADDRESS command + RESULT string beyond Exec PutMsg
