# Physical Stage 2 — Actual Operator Preflight Instructions (review)

> **Status:** Prepared for operator review. **Do not execute physical console commands yet.**
> Host-autonomous preparation is listed first. Indispensable physical observations remain scheduled separately.
>
> Related: [`stage-2-operator-assisted-procedure.md`](stage-2-operator-assisted-procedure.md), [`stage-2-operator-preflight-worksheet.md`](stage-2-operator-preflight-worksheet.md), [`physical-stage2-readiness.md`](physical-stage2-readiness.md), ADR-0011.

## Boundaries

- No physical target contact, TLS probe, or MCP `tools/call` in this preparation.
- No production AmiGent upgrade or production MCP configuration changes.
- No EXEC, Area C, GUI automation, or automatic recovery.
- Retain ApolloOS **Workbench** terminology (do not substitute Directory Opus as the desktop).

---

## A. Host-autonomous preparation (complete before asking the operator)

1. Confirm dedicated `f3990b6` candidate runtime identity (digest/interpreter/package/MCP) via host-only verify.
2. Prepare authoritative disposition root layout (`registration/`, `sessions/`, markers) — never a parallel fresh root that would bypass prior disposition.
3. Prepare local evidence destination under `sessions/<session_id>/evidence` (session id not claimed until separately authorised).
4. Draft binding fields (framework target id, roster id, machine selector, endpoint placeholder, TLS peer placeholder, operator hardware id placeholder).
5. Record intended launch env: `AMIGENT_TESTING=1`, `AMIGENT_READ_ONLY=1`, `AMIGENT_REQUIRE_TLS=1`, outbound-update suppression; dedicated `XDG_CONFIG_HOME` only.
6. Identify required host-side TLS pin / credential preparation **without** copying production secrets or printing secret values.
7. Do **not** ask the operator to perform routine host or GitHub administration.

---

## B. Indispensable physical observations (when separately scheduled)

For each item: inspect → obtain safely → record → blocking result.

### O2 — Environment

| | |
| --- | --- |
| Inspect | Physical display / console |
| Obtain | Look only — no network contact required |
| Record | Exactly one of: *Workbench* / *CLI without Workbench running* / *uncertain* (+ what was seen) |
| Blocking | `uncertain` without later clarification; wrong class assumed without observation |

### O3 — OS / machine identity

| | |
| --- | --- |
| Inspect | About UI or console banners the operator trusts |
| Obtain | Read strings at the console |
| Record | OS version/build; machine name if trusted; label **operator-confirmed** |
| Blocking | Missing OS identity for the intended machine |

### O7 — Memory + reserve judgement

| | |
| --- | --- |
| Inspect | Free/available memory via console (`Avail` or equivalent) — **not** AmiGent EXEC |
| Obtain | Figures with units; timestamp; method |
| Record | Measurements **and** explicit judgement: reserve adequate for one supervised `amiga_baseline`? |
| Blocking | Missing figures; negative/inadequate reserve; invented framework thresholds are forbidden |

### O8 — Responsiveness and `RAM:` usability

| | |
| --- | --- |
| Inspect | Console responsiveness; whether `RAM:` is usable for ordinary Workbench/CLI work |
| Obtain | Operator observation only |
| Record | `responsive=yes/no`; `ram_usable=yes/no`; volume free-space detail may stay sparse |
| Blocking | Not responsive; `RAM:` not usable |

### O9 — Physical recovery capability

| | |
| --- | --- |
| Inspect | Console access, power control, ability to observe the machine after a stuck session |
| Obtain | Operator confirmation of recovery path (ADR-0005) |
| Record | `recovery_available=yes` with brief method (console+power) |
| Blocking | No recovery path |

### O10 — Hardware / binding confirmation

| | |
| --- | --- |
| Inspect | Physical label/serial/console identity vs drafted binding |
| Obtain | Operator confirmation that roster id ≠ hardware claim alone; endpoint explicit |
| Record | Confirmed hardware identity string; binding match yes/no |
| Blocking | Mismatch; duplicate hardware under another framework id |

### Concurrent clients

| | |
| --- | --- |
| Inspect | Whether any other AmiGent/framework session will use the target |
| Record | Explicit confirmation: none |
| Blocking | Any concurrent client planned |

---

## C. May remain unavailable (baseline-only policy)

| Field | Policy |
| --- | --- |
| O4 `T:` / Assign | May be `unavailable`; **blocks EXEC**, not necessarily baseline-only admission |
| O5 Daemon path/flags/revision | May be `unavailable` if operator accepts TLS/daemon uncertainty until first authorised baseline |

---

## D. Not requested yet

Do **not** run physical commands, mint physical authorisation, or enable `DEFAULT_PHYSICAL_CONTACT_ALLOWED` from this document alone.
