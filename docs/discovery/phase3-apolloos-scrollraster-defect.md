# ApolloOS defect candidate — ScrollRaster negative-dy loses ink

> **Audience:** ApolloOS developers (triage)  
> **Status:** Open reproducible defect candidate (retained)  
> **ID:** `gfx_scroll_raster_destroys_ink`  
> **Classification:** ApolloOS defect candidate  
> **Framework:** ATestFramework ADR-0012 Shell-route  
> **Suite case:** `gfx_scroll_raster` (catalogue remains; known failing)  
> **Standalone reproducer:** `native/scrollraster-repro/`  
> **Runner:** `examples/scripts/scrollraster_repro_run.py`

**Oracle (PASS criterion, Autodocs):** after explicit `InitRastPort` /
`SetAPen`/`SetBPen`/`SetDrMd(JAM2)`/`SetWriteMask`, paint marker `(20,16)`
inside scroll rect `0,0–39,23` and exterior sentinel `(50,28)` outside it;
`ScrollRaster(rp, dx, dy, …)`; `WaitBlit`; then:

| Check | Expectation |
| --- | --- |
| Displaced | `ReadPixel(20-dx, 16-dy)==1` and matching planar bit (depth-1) |
| Vacated | `ReadPixel(20,16)==0` and planar bit 0 (filled with BPen) |
| Exterior | `ReadPixel(50,28)==1` unchanged |

Positive `dx` scrolls content left; positive `dy` scrolls content up.

### Documentation cross-reference

| Item | Citation | Epistemic class |
| --- | --- | --- |
| Contract | `RKRM-IA` Autodoc `graphics.library/ScrollRaster` (Includes & Autodocs 3rd): move bits by `(dx,dy)` toward `(0,0)`; vacated filled with `BPen`; `dx`/`dy` may be positive, zero, or negative | **Documented contract** |
| Narrative / examples | `RKRM-LI` Libraries 3rd (Beats), scrolling section (OCR index ~pp. 593, 612); example `ScrollRaster(rp,-1,-1)` shifts down and right | Documented |
| Version note | Same Autodoc BUGS: V1.2/V1.3 SuperBitMap left/right TmpRas leak; damage list not updated for simple-refresh | **Version-dependent** (not the ApolloOS offscreen failure mode) |
| AmigaOS 3.1 PASS | Disposable WinUAE KS 40.68 | **Reference-system observation** |
| Operator library | `N:\Amiga\Development\Books` — see `docs/reference/amiga-dev-library-inventory.md` | — |

---

## 1. Summary

On physical ApolloOS (V4-SA), **offscreen** depth-1 `BitMap` `ScrollRaster`
**fails when `dy < 0`** (content should move down): the source is vacated
(`ReadPixel` and planar bit both 0) but the Autodocs destination never
receives ink. Horizontal-only and non-negative-`dy` offscreen scrolls **PASS**.
The **same source** (`scrollraster_repro.c`) built as a **68020** binary for
disposable **AmigaOS 3.1** (WinUAE A4000, KS 40.68) **PASSes all 12 cases**
(offscreen + window). ApolloOS physical used the **68080** build of that
source — not a bit-identical binary.

Window RastPorts on ApolloOS use an 8-bit RTG/SAGA bitmap: `ReadPixel` does
not round-trip the marker (`pre_src_rp=0`, post values like 170). Window
behaviour was therefore **inconclusive** under direct ReadPixel (invalid
precondition for that oracle); classic depth-2 window on AmigaOS 3.1 PASSes.

## 2. Minimal reproducer

Source: [`native/scrollraster-repro/scrollraster_repro.c`](../../native/scrollraster-repro/scrollraster_repro.c)

- Explicit `InitRastPort`, pens, `JAM2`, write mask; `WaitBlit` before inspect.
- Offscreen: `AllocBitMap` 64×32×1; planar bit check on `Planes[0]`.
- Window: borderless simple-refresh; planar check only if `Depth==1`.
- Offsets: `(±5,0)`, `(0,±3)`, `(±5,±3)`.

Build: `make compile` in `native/scrollraster-repro` (68080 + 68020 binaries).

## 3. Measurements

### 3.1 Offscreen (authoritative)

| dx | dy | ApolloOS physical | AmigaOS 3.1 disposable |
| --- | --- | --- | --- |
| +5 | 0 | PASS | PASS |
| −5 | 0 | PASS | PASS |
| 0 | +3 | PASS | PASS |
| 0 | **−3** | **FAIL** (vacate=1 displace=0; planar agrees) | PASS |
| −5 | **−3** | **FAIL** (vacate=1 displace=0; planar agrees) | PASS |
| +5 | +3 | PASS | PASS |

ApolloOS FAIL detail (`dy=-3`): `post_src_rp=0 post_dst_rp=0` and
`post_src_pl=0 post_dst_pl=0` — ink destroyed, not moved. Exterior sentinel
remains 1 (scroll-rect exterior OK).

### 3.2 Window

| Target | Bitmap depth | Plane check | Result |
| --- | --- | --- | --- |
| ApolloOS physical | 8 (RTG) | no | Window scroll under **host RGB** PASSes (±dy); classic `ReadPixel` pen mismatch is a **separate** RTG contract issue (`phase3-apolloos-rtg-readpixel-contract.md`) |
| AmigaOS 3.1 disposable | 2 | no | **6/6 PASS** via ReadPixel |

## 4. Environment

| Item | ApolloOS physical | AmigaOS 3.1 disposable |
| --- | --- | --- |
| OS | KS **51.51**, WB **40.0**, exec **51.3**, V4-SA 68080 | KS **40.68**, WB 40.x, 68040 WinUAE |
| Route | ADR-0012 Shell-route (`ATEST-FW`) | amigentd EXEC + RAM scratch |
| Binary | `scrollraster_repro` (`-m68080`) | `scrollraster_repro_68020` (`-m68020`) |
| Same source | yes | yes |
| Bit-identical | no (CPU flavour differs) | no |
| SHA-256 (68080) | `53a6fc9179943639a4222186084e839876c49fbbf37332e15fb1f2a138379580` | — |

Evidence fixtures:
`docs/discovery/fixtures/phase3-apolloos-native-coverage/scrollraster_*.txt` /
`scrollraster_defect.json`.

## 5. Relation to suite case

Suite `gfx_scroll_raster` uses `ScrollRaster(-5,-3,…)` on an offscreen
`RastPort` — the **confirmed failing quadrant**. Retain as known failing;
do not weaken the Autodocs oracle.

## 6. Separation from NewShell reclaim

| ID | Status |
| --- | --- |
| `newshell_endshell_unreclaimed_53208` | Known failing; **not** re-opened |
| `gfx_scroll_raster_destroys_ink` | This candidate — negative-`dy` offscreen ScrollRaster |

## 7. Suggested developer focus

`graphics.library` `ScrollRaster` blit path for **negative `dy`** on
layer-less / offscreen bitmaps (copy then BPen fill). Positive `dy` and
pure `dx` already match Autodocs on the same ApolloOS build. Compare with
working `BltBitMap` path (`gfx_blit_*` suite cases PASS).
