# ApolloOS — RTG window pixel readback contract

> **Audience:** ApolloOS / graphics triage  
> **Status:** Contract established; CGX RGB readback **PASS** on physical WB  
> **Suite cases:** `gfx_win_bitmap_attrs`, `gfx_rtg_api_presence`,
> `gfx_win_direct_readback`, `gfx_win_cgx_readrgb`  
> **Related:** host RGB display oracles (`gfx_win_host_*`)

## Applicable contracts

### Classic (pen) — RKRM Includes & Autodocs 3rd (`RKRM-IA`)

**Autodoc** `graphics.library/ReadPixel`:

- Returns pen **0..255**, or **−1** if that pixel cannot be read.
- Semantics assume combining **bitplanes** into a pen selector.

Applies to **planar / CLUT pen** RastPorts where `GetBitMapAttr(BMA_DEPTH) ≤ 8`
and the bitmap is not a hi/truecolour RTG format.

### RTG — Picasso96API (`P96-API`)

- Hi/TrueColor need RGB-oriented APIs (`p96ReadPixel` returns **ARGB**).
- Never trust raw `BitMap->Planes`; use `GetBitMapAttr` / `p96GetBitMapAttr`.
- If a P96 function is missing: try graphics.library with appropriate parameters.

### RTG — CyberGraphX (`CGX-H`)

- `ReadRGBPixel` / `WriteRGBPixel` / pixel-array APIs for RGB RastPorts.

## Physical observations (ApolloOS V4-SA Workbench window)

| Check | Result | Class |
| --- | --- | --- |
| `BitMap->Depth` field | **8** | Misleading if used alone |
| `GetBitMapAttr(BMA_DEPTH)` | **24** | Independently verified — truecolour depth |
| `GetBitMapAttr(BMA_FLAGS)` | 2 | Independently verified |
| `Picasso96API.library` | **absent** | Independently verified |
| `cybergraphics.library` | **present** | Independently verified |
| Classic `ReadPixel` after pen-1 `WritePixel` | **255** | Independently verified |
| Host RGB after pen/`RectFill` | Bright ink visible | Independently verified |

## Conclusion

1. **Do not dismiss** the ReadPixel discrepancy merely because host RGB drawing
   PASSes — but also **do not apply the classic pen Autodoc** once
   `GetBitMapAttr(BMA_DEPTH)` shows **24**. The pen contract is the wrong API
   class for this Workbench window.
2. **Applicable readback contract** on this target: **CyberGraphX**
   `ReadRGBPixel`/`WriteRGBPixel` (CGX present; P96 absent). Classic
   `gfx_win_direct_readback` is **INCONCLUSIVE** (`classic_pen_N/A`) for this
   screen — invalid *API class*, not a waived OS failure.
3. Host RGB remains a valid **independent display** oracle; CGX ReadRGBPixel is
   the **documented RTG readback** oracle — physical result
   `c1=0x00ffffff` / `c0=0x00000000` (**PASS**).
4. Trusting `BitMap->Depth==8` alone was an **undocumented / invalid
   assumption** for RTG (`P96-API` bitmap rules). Corrected via
   `gfx_win_bitmap_attrs`.
