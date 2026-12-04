# Physical Stage 2 Preparation — Readiness Record

> **Status:** Restricted physical **admission path implemented** and verified against TLS FakeAmiga under Increment 4 isolation. **Default physical contact remains prohibited.** Real physical authorisation and operator preflight are **not** minted or executed in this increment.
>
> **Basis:** Merged Increment 4 on `main` (`b2d97092e9b56b3b6b75a5add53fab79a80badc3`, tree ≡ reviewed PR #12 head `2ef9d79…`). AmiGent Areas A/B reference `f3990b6bcb1c08155da50701eea488d9ecf748ff`. Area C remains parked.
>
> **Related:** [`amigent-capability-requirements.md`](amigent-capability-requirements.md), [`amigent-capability-integration.md`](amigent-capability-integration.md), [`stage-2-operator-assisted-procedure.md`](stage-2-operator-assisted-procedure.md), [`stage-2-operator-preflight-worksheet.md`](stage-2-operator-preflight-worksheet.md), [`isolated-amigent-integration.md`](isolated-amigent-integration.md), [`deferred-host-hardening.md`](deferred-host-hardening.md), [`physical_admission.py`](../../src/atestframework/adapt/amigent/physical_admission.py).

---

## 1. Objective and boundary

Implement and verify the narrowly constrained admission path for a **separately authorised**, supervised, read-only physical ApolloOS discovery session whose **only** permitted target operation is `amiga_baseline`.

This increment:

- implements registration, disposition, authorisation, network contract, limits, preflight representation and the sealed single-op path;
- verifies that path against TLS-enabled FakeAmiga under Increment 4 isolation (`host_simulated_tls`);
- does **not** contact a physical target;
- does **not** mint non-fictional physical authorisation;
- keeps `DEFAULT_PHYSICAL_CONTACT_ALLOWED=False` and refuses `contact_mode=physical`.

---

## 2. Proposed physical-discovery runtime

### 2.1 Decision

| Option | Assessment |
| --- | --- |
| Production / sibling WSL MCP install (`amigent==1.4.0`) | **Rejected** for Areas A/B: no `amiga_baseline`, no `AMIGENT_TESTING` hold semantics |
| Increment 4 isolated FakeAmiga candidate | **Evidence only** of host integration under isolation — **not** automatically the approved physical-discovery runtime |
| **Dedicated Areas A/B candidate install** at pin `f3990b6…` | **Proposed** — separately identifiable from production; same pin/tree/digest contract as Increment 4 |

### 2.2 Proposed identity (operator decision still required)

| Field | Proposed value | Status |
| --- | --- | --- |
| Source revision | `f3990b6bcb1c08155da50701eea488d9ecf748ff` | Established (AmiGent Areas A/B) |
| Source tree | `3e37e1706c217ed3ee941e4b5e873015d5978423` | Established |
| `src/` digest | `26752f2e0d570f35d2ca7f8148d16575afc0034ffb8d061a145b52d5aa0edd1c` | Established for clean archive |
| Package | `amigent==1.5.0` from that pin | Established on Increment 4 candidate |
| MCP dependency | `mcp==1.30.0` (as recorded on candidate) | Established on Increment 4 candidate |
| Interpreter | Dedicated Linux venv, **not** the production MCP interpreter | Requires operator confirmation of path for physical session |
| Installation path | Separate tree (e.g. `~/atestframework-stage2-candidate`) distinct from production | Requires operator decision |
| Launch | `python -m amigent.server` with controlled env (below) | Established pattern; physical env differs (TLS, real host, real roster) |
| Production MCP config | Untouched | Established policy |

### 2.3 Required launch configuration (physical session — not executed here)

When separately authorised:

- `AMIGENT_TESTING=1`
- `AMIGENT_READ_ONLY=1`
- `AMIGENT_REQUIRE_TLS=1`
- `AMIGENT_NO_UPDATE_CHECK=1` (or equivalent outbound-update suppression accepted by operator)
- Dedicated `XDG_CONFIG_HOME` established **before** AmiGent import (FOLDER is fixed at import)
- Explicit machine selector / roster id (no default, no sole-machine fallback, no fleet scan)
- Loopback-only isolation is **not** assumed for physical discovery; Increment 4 isolation remains a host FakeAmiga gate

### 2.4 Operator decisions still open

1. Confirm dedicated candidate path vs any other Areas A/B-bearing install.
2. Confirm whether physical-session `XDG_CONFIG_HOME` is a fresh directory or a carefully reviewed copy of selected roster/TLS pins (never silent production reuse).
3. Confirm physical network endpoint and TLS pin provenance (operator-assisted; not scraped by this preparation).

---

## 3. Host-only TLS verification (R51)

### 3.1 Trust model (source-grounded, AmiGent `f3990b6`)

AmiGent TLS is **certificate-pin** based (`tls.py`): no CA/DNS hostname check; pin file `tls-<name|id|address>.pem` under the config folder; `AMIGENT_REQUIRE_TLS=1` refuses plaintext, refuses `AMIGENT_TLS=off`, refuses missing pin, and (with testing/read-only) refuses `amigactld` fallback.

### 3.2 Facilities reused (not a new TLS simulator)

Harness: `tools/physical_stage2_prep/host_tls_assessment.py` + `tls_front_reuse.py`, under Increment 4 `unshare -Urmn` via `run_isolated_tls.sh`.

Reuses AmiGent test facilities from pin `f3990b6` (`tests/test_mcp_safety.py`): **TlsFront**, Tripwire, KeyedFake, temporary certificates, plaintext/control-channel tripwires. Dedicated XDG and controlled env are set **before** AmiGent import. Fictional loopback only; no production secrets; no physical contact.

**Admission integrity (corrected):** the framework-baseline TLS path uses intact Increment 4 checks — live `require_current_isolation` / `require_tls_assessment_isolation`, live `require_live_candidate_digest` / candidate-interpreter probe (package path, package version, MCP version). It does **not** patch `compute_src_content_digest` or install a fictional boundary hook. Pin/tree/digest files alone are preliminary; failed gates stop and record the real blocker.

Fixture: [`fixtures/physical-stage2-prep/host_tls_assessment.json`](fixtures/physical-stage2-prep/host_tls_assessment.json) (paths sanitised).

### 3.3 Actual host outcomes (isolated run)

| Case | Result | Evidence class |
| --- | --- | --- |
| Missing pin | Refused before cleartext | Host Simulated |
| TLS disabled despite `REQUIRE_TLS` | Refused | Host Simulated |
| Legacy `amigactld` / control-channel fallback | Refused | Host Simulated |
| Successful authenticated TLS | Handshake + `list_dir`; `is_tls=True`; no tripwire knocks | Host Simulated (TlsFront) |
| Wrong certificate | `CERTIFICATE_VERIFY_FAILED`; no rediscovery/retry; no tripwire knocks | Host Simulated |
| Invalid trust material (non-PEM pin) | Connection/handshake refused before authenticated work | Host Simulated |
| Plaintext on TLS port | `WRONG_VERSION_NUMBER` / refuse; no tripwire knocks | Host Simulated |
| Connection / handshake failure | Connection refused; no plaintext diagnostic; no rediscovery | Host Simulated |
| No plaintext diagnostic under testing | Tripwires quiet after TLS refuse | Host Simulated |
| No automatic rediscovery/retry | `not_attempted` / hold semantics; no follow-up | Host Simulated |
| Framework baseline over TlsFront | Intact Increment 4 admission + `RestrictedAmiGentDiscovery`; live digest/isolation; handshake; permitted opcodes; quiet tripwires; roster bind; persisted baseline; provider terminated | Host Simulated |

### 3.4 Remaining TLS gap

| Gap | Status |
| --- | --- |
| Physical ApolloOS `amigentd` TLS / AmiSSL / `TLSONLY` / pin compatibility | **Unknown** — host TlsFront evidence is **not** Observed daemon evidence |

### 3.5 Distinction retained

Verified host-side authenticated TLS against AmiGent's existing TlsFront ≠ physical daemon TLS compatibility.

---

## 4. Physical target identity, binding, and disposition (R52)

### 4.1 Identity layers

Keep these identities separate (`PhysicalTargetBinding`; not an admission enablement):

| Layer | Role |
| --- | --- |
| Framework target id | Stable ATestFramework logical target (**authoritative disposition key**) |
| AmiGent roster id / machine selector | Host roster identity only |
| Configured network endpoint | Operator-supplied address/port — not discovered by scan |
| TLS peer identity | Pin fingerprint / pin file identity |
| Operator-confirmed hardware identity | Console/label/serial — operator-assisted |
| OS / daemon identity from baseline | Framework-observed only after authorised exchange |

**Rules:** roster id alone ≠ hardware; explicit endpoint; no fleet scan/default; mismatches → stop.

### 4.2 Authoritative disposition across sessions

Layout: `PhysicalSessionLayout` / `physical_session.py`.

| Rule | Policy |
| --- | --- |
| Stable target identity | `framework_target_id` is the durable key |
| One authoritative store | Single `DispositionStore` root per physical target |
| Session evidence | Nested under `authoritative_root/sessions/<session_id>/evidence` |
| Pre-session inspection | `inspect_before_session` / `refuse_fresh_dir_bypass` before any session |
| Fresh directory bypass | **Forbidden** — a new evidence/state dir must not clear prior taint, UNKNOWN, incomplete, or unresolved exclusion |
| Concurrent operations | **Forbidden** — no other framework session or ordinary AmiGent client against the same target during the session |
| Manual lock clear | **Not** sufficient recovery; unresolved exclusion requires the established recovery and verification procedure |
| Distributed coordination / queue reconciliation | **Remain deferred** (items 2; no general foundation redesign) |

Evidence before **pre-contact admission**: operator-confirmed binding + dedicated runtime identity + TLS pin presence (host files) + completed operator preflight (§5). Evidence from the first baseline belongs to **post-exchange verification**.

---

## 5. Operator-assisted baseline procedure

Refined procedure: [`stage-2-operator-assisted-procedure.md`](stage-2-operator-assisted-procedure.md) (**O1–O11**).

**Indispensable operator actions:** environment class, OS strings, live `Assign` including `T:`, memory/`Avail` + reserve judgement, volumes/responsiveness, daemon path/flags/revision as visible, physical recovery capability, hardware identity confirmation.

**Cursor / host:** evidence dirs, manifests, runtime inventory from operator-named paths, GitHub/repo admin, host-only TLS harness, binding drafts, disposition-store layout.

**Do not yet ask the operator to run physical preflight commands** — deliver the procedure for review first.

---

## 6. Deferred host hardening vs restricted physical baseline

See [`deferred-host-hardening.md`](deferred-host-hardening.md) Stage 2 assessment (updated for R52).

| Item | Decision for first supervised baseline |
| --- | --- |
| 1 Completion ↔ exclusion | **Operational mitigation:** authoritative store + session evidence nesting; no fresh-dir bypass |
| 2 Queue reconciliation | **Retain deferred** (no batch queue) |
| 3 PID liveness | **Operational mitigation:** inspect disposition/exclusion before session; manual lock clear ≠ recovery |
| 4 Host durability | **Retain deferred**; existing fail-closed paths |
| 5 Exclusive scope | **Operational control required:** one authoritative store, one operator session; no concurrent clients |

Increment 4 residuals retained: AF_VSOCK (FakeAmiga netns only); admission ≠ sandbox; artifact-presence ≠ full payload audit.

---

## 7. Physical Stage 2 admission checklist (R53)

### 7.1 Phases (non-circular)

1. **Pre-contact admission** — host/runtime/TLS-pin/operator preflight/binding/disposition inspection complete; **no** requirement for daemon revision Observed via MCP.
2. **Authorised initial restricted baseline exchange** — single `amiga_baseline` only.
3. **Post-exchange verification and disposition** — classify result, hold/taint, persist evidence.
4. **Permission for any subsequent discovery** — **not** implied by (2).

### 7.2 Checklist

| Prerequisite | Classification | Notes |
| --- | --- | --- |
| Areas A/B pin `f3990b6` as physical-discovery source | Established (proposed); **operator confirms** install path | |
| Dedicated candidate ≠ production | **Operator confirms** | |
| Production MCP config untouched | Established (policy) | |
| `TESTING` + `READ_ONLY` + `REQUIRE_TLS` | Established (policy) | |
| Host TlsFront assessment actionable | **Done** (this prep); physical daemon TLS still unknown | |
| Authenticated TLS to physical daemon | **Requires separately authorised physical observation** | Gap |
| Binding: framework id + roster + endpoint + TLS peer + hardware id | **Operator confirms** | |
| Authoritative disposition store inspected; admissible | **Required** before session | Fresh dir must not bypass |
| No concurrent target ops | **Operator / host control** | |
| Operator preflight **O1–O11** | **Operator confirms** (not requested yet) | See procedure for indispensable vs may-be-unavailable |
| Memory headroom + operational reserve judgement (O7) | **Indispensable judgement** before initial contact | No invented ApolloOS thresholds — derive from operator-confirmed capacity |
| Operational responsiveness (O8) | **Must be confirmed** before admission (or explicit refuse) | |
| Unknown daemon identity/flags (O5) | **Admission may proceed** for baseline-only if operator records `unavailable` and accepts uncertainty; EXEC remains blocked | Acceptable unknowns because EXEC prohibited |
| Unknown `T:` / Assign | Acceptable for baseline-only; **blocks EXEC** | |
| Time limits (host process / connect / handshake / operation) | See §8 concrete bounds | Exceed → abort, hold, no retry |
| Deferred hardening 1–5 accepted with mitigations | Established | |
| AF_VSOCK / non-sandbox / artifact-presence limits | Established | |
| Physical admission factory enabled | **Not applicable — must remain disabled** | This PR does not implement admission |
| Area C / EXEC / writes / GUI / recovery automation | **Blocked** | |
| First baseline Observed fields | Post-contact only | Not a circular pre-contact gate |

### 7.3 Stop conditions (exact)

Stop and refuse further ordinary ops on: communications loss / uncertain completion / conflicting markers; roster identity mismatch; unavailable **indispensable** preflight fields; resource uncertainty admitting doubt about safe continuation; host persistence failure retaining exclusion; any attempt to expand beyond `amiga_baseline`; plaintext or control-channel fallback; automatic recovery; concurrent clients; fresh-dir bypass of prior disposition.

---

## 8. First physical discovery authorisation proposal

> **This section does not authorise execution. This preparation PR does not implement physical admission.**

| Field | Proposal |
| --- | --- |
| Intended target | Operator-named ApolloOS machine; explicit endpoint + roster + hardware id |
| Runtime | Dedicated `f3990b6` candidate (§2); not production `1.4.0` |
| Permitted operation | **`amiga_baseline` only** |
| Required preflight | O1–O11 complete per procedure + binding + TLS pin present + REQUIRE_TLS env + disposition admissible |
| Expected daemon opcode scope | `CMD_CHANNEL` (20), `SYSINFO` (30), `VOLUMES` (31), `COMPRESS` (34) as applicable — **no** `EXEC` (21), **no** `NOTE` (37) |
| Known / possible side effects | Channel open; connect-time SYSINFO packing-rate learning; possible COMPRESS negotiation; protocol 5+ deflate measurement on first SYSINFO; **not** zero-effect |
| Concrete time limits | Host provider process wall: **120 s**; TCP connect: **10 s**; TLS handshake: **15 s**; single `amiga_baseline` operation: **60 s**. Exceed any → abort that attempt, treat as communications/incomplete per shared failure contract, **no automatic retry** |
| Memory / reserve | Operator-confirmed free memory (O7) + explicit **operational reserve judgement** that remaining headroom is adequate for a single baseline exchange. **No invented ApolloOS numeric threshold** in this record — operator decision is required |
| Responsiveness | O8 operational responsiveness confirmed before admission |
| Evidence destinations | Authoritative disposition root; session evidence under `sessions/<id>/evidence` |
| Failure handling | Shared failure contract; session hold; durable disposition (TAINTED/UNKNOWN as applicable); **no automatic recovery** |
| Provider termination | Kill/close host MCP provider process and release host resources |
| Target recovery | Operator physical console only ([`ADR-0005`](../adr/0005-physical-recovery-and-deferred-automation.md)); framework does not automate power/video |
| Verified operational baseline | Distinct from provider termination and from target recovery: means compatible restricted baseline persisted with honest provenance and clean or honestly recorded disposition |
| Success evidence | Compatible assessment; baseline result persisted; provenance tier not overclaimed; no EXEC/NOTE; tripwire/comms contract satisfied; disposition recorded; provider closed |
| Safely contained failure disposition | Durable `TAINTED` or `UNKNOWN` on authoritative store as applicable; exclusion retained until established recovery/verification; session evidence retained; no clear-to-CLEAN via fresh directory |
| Stop conditions | §7.3 |
| Operator recovery | Physical console recovery per ADR-0005 |

Unknown side effects or unresolved **indispensable** safety prerequisites **prevent admission**.

### 8.1 Implementation status (R54–R58 close-out)

Implemented modules (default physical contact **off**):

| Piece | Enforcement class | Module / guarantee |
| --- | --- | --- |
| Registration | application | `physical_registration.py` — one authoritative registration+disposition mapping; identity change blocked while tainted; alternate-root bypass refused |
| Disposition | application | `physical_session.py` / `refuse_fresh_dir_bypass` — nested session evidence cannot clear unresolved disposition |
| Authorisation (R54) | durable application claim | `physical_authorisation.py` — atomic `auth_claims/` + exclusive session dir under disposition root; reuse across reconstruction/restart/concurrent refused; bound to full preflight/registration/runtime/deadline digests; frozen dataclass; physical non-fictional mint refused |
| Preflight (R55) | application schema | `physical_preflight.py` — central O1–O11; refuse missing/empty/duplicate/contradictory/invalid availability; refuse marking indispensable optional; affirmative resource tokens; baseline-only O4/O5 unavailable allowed; no invented ApolloOS memory thresholds |
| Network / runtime (R56) | application | `physical_network.py` + admission — exact `host:base_port`; TLS port = base+1 (AmiGent pin); roster resolves selector→endpoint; authorisation binds **certificate fingerprint** (`sha256:…`), not AmiGent revision label; runtime identity/config from verified identity record; screen_port derived from endpoint |
| Limits (R57) | framework lifetime | `physical_limits.py` — `ProviderLifetimeGuard` independently terminates provider; operation budget caps send + response wait (send_timeout alone is insufficient); catalogued 120s/60s are **intended_pending_verification** (mechanism verified by short subprocess tests; do not call those bounds hard until duration-verified); TCP 10s / TLS 15s **not_independently_available** — proposed smallest alternative: cover under operation budget (**not silently ratified**) |
| Seal / ownership (R58) | application + discovery exclusion | `physical_admission.py` — durable claim before launch; exclusive `begin_execution` from open through final disposition; adapter/exchange not exposed; setup failures force-terminate provider; admission-path e2e scenarios in isolated verify |

Host verification fixture: [`fixtures/physical-stage2-prep/physical_admission_verify.json`](fixtures/physical-stage2-prep/physical_admission_verify.json) (`host_simulated_tls` only; admission-path scenarios).

### 8.2 Recommendations for the first supervised physical session (not approved)

These are concrete recommendations for operator decision — **not** ratified by this PR.

1. **Network boundary.** Application-level endpoint restrictions, dedicated XDG configuration, authenticated TLS, and supervised single-op admission are **necessary but not sufficient** as a physical-network guarantee. Increment 4 loopback `unshare` is FakeAmiga verification only. A **narrowly scoped OS-level network restriction** (allow only the authorised host:ports for the supervised process) remains the recommended indispensable control before non-fictional physical contact, unless the operator explicitly accepts residual host-egress risk under supervised procedure alone.
2. **Connection/handshake timing.** Independent 10s TCP / 15s TLS limits are unavailable through AmiGent MCP without AmiGent changes (out of scope). **Proposed contract:** retain those figures as requirements-on-paper; enforce a single overall baseline operation budget that covers connect+handshake+exchange+termination accounting; record unmet independent limits as a known gap. Do not treat budget coverage as ratification of a changed requirement.
3. **Minimum change to enable separately authorised physical mode.** (a) Operator-completed non-fictional O1–O11 preflight; (b) non-fictional `SessionAuthorisation` mint path with `contact_mode=physical` and `DEFAULT_PHYSICAL_CONTACT_ALLOWED` flip under explicit operator gate; (c) physical TLS compatibility evidence; (d) dedicated runtime/config confirmation; (e) operator decision on item 1. No Area C / EXEC / AmiGent source changes required for that minimum.

---

## 9. Remaining blockers before physical contact

1. Operator confirmation of dedicated runtime path and session config directory.
2. Operator execution of the assisted preflight (worksheet); not started.
3. Physical TLS compatibility observation (daemon AmiSSL / pin / TLSONLY).
4. Explicit non-fictional physical session authorisation (not minted here).
5. Operator decision on **physical network boundary** (OS-level vs supervised app-level acceptance) — see §8.2; **not approved by this PR**.
6. Timing contract acceptance for unavailable independent TCP/TLS limits — see §8.2; **not approved by this PR**.

---

## 10. Verification notes

- Ordinary CI independent of physical targets, production credentials, AmiGent installs, privileged isolation.
- Isolated TLS + physical-admission verification run separately (`run_isolated_tls.sh`, `run_isolated_physical_admission.sh`).
- Admission-path e2e (not merely Commands): successful baseline, sparse, wrong certificate, connection failure, interrupted baseline, deadline expiry; durable claim reuse refused; adapter/exchange not exposed.
- TLS outer gates (live isolation + live digest/probe) run **before** AmiGent import; provider exit verified by process poll/wait.
- Lifetime mechanism verified by controlled short-duration subprocess tests; catalogued 120s/60s remain intended until duration-verified.
- Published fixtures sanitise host paths.
- No fabricated physical observations; fictional auth/preflight/registration only.
- No merge without operator approval.
