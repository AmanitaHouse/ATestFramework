# Native coverage oracle ↔ documentation traceability

> Concise map from catalogue cases to the operator documentation library.
> Inventory IDs: [`amiga-dev-library-inventory.md`](amiga-dev-library-inventory.md).
> Catalogue size at last update: **138** (see `EXPECTED_CASES`).
> Full-campaign accounting: [`../discovery/phase3-apolloos-full-catalogue-accounting.md`](../discovery/phase3-apolloos-full-catalogue-accounting.md).

## Graphics (selected)

| Case | Documented requirement | Citation | Epistemic class | Notes |
| --- | --- | --- | --- | --- |
| `gfx_scroll_raster` | After `ScrollRaster(rp,dx,dy,…)`, bits move by `(dx,dy)` toward `(0,0)`; vacated area `RectFill`ed with `BPen`; `dx`/`dy` may be negative | `RKRM-IA` Autodoc `graphics.library/ScrollRaster`; `RKRM-LI` Libraries ch. scrolling (~pp. 593, 612 OCR) | **Documented contract** | Known FAIL on ApolloOS offscreen `dy<0`. AmigaOS 3.1 disposable = **reference-system observation** PASS |
| `gfx_win_host_scroll` / `_neg` | Same Autodoc; observed via host RGB | `RKRM-IA` ScrollRaster + host sample | Contract + **empirical** host oracle | Window `dy<0` PASS under host RGB |
| `gfx_win_direct_readback` | Classic pen `ReadPixel` only when `GetBitMapAttr(BMA_DEPTH)≤8` | `RKRM-IA` ReadPixel | Documented for pens; **INCONCLUSIVE** on WB (`BMA_DEPTH=24`) | Do not use `BitMap->Depth` alone (`P96-API` bitmap rules) |
| `gfx_cgx_map_classify` | `GetCyberMapAttr`: ISCYBERGFX first; DEPTH/PIXFMT/BPPIX | `CGX-DOC` GetCyberMapAttr | **Documented contract** | Physical: is≠0 depth=24 pixfmt=9 (RGB24) bpp=3 |
| `gfx_win_cgx_readrgb` | AARRGGBB Read/Write; Write returns 0; **only depth>8** | `CGX-DOC` ReadRGBPixel / WriteRGBPixel | **Documented RTG contract** | PASS `wr=0` white↔black |
| `gfx_cgx_write_oob` | WriteRGBPixel outside RastPort → **−1** | `CGX-DOC` WriteRGBPixel RESULT | Documented error handling | PASS `oob=-1` |
| `gfx_win_host_draw` / `_clear` / `_line` / `_text` | Drawing APIs leave visible ink; host luminance is framework oracle | `RKRM-IA` RectFill / Move / Draw / Text | Contract for draw; host threshold = **empirical tolerance** | |
| `gfx_win_host_blt` | Layer-aware blit for windows | `RKRM-IA` Autodoc `graphics.library/ClipBlit` (“Calls BltBitMap after accounting for windows”) | **Documented contract** | Raw `BltBitMap` on `wrp->BitMap` = **invalid precondition** for layered windows |
| `gfx_blit_copy` / offscreen | `BltBitMap` on planar/friend bitmaps | `RKRM-IA` BltBitMap | Documented contract | |
| `gfx_win_bitmap_attrs` | Query depth/flags via `GetBitMapAttr`; do not trust raw plane pointers on RTG | `RKRM-IA` GetBitMapAttr; `P96-API` `--bitmaps--` | Documented + RTG extension | |
| `gfx_rtg_api_presence` | Presence of Picasso96API / cybergraphics | `P96-API` / `CGX-H` | Observation of installed RTG stack | Not a Books Autodoc |

### RTG ReadPixel contract (established on physical WB)

| Source | Statement |
| --- | --- |
| `RKRM-IA` ReadPixel | Pen selector; 0..255 or −1 — **planar/CLUT class** |
| `P96-API` | Hi/TrueColor → RGB APIs; query attrs, do not trust `Planes` / naive depth |
| `CGX-H` | `ReadRGBPixel` / `WriteRGBPixel` for CyberGraphX RastPorts |
| Independently verified | `BMA_DEPTH=24`, `bm->Depth=8` (misleading), **CGX=yes**, **P96=no**; classic ReadPixel→255; host RGB still sees ink |

**Conclusion:** Host RGB PASS does not waive readback analysis. On this WB the
**applicable** readback contract is **CGX ReadRGBPixel**, not classic pens.
Classic `ReadPixel` is the wrong API class (`INCONCLUSIVE`), not a waived OS
defect. See `docs/discovery/phase3-apolloos-rtg-readpixel-contract.md`.

## DOS / Shell (selected)

