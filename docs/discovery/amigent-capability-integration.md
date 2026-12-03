# AmiGent Capability Integration Record (Areas A–C)

> **Status:** Discovery / integration record. Distinguishes **committed AmiGent implementation**, **simulated (host-development) verification**, **Exposed runtime capabilities on the operator host**, and **physical observations**. It does **not** claim that the installed AmiGent wheel, sibling WSL MCP runtime, or physical `amigentd` has been upgraded, redeployed, or Observed on the ApolloOS target.
>
> **ATestFramework independence:** AmiGent remains an external capability provider ([`ADR-0001`](../adr/0001-amigent-independence-and-mcp-abstraction.md)). Area C is **parked** and must not block ATestFramework host-side preparation.
>
> **Basis SHAs (AmiGent `AmanitaHouse/amigent`, operator-supplied):** Area A merge `df51a3167c099ed63eb00e669c626e7b7d70fd5d` (PR #30); Area B merge `f3990b6bcb1c08155da50701eea488d9ecf748ff` (PR #31); Area C reviewed draft head `594a6ef71eb7f0b31c07267bae490001d1b6477c` (draft PR #32). Requirements origin: [`amigent-capability-requirements.md`](amigent-capability-requirements.md).

---

## 0. Evidence-tier legend

| Tier | Meaning | What it does **not** establish |
| --- | --- | --- |
| **Committed implementation** | Change exists on the AmiGent repository branch/merge cited | That any installed runtime or physical daemon includes it |
| **Simulated verification** | Host-side tests / FakeAmiga (or equivalent) exercised the change under development | Physical target behaviour or Exposed MCP surface on the operator’s install |
| **Exposed runtime** | Advertised by a configured, running MCP/server install under recorded env | Operational correctness on the physical target (**Observed**) |
| **Physical observation** | Independently verified on the ApolloOS target | — |

Stage 1 still stands for the **installed sibling wheel `amigent==1.4.0`** (six-tool restricted **Exposed** under isolation; reconnect/repeat present; no testing mode). See [`README.md`](README.md) §5.2. Until that install (or another deliberately chosen runtime) is re-verified, Areas A–C below remain **unexposed** on the operator host and **untested** on the physical target.

---

## 1. Area A — Communications-failure handling

| Field | Content |
| --- | --- |
| **ATestFramework requirement** | A-REQ-1–4 in [`amigent-capability-requirements.md`](amigent-capability-requirements.md) §1 |
| **AmiGent delivery (host-development)** | **Delivered** on AmiGent `main` via PR #30, merge SHA `df51a3167c099ed63eb00e669c626e7b7d70fd5d` |
| **Committed implementation** | `AMIGENT_TESTING` opt-in mode; stable failure markers; process-local holds after uncertain completion; operation allowlist (`TESTING_TOOLS`); no automatic reconnect / repeat / transport fallback / post-drop follow-up while held |
| **Simulated verification** | AmiGent host/FakeAmiga test suites under development of PR #30 (simulated drops / holds). Not re-run inside this ATestFramework documentation session |
| **Exposed on operator runtime** | **Not established.** Sibling install remains recorded as `1.4.0` without `AMIGENT_TESTING` |
| **Physical observation** | **None.** No target contact |
| **Framework responsibility retained** | Durable taint across process restarts; recovery authorisation; capability admission; assessment of **composite** operations (each constituent still assessed individually) |
| **Admission implication** | Target-communicating automation must not assume Area A behaviour until the **chosen** runtime is re-verified as Exposed and, for Observed claims, exercised on the physical target |

---

## 2. Area B — Restricted baseline inspection

| Field | Content |
| --- | --- |
| **ATestFramework requirement** | B-REQ-1–5 in [`amigent-capability-requirements.md`](amigent-capability-requirements.md) §2 |
| **AmiGent delivery (host-development)** | **Delivered** on AmiGent `main` via PR #31, merge SHA `f3990b6bcb1c08155da50701eea488d9ecf748ff` |
| **Committed implementation** | `amiga_baseline`: restricted identity / memory / volume telemetry without `EXEC`, agent scans, or update checks; usable under combined `AMIGENT_READ_ONLY` + `AMIGENT_TESTING`; MCP result is a single JSON object; missing fields listed rather than invented |
| **Recorded semantics (from AmiGent delivery notes)** | Missing-field reporting is first-class; daemon **binary revision** is not claimed by baseline; live assignments / `T:` are **not** resolved by this tool; environment discrimination remains incomplete / operator-assisted |
| **Residual connection / packing effects** | Connect-time packing-rate learning and `COMPRESS` sync may still occur as documented residual side effects of opening a channel — assess per operation; do not treat baseline as “zero target effect” without that assessment |
| **Simulated verification** | AmiGent host tests for baseline under development of PR #31. Not re-run here |
| **Exposed on operator runtime** | **Not established** for the recorded `1.4.0` sibling install |
| **Physical observation** | **None** |
| **Operator-assisted interim (unchanged)** | Identity strings, `T:` / Assign, daemon path/flags, and *CLI without Workbench* vs *Workbench* may still be recorded as **operator-confirmed** per [`amigent-capability-requirements.md`](amigent-capability-requirements.md) §6 and [`stage-2-operator-assisted-procedure.md`](stage-2-operator-assisted-procedure.md) |
| **Admission implication** | Automated Stage 2 safety checks that depend on baseline must wait for Exposed re-verification of a runtime that includes PR #31; operator-assisted recording may proceed without that upgrade |

---

## 3. Area C — Controlled temporary storage (**parked**)

| Field | Content |
| --- | --- |
| **ATestFramework requirement** | C-REQ-1–4 in [`amigent-capability-requirements.md`](amigent-capability-requirements.md) §3 |
| **AmiGent status** | **Parked / incomplete.** Draft PR #32; reviewed head `594a6ef71eb7f0b31c07267bae490001d1b6477c`. **Not merged.** Must not block ATestFramework work |
| **What has been developed (committed on the draft branch only)** | Controlled capture under authorised `RAM:` roots; exclusive namespaces; ownership-safe collision handling; volatility attestation; packing-aligned confined replies; trailing cleanup after successful body delivery; `_put` admission policy; resource-safe admission **refused** while C-REQ-3 is open (`refuse_resource_safe_admission` / equivalent) |
| **What remains unresolved** | Hard **runtime** storage bounds during `SystemTags` capture (C-REQ-3 architectural blocker); general **EXEC** admission for resource-safe testing; residual native lifetime / confinement / evidence-durability issues calling for eventual resolution |
| **Simulated verification** | Host/FakeAmiga coverage on the draft branch (not Accepted; not installed) |
| **Exposed / physical** | **Neither.** Do not treat draft behaviour as available |
| **Admission implication** | **General EXEC remains blocked** for ATestFramework resource-safe testing. Stage 3 volatile/`EXEC` work stays gated. Host-only framework increments must use a **simulated adapter**, not live EXEC |

---

## 4. Integration posture for ATestFramework

| Topic | Posture |
| --- | --- |
| Stage 1 | Complete with established limitations ([`README.md`](README.md)) |
| Areas A & B | Usable as **external capability expectations** once a runtime Exposing them is chosen and re-verified; until then, treat as Documented/committed upstream only |
| Area C | Incomplete; EXEC blocked; do not wait on AmiGent |
| Stage 2 MCP target ops | Still require explicit operator authorisation, per-operation assessment, and communications-loss compatibility on the **actual** runtime |
| Host-only preparation | Authorised path forward: simulated adapter + lifecycle / admission / disposition / evidence / orchestration ([`host-only-implementation-increment.md`](host-only-implementation-increment.md)) |
| Physical target / deployment | **Out of scope** for this record |

---

## 5. Open follow-ups (not decided here)

1. Which AmiGent install ATestFramework will next verify for Exposed Area A/B (`1.4.0` vs a build containing `df51a31`/`f3990b6`).
2. Whether operator-assisted Stage 2 recording proceeds before any MCP `tools/call` ([`stage-2-operator-assisted-procedure.md`](stage-2-operator-assisted-procedure.md)).
3. When (if ever) Area C returns from park — ATestFramework keeps EXEC blocked until C-REQ-3 is honestly satisfied.
