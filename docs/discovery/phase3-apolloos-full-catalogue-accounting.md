# Full-catalogue accounting campaign (138 cases)

> **Status:** Productive campaign after accepted **131-case** milestone  
> **Route:** ADR-0012 Shell-route  
> **Evidence:** local `full-catalogue/RESULT.json`; fixture
> [`fixtures/phase3-apolloos-native-coverage/full_catalogue_accounting.json`](fixtures/phase3-apolloos-native-coverage/full_catalogue_accounting.json)

## Strict catalogue buckets (must sum to catalogue size)

| Bucket | Count | Notes |
| --- | --- | --- |
| **PASS** | **136** | Strict pass (excludes INCONCLUSIVE) |
| **known FAIL** | **1** | `gfx_scroll_raster` (retained ScrollRaster defect) |
| **FAIL** | **0** | Unexpected OS defect candidates |
| **INCONCLUSIVE** | **1** | `gfx_win_direct_readback` (classic pen N/A at BMA_DEPTH=24) |
| **NOT_RUN** | **0** | — |
| **Sum** | **138** | Equals `catalogue_expected` |

Outside this catalogue (retained, not reopened): NewShell reclaim defect
`newshell_endshell_unreclaimed_53208` (separate oracle / report).

## By subsystem

| Subsystem | PASS | known FAIL | FAIL | INCONCLUSIVE | NOT_RUN |
| --- | --- | --- | --- | --- | --- |
| exec | 16 | 0 | 0 | 0 | 0 |
| dos | 24 | 0 | 0 | 0 | 0 |
| intuition | 16 | 0 | 0 | 0 | 0 |
| graphics | 26 | 1 | 0 | 1 | 0 |
| workbench | 11 | 0 | 0 | 0 | 0 |
| timer | 10 | 0 | 0 | 0 | 0 |
| asyncio | 8 | 0 | 0 | 0 | 0 |
| arexx | 14 | 0 | 0 | 0 | 0 |
| apps | 11 | 0 | 0 | 0 | 0 |

## This wave (mixed workloads + reserve-safe AllocMem)

- **AllocMem fail:** request `AvailMem(MEMF_LARGEST)+1` only when
  `largest < free − COV_MEM_RESERVE_BYTES`, so unexpected success cannot consume
  the mandatory reserve; otherwise **INCONCLUSIVE**
- **Semaphore / concurrent:** `exec_sem_contention`, `exec_sem_attempt_held`
- **Mixed DOS + window + async:** `app_mixed_dos_async_window`,
  `app_async_cancel`, `app_cancel_reclaim`
- **ARexx error path:** `arexx_host_cmd_error` (nonzero `rm_Result1` → script RC)
- **Repeated graphics:** `gfx_win_repeat_transfer` (refresh + ClipBlit loop)
