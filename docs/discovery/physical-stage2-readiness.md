# Physical Stage 2 — Enablement and Operational Readiness

> **Status:** Restricted physical **enablement** implemented on `feature/physical-stage2-enablement`. Admission path verified against TLS FakeAmiga / TlsFront under Increment 4 isolation. **Default physical contact remains prohibited.** This enablement **does not authorise** physical contact, mint a session authorisation, or execute a physical session.
>
> **Basis:** PR #14 squash-merged to `main` (`b15bd1c…`, tree ≡ reviewed head `5a6e342…`). AmiGent Areas A/B pin `f3990b6bcb1c08155da50701eea488d9ecf748ff`. Area C remains parked. Operating model: **[ADR-0011](../adr/0011-initial-supervised-physical-operating-model.md)** (Accepted).
>
> **Related:** [`physical-stage2-first-session-proposal.md`](physical-stage2-first-session-proposal.md), [`physical-stage2-operator-preflight-instructions.md`](physical-stage2-operator-preflight-instructions.md), [`stage-2-operator-assisted-procedure.md`](stage-2-operator-assisted-procedure.md), [`stage-2-operator-preflight-worksheet.md`](stage-2-operator-preflight-worksheet.md), [`amigent-capability-integration.md`](amigent-capability-integration.md).

---

## 1. Objective and boundary

Complete the **minimum** host enablement required to support a **separately authorised** supervised physical ApolloOS baseline discovery — reusing admission, restricted discovery adapter, disposition store, and verified Areas A/B runtime.

This increment:

- closes retained PR #14 qualifications (finalisation associations, lifetime-through-shutdown, stable physical identity);
- enables a restricted physical execution **path** that remains default-off;
- records ADR-0011 as accepted decisions (not proposals);
- prepares dedicated runtime verification and operator preflight instructions (O1–O11);
- does **not** contact a physical target, mint physical authorisation, or flip `DEFAULT_PHYSICAL_CONTACT_ALLOWED`.
- does **not** treat enablement as physical admission execution — the sealed path remains default-off.

---

## 2. Dedicated physical-discovery runtime

### 2.1 Decision

| Option | Assessment |
| --- | --- |
| Production / sibling WSL MCP install (`amigent==1.4.0`) | **Rejected** for Areas A/B |
| Increment 4 isolated FakeAmiga candidate | **Evidence** of host integration — reuse as dedicated candidate where practical |
| **Dedicated Areas A/B candidate** at pin `f3990b6…` | **Accepted pin**; host-only identity verification in this enablement |

### 2.2 Identity contract

| Field | Value |
| --- | --- |
| Source revision | `f3990b6bcb1c08155da50701eea488d9ecf748ff` |
| Source tree | `3e37e1706c217ed3ee941e4b5e873015d5978423` |
| `src/` digest | `26752f2e0d570f35d2ca7f8148d16575afc0034ffb8d061a145b52d5aa0edd1c` |
| Package | `amigent==1.5.0` |
| MCP dependency | `mcp==1.30.0` |
| Production MCP config | **Untouched** |

Host-only verifier: `tools/physical_stage2_enablement/verify_dedicated_runtime_host.py`.

### 2.3 Launch configuration (physical session — not executed here)

- `AMIGENT_TESTING=1`, `AMIGENT_READ_ONLY=1`, `AMIGENT_REQUIRE_TLS=1`
- Outbound-update suppression (`AMIGENT_NO_UPDATE_CHECK=1` or accepted equivalent)
- Dedicated `XDG_CONFIG_HOME` before AmiGent import
- Single intended machine; explicit selector; no scan/default/fleet fallback
- Operator-owned TLS pin material prepared under dedicated config only (specific approval; secrets not printed)

---

## 3. Ratified operating model (ADR-0011)

Accepted for the **initial supervised** physical Stage 2 session only:

| Requirement | Approved policy |
| --- | --- |
| Network enforcement | Tightly restricted application-level admission |
| Residual host-egress risk | Accepted for the initial supervised session only |
| OS-level network allow-list | Deferred before unattended operation |
| Provider lifetime | Maximum **120 s** |
| Baseline operation | Maximum **60 s**, including connection and TLS handshake |
| Independent TCP/TLS limits | Previous 10 s / 15 s requirements **withdrawn** for this initial session |
| Preliminary physical TLS probe | **Not required** |
| Physical TLS compatibility | Established during the first authorised baseline exchange |
| Permitted operation | `amiga_baseline` only |
| Operator supervision | Required |
| Automatic recovery | Prohibited |

These decisions **do not** authorise physical contact. Unattended execution remains a separate future decision.

---

## 4. Enablement implementation

### 4.0 Operational corrections (R59–R61)

| Defect | Correction |
| --- | --- |
| R59 Physical launch | `open_restricted_physical_stdio_exchange` — ADR-0011 application-level launch; does not require Increment 4 isolation/loopback. Isolated launcher preserved unchanged. Path-verification simulated authorisations exercise the physical launcher on FakeAmiga under isolation (Simulated provenance). Enablement is the issued durable authorisation, not a Boolean flag. |
| R60 Runtime verify | Prefers verified Linux candidate; live source vs pinned digest/archive; exact seven-tool MCP registry intersection; controlled XDG before import; no production inherit. |
| R61 Finalisation | Mandatory baseline_result associations for successful collection; authoritative completion record before exclusion release; no mandatory post-release amend; collection ≠ operator operational baseline / CLEAN. Lifetime force-terminates promptly on expiry; armed through setup-failure terminate. |

### 4.0b Operational boundary close-out

