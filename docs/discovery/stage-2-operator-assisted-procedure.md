# Stage 2 — Operator-Assisted Baseline Procedure

> **Status:** Refined preflight for Physical Stage 2 preparation review ([`physical-stage2-readiness.md`](physical-stage2-readiness.md)). Establishes **operator-confirmed** baseline records without requiring MCP target calls.
>
> **Boundaries:** No physical target contact by an agent unless the operator explicitly authorises a listed step and performs or supervises it. No AmiGent deployment or production MCP changes by this procedure. No `tools/call` against the live target is required here. Area C / EXEC remain **blocked**.
>
> **Do not execute physical preflight commands until the operator accepts this procedure and separately schedules a preflight session.**

---

## 1. Purpose

Produce a durable, host-persisted baseline package that Stage 2 review can use **before** any automated read-only MCP interrogation of the physical ApolloOS target. Distinguishes operator-confirmed facts from later framework-observed telemetry.

---

## 2. Who does what

| Actor | Responsibilities |
| --- | --- |
| **Operator (indispensable)** | Physical console confirmation: environment class, OS/machine strings, live `Assign`/`T:`, memory, volumes/responsiveness, daemon path/flags/revision as visible, physical recovery capability, hardware identity label |
| **Cursor / framework (autonomous host)** | Evidence directory layout, manifests, checklist drafts, host runtime inventory from operator-named paths, GitHub/repo administration, host-only TLS assessment harness, binding record drafts |
| **Not required of the operator** | Routine GitHub PR/CI administration, local repository housekeeping already handled by the agent |

---

## 3. Preconditions

| # | Precondition |
| --- | --- |
| 1 | Stage 1 documentation accepted with known limitations ([`README.md`](README.md)) |
| 2 | Physical Stage 2 readiness record reviewed ([`physical-stage2-readiness.md`](physical-stage2-readiness.md)) |
| 3 | Operator available at the physical ApolloOS display/console for the scheduled preflight |
| 4 | Host evidence directory prepared (local only; not committed) — e.g. `.atestframework/evidence/stage-2-operator/<date>/` |
| 5 | AmiGent runtime **not** assumed upgraded; record the install that will actually be used for any later authorised session |
| 6 | No EXEC, unrestricted MCP workaround, GUI automation, or Area C capture |

---

## 4. Recording rules

1. Label every fact as **operator-confirmed**, **host-file inspection**, or (only if later authorised) **MCP Exposed/Observed**.
2. Never promote operator-confirmed facts to **Observed**.
3. Record failures and refusals; do not invent missing fields — use explicit `unavailable` with reason.
4. Persist notes progressively on the host ([`ADR-0004`](../adr/0004-progressive-evidence-and-host-persistence.md)).
5. Keep identity layers separate: framework target id, roster id, endpoint, TLS peer, operator hardware id, OS/daemon strings ([`physical_binding.py`](../../src/atestframework/adapt/amigent/physical_binding.py)).
6. If communications are later attempted and become uncertain, apply taint / recovery rules ([`ADR-0005`](../adr/0005-physical-recovery-and-deferred-automation.md)); this procedure itself should not open target sockets.

---

## 5. Preflight sequence

### Step O1 — Session header *(operator + host assist)*

Record UTC date/time, operator role (not personal secrets), target nickname, framework target id draft, and that this package is Stage 2 operator-assisted (not automated Observed).

### Step O2 — Environment *(operator — indispensable)*

Operator visually confirms the physical display. Record exactly one of:

- *CLI without Workbench running*
- *Workbench*
- *uncertain* (describe what was seen)

Do **not** assume Directory Opus is the desktop ([`ADR-0002`](../adr/0002-target-platform-progression-and-environments.md)).  
Do **not** assume an environment without `Startup-Sequence` is CLI-only ([`TERMINOLOGY.md`](../TERMINOLOGY.md)).

### Step O3 — OS / machine identity *(operator — indispensable)*

From the target console or About UI, record OS version/build strings and any machine name the operator trusts. Mark **operator-confirmed**. This is **not** the AmiGent roster id.

### Step O4 — Live `T:` and critical assignments *(operator — indispensable)*

