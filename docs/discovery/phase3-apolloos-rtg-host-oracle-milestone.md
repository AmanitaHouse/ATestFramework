# ApolloOS native coverage — RTG/SAGA host RGB oracle milestone

> **Audience:** ATestFramework operators and ApolloOS triage  
> **Status:** Accepted coverage milestone (108 catalogue cases; grew with CGX attrs)  
> **Framework:** ADR-0012 Shell-route (`reuse_shell=True`)  
> **Evidence:** [`fixtures/phase3-apolloos-native-coverage/rtg_host_oracle_milestone.json`](fixtures/phase3-apolloos-native-coverage/rtg_host_oracle_milestone.json)  
> **Target:** ApolloOS KS 51.51 / WB 40.0 / exec 51.3 / V4-SA (physical)

## Summary

Window RastPort drawing on depth-8 RTG/SAGA cannot use `ReadPixel` as a
PASS/FAIL oracle (`pre=255` — **invalid precondition → INCONCLUSIVE**, not an
OS failure). Independent host RGB capture (`host_req.gfx_sample` /
`host_ack.gfx_sample`) while the window remains open is the reliable readback.

Established against independently observed screen output:

| Case | Result | Notes |
| --- | --- | --- |
| `gfx_win_bitmap_attrs` | PASS | `BMA_DEPTH=24` (truecolour); `bm->Depth=8` misleading |
| `gfx_rtg_api_presence` | PASS | P96=no, CGX=yes |
| `gfx_win_direct_readback` | INCONCLUSIVE | Classic pen N/A at `BMA_DEPTH=24` — see ReadPixel contract note |
| `gfx_win_cgx_readrgb` | PASS | `WriteRGBPixel`/`ReadRGBPixel` `0xffffff`↔`0` — [`phase3-apolloos-rtg-readpixel-contract.md`](phase3-apolloos-rtg-readpixel-contract.md) |
| `gfx_win_host_draw` | PASS | `RectFill` bright (pens forced B/W) |
| `gfx_win_host_clear` | PASS | pen-0 clear → dark |
| `gfx_win_host_clip` | PASS | clipped fill visible |
| `gfx_win_host_scroll` | PASS | `ScrollRaster` +dy, ink remains |
| `gfx_win_host_scroll_neg` | PASS | Window `dy<0` (content down) — ink remains |
| `gfx_win_host_line` | PASS | `Move`/`Draw` band |
| `gfx_win_host_text` | PASS | `Text` ink |
| `gfx_win_host_blt` | PASS | `ClipBlit` window→window transfer |
| `gfx_win_refresh` | PASS | `RefreshWindowFrame` completes |

Known retained failure (unchanged; not reopened): `gfx_scroll_raster`
(`gfx_scroll_raster_destroys_ink`, **offscreen** `dy<0`). Window `dy<0`
under host RGB **PASSes**, so the retained defect remains offscreen-scoped.

Independently verified: RTG window `ScrollRaster` negative-dy path does not
reproduce the offscreen ink-loss failure under host observation.

## Preconditions classified correctly

- Depth-mismatched 1-bit→8-bit `BltBitMap` into an RTG window is **not** used
  as an OS-failure oracle.
- Raw `BltBitMap` on `wrp->BitMap` bypasses layers; the valid window transfer
  precondition is **`ClipBlit`** (or equivalent layer-aware path).
- Workbench palette pens are forced black/white via `SetRGB4` for the host
  sample window so luminance thresholds are meaningful.

## Shell-route note

Successive `host_req.gfx_sample` bodies within one suite are keyed by full
request text (including case id) so rewritten samples are not skipped when the
host never observes a gap between delete and rewrite.
