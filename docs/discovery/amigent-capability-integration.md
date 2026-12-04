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

Stage 1 still stands for the **installed sibling wheel `amigent==1.4.0`** (six-tool restricted **Exposed** under isolation; reconnect/repeat present; no testing mode). See [`README.md`](README.md) §5.2. Separately, an **isolated candidate runtime** at AmiGent `f3990b6` was verified host-side against FakeAmiga (seven-tool restricted/testing surface; Areas A/B behaviour under simulation) — see [`isolated-amigent-runtime-verification.md`](isolated-amigent-runtime-verification.md). That candidate is **not** an upgrade of the sibling install or production MCP configuration. Physical **Observed** behaviour remains untested.

---

## 1. Area A — Communications-failure handling

| Field | Content |
| --- | --- |
| **ATestFramework requirement** | A-REQ-1–4 in [`amigent-capability-requirements.md`](amigent-capability-requirements.md) §1 |
| **AmiGent delivery (host-development)** | **Delivered** on AmiGent `main` via PR #30, merge SHA `df51a3167c099ed63eb00e669c626e7b7d70fd5d` |
| **Committed implementation** | `AMIGENT_TESTING` opt-in mode; stable failure markers; process-local holds after uncertain completion; operation allowlist (`TESTING_TOOLS`); no automatic reconnect / repeat / transport fallback / post-drop follow-up while held |
| **Simulated verification** | AmiGent host/FakeAmiga suites under PR #30 development; **plus** ATestFramework isolated candidate verification ([`isolated-amigent-runtime-verification.md`](isolated-amigent-runtime-verification.md)) exercising hold / `not_attempted` / nested interrupt markers against FakeAmiga |
| **Exposed on operator runtime** | Sibling install remains `1.4.0` without `AMIGENT_TESTING`. **Candidate** editable `f3990b6` runtime: MCP metadata **Exposed** under the recorded isolated configuration (not the production install) |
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
| **Simulated verification** | AmiGent host tests under PR #31; **plus** isolated candidate FakeAmiga `amiga_baseline` success / sparse / refusal exchanges ([`isolated-amigent-runtime-verification.md`](isolated-amigent-runtime-verification.md)) |
| **Exposed on operator runtime** | Sibling `1.4.0` still lacks `amiga_baseline`. **Candidate** `f3990b6` editable runtime: seven-tool surface including `amiga_baseline` **Exposed** via `tools/list` under the recorded env |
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
| Areas A & B | Documented on `f3990b6`; **Exposed** on the isolated candidate runtime (not the sibling `1.4.0` install). Live ATestFramework transport and physical Stage 2 remain separately authorised |
| Area C | Incomplete; EXEC blocked; do not wait on AmiGent |
| Stage 2 MCP target ops | Still require explicit operator authorisation, per-operation assessment, and communications-loss compatibility on the **actual** runtime |
| Host-only preparation | Authorised path forward: simulated adapter + restricted MCP/stdio discovery ([`host-only-implementation-increment.md`](host-only-implementation-increment.md), [`restricted-stdio-integration.md`](restricted-stdio-integration.md)) |
| Increment 3 actual candidate launch | Gate 1/2 delivered; actual launch withheld pending isolation ([`restricted-stdio-integration.md`](restricted-stdio-integration.md)) |
| Increment 4 isolated actual path | **Accepted and merged** (PR #12): enforced `unshare -Urmn` boundary + sealed `open_isolated_amigent_stdio_exchange` against FakeAmiga ([`isolated-amigent-integration.md`](isolated-amigent-integration.md)). Still Simulated verification; not Observed; not physical Stage 2 |
| Physical Stage 2 / restricted admission | PR #14 admission merged; enablement under review ([`physical-stage2-readiness.md`](physical-stage2-readiness.md); ADR-0011 accepted for initial supervised session). **Default physical contact prohibited**; no physical authorisation minted; physical daemon TLS unknown until first authorised baseline |
| Physical target / deployment | **Out of scope** for live contact in this record |

---

## 5. Open follow-ups (not decided here)

1. Operator confirmation of the **dedicated** `f3990b6` physical-discovery install path and session config (see [`physical-stage2-readiness.md`](physical-stage2-readiness.md); sibling `1.4.0` remains insufficient for Areas A/B). Host-only runtime verify supports enablement; Increment 4 FakeAmiga candidate is evidence, not automatic physical approval.
2. Operator-assisted Stage 2 recording before any MCP `tools/call` ([`stage-2-operator-assisted-procedure.md`](stage-2-operator-assisted-procedure.md)) — procedure refined; physical commands not yet requested.
3. When (if ever) Area C returns from park — ATestFramework keeps EXEC blocked until C-REQ-3 is honestly satisfied.
4. Operational mitigations for deferred host-hardening items 1–5 ([`deferred-host-hardening.md`](deferred-host-hardening.md)); no foundation reopen for restricted baseline.
5. Physical TLS observation and explicit authorisation for the first `amiga_baseline` session — host TlsFront evidence does not establish daemon compatibility; gated admission seal is the smallest subsequent implementation step (readiness §8.1).
