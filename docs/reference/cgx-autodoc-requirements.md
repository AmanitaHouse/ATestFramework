# CyberGraphX AutoDoc — derived test requirements

> **Source (operator-local, not in Git):**  
> `~/.cache/crosstools-rootfs/opt/m68k-amigaos/m68k-amigaos/doc/cybergraphics.doc`  
> Inventory ID: **`CGX-DOC`** (supplements header-only `CGX-H`).  
> Do not copy the AutoDoc file into the repository; cite Autodoc NAME entries.

## Bitmap classification (`GetCyberMapAttr`)

| Requirement | Autodoc | Test implication |
| --- | --- | --- |
| Query attrs; do not assume `BitMap` fields | `GetCyberMapAttr` FUNCTION | Prefer CGX attrs over `Planes` / naive depth |
| Check **`CYBRMATTR_ISCYBERGFX` first** | NOTES | Fail closed / INCONCLUSIVE if not CyberGraphX before other attrs |
| Unknown attributes return **(−1L)** | NOTES | Reserved attrs must not be treated as real sizes |
| `CYBRMATTR_DEPTH` = bits per pixel | Attribute list | Compare with `GetBitMapAttr(BMA_DEPTH)` |
| Header: ISCYBERGFX returns **−1** if CyberGraphX bitmap | `cybergraphics.h` | Treat nonzero/−1 as CyberGraphX |

## `ReadRGBPixel` / `WriteRGBPixel`

| Requirement | Autodoc | Test implication |
| --- | --- | --- |
| Colour format **AARRGGBB** (8 bits each); no-alpha boards return AA=`00` | RESULT | Round-trip on low 24 bits; alpha may be 0 |
| **Only for screen depths > 8**; use classic `ReadPixel`/`WritePixel` on 8-bit | NOTES | Gate on `GetCyberMapAttr(DEPTH)` or `BMA_DEPTH`; else invalid precondition → INCONCLUSIVE |
| `WriteRGBPixel` returns **0** on success, **−1** if `(x,y)` outside RastPort | RESULT | OOB write must return −1; in-bounds write must return 0 |

## LockBitMap (low-level — avoid in routine oracles)

| Requirement | Autodoc | Test implication |
| --- | --- | --- |
| Check cybermap first; unlock promptly; no library calls while locked | NOTES | Not a routine suite oracle; ownership/lifecycle hazard |
| `LBMI_DEPTH` **BUG**: always 8 — use `GetCyberMapAttr` / `GetBitMapAttr` | BUGS | Do not oracle on LockBitMap depth tag |

## Suite mapping

| Case | Autodoc requirement exercised |
| --- | --- |
| `gfx_cgx_map_classify` | ISCYBERGFX → DEPTH / PIXFMT / BPPIX |
| `gfx_win_cgx_readrgb` | Write/Read AARRGGBB; Write result 0; depth>8 precondition |
| `gfx_cgx_write_oob` | WriteRGBPixel outside RastPort → −1 |
