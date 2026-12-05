# ApolloOS defect candidate — NewShell/EndShell unreclaimed memory

> **Audience:** ApolloOS developers (triage)  
> **Status:** Open defect candidate — **known failing** reclaim regression  
> **ID:** `newshell_endshell_unreclaimed_53208`  
> **Classification:** ApolloOS defect candidate  
> **Framework:** ATestFramework ADR-0012 Shell-route  

**Oracle (PASS criterion):** after verified open→end with the window absent,
`|Δ sysinfo.total_free| ≤ 512`. Reproduction of −53208 / −53224 is **not** PASS.

### Documentation cross-reference

| Item | Citation | Epistemic class |
| --- | --- | --- |
| Open Shell | `ADOS-M` *The AmigaDOS Manual* 3rd ed., command **NEWSHELL** (~p. 120): invokes new interactive Shell; **NEWCLI** same effect | **Documented contract** (lifecycle open) |
| Close Shell | Same manual **ENDSHELL** / **ENDCLI** (~pp. 82–83): ends a Shell process / closes Shell window | **Documented contract** (lifecycle close) |
| Reclaim ≤512 B | Not stated in AmigaDOS Manual or RKRM Autodocs | **Empirical tolerance**; AmigaOS 3.1 reclaim = **reference-system observation** |
| −53208 delta | Measured on ApolloOS V4-SA | **ApolloOS-specific** defect candidate vs reference |

Operator library: `N:\Amiga\Development\Books` —
`docs/reference/amiga-dev-library-inventory.md`.

---

## 1. Summary

On physical ApolloOS (V4-SA), each Workbench **`NewShell` → `EndShell`** or
**`NewCLI` → `EndCLI`** cycle leaves ≈**53 KiB** unreclaimed in
`sysinfo.total_free` after the window is gone. Disposable **AmigaOS 3.1**
(WinUAE) reclaims to within 512 bytes for both Shell and CLI.

## 2. Reproduction

1. Focus Workbench.  
2. `Workbench` → `Execute command…`  
3. `C:NewShell` (or `C:NewCLI`) — observe full command text — Return.  
4. `EndShell` (or `EndCLI`) — observe text — Return — confirm window gone.  
5. Compare `sysinfo.total_free` before step 3 and after step 4.

Fail-closed if command text is missing before Return or the window remains.

## 3. Measurements

| Probe | Environment | Δ free (bytes) | Reclaim oracle |
| --- | --- | --- | --- |
| NewShell → EndShell | ApolloOS physical | **−53208** ×3 | **FAIL** |
| NewCLI → EndCLI | ApolloOS physical | **−53224** ×3 | **FAIL** |
| NewShell → EndShell | AmigaOS 3.1 disposable | −512, +48, −24 | **PASS** |
| NewCLI → EndCLI | AmigaOS 3.1 disposable | +24, −24, +48 | **PASS** |

Controls (ApolloOS): soft_prep Δ0; stage+delete without execute Δ0.

## 4. Process vs window

| Environment | Window gone | Process still listed |
| --- | --- | --- |
| AmigaOS 3.1 disposable | yes | no (`tasks()`) |
| ApolloOS physical | yes | **unverified** (no AmiGent upgrade for task list) |

## 5. Environment (physical ApolloOS)

| Field | Value |
| --- | --- |
| Board | V4-SA |
| CPU | 68080 |
| OS | ApolloOS |
| Kickstart | 51.51 |
| Workbench | 40.0 |
| exec | 51.3 |
| graphics | 45.1 |
| bsdsocket | 4.57 |

Reference: WinUAE A4000Test, Kickstart 40.68, `bsdsocket_emu=true`.

## 6. Asks for ApolloOS developers

- What retains ≈53208 bytes after EndShell with the window gone?  
- CON: / console.device / Shell segment involvement?

## 7. Framework handling (not a fix for the OS)

- Permanent regression oracle: reclaim ≤512 B (`src/atestframework/newshell_reclaim.py`).  
- Known-failing evidence retained; diagnostic quanta are not pass criteria.  
- Routine testing uses a dedicated reusable Shell titled **`ATEST-FW`**; intentional
  residency is recorded in `shell_residency` and is **not** part of
  `normal_cleanup_ok` (staging/RUN_ROOT only).  
- Recheck this defect when an updated ApolloOS build is available.

## 8. Artefacts

| Artefact | Path |
| --- | --- |
| This report | `docs/discovery/phase3-apolloos-newshell-reclaim-defect.md` |
| Fixture | `docs/discovery/fixtures/phase3-apolloos-native-coverage/newshell_reclaim_defect.json` |
| Oracle + unit test | `src/atestframework/newshell_reclaim.py`, `tests/unit/test_newshell_reclaim.py` |
| Live reproducer | `examples/scripts/newshell_reclaim_repro.py` |
