# Full-catalogue accounting campaign (127 cases)

> **Status:** Accepted productive campaign after 118-case docs-led milestone  
> **Route:** ADR-0012 Shell-route  
> **Evidence:** local `full-catalogue/RESULT.json`; fixture
> [`fixtures/phase3-apolloos-native-coverage/full_catalogue_accounting.json`](fixtures/phase3-apolloos-native-coverage/full_catalogue_accounting.json)

## Strict catalogue buckets (must sum to catalogue size)

| Bucket | Count | Notes |
| --- | --- | --- |
| **PASS** | **125** | Strict pass (excludes INCONCLUSIVE) |
| **known FAIL** | **1** | `gfx_scroll_raster` (retained ScrollRaster defect) |
| **FAIL** | **0** | Unexpected OS defect candidates |
| **INCONCLUSIVE** | **1** | `gfx_win_direct_readback` (classic pen N/A at BMA_DEPTH=24) |
| **NOT_RUN** | **0** | — |
| **Sum** | **127** | Equals `catalogue_expected` |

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
| timer | 9 | 0 | 0 | 0 | 0 |
| asyncio | 7 | 0 | 0 | 0 | 0 |
| arexx | 11 | 0 | 0 | 0 | 0 |
| apps | 8 | 0 | 0 | 0 | 0 |

## This wave (priorities)

- **Devices:** `timer_abortio`, `timer_opendevice_badunit`, `timer_microhz_doio`, `async_checkio_pending`
- **Concurrent Exec:** `exec_msg_two_workers`; reserve-safe `exec_allocmem_fail` (`COV_MEM_RESERVE_BYTES`, request `free+64KiB`, free immediately if unexpected success)
- **DOS boundaries:** `dos_seek_past_eof` (Seek reject **or** Read=0), `dos_read_empty`, `dos_excl_blocks_delete`
- **ARexx IPC:** `arexx_ipc_putget_reply` (named ports PutMsg/GetMsg/ReplyMsg)