Operator runs `Assign` (or equivalent) on the target console. Record the live `T:` destination verbatim and other critical assignments. If `T:` is not clearly `RAM:`-backed, note that **all EXEC-dependent work remains blocked** ([`ADR-0003`](../adr/0003-ram-confinement-and-non-persistent-scope.md)). Circumstantial `List RAM:` results may be annexed but do **not** substitute for live `T:`.

### Step O5 — `amigentd` baseline characteristics *(operator — indispensable where visible)*

Operator records, as available: binary path/name, startup flags (`TLSONLY`, `NOTEXT`, `NODEBUG`, `ALLOWPOKE`, `SETUP`, …), and any version string. Compare to known release artefacts only as **operator-confirmed** / documentary cross-check — not a live protocol Observed result.

### Step O6 — Host AmiGent runtime inventory *(host-autonomous with operator-named paths)*

On the host, record which AmiGent install would be used for a future MCP session: package version, path/entry point, pin/tree/digest if candidate, env flags intended (`AMIGENT_READ_ONLY`, `AMIGENT_REQUIRE_TLS`, `AMIGENT_TESTING`). Explicitly state relationship to production MCP configuration (**must remain untouched** unless the operator separately decides otherwise). Prefer the dedicated Areas A/B candidate at `f3990b6…` over sibling `1.4.0` ([`physical-stage2-readiness.md`](physical-stage2-readiness.md) §2).

### Step O7 — Memory measurements *(operator — indispensable)*

Operator records free/available memory using a console method that does **not** use AmiGent `EXEC` (for example `Avail`).

- If obtained: record figures, units, method, timestamp as **operator-confirmed**, plus any operational reserve judgement the operator states.
- If unavailable: record `memory=unavailable` with reason. Do **not** leave blank or invent values.

### Step O8 — Volumes, `RAM:`, and operational baseline *(operator — indispensable)*

Operator records:

1. Mounted volumes (names / rough free space if known), or `volumes=unavailable`.
2. Whether `RAM:` is usable.
3. Operational responsiveness / cleanup-relevant observations matching Step O2, or `unavailable` with reason.

Prefer console methods over unsafe composites such as historical `amiga_status` (EXEC).

### Step O9 — Physical recovery capability *(operator — indispensable)*

Operator records what physical recovery is available (console access, power control, independent observation). Framework does **not** automate recovery ([`ADR-0005`](../adr/0005-physical-recovery-and-deferred-automation.md)).

### Step O10 — Binding draft *(host-autonomous; operator confirms)*

Draft `PhysicalTargetBinding` fields: framework target id, roster id, machine selector, explicit endpoint, TLS peer identity, operator hardware identity. Operator confirms or corrects. Roster id must not be reused as hardware identity.

### Step O11 — Package seal *(host-autonomous)*

Write `MANIFEST.md` listing files, epistemic labels, unavailable fields, open gaps (Exposed Areas A/B on chosen runtime pending host re-verify; Area C parked; EXEC blocked; physical TLS unknown).

---

## 6. Explicit non-goals

| Non-goal | Reason |
| --- | --- |
| MCP `tools/call` to the target | Requires separate authorisation and runtime communications-loss compatibility |
| Establishing Observed classifications | Needs controlled target interaction under Stage 2 gates |
| Unblocking EXEC | Requires Area C hard bounds + `T:` policy; Area C parked |
| Upgrading/deploying AmiGent or changing production MCP | Out of scope; operator-owned if ever done |
| Asking the operator to run GitHub CI/PR chores | Agent handles routine repository administration |

---

## 7. Exit criteria

- Host evidence package exists with O1–O11 complete or explicitly `unavailable` where allowed.
- O7 memory and O8 volumes/`RAM:` recorded as values **or** explicit `unavailable`.
- `T:` destination recorded or explicitly marked unknown (EXEC stays blocked either way).
- Environment and daemon baseline recorded as operator-confirmed or marked unknown.
- Binding draft separates roster vs hardware identity.
- No claim that the installed runtime Exposes Areas A/B unless independently re-verified on that install.
- No claim of physical TLS compatibility from host-only assessment alone.

After exit, the operator may separately authorise the first physical `amiga_baseline` session per the proposal in [`physical-stage2-readiness.md`](physical-stage2-readiness.md) §8 — that authorisation is **not** this procedure.
