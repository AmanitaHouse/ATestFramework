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

Stage 1 still stands for the **installed sibling wheel `amigent==1.4.0`** (six-tool restricted **Exposed** under isolation; reconnect/repeat present; no testing mode). See [`README.md`](README.md) §5.2. Separately, an **isolated candidate runtime** at AmiGent `f3990b6` was verified host-side against FakeAmiga (seven-tool restricted/testing surface; Areas A/B behaviour under simulation) — see [`isolated-amigent-runtime-verification.md`](isolated-amigent-runtime-verification.md). That candidate is **not** an upgrade of the sibling install or production MCP configuration. Physical **Observed** work has completed authorised `amiga_baseline`, non-recursive `amiga_list` on `RAM:`, and defaults-only `amiga_screen_text` (see §2 and §5); `amiga_tasks` / `amiga_loaded` remain deferred. Verified operational baseline is **not** claimed.

---

## 1. Area A — Communications-failure handling

| Field | Content |
| --- | --- |
| **ATestFramework requirement** | A-REQ-1–4 in [`amigent-capability-requirements.md`](amigent-capability-requirements.md) §1 |
| **AmiGent delivery (host-development)** | **Delivered** on AmiGent `main` via PR #30, merge SHA `df51a3167c099ed63eb00e669c626e7b7d70fd5d` |
| **Committed implementation** | `AMIGENT_TESTING` opt-in mode; stable failure markers; process-local holds after uncertain completion; operation allowlist (`TESTING_TOOLS`); no automatic reconnect / repeat / transport fallback / post-drop follow-up while held |
| **Simulated verification** | AmiGent host/FakeAmiga suites under PR #30 development; **plus** ATestFramework isolated candidate verification ([`isolated-amigent-runtime-verification.md`](isolated-amigent-runtime-verification.md)) exercising hold / `not_attempted` / nested interrupt markers against FakeAmiga |
| **Exposed on operator runtime** | Sibling install remains `1.4.0` without `AMIGENT_TESTING`. **Candidate** editable `f3990b6` runtime: MCP metadata **Exposed** under the recorded isolated configuration (not the production install) |
| **Physical observation** | **Partial.** First physical bootstrap used dedicated candidate runtime with `AMIGENT_TESTING=1`: one baseline, second request refused, no automatic recovery observed on that path. Not a full Area A matrix on the physical daemon. |
| **Framework responsibility retained** | Durable taint across process restarts; recovery authorisation; capability admission; assessment of **composite** operations (each constituent still assessed individually) |
| **Admission implication** | Further physical ops must keep testing profile + single-use authorisation; do not assume Area A on production/sibling installs |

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
| **Physical observation** | **Yes (first session).** Run `44d9f78a-9d54-4207-80fe-9aabf564eee6` (2026-12-04): Observed `amiga_baseline` after offline host-mapping correction. Protocol **5**; OS ApolloOS / KS 51.51 / 68080; memory and volumes reported; daemon revision **unavailable**; `daemon.sysinfo.loaded` **unavailable**. Live `T:` / assignments **not_provided**. Host roster id/name/address remain host-side metadata. Actual numeric telemetry stays in local operational records. |
| **Operator-assisted interim** | Historical O7/O8 console figures retained with timestamps but are **not** current Observed memory. Environment class and `T:` assign still not Observed. |
| **Admission implication** | Baseline / RAM: list / screen-text / formal smoke need not be repeated solely to refresh retained evidence (four independent trees including formal run `8dcc16da-…`). Further physical ops require new single-use contracts. `amiga_tasks` / `amiga_loaded` remain deferred. Host Phase 3 simulated, isolated, and first physical formal observation are **accepted** ([`phase3-simulated-observation-acceptance.md`](phase3-simulated-observation-acceptance.md), [`phase3-isolated-observation-acceptance.md`](phase3-isolated-observation-acceptance.md), [`phase3-physical-formal-observation-closeout.md`](phase3-physical-formal-observation-closeout.md)); next assessed step is the first substantive ApolloOS behavioural test ([`phase3-first-apolloos-behavioural-test-assessment.md`](phase3-first-apolloos-behavioural-test-assessment.md)). |

---

## 3. Area C — Controlled temporary storage (**parked**)

