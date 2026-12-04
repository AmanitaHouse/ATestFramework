# Stage 2 — Operator-Assisted Baseline Procedure

> **Status:** Operator-assisted preflight for Physical Stage 2 enablement ([`physical-stage2-readiness.md`](physical-stage2-readiness.md); ADR-0011). Practical review copy: [`physical-stage2-operator-preflight-instructions.md`](physical-stage2-operator-preflight-instructions.md). Establishes **operator-confirmed** baseline records without requiring MCP target calls.
>
> **Boundaries:** No physical target contact by an agent unless the operator explicitly authorises a listed step and performs or supervises it. No AmiGent deployment or production MCP changes by this procedure. No `tools/call` against the live target is required here. Area C / EXEC remain **blocked**. Default physical contact remains prohibited; this procedure does **not** mint session authorisation.
>
> **Do not execute physical preflight commands until the operator accepts this procedure and separately schedules a preflight session.**

---

## 1. Purpose

Produce a durable, host-persisted baseline package that Stage 2 review can use **before** any automated read-only MCP interrogation of the physical ApolloOS target. Distinguishes operator-confirmed facts from later framework-observed telemetry.

---

## 2. Who does what

| Actor | Responsibilities |
| --- | --- |
| **Operator (indispensable)** | Physical console confirmation: environment class, OS/machine strings, live `Assign`/`T:`, memory + operational reserve judgement, volumes/responsiveness, daemon path/flags/revision as visible, physical recovery capability, hardware identity label |
| **Cursor / framework (autonomous host)** | Evidence directory layout under the authoritative disposition store, manifests, checklist drafts, host runtime inventory from operator-named paths, GitHub/repo administration, host-only TLS assessment harness, binding record drafts, disposition pre-inspection |
| **Not required of the operator** | Routine GitHub PR/CI administration, local repository housekeeping already handled by the agent |

---

## 3. Preconditions

| # | Precondition |
| --- | --- |
| 1 | Stage 1 documentation accepted with known limitations ([`README.md`](README.md)) |
| 2 | Physical Stage 2 readiness record reviewed ([`physical-stage2-readiness.md`](physical-stage2-readiness.md)) |
| 3 | Operator available at the physical ApolloOS display/console for the scheduled preflight |
| 4 | Host evidence layout prepared under the **authoritative** disposition root (local only; not committed) — session evidence nested; never a parallel fresh root intended to bypass prior disposition |
| 5 | AmiGent runtime **not** assumed upgraded; record the install that will actually be used for any later authorised session |
| 6 | No EXEC, unrestricted MCP workaround, GUI automation, or Area C capture |
| 7 | Authoritative disposition for the framework target id inspected and admissible (or session refused) |

---

## 4. Recording rules

1. Label every fact as **operator-confirmed**, **host-file inspection**, or (only if later authorised) **MCP Exposed/Observed**.
2. Never promote operator-confirmed facts to **Observed**.
3. Record failures and refusals; do not invent missing fields — use explicit `unavailable` with reason.
4. Persist notes progressively on the host ([`ADR-0004`](../adr/0004-progressive-evidence-and-host-persistence.md)).
5. Keep identity layers separate: framework target id, roster id, endpoint, TLS peer, operator hardware id, OS/daemon strings ([`physical_binding.py`](../../src/atestframework/adapt/amigent/physical_binding.py)).
6. If communications are later attempted and become uncertain, apply taint / recovery rules ([`ADR-0005`](../adr/0005-physical-recovery-and-deferred-automation.md)); this procedure itself should not open target sockets.
7. Distinguish **indispensable** fields (must be recorded as value or blocking `unavailable` that prevents admission) from fields that may **legitimately remain unavailable** for a baseline-only session because EXEC is prohibited (see §5.1).

---

## 5. Preflight sequence (O1–O11)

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

### Step O4 — Live `T:` and critical assignments *(operator — indispensable to record; may be unavailable)*

Operator runs `Assign` (or equivalent) on the target console. Record the live `T:` destination verbatim and other critical assignments.

- If recorded: note implications for EXEC (EXEC remains blocked until Area C + `T:` policy anyway).
- If `unavailable`: record reason. **Baseline-only admission may still proceed** because EXEC is prohibited; EXEC-dependent work stays blocked ([`ADR-0003`](../adr/0003-ram-confinement-and-non-persistent-scope.md)).

### Step O5 — `amigentd` baseline characteristics *(operator — record where visible)*

Operator records, as available: binary path/name, startup flags (`TLSONLY`, `NOTEXT`, `NODEBUG`, `ALLOWPOKE`, `SETUP`, …), and any version string.

- **Unknown daemon identity or flags:** admission for **baseline-only** may proceed if the operator records `unavailable` and explicitly accepts that physical TLS/daemon behaviour remains unknown until observed. Compare to release artefacts only as **operator-confirmed** / documentary cross-check — not a live protocol Observed result.
- Unknown flags do **not** unlock EXEC, writes, or expansion beyond `amiga_baseline`.

### Step O6 — Host AmiGent runtime inventory *(host-autonomous with operator-named paths)*

On the host, record which AmiGent install would be used for a future MCP session: package version, path/entry point, pin/tree/digest if candidate, env flags intended (`AMIGENT_READ_ONLY`, `AMIGENT_REQUIRE_TLS`, `AMIGENT_TESTING`). Explicitly state relationship to production MCP configuration (**must remain untouched** unless the operator separately decides otherwise). Prefer the dedicated Areas A/B candidate at `f3990b6…` over sibling `1.4.0` ([`physical-stage2-readiness.md`](physical-stage2-readiness.md) §2).

