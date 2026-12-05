# ApolloOS defect candidate — NewShell/EndShell unreclaimed memory

> **Status:** Open ApolloOS defect candidate (ADR-0012).  
> **ID:** `newshell_endshell_unreclaimed_53208`  
> **Classification:** ApolloOS defect candidate (not framework staging retention; not subsystem batch leak)

## 1. Summary

On physical ApolloOS (`apollo-v4-sa-phys-1`), each Workbench **`NewShell` → `EndShell`** cycle reduces `sysinfo.total_free` by a reproducible **−53208** bytes after the Shell window is verified absent. The same cycle on disposable **AmigaOS 3.1** (WinUAE A4000Test) reclaims to within the **512**-byte reclaim slack.

This accounts for the warm native-coverage cumulative loss of **−55152** bytes per successive full suite after a RexxMast-resident baseline (Shell-route extras ≈1–2 KiB above the NewShell quantum).

## 2. Reproduction (smallest)

1. Focus Workbench (backdrop click if window titles are empty).
2. `Workbench` → `Execute command…`
3. Enter `C:NewShell`, Return; confirm a Shell window appears.
4. In that Shell: `EndShell`, Return; confirm the Shell window is gone.
5. Read `sysinfo.total_free` (AmiGent) before step 3 and after step 4.

**Expected on ApolloOS:** Δ ≈ **−53208** (exact in isolation samples).  
**Expected on AmigaOS 3.1 disposable:** |Δ| ≤ **512**.

## 3. Exact measurements

### 3.1 ApolloOS physical

| Probe | Δ free (bytes) | Notes |
| --- | --- | --- |
| soft_prep only | **0**, **0** | Control |
| stage harness + delete (no execute) | **0**, **0**, **0** | Control |
| idle Shell-route (no batches) | **−53896** ×3 | Framework route without subsystems |
| NewShell → EndShell only | **−53208** ×3 | Dominant quantum |
| warm `all` successive step (r6) | **−55152** ×2 | Suite path after warm baseline |

Evidence (local): `.atestframework/.../leak-minimal-repro/`, `.../leak-isolation-55152-r3/`, `.../warm-campaign-ramt-r6/`.

### 3.2 Disposable AmigaOS 3.1 reference

| Probe | Δ free (bytes) | Window gone | Process still listed |
| --- | --- | --- | --- |
| NewShell → EndShell | −512, +48, −24 | yes ×3 | no ×3 |
| NewCLI → EndCLI | +24, −24, +48 | yes ×3 | no ×3 |

Environment: WinUAE (`A4000Test-shell-route-disposable.uae`), Kickstart **40.68**, `bsdsocket_emu=true`, AmiGent `127.0.0.1:16801`, CPU reported **68040**.

Evidence (local): `.atestframework/.../disposable-r92-a4000/evidence/newshell-reclaim-compare/COMPARE_SUMMARY.json`.

## 4. Process termination vs window disappearance

On the AmigaOS 3.1 reference, after `EndShell` / `EndCLI`:

- UI tree: Shell/CLI window **absent**
- AmiGent `tasks()`: matching Shell/CLI process **not still listed**
- Free memory returns to within reclaim slack

Therefore the reference does **not** show a “window closed but process retained” pattern. The ApolloOS loss occurs despite the same operator-visible EndShell completion used by ADR-0012 (Shell window absent; `shell_gone` true in minimal repro).

Physical AmiGent on `apollo-v4-sa-phys-1` currently refuses `tasks()` (requires amigentd protocol 6 / 1.4.0+). Process-list confirmation is therefore from the disposable reference; physical evidence is window absence + exact free-byte quantum.

NewCLI→EndCLI on the reference behaves like NewShell→EndShell (near-zero reclaim); the defect is not Shell-specific versus CLI on AmigaOS 3.1.

## 5. Controls / ruled out

| Hypothesis | Result |
| --- | --- |
| soft_prep / AMIGent resume churn | Δ 0 |
| Staging file write/delete without execute | Δ 0 |
| Subsystem batch API leak | Idle and NewShell-only reproduce without batches |
| RexxMast cumulative resident growth after warm baseline | NewShell-only has no RexxMast |
| Inflated reclaim slack / reboot / quarantine | Not used; slack remains 512 |

## 6. Framework role

ADR-0012 opens a new Shell per suite invocation. That **triggers** the OS retention; verified cleanup removes session-owned RAM drawers. Mitigation by Shell reuse would avoid the cycle but would not make EndShell reclaim on ApolloOS.

## 7. Regression preservation

| Artefact | Path |
| --- | --- |
| Constants + classifiers | `src/atestframework/newshell_reclaim.py` |
| Unit regression | `tests/unit/test_newshell_reclaim.py` |
| Fixture | `docs/discovery/fixtures/phase3-apolloos-native-coverage/newshell_reclaim_defect.json` |
| Live repro helper | `examples/scripts/newshell_reclaim_repro.py` |

## 8. Unresolved / follow-ups for OS developers

- Which allocator / console / Shell segment retains ≈53208 bytes on ApolloOS after EndShell?
- Does the same quantum appear for NewCLI→EndCLI on ApolloOS (physical)?
- Is the retention tied to CON: / console.device, Shell Process stack, or Workbench Execute?

Fixture JSON: [`fixtures/phase3-apolloos-native-coverage/newshell_reclaim_defect.json`](fixtures/phase3-apolloos-native-coverage/newshell_reclaim_defect.json).