| Field | Content |
| --- | --- |
| **ATestFramework requirement** | C-REQ-1–4 in [`amigent-capability-requirements.md`](amigent-capability-requirements.md) §3 |
| **AmiGent status** | **Parked / incomplete.** Draft PR #32; reviewed head `594a6ef71eb7f0b31c07267bae490001d1b6477c`. **Not merged.** Must not block ATestFramework work |
| **What has been developed (committed on the draft branch only)** | Controlled capture under authorised `RAM:` roots; exclusive namespaces; ownership-safe collision handling; volatility attestation; packing-aligned confined replies; trailing cleanup after successful body delivery; `_put` admission policy; resource-safe admission **refused** while C-REQ-3 is open (`refuse_resource_safe_admission` / equivalent) |
| **What remains unresolved** | Hard **runtime** storage bounds in **production** `SystemTags` capture (C-REQ-3). Standalone AmigaOS 3.1 feasibility **accepted**; daemon integration + ApolloOS R10 remain open ([`phase3-area-c-option-d-feasibility.md`](phase3-area-c-option-d-feasibility.md)). `resource_safe_ready` stays false. General **EXEC** admission remains blocked. |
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
| Physical Stage 2 / restricted admission | PRs #14–#20 on `main`. Observed baseline + Observed `amiga_list` on `RAM:` + Observed defaults-only `amiga_screen_text` (close-outs [`stage2-ram-list-closeout.md`](stage2-ram-list-closeout.md), [`stage2-screen-text-closeout.md`](stage2-screen-text-closeout.md); review [`stage2-discovery-review.md`](stage2-discovery-review.md)). First physical formal observation smoke closed out ([`phase3-physical-formal-observation-closeout.md`](phase3-physical-formal-observation-closeout.md)). Target disposition **CLEAN**; authorisations consumed. Not a verified operational baseline. Further contact still requires a new session contract. |
| Physical target / deployment | Physical contact only under explicit single-use authorisation; no production AmiGent/daemon changes; Area C parked |

---

## 5. Restricted-tool applicability after protocol-5 observation

| Tool | Wire | Protocol-5 fit (this target) | Side effects / notes | Next-step posture |
| --- | --- | --- | --- | --- |
| `amiga_list` (non-recursive) | `DIR` | **Applicable** — `DIR` is on the restricted opcode set | Connect residuals (SYSINFO/COMPRESS) already characterised; recursive refused before wire; discloses directory names | **Observed** for exact `path=RAM:` / `recursive=False` under `readonly_discovery` ([`stage2-ram-list-closeout.md`](stage2-ram-list-closeout.md)) and again under `formal_observation` smoke ([`phase3-physical-formal-observation-closeout.md`](phase3-physical-formal-observation-closeout.md)). Entry names remain local-only. Does **not** establish inventory correctness, write usability, `T:` assign, or EXEC readiness. Do not repeat solely to refresh evidence. |
| `amiga_screen_text` | `TEXT` | **Applicable** — SYSINFO `text=1` (not `NOTEXT`); TEXT opcode 32 Observed | Depends on daemon text hooks; returns sensitive screen content | **Observed** for defaults-only under `readonly_discovery` (sanitised close-out [`stage2-screen-text-closeout.md`](stage2-screen-text-closeout.md)). Screen bodies local-only. Does **not** establish Workbench/OS/`T:` inference or verified operational baseline. Filtered args remain untested. |
| `amiga_tasks` | `TASKS` / proto-5 map | **Uncertain / likely unavailable** — needs proto ≥6 or `tasklist=1`; `loaded` capability field unavailable on this daemon | Heuristic environment only | Deferred until extension evidence |
| `amiga_loaded` | `LOADED` | **Uncertain / likely unavailable** — needs proto ≥6 or `modules=1`; `daemon.sysinfo.loaded` unavailable | `Forbid` while traversing Exec lists | Deferred until extension evidence |

---

## 6. Open follow-ups (not decided here)

1. Echo behavioural oracle is locked ([`phase3-amiga-dos-echo-oracle.md`](phase3-amiga-dos-echo-oracle.md)); physical EXEC stays blocked (no exception).
2. Continue minimum Area C work: daemon-integrate option D Write-ceiling on the draft branch ([`phase3-area-c-option-d-feasibility.md`](phase3-area-c-option-d-feasibility.md)); keep `resource_safe_ready` false until daemon + ApolloOS proof. Note: Shell-internal `Echo` did not hit custom `SYS_Output`; accepted plumbing used `C:Echo`.
3. Operational mitigations for deferred host-hardening items 1–5 ([`deferred-host-hardening.md`](deferred-host-hardening.md)).
4. Reassess `amiga_tasks` / `amiga_loaded` only if future baseline/SYSINFO advertises the required protocol-5 extensions (do not deploy a new daemon solely for this; do not re-run successful discovery merely to refresh evidence).
5. Deferred R76 follow-ups (ordinary-baseline marker validation; offline exact-timestamp tooling) remain tracked; they do **not** block Phase 3 host work.
6. Simulated observation increment (PR #21) is closed — [`phase3-simulated-observation-acceptance.md`](phase3-simulated-observation-acceptance.md).
