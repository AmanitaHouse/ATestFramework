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

## 7. Developer handover (2026-12-13)

Further measurement is deferred until a candidate `graphics.library` build
is available. The public frozen tree now supplies a source hypothesis. It
is not established that Kickstart 51.51 was built from that file.

### Expected

Autodocs `graphics.library/ScrollRaster`: bits move by `(dx,dy)` towards
`(0,0)`. Positive `dy` moves content up. Negative `dy` moves content down.
The vacated area is filled with `BPen`. A depth-1 marker at `(20,16)` inside
rectangle `(0,0)-(39,23)` must be readable at `(20-dx,16-dy)` after the
call, and `(20,16)` must read as pen 0. The exterior pixel `(50,28)` stays 1.

### Observed

On ApolloOS, offscreen depth-1, `dy < 0` clears the source and leaves the
destination empty. Planar bit 0 agrees with `ReadPixel`. The exterior pixel
stays 1.

| dx | dy | Destination | ApolloOS offscreen | AmigaOS 3.1 offscreen |
| --- | --- | --- | --- | --- |
| +5 | 0 | (15,16) | pass | pass |
| −5 | 0 | (25,16) | pass | pass |
| 0 | +3 | (20,13) | pass | pass |
| 0 | −3 | (20,19) | source 0, destination 0 | source 0, destination 1 |
| −5 | −3 | (25,19) | source 0, destination 0 | source 0, destination 1 |
| +5 | +3 | (15,13) | pass | pass |

The same C source passes all 12 offscreen and window cases on AmigaOS 3.1.
ApolloOS window `ReadPixel` does not round-trip on the 8-bit RTG bitmap;
that is a separate observation. Host-RGB window scrolling was already
recorded as passing.

### Build and hardware

| | ApolloOS | AmigaOS 3.1 |
| --- | --- | --- |
| Machine | V4-SA, 68080 | Disposable WinUAE A4000, 68040 |
| System | Kickstart 51.51, Workbench 40.0, exec 51.3 | Kickstart 40.68 |
| Binary | `scrollraster_repro`, `-m68080` | `scrollraster_repro_68020`, `-m68020` |
| SHA-256 | `53a6fc9179943639a4222186084e839876c49fbbf37332e15fb1f2a138379580` | not the same binary |

Reproducer: [`native/scrollraster-repro/`](../../native/scrollraster-repro/).

### Hypothesis

In the frozen ApolloOS tree, `rom/graphics/scrollraster.c` copies with
`MoveRaster` and then `RectFill`s the vacated strip. For `dy < 0` that
strip is the top of the rectangle. With this reproducer and `dy = -3`,
the marker at y=16 is outside that strip, so the trailing fill does not
explain a cleared source and an empty destination. The suspected fault is
the downward `MoveRaster` on a layer-less bitmap. This is a hypothesis.
`BltBitMap` catalogue cases already pass, which points away from a general
blitter failure.

No ScrollRaster issue was present before this handover. It is now
[ApolloTeam-dev/ApolloOS#169](https://github.com/ApolloTeam-dev/ApolloOS/issues/169).
Pull requests on that repository are disabled. NewShell
`newshell_endshell_unreclaimed_53208` also has no issue there. It stays
recorded and is not being retested or re-filed.