| Topic | Enforcement |
| --- | --- |
| Trusted issuance | Simulated issuance refuses non-fictional physical; real admission refuses `simulated_issuance=True` and `unit_test_nominal_only`; **non-fictional physical gated by durable real issuance** (`issue_real_session_approval`; `REAL_PHYSICAL_EXECUTION_AVAILABLE` remains informational False until a session is separately authorised) |
| Launcher ownership | Genuine sealed `AdmittedExecutionOwnership`; durable claim contents (auth/session/target/run); active exclusion for that run; claim file alone insufficient; **single-use** `provider_launch_consumed` |
| Pending confirmation | Persist PENDING + run/session records before exclusion release; persist failure retains exclusion; meaningful observations required; taint not cleared by favourable later observation |
| Expiry terminate | `_force_terminate_exchange` calls `force_terminate` promptly; does not wait on `close()` first |

### 4.0c Carry-forward (first-session preparation increment)

Addressed in the first-physical-session-preparation increment and R62–R66 close-out (**no** physical auth mint / contact):

1. Genuine operator issuance: Cursor presents exact proposal digest; `record_operator_approval_response` then `issue_real_session_approval` (caller `approved=True` alone refused; strict Booleans).
2. Atomic single-use provider launch consume (`O_CREAT|O_EXCL` marker; no automatic reuse after failed launch).
3. Canonical approval, claim, target, session and run associations; attestation provenance retained through claim.
4. Dedicated configuration / TLS pin binding (local only); tracked proposal sanitised (R66).
5. Post-session confirmation verifies associations before PENDING→CLEAN; refuses mismatched/stale overwrite.
6. Non-fictional admission refuses fictional preflight; session-time volatile refresh + O5 uncertainty bound into the contract.

### 4.1 Closed PR #14 qualifications

| Topic | Enforcement |
| --- | --- |
| Finalisation / persistence | Validate result/evidence associations with the authorised session, target and run; durable finalisation evidence before exclusion release; persist failure retains exclusion; admission-entry tests |
| Provider lifetime | Watchdog armed through setup, operation and termination; stop only after terminate; verified process exit; combined operation budget; separate operation vs shutdown timing; distinguish enforced deadline from termination overrun |
| Stable physical identity | Refuse duplicate `operator_hardware_identity` under alternate `framework_target_id` even when both would be clean; authoritative registration+disposition root required |

### 4.2 Restricted physical path (default-off)

Requires (when eventually authorised): explicit session-bound authorisation; non-fictional completed preflight; registered physical identity; exact endpoint + TLS pin; verified dedicated runtime/config; authoritative disposition; durable single-use claim; exclusive ownership; approved limits; operator supervision + residual-egress acknowledgement.

`DEFAULT_PHYSICAL_CONTACT_ALLOWED=False`. Fictional authorisation cannot enable real physical contact. Host-simulated and physical provenance remain distinct.

### 4.3 Application-level network controls

Exact endpoint/port; machine selector; single-machine dedicated roster; selected certificate pin; mandatory authenticated TLS; testing + read-only profiles; no plaintext / legacy control-channel fallback; no scan/rediscovery/relocation; no unrelated ops; outbound-update suppression applicable. Residual host-egress risk recorded explicitly. **No** claim of OS-level containment. TLS refusal/mismatch during authorised baseline → conservative failure handling.

---

## 5. Operator preflight

Practical instructions: [`physical-stage2-operator-preflight-instructions.md`](physical-stage2-operator-preflight-instructions.md).

Host completes autonomous preparation first. Indispensable physical observations (O2, O3, O7–O10, concurrent clients) remain for a separately scheduled session. O4/O5 may stay unavailable under baseline-only policy. **No physical commands requested yet.**

---

## 6. First-session authorisation proposal

Concrete proposal (not authorisation): [`physical-stage2-first-session-proposal.md`](physical-stage2-first-session-proposal.md).

---

## 7. Admission checklist (enablement)

| Prerequisite | Status |
| --- | --- |
| Areas A/B pin `f3990b6` | Established; host-only verify |
| Dedicated candidate ≠ production | Host verify; production untouched |
| ADR-0011 operating model | **Accepted** |
| Host TlsFront / FakeAmiga admission verify | Established (prep + enablement regression) |
| Association-validated finalisation | Implemented |
| Lifetime through shutdown | Implemented |
| Stable hardware→framework identity | Implemented |
| Physical path default-off | Implemented |
| Operator preflight instructions | Prepared for review |
| Physical TLS to daemon | Unknown until authorised first baseline |
| Non-fictional physical authorisation | **Not minted** (real issuance procedure implemented; gate enforced) |
| Physical contact | **Prohibited** |

---

## 8. Remaining physical prerequisites

1. Operator review/acceptance of preflight instructions; scheduled physical observations.
2. Binding confirmation (endpoint, TLS pin provenance, hardware id).
3. Dedicated session `XDG_CONFIG_HOME` with operator-approved pin material (no silent production copy).
4. Separate authorisation mint + explicit enablement gate for that session only.
5. Supervised session execution (out of scope for this PR).
6. OS-level allow-list reconsideration before any unattended operation.

---

## 9. Verification notes

- Ordinary CI independent of physical targets / production credentials.
- Isolated TLS + physical-admission verification retained (`run_isolated_tls.sh`, `run_isolated_physical_admission.sh`).
- Unit coverage for association failure, lifetime arming order, physical default-off, fictional-cannot-enable, duplicate hardware when clean.
- Regression baseline retained (≥237 tests).
- Increment 4 residuals retained: AF_VSOCK (FakeAmiga netns only); admission ≠ sandbox; artifact-presence ≠ full payload audit.
- No fabricated physical observations; no merge without operator approval.
