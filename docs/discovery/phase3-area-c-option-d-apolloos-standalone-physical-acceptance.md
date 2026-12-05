# ApolloOS R10 — physical standalone native compatibility (accepted, closed)

> **Status:** Milestone **accepted and closed**. Harness result **ALL PASS**.
> Do **not** repeat the harness or reopen its development for this close-out.
> Original host staging cleanup **failed** (exclusive lock on empty
> `RAM:atest-apollo-load`). Target restored to **CLEAN** by authorised
> controlled reboot (`Workbench/Execute command…` → `NewShell` → `C:Reboot`).
> Original cleanup is **not** rewritten as success. Formal behavioural prep
> continues on the clean target.

## 1. Acceptance

| Item | Value |
| --- | --- |
| Framework target | `apollo-v4-sa-phys-1` |
| Contract (objective) | `279bd276ff22f047bddb7a277c4d7ed6be1113c9118ccd3d54eb47c21d933549` |
| Source revision | `a5a002b816421ae74c437ac0cd745fa21dab4fc9` |
| Harness / writer digests | `78496be6…` / 18408 ; `823f88e4…` / 2072 |
| Harness stdout | `ALL PASS` + `cleanup ok: namespace absent` (840 bytes) |
| Evidence | `physical-enablement/physical-standalone-execution-2026-12-05/physical-shell-route-run/objective-execution/sa-harness-out.txt` |
| Classic `amiga_exec` | Not used |
| `resource_safe_ready` | Still **false** until maintainers bind this evidence into Area C admission |
| General EXEC | Remains **blocked** |
| Milestone | **Closed** after CLEAN restore |

Accepted claim: **native standalone bounded-capture harness compatibility on
ApolloOS R10** via autonomous Shell-route (not a general EXEC readiness claim).

## 2. Honest retained caveats (do not rewrite)

| Event | Evidence | Disposition |
| --- | --- | --- |
| Prior title-only Shell ID → `UNCERTAIN-HALT` | `physical-shell-route-run/PHYSICAL_RESULT.json` | **Retained** |
| Recovery content gate → `STOP` (no open Shell) | `RECOVERY_CONDITIONAL_RESULT.json` | **Retained** |
| Misdirected type into Workbench **Execute a file** (empty-substr U1) | `OBJECTIVE_RESULT` steps / halt snapshot; no Return | **Retained** — not success |
| Host `RAM:atest-apollo-load` delete incomplete (in use) then TLS fail-closed | `OBJECTIVE_RESULT` / `CLEANUP_*` | **Retained as failed cleanup** |
| Controlled reboot recovery → CLEAN | `RESTORE_OBJECTIVE_RESULT.json`, `SESSION_OUTCOME.json` | Recovery only — does **not** make original cleanup successful |
| Dock double-click opened Shell successfully once | objective-execution visuals | Historical; not preferred |

## 3. Preferred autonomous Shell-open (future sessions)

Proven on this target after reboot recovery:

1. **`amiga_menu_select` path `Workbench/Execute command...`** (menu item hotkey is E; `press("lamiga+e")` alone did **not** open Execute here)
2. In that dialog, enter **`NewShell`** or **`NewCLI`**
3. Confirm / Return once
4. Content-verify an **active idle Shell** before any type

Do **not** prefer dock icon clicks as the primary autonomous path unless a
later contract explicitly re-admits them. Bind clicks/keys only to visually or
structurally identified controls; never blind-type into Execute.

## 4. Close-out

Milestone closed when owned `RAM:atest-apollo-*` staging was absent after the
authorised restore objective, target answered again, and session outcome was
recorded as functionally successful with **failed original cleanup**, recovered
by reboot. See `SESSION_OUTCOME.json` / `RESTORE_CLOSEOUT.json`.
