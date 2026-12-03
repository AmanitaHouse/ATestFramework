# Stage 2 — Operator-Assisted Baseline Procedure

> **Status:** Proposed operating procedure for operator ratification. It prepares **operator-confirmed** baseline records without assuming MCP target calls, AmiGent runtime upgrades, or physical automation.
>
> **Boundaries:** No physical target contact by an agent unless the operator explicitly authorises a listed step and performs or supervises it. No AmiGent deployment. No `tools/call` against the live target is required by this procedure. Area C / EXEC remain **blocked**.

---

## 1. Purpose

Establish a durable, host-persisted baseline package that Stage 2 review can use before any automated read-only MCP interrogation. This unblocks planning and host-only framework work while Areas A/B remain **unexposed** on the recorded sibling `1.4.0` install and Area C is parked ([`amigent-capability-integration.md`](amigent-capability-integration.md)).

---

## 2. Preconditions

| # | Precondition |
| --- | --- |
| 1 | Stage 1 documentation accepted with known limitations ([`README.md`](README.md)) |
| 2 | Operator available at the physical ApolloOS display/console |
| 3 | Host evidence directory prepared (local only; not committed) — for example `.atestframework/evidence/stage-2-operator/<date>/` |
| 4 | AmiGent installed runtime **not** assumed upgraded; record whatever is actually running |
| 5 | No EXEC, no unrestricted MCP “workaround”, no Area C capture |

---

## 3. Recording rules

1. Label every fact as **operator-confirmed**, **host-file inspection**, or (if later authorised) **MCP Exposed/Observed**.
2. Never promote operator-confirmed facts to **Observed**.
3. Record failures and refusals; do not invent missing fields.
4. Persist notes progressively on the host ([`ADR-0004`](../adr/0004-progressive-evidence-and-host-persistence.md)).
5. If communications are attempted later and become uncertain, apply taint / recovery rules ([`ADR-0005`](../adr/0005-physical-recovery-and-deferred-automation.md)); this procedure itself should not open target sockets.

---

## 4. Procedure steps

### Step O1 — Session header

Record date/time (UTC), operator identity (role only), target nickname, and that this package is Stage 2 operator-assisted (not automated Observed).

### Step O2 — Environment (*CLI without Workbench* vs *Workbench*)

Operator visually confirms the physical display. Record exactly one of:

- *CLI without Workbench running*
- *Workbench*
- *uncertain* (describe what was seen)

Do **not** assume Directory Opus is the desktop ([`ADR-0002`](../adr/0002-target-platform-progression-and-environments.md)).

### Step O3 — OS / machine identity

From the target console or About UI, record OS version/build strings and any machine name the operator trusts. Mark **operator-confirmed**.

### Step O4 — Live `T:` and critical assignments

Operator runs `Assign` (or equivalent) on the target console. Record the live `T:` destination verbatim. If `T:` is not clearly `RAM:`-backed, note that **all EXEC-dependent work remains blocked** ([`ADR-0003`](../adr/0003-ram-confinement-and-non-persistent-scope.md)). Circumstantial `List RAM:` results may be annexed but do **not** substitute for live `T:`.

### Step O5 — `amigentd` baseline characteristics

Operator records, as available: binary path/name, startup flags (`TLSONLY`, `NOTEXT`, `NODEBUG`, `ALLOWPOKE`, …), and any version string. Compare to known release artefacts only as **operator-confirmed** / documentary cross-check — not a live protocol Observed result.

### Step O6 — Host AmiGent runtime inventory (no target connect)

On the host, record which AmiGent install would be used for a future MCP session: package version if known, path/entry point, env flags (`AMIGENT_READ_ONLY`, `AMIGENT_REQUIRE_TLS`, `AMIGENT_TESTING` if present). Explicitly state whether Areas A/B commits are present in that install (**likely no** for the Stage 1 `1.4.0` sibling).

### Step O7 — Memory measurements (required)

Operator records free/available memory using a console method that does **not** use AmiGent `EXEC` (for example `Avail` or an equivalent operator-confirmed reading).

- If obtained: record the figures, units, method, and timestamp as **operator-confirmed**.
- If unavailable: record explicitly `memory=unavailable` with the reason (for example “console inaccessible”, “command refused”). Do **not** leave the field blank or invent values.

These measurements support later admission planning. They do **not** establish Observed MCP capability and do **not** prove runtime resource protection on the target.

### Step O8 — Volumes and operational baseline (required)

Operator records:

1. Mounted volumes (names / rough free space if known), or `volumes=unavailable` with reason.
2. Operational baseline observations relevant to later cleanup verification (for example whether `RAM:` is usable, whether the target is responsive, whether Workbench/CLI matches Step O2), or mark each item `unavailable` with reason.

Prefer console/operator methods over unsafe composites such as historical `amiga_status` (EXEC). When a future runtime Exposes `amiga_baseline`, automated capture may **supplement** — not silently replace — this record after Exposed re-verification.

### Step O9 — Package seal

Write a short `MANIFEST.md` listing files captured, epistemic labels, unavailable fields, and open gaps (especially: Exposed Area A/B pending; Area C parked; EXEC blocked).
---

## 5. Explicit non-goals

| Non-goal | Reason |
| --- | --- |
| MCP `tools/call` to the target | Requires separate authorisation and runtime communications-loss compatibility |
| Establishing Observed classifications | Needs controlled target interaction under Stage 2 gates |
| Unblocking EXEC | Requires Area C hard bounds + `T:` policy; Area C parked |
| Upgrading/deploying AmiGent | Out of scope; operator-owned |

---

## 6. Exit criteria for this procedure

- Host evidence package exists with O1–O6 complete.
- O7 memory measurements recorded as values **or** explicit `unavailable`.
- O8 volumes / operational baseline recorded as values **or** explicit `unavailable`.
- `T:` destination recorded or explicitly marked unknown (EXEC stays blocked either way until Area C and policy allow).
- Environment and daemon baseline recorded as operator-confirmed or marked unknown.
- No claim that installed runtime Exposes Areas A/B unless independently re-verified.

After exit, the operator may: (a) authorise host-only framework implementation ([`host-only-implementation-increment.md`](host-only-implementation-increment.md)); (b) separately authorise Stage 2 MCP Track A/B candidates under [`stage-2-candidates-and-questions.md`](stage-2-candidates-and-questions.md); or (c) choose a runtime that includes Areas A/B and schedule Exposed re-verification.
