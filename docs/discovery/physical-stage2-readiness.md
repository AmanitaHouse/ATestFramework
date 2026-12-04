# Physical Stage 2 Preparation — Readiness Record

> **Status:** Host-only preparation for review. **Does not authorise** physical target contact, enable physical admission in the framework, upgrade production AmiGent, or alter production MCP configuration.
>
> **Basis:** Merged Increment 4 on `main` (`b2d97092e9b56b3b6b75a5add53fab79a80badc3`, tree ≡ reviewed PR #12 head `2ef9d79…`). AmiGent Areas A/B reference `f3990b6bcb1c08155da50701eea488d9ecf748ff`. Area C remains parked.
>
> **Related:** [`amigent-capability-requirements.md`](amigent-capability-requirements.md), [`amigent-capability-integration.md`](amigent-capability-integration.md), [`stage-2-operator-assisted-procedure.md`](stage-2-operator-assisted-procedure.md), [`isolated-amigent-integration.md`](isolated-amigent-integration.md), [`deferred-host-hardening.md`](deferred-host-hardening.md), binding schema `adapt/amigent/physical_binding.py`.

---

## 1. Objective and boundary

Prepare a complete, reviewable admission procedure for a **separately authorised**, restricted, read-only physical ApolloOS discovery session whose **only** proposed framework operation is `amiga_baseline`.

This increment:

- assesses host runtime choice, TLS host-side behaviour, target identity binding, operator preflight, deferred hardening relevance, and stop conditions;
- does **not** contact the physical target;
- does **not** launch a provider process capable of reaching the physical daemon;
- does **not** enable a physical-admission factory or seal in ATestFramework.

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
- Dedicated `XDG_CONFIG_HOME` (fresh roster/TLS pins for the session; **not** production `~/.config/amigent` reuse without explicit operator choice)
- Explicit machine selector / roster id (no default, no sole-machine fallback, no fleet scan)
- Loopback-only isolation is **not** assumed for physical discovery (physical networking is required); Increment 4 isolation remains a host FakeAmiga gate, not the physical operating model

### 2.4 Operator decisions still open

1. Confirm dedicated candidate path vs any other Areas A/B-bearing install.
2. Confirm whether physical-session `XDG_CONFIG_HOME` is a fresh directory or a carefully reviewed copy of selected roster/TLS pins (never silent production reuse).
3. Confirm physical network endpoint and TLS pin provenance (operator-assisted; not scraped by this preparation).

---

## 3. Host-only TLS verification

### 3.1 Trust model (source-grounded, AmiGent `f3990b6`)

AmiGent TLS is **certificate-pin** based (`tls.py`): no CA/DNS hostname check; pin file `tls-<name|id|address>.pem` under the config folder; `AMIGENT_REQUIRE_TLS=1` refuses plaintext, refuses `AMIGENT_TLS=off`, refuses missing pin, and (with testing/read-only) refuses `amigactld` fallback.

### 3.2 What was verified host-side (this preparation)

Harness: `tools/physical_stage2_prep/host_tls_assessment.py` (fictional credentials / temporary material only; no production secrets; no physical daemon).

| Case | Result | Tier |
| --- | --- | --- |
| `AMIGENT_REQUIRE_TLS=1` + no pin | Refuses before cleartext send (`TlsRequired` / required_failure) | Host-side Simulated / source-compatible |
| `AMIGENT_REQUIRE_TLS=1` + `AMIGENT_TLS=off` | Refuses (`REQUIRED_OFF_TEXT`) | Host-side |
| `AMIGENT_REQUIRE_TLS=1` / testing / read-only vs `amigactld` | Plain control-channel fallback refused | Host-side (FakeAmiga / source contract) |
| Combined testing+read-only+require_tls env construction | Protected flags retained; production roster reuse blocked by existing admission patterns | Host-side |
| Authenticated TLS handshake to a **simulated amigentd TLS listener** | **Not available** — FakeAmiga speaks plain AMGT; no existing TLS FakeAmiga in-tree | **Gap recorded** |
| Physical daemon certificate / protocol / AmiSSL / `TLSONLY` | **Unknown** — must not be inferred; requires separately authorised physical observation | Unknown |

### 3.3 Distinction retained

Verified host-side REQUIRE_TLS refusal and fallback prevention ≠ physical daemon TLS compatibility. Physical Stage 2 must treat daemon TLS capability as **requires separately authorised physical observation** until observed under operator control.

---

## 4. Physical target identity and binding

Keep these identities separate (`PhysicalTargetBinding` schema; not an admission enablement):

| Layer | Role |
| --- | --- |
| Framework target id | ATestFramework logical target |
| AmiGent roster id / machine selector | Host roster identity only |
| Configured network endpoint | Operator-supplied address/port — not discovered by scan |
| TLS peer identity | Pin fingerprint / pin file identity |
| Operator-confirmed hardware identity | Console/label/serial — operator-assisted |
| OS / daemon identity from baseline | Framework-observed only after authorised exchange |

**Rules:**

- Roster id **alone** does not establish hardware identity.
- Explicit target selection required; no implicit default, fleet scan, automatic discovery, or address fallback.
- Mismatch between expected roster id and returned baseline roster id → durable uncertainty / refuse further ordinary ops (existing adapter behaviour).
- Mismatch between operator-confirmed hardware identity and any later Observed claim → stop; do not invent reconciliation.
- Live identity verification is **out of scope** for this preparation increment.

Evidence before **pre-contact admission**: operator-confirmed binding record + dedicated runtime identity + TLS pin presence (host files) + completed operator preflight (Section 5). Evidence from the first baseline call belongs to **post-exchange verification**, not circular pre-contact requirements.

---

## 5. Operator-assisted baseline procedure

Refined procedure: [`stage-2-operator-assisted-procedure.md`](stage-2-operator-assisted-procedure.md).

**Indispensable operator actions (physical console):** environment (Workbench / CLI without Workbench / uncertain), OS strings, live `Assign` including `T:`, memory/`Avail`, volumes/responsiveness, daemon path/flags/revision as visible, physical recovery capability statement.

**Autonomous / Cursor-capable host steps:** prepare evidence directories, draft manifests, record host runtime inventory from paths the operator names, GitHub/repo administration, checklist status updates, host-only TLS assessment harness.

**Do not yet ask the operator to run physical preflight commands** — deliver the procedure for review first (this document + updated procedure).

---

## 6. Deferred host hardening vs restricted physical baseline

| Item | Relevance to Stage 2 baseline | Risk if deferred | Must resolve before first physical request? | Decision |
| --- | --- | --- | --- | --- |
| 1 Completion vs exclusion association | Medium — post-failure inspection clarity | Mis-attributing exclusion to wrong run during review | No for single-run supervised session | **Retain deferred**; use single dedicated state dir per session |
| 2 Queue reconciliation | Low if one supervised baseline | Higher for unattended queues | No | **Retain deferred** |
| 3 PID liveness | Low/medium on single operator host | Stale exclusion lock | Prefer fresh state dir; manual clear if stuck | **Retain deferred**; operational mitigation |
| 4 Host durability / fsync | Medium — disposition/evidence | Lost taint record | Accept host FS semantics; fail closed on persistence errors (existing) | **Retain deferred**; existing fail-closed paths suffice |
| 5 Exclusive execution single-host | High if shared state dir | Concurrent sessions | Yes operationally: one state dir, one operator session | **Operational control required**; no distributed lock work |

**Increment 4 residuals (retained, assessed for physical model):**

| Residual | Physical relevance | Action |
| --- | --- | --- |
| AF_VSOCK | Isolation residual for FakeAmiga netns; **not** a physical-network control | Retain; do not start general isolation project for physical |
| Admission ≠ sandbox | Application controls are not a comprehensive security sandbox | Retain explicitly in admission checklist |
| Artifact-presence evidence checks | E2e fixtures check presence; not full independent payload audit | Retain; physical session should retain bounded raw evidence under existing limits |

**No foundation/architecture reopen.** No sequential-execution redesign. No distributed coordination project.

---

## 7. Physical Stage 2 admission checklist

### 7.1 Phases (non-circular)

1. **Pre-contact admission** — host/runtime/TLS-pin/operator preflight/binding complete; **no** requirement for daemon revision Observed via MCP.
2. **Authorised initial restricted baseline exchange** — single `amiga_baseline` only.
3. **Post-exchange verification and disposition** — classify result, hold/taint, persist evidence.
4. **Permission for any subsequent discovery** — **not** implied by (2); requires separate authorisation.

### 7.2 Checklist

| Prerequisite | Classification |
| --- | --- |
| Areas A/B pin `f3990b6` chosen as physical-discovery source | Established (proposed); **Requires operator confirmation** of install path |
| Dedicated candidate ≠ production install | **Requires operator confirmation** |
| Production MCP config untouched | Established (policy) |
| `AMIGENT_TESTING` + `AMIGENT_READ_ONLY` + `AMIGENT_REQUIRE_TLS` intended | Established (policy); **Requires host-only verification** of chosen install metadata before contact |
| Host-side REQUIRE_TLS refusal / no plaintext / no amigactld fallback | **Requires host-only verification** (partially done; see §3) |
| Authenticated TLS to physical daemon | **Requires separately authorised physical observation** |
| Explicit framework target + roster + endpoint + TLS pin + hardware id recorded | **Requires operator confirmation** |
| Operator preflight O1–O8 (procedure) | **Requires operator confirmation** (not requested yet) |
| `T:` / Assign recorded | **Requires operator confirmation** (blocks EXEC only; baseline itself does not resolve Assign) |
| Workbench / CLI-without-Workbench / uncertain | **Requires operator confirmation** |
| Deferred hardening 1–5 accepted with operational mitigations | Established (this record) |
| AF_VSOCK / non-sandbox / artifact-presence limits acknowledged | Established |
| Physical admission factory enabled in framework | **Not applicable** — must remain disabled |
| Area C / EXEC / writes / GUI / recovery commands | **Blocked** |
| First baseline OS/daemon Observed fields | **Requires separately authorised physical observation** (post-contact; not a circular pre-contact gate) |

### 7.3 Stop conditions (exact)

Stop and refuse further ordinary ops on: communications loss / uncertain completion / conflicting markers; roster identity mismatch; unavailable mandatory preflight fields marked blocking by operator policy; resource uncertainty that admits doubt about safe continuation; host persistence failure retaining exclusion; any attempt to expand beyond `amiga_baseline`; plaintext or control-channel fallback; automatic recovery actions.

---

## 8. First physical discovery authorisation proposal

> **This section does not authorise execution.**

| Field | Proposal |
| --- | --- |
| Intended target | Operator-named ApolloOS machine; explicit endpoint + roster + hardware id |
| Runtime | Dedicated `f3990b6` candidate (§2); not production `1.4.0` |
| Permitted operation | **`amiga_baseline` only** |
| Required preflight | Completed operator procedure + binding record + TLS pin present + REQUIRE_TLS env |
| Expected daemon opcode scope | `CMD_CHANNEL` (20), `SYSINFO` (30), `VOLUMES` (31), `COMPRESS` (34) as applicable — **no** `EXEC` (21), **no** `NOTE` (37) |
| Known / possible side effects | Channel open; connect-time SYSINFO packing-rate learning; possible COMPRESS negotiation; protocol 5+ deflate measurement on first SYSINFO; **not** zero-effect |
| Time / resource bounds | Single baseline call; supervised; abort on hold/comms-loss; no retries |
| Evidence destinations | Dedicated host state dir under `.atestframework/` (local; not committed) |
| Failure handling | Shared failure contract; session hold; durable disposition; no automatic recovery |
| Stop conditions | §7.3 |
| Operator recovery | Physical console recovery per ADR-0005; framework does not automate power/video |
| Success | Compatible restricted baseline persisted; provenance not overclaimed; no EXEC/NOTE; hold clean or durable taint recorded honestly; subprocess/session closed |

Unknown side effects or unresolved mandatory safety prerequisites **prevent admission**.

---

## 9. Remaining blockers before physical contact

1. Operator confirmation of dedicated runtime path and session config directory.
2. Operator execution of the assisted preflight procedure (not started).
3. Physical TLS compatibility observation (daemon AmiSSL / pin / TLSONLY).
4. Explicit operator authorisation for the first baseline session (this proposal is not that authorisation).
5. Optional: close FakeAmiga TLS simulation gap if host-side authenticated handshake verification is demanded before contact (not started; not a general TLS infrastructure project).

---

## 10. Verification notes

- Ordinary CI remains independent of physical targets, production credentials, AmiGent installs, and privileged isolation.
- Host TLS assessment is recorded separately from ordinary CI.
- No fabricated physical observations.
