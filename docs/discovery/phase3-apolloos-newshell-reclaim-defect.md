# ApolloOS defect candidate — NewShell/EndShell unreclaimed memory

> **Status:** Open ApolloOS defect candidate (ADR-0012)  
> **ID:** `newshell_endshell_unreclaimed_53208`  
> **Classification:** ApolloOS defect candidate

## 1. Oracle (correct behaviour)

After a verified `NewShell` / `NewCLI` → `EndShell` / `EndCLI` cycle with the
Shell/CLI **window absent**:

\[
|\Delta\,\mathtt{sysinfo.total\_free}| \le 512
\]

The permanent regression oracle asserts **reclamation within 512 bytes**. It does
**not** treat reproduction of −53208 as success.

## 2. Diagnostic evidence (not pass criteria)

| Observation | Δ free (bytes) |
| --- | --- |
| ApolloOS NewShell → EndShell | **−53208** (exact ×3) |
| ApolloOS NewCLI → EndCLI | **−53224** (exact ×3; within 512 of −53208) |
| ApolloOS idle Shell-route | −53896 ×3 |
| ApolloOS warm `all` step (r6) | −55152 ×2 |

These quanta document the open defect only. NewCLI matches NewShell retention on ApolloOS.

## 3. Reproduction

1. Focus Workbench (backdrop click if titles empty).  
2. `Workbench` → `Execute command…`  
3. Type `C:NewShell` (or `C:NewCLI`); **observe complete text** in screen text; Return.  
4. In the new window: `EndShell` (or `EndCLI`); verify text; Return; confirm window gone.  
5. Measure `sysinfo.total_free` before step 3 and after step 4.

Fail-closed: if command text is not observed before Return, or the window remains, halt.

Live helper: `examples/scripts/newshell_reclaim_repro.py`  
(`--require-oracle` for routine regression exit status).

## 4. Reference comparison (AmigaOS 3.1 disposable)

| Probe | Δ free | Window gone | Process still listed |
| --- | --- | --- | --- |
| NewShell → EndShell | −512, +48, −24 | yes | no |
| NewCLI → EndCLI | +24, −24, +48 | yes | no |

Environment: WinUAE `A4000Test-shell-route-disposable.uae`, Kickstart **40.68**,
`bsdsocket_emu=true`, AmiGent `127.0.0.1:16801`. **Passes reclaim oracle.**

## 5. Physical NewCLI and process termination

- Physical **NewCLI → EndCLI**: **−53224** ×3; window gone; fails reclaim oracle;
  diagnostic match to the NewShell quantum (Δ16 B).
- **Process termination on physical ApolloOS is unverified.** This investigation
  does **not** upgrade AmiGent solely for a task list. Window absence is
  established; process absence is confirmed on the disposable reference only.

## 6. Environment / versions (physical)

| Field | Value |
| --- | --- |
| OS | ApolloOS |
| Board | V4-SA |
| CPU | 68080 |
| Kickstart | 51.51 |
| Workbench (Version) | 40.0 (`Kickstart 51.51, Workbench 40.0`) |
| exec | 51.3 |
| graphics | 45.1 |
| bsdsocket | 4.57 |

Local evidence: `.atestframework/.../newcli-reclaim-versions/`.

## 7. Controls

| Control | Result |
| --- | --- |
| soft_prep only | Δ 0 |
| stage + delete (no execute) | Δ 0 |
| Subsystem batches | not required |
| RexxMast | not required for NewShell quantum |

## 8. Framework mitigation (routine regression)

Repeated NewShell→EndShell burns ≈53 KiB per suite on ApolloOS. For routine
regression, prefer **Shell reuse**:

- Environment: `ATEST_REUSE_SHELL=1`, or  
- Adapter flag: `PhysicalNativeCoverageAdapter(reuse_shell=True)`

The Shell-route then parks on `SYS:` after deleting session-owned drawers and
**leaves the Shell resident** for the next invocation. Staging/RUN_ROOT absence
remains the normal-cleanup criterion.

Measured smoke (idle harness): first invocation with no resident Shell still pays
open cost; a successive reuse cycle measured **Δ ≈ −3296 B** (not −53208).

## 9. Artefacts

| Artefact | Path |
| --- | --- |
| Oracle + diagnostics | `src/atestframework/newshell_reclaim.py` |
| Unit regression | `tests/unit/test_newshell_reclaim.py` |
| Fixture | `docs/discovery/fixtures/phase3-apolloos-native-coverage/newshell_reclaim_defect.json` |
| Live reproducer | `examples/scripts/newshell_reclaim_repro.py` |

## 10. Asks for ApolloOS developers

- What retains ≈53208 bytes after EndShell with the window gone?  
- Does NewCLI match NewShell on ApolloOS?  
- CON: / console.device / Shell segment involvement?