### Step O7 — Memory measurements and operational reserve *(operator — indispensable)*

Operator records free/available memory using a console method that does **not** use AmiGent `EXEC` (for example `Avail`).

- Record figures, units, method, timestamp as **operator-confirmed**.
- Record an explicit **operational reserve judgement**: whether remaining headroom is adequate for a single supervised `amiga_baseline` exchange.
- **Do not invent ApolloOS numeric thresholds** in the framework. Defensible bounds come from (a) source evidence of baseline side effects (SYSINFO/VOLUMES/COMPRESS learning — not zero-effect) and (b) **operator-confirmed capacity**. The operator decision is required before initial contact.
- If memory figures are unavailable: record `memory=unavailable` with reason → **blocks admission** until the operator can judge reserve or formally refuses the session.

### Step O8 — Volumes, `RAM:`, and operational responsiveness *(operator — indispensable)*

Operator records:

1. Mounted volumes (names / rough free space if known), or `volumes=unavailable`.
2. Whether `RAM:` is usable.
3. **Operational responsiveness** matching Step O2 — must be confirmed before admission (machine answers console input without apparent hang). If responsiveness cannot be confirmed, record `unavailable` → **blocks admission**.

Prefer console methods over unsafe composites such as historical `amiga_status` (EXEC).

### Step O9 — Physical recovery capability *(operator — indispensable)*

Operator records what physical recovery is available (console access, power control, independent observation). Framework does **not** automate recovery ([`ADR-0005`](../adr/0005-physical-recovery-and-deferred-automation.md)).

Distinguish later:

| Outcome class | Meaning |
| --- | --- |
| Provider termination | Host MCP/provider process closed; host resources released |
| Target recovery | Operator physical actions only |
| Verified operational baseline | Compatible restricted baseline persisted with honest provenance — **not** implied by mere provider exit or power-cycle |

### Step O10 — Binding draft + disposition layout *(host-autonomous; operator confirms)*

Draft `PhysicalTargetBinding` fields: framework target id, roster id, machine selector, explicit endpoint, TLS peer identity, operator hardware identity. Operator confirms or corrects. Roster id must not be reused as hardware identity.

Confirm authoritative disposition root and that `inspect_before_session` is admissible. Confirm no concurrent framework/AmiGent clients will target this machine.

### Step O11 — Package seal *(host-autonomous)*

Write `MANIFEST.md` listing files, epistemic labels, unavailable fields, open gaps (Exposed Areas A/B on chosen runtime pending host re-verify; Area C parked; EXEC blocked; physical TLS unknown; time limits from readiness §8).

### 5.1 Indispensable vs may-remain-unavailable

| Field | Class | Effect if unavailable |
| --- | --- | --- |
| O2 environment class | Indispensable | Blocks admission |
| O3 OS / machine strings | Indispensable | Blocks admission |
| O7 memory + reserve judgement | Indispensable | Blocks admission |
| O8 responsiveness | Indispensable | Blocks admission |
| O9 recovery capability statement | Indispensable | Blocks admission |
| O10 binding + disposition admissible | Indispensable | Blocks admission |
| O4 `T:` / Assign | Record required; value may be unavailable | Baseline-only may proceed; EXEC stays blocked |
| O5 daemon path/flags/revision | Record required; value may be unavailable | Baseline-only may proceed with explicit acceptance that daemon TLS/identity remain unknown |
| O8 volume free-space detail | May be unavailable | Does not alone block if responsiveness and RAM usability are confirmed |

---

## 6. Explicit non-goals

| Non-goal | Reason |
| --- | --- |
| MCP `tools/call` to the target | Requires separate authorisation and runtime communications-loss compatibility |
| Establishing Observed classifications | Needs controlled target interaction under Stage 2 gates |
| Unblocking EXEC | Requires Area C hard bounds + `T:` policy; Area C parked |
| Upgrading/deploying AmiGent or changing production MCP | Out of scope; operator-owned if ever done |
| Asking the operator to run GitHub CI/PR chores | Agent handles routine repository administration |
| Implementing physical admission in this preparation PR | Admission remains disabled; see readiness §8.1 for smallest next step |

---

## 7. Concrete limits (reference; applied when a session is later authorised)

From [`physical-stage2-readiness.md`](physical-stage2-readiness.md) §8 — not executed by this procedure:

| Limit | Bound | On exceed |
| --- | --- | --- |
| Host provider process wall clock | 120 s | Terminate provider; incomplete/comms failure; no retry |
| TCP connect | 10 s | Abort attempt; hold; no retry |
| TLS handshake | 15 s | Abort attempt; hold; no retry |
| Single `amiga_baseline` operation | 60 s | Abort attempt; hold; no retry |

---

## 8. Exit criteria

- Host evidence package exists with **O1–O11** complete or explicitly `unavailable` where §5.1 allows.
- O7 memory **and** operational reserve judgement recorded, or admission blocked.
- O8 operational responsiveness confirmed, or admission blocked.
- `T:` destination recorded or explicitly marked unknown (EXEC stays blocked either way).
- Environment and daemon baseline recorded as operator-confirmed or marked unknown per §5.1.
- Binding draft separates roster vs hardware identity; authoritative disposition inspected.
- No claim that the installed runtime Exposes Areas A/B unless independently re-verified on that install.
- No claim of physical TLS compatibility from host-only TlsFront assessment alone.
- No implication that manually clearing a stale exclusion lock is sufficient recovery.

After exit, the operator may separately authorise the first physical `amiga_baseline` session per [`physical-stage2-first-session-proposal.md`](physical-stage2-first-session-proposal.md) — that authorisation is **not** this procedure, and enablement does not mint or execute it.
