# Operator Amiga development documentation library (inventory)

> **Audience:** ATestFramework agents and operators  
> **Status:** Living inventory — paths are **operator-local**, never committed as content  
> **Root (read-only):** `N:\Amiga\Development\Books`  
> **Rule:** Do not copy this collection into Git. Do not modify originals. Cite title,
> edition, chapter/API entry, and (where available) page or Autodoc NAME.

Derived requirements and concise citations live under `docs/reference/` and
defect reports. Binary books stay outside the repository.

## Primary developer references (prefer for API contracts)

| ID | Title / artefact | Edition / year | Form at root | Use for |
| --- | --- | --- | --- | --- |
| `RKRM-LI` | Amiga ROM Kernel Reference Manual: Libraries | 3rd (Beats et al.), 1990 | PDF + IA folder with `_djvu.txt` | Graphics/Intuition narrative; ScrollRaster / ReadPixel chapters |
| `RKRM-IA` | Amiga ROM Kernel Reference Manual: Includes & Autodocs | 3rd | PDF + IA folder `_djvu.txt` | Authoritative Autodoc NAME entries (`graphics.library/ReadPixel`, `ScrollRaster`, `ClipBlit`, …) |
| `RKRM-DEV` | Amiga ROM Kernel Reference Manual: Devices | 3rd | PDF | timer.device and other devices |
| `AHRM` | Amiga Hardware Reference Manual | 3rd | PDF + IA folder | Chipset / planar assumptions (not RTG) |
| `ADOS-M` | The AmigaDOS Manual | 3rd (Baker, Jesup, et al.), 1991 | IA folder `_djvu.txt` | Shell/`NEWSHELL`/`ENDSHELL`/`NEWCLI` command contracts |
| `ADOS-R` | Mastering AmigaDOS 3 Reference | Smiddy, 1993 | PDF | DOS command behaviour |
| `ADOS-S` | Mastering AmigaDOS Scripts | Smiddy, 1994 | PDF | Script / Shell edge cases |

## RTG / high-colour extensions (not in Books root; local toolchain)

| ID | Title / artefact | Location (operator host) | Use for |
| --- | --- | --- | --- |
| `P96-API` | Picasso96API.library Autodocs | ApolloCrossDev `Compilers/_archives/P96/autodocs/Picasso96API.doc` | Hi/TrueColor vs pen APIs; `p96ReadPixel` / bitmap rules |
| `CGX-H` | cybergraphics.library protos / headers | ApolloCrossDev archives; crosstools `include/cybergraphics*` | Constants / LVO shapes |
| `CGX-DOC` | **cybergraphics.library AutoDocs** (`cybergraphics.doc`) | Operator host: crosstools-rootfs `…/doc/cybergraphics.doc` (not under Books) | Return values, depth preconditions, `GetCyberMapAttr` NOTES/BUGS — see [`cgx-autodoc-requirements.md`](cgx-autodoc-requirements.md) |

Classic Books do **not** document Picasso96/CyberGraphX. RTG conclusions must
cite `P96-API` / `CGX-DOC` / `CGX-H` (or ApolloOS-specific docs), not RKRM alone.

## Secondary / language / ARexx

| ID | Title | Notes |
| --- | --- | --- |
| `AREXX-U` | Using ARexx on the Amiga (Abacus, 1992) | IA folder |
| `AREXX-C` | ARexx Cookbook (Callaway, 1992) | PDF |
| `AREXX-M` | Mastering Amiga ARexx (Overaa, 1993) | PDF |
| `C-ADV` / `C-BEG` / `C-COM` | Amiga C texts (Bleek et al., Schaun, Ramshaw) | Language examples; not OS contracts |
| `GFX-IO` | Amiga Graphics Inside and Out (1988) | Pre-RTG graphics tutorial |
| `MAP` | Mapping the Amiga (2nd, 1993) | Structures / offsets |
| `ADD` | ROM Kernel Reference Manual — The Coveted Addendum (2021) | Supplementary |
| `SASC` | SAS/C library docs | Compiler library, not AmigaOS |

## Text search aids

Several IA folders include `*_djvu.txt` OCR. Prefer those for citation text;
verify against Autodoc NAME lines when OCR is noisy.

## Epistemic labels (use in oracle tables)

| Label | Meaning |
| --- | --- |
| **Documented contract** | Stated in Autodocs / official manuals for the cited API |
| **Reference-system observation** | Measured on AmigaOS 3.x (or other reference), not a written guarantee |
| **Empirical tolerance** | Framework-chosen pass band (e.g. ≤512 B free delta) |
| **ApolloOS-specific** | Requirement or behaviour only claimed for ApolloOS / V4-SA |
| **Undocumented assumption** | Used by a test but not found in the library — must be flagged |
| **Invalid precondition** | Call site outside documented domain (e.g. planar plane peek on chunky BM) |
| **Version-dependent** | Autodoc BUGS / V1.2–V1.3 notes, or Kickstart-revision sensitive |
