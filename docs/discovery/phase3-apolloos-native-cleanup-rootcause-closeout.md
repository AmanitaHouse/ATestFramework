# Phase 3 — Staging-lock root cause and warm cleanup recovery (close-out)

> **Status:** Root cause identified and corrected. Functional **74/74 × 3** warm
> results remain accepted; cleanup and memory recovery were unresolved and are
> now addressed for the staging-lock class. ADR-0012 Shell-route only.

## 1. Acceptance

| Item | Status |
| --- | --- |
| Functional 74/74 × 3 (prior warm) | **Accepted / retained** |
| Cleanup / memory recovery | Were unresolved; staging-lock root cause corrected below |
| AmigaDOS 25/25, native 48/48, campaign 71/71 × 5 | Retained |

## 2. AppMessage ownership correction

Workbench owns `wa_Lock` / `wa_Name` on AppWindow `AppMessage`s. The temporary
`UnLock(wa_Lock)` path was incorrect (and earlier `FreeVec(wa_Name)` caused
Recoverable Alert `0x0100000F`).

**Correction in `batch_workbench.c`:** inspect args, `ReplyMsg` only, then
`RemoveAppWindow`, drain remaining messages with `GetMsg`/`ReplyMsg`, then
`DeleteMsgPort`. No UnLock/free of Workbench-owned arguments.

## 3. Staging-lock isolation

Minimal workloads (create/invoke/terminate/delete → add batches):

| Mode | Lock reproduced? | Notes |
| --- | --- | --- |
| idle, exec, dos, workbench, timer | No (when run succeeded) | Normal Delete OK |
| **arexx** | **Yes** | First reproducing mode |
| apps / full (prior) | Yes when arexx path active | |

Live probe: empty drawer refuses Delete; rename would move it aside — **quarantine
is not cleanup** and must not accumulate (removed from Shell-route).

## 4. Root cause

The harness binary was staged and **executed from `RAM:atest-apollo-cov/`**.
Libnix/Shell program-directory semantics leave that drawer as CurrentDir for the
harness process. Starting **RexxMast** asynchronously from that context leaves
RexxMast resident with CurrentDir on the staging drawer, so after all files
delete the **empty drawer remains “object in use” until reboot**.

Moving ARexx script I/O to `T:` alone was insufficient while the binary still
ran from staging.

## 5. Correction

1. Shell-route copies the harness to **`RAM:atest-run/atest_apolloos_cov`** and
   invokes it there (`cd RAM:atest-run`); evidence outputs remain under
   `RAM:atest-apollo-cov/`. Global `T:` is **not** reassigned.
2. Optional Shell `Run` of RexxMast from `SYS:` before invoke.
3. Harness may still `SystemTags`-start RexxMast when absent — safe only because
   the process program directory is `RAM:atest-run` (not staging).
4. ARexx script/stdout under `RAM:atest-run/`; delete after assertion.
5. Quarantine rename **removed**; locked staging ⇒ reboot-assisted, not cleanup.
6. AppWindow host path: one observation-driven drag after positive icon and
   destination identification. Destination-window disappearance is a lifecycle
   observation only; the native AppMessage assertion remains authoritative.

## 6. Verified warm-state recovery

Evidence:
`.atestframework/.../lock-isolation/VERIFY_AREXX_CLEANUP.json` (LOG7).

| Run | Functional | Normal cleanup | Staging after | Quarantine |
| --- | --- | --- | --- | --- |
| arexx-only | PASS | **PASS** | absent | none |
| full `all` | PASS | **PASS** | absent | none |
| warm `all` #2 (no reboot) | PASS | **PASS** | absent | none |

## 7. Prior −329696 byte deficit (accounted)

| Component | Role |
| --- | --- |
| RexxMast resident | One-time ≈ **−48 KiB** per boot (`rexxmast` samples); warm #2 shows no restart |
| Quarantined empty drawers (prior warm ×3) | **Operational artefact** (not genuine OS leakage); rename-as-cleanup withdrawn |
| Per-suite free Δ after fix | Full suite ≈ **−145 KiB** (includes RexxMast start); warm #2 ≈ **−56 KiB** with RexxMast already up |
| Genuine unbounded harness leak | **Not evidenced** once staging Delete succeeds and quarantine is forbidden |

Reclaim slack remains **512 bytes** (not inflated).