| Case / defect | Documented requirement | Citation | Epistemic class |
| --- | --- | --- | --- |
| `newshell_endshell_unreclaimed_53208` | `NEWSHELL`/`NEWCLI` open an interactive Shell; `ENDSHELL`/`ENDCLI` end that Shell process | `ADOS-M` Commands: NEWSHELL (~p. 120), ENDSHELL (~p. 83) | **Documented** open/close behaviour only |
| Same defect oracle | `\|Δ total_free\| ≤ 512` after EndShell | — | **Empirical tolerance**; AmigaOS 3.1 reclaim = **reference-system observation**. **Undocumented** in AmigaDOS Manual as a numeric reclaim guarantee |
| `dos_*` FH/lock/ExNext/SetProtection/SetComment | dos.library Autodocs / AmigaDOS Manual file ops | `RKRM-IA` dos Autodocs; `ADOS-M` | Documented contracts |
| `dos_ioerr_delete_missing` | Failed DeleteFile → FALSE + IoErr | dos Autodocs / AmigaDOS error model | Documented error handling |
| `dos_namefromlock` | NameFromLock then UnLock | dos Autodocs | Ownership / lifecycle |
| `dos_setfiledate` | SetFileDate + Examine DateStamp | dos Autodocs | Lifecycle |
| `exec_allocmem_fail` | AllocMem may return NULL | `RKRM-IA` AllocMem | Error handling |
| `exec_signal_free` | AllocSignal / FreeSignal | `RKRM-IA` signals | Resource ownership |
| `intui_lockpub_default` | LockPubScreen(NULL) default pub screen | Intuition Autodocs | Ownership unlock |
| `intui_refresh_frame` | RefreshWindowFrame on open window | Intuition Autodocs | Lifecycle |
| `arexx_findport_absent` | FindPort unknown → NULL | Exec FindPort | Error path |
| `arexx_ipc_putget_reply` | Named ports PutMsg/GetMsg/ReplyMsg | Exec message ports (baseline) | Interprocess messaging |
| `arexx_host_cmd_exchange` / `_result` | ADDRESS host receives `RexxMsg`; `rm_Result1` + RESULT argstring; script RC/RESULT | `RKRM-IA` rexxsyslib / ARexx host | Genuine ARexx IPC |
| `arexx_host_cmd_error` | Host `rm_Result1≠0` → script nonzero RC / error SAY | ARexx host RESULT contract | Application error response |
| `exec_allocmem_fail` | AllocMem NULL when `req > MEMF_LARGEST`; unexpected success must leave reserve | `RKRM-IA` AllocMem/AvailMem + **ADR-0003** | `req=largest+1` only if `largest < free−reserve`; else **INCONCLUSIVE** |
| `exec_sem_contention` / `_attempt_held` | ObtainSemaphore serialises; AttemptSemaphore fails while held | `RKRM-IA` SignalSemaphore | Concurrent Exec |
| `app_mixed_dos_async_window` / `_cancel` / `_reclaim` | DOS under live window + pending SendIO; AbortIO cancel; reclaim | Devices + Intuition + dos | Mixed workload / cancellation |
| `gfx_win_repeat_transfer` | Repeated RectFill/ClipBlit/RefreshWindowFrame | graphics Autodocs | Repeated window transfers |
| `exec_msg_two_workers` | Concurrent PutMsg → two GetMsg | Exec MsgPort | Concurrent Exec |
| `timer_abortio` / `async_abortio` | Pending CheckIO; AbortIO; WaitIO; `io_Error==IOERR_ABORTED`; elapsed ≪ request | `RKRM-IA` AbortIO; `exec/errors.h` | Strengthened AbortIO oracle |
| `timer_iocmd_nocmd` | Unsupported `io_Command` → `IOERR_NOCMD` | `exec/errors.h` / Devices | Documented error path |
| `async_abort_peer_overlap` | Abort long request while peer short request completes | AbortIO + concurrent IORequest | Device concurrent lifecycle |
| `async_checkio_pending` | CheckIO while pending → NULL | Exec CheckIO | Devices |
| `dos_seek_past_eof` | Seek beyond EOF reject **or** Read=0 | dos Seek/Read | Version-dependent boundary (both OK) |
| `dos_read_empty` / `dos_excl_blocks_delete` | Empty Read=0; exclusive lock blocks DeleteFile | dos Autodocs | Boundary / ownership |

## Undocumented assumptions still in suite (flagged)

- ATEST-FW Shell residency ≠ target `normal_cleanup_ok` (framework operational, not OS Autodoc).
- Host RGB luminance thresholds (nonzero > 24, fraction of samples) — empirical.
- Forced `SetRGB4` pens 0/1 black/white for host oracles — test harness setup, not OS requirement.
- NewShell 512 B reclaim band — empirical / reference-derived, not `ADOS-M`.
