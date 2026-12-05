# Documentation-led coverage milestone (catalogue 118)

> **Status:** Accepted expansion after 108-case + Books/CGX-DOC traceability  
> **Evidence:** `.atestframework/…/docs-led-expansion/RESULT.json` (local); fixture below  
> **Known fails retained:** `gfx_scroll_raster`, NewShell reclaim (not re-run / not reopened)

## Subsystem report (physical, ADR-0012 Shell-route)

| Subsystem | Result | PASS | FAIL | Known failing | INCONCLUSIVE |
| --- | --- | --- | --- | --- | --- |
| exec | PASS | 13/13 | 0 | — | — |
| dos | PASS | 21/21 | 0 | — | — |
| intuition | PASS | 16/16 | 0 | — | — |
| graphics | SUITE_FAIL (known only) | 25 (+1 incon) | 1 | `gfx_scroll_raster` | `gfx_win_direct_readback` |
| arexx | PASS | 10/10 | 0 | — | — |

Unexpected FAIL: **none**.

## Documentation sources used this wave

| ID | Use |
| --- | --- |
| `CGX-DOC` | `cybergraphics.doc` — ISCYBERGFX-first classify; RGB depth>8; WriteRGBPixel 0/−1 |
| `RKRM-IA` / dos Autodocs | DeleteFile/IoErr, NameFromLock, SetFileDate ownership |
| `RKRM-IA` exec | AllocMem NULL on failure; AllocSignal/FreeSignal |
| Intuition LockPubScreen | NULL = default public screen; RefreshWindowFrame lifecycle |
| ARexx / Exec ports | FindPort absent → NULL |

Derived CGX requirements: [`docs/reference/cgx-autodoc-requirements.md`](../reference/cgx-autodoc-requirements.md).

## New cases (this wave)

- Graphics: `gfx_cgx_map_classify`, `gfx_cgx_write_oob` (+ tightened `gfx_win_cgx_readrgb` write rc)
- DOS: `dos_ioerr_delete_missing`, `dos_namefromlock`, `dos_setfiledate`
- Exec: `exec_allocmem_fail`, `exec_signal_free`
- Intuition: `intui_lockpub_default`, `intui_refresh_frame`
- ARexx: `arexx_findport_absent`
