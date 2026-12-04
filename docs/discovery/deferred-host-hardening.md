# Deferred Host Hardening (Post–Increment 1)

> **Status:** Recorded and **retained**. These residual limitations do **not** prevent acceptance of the simulated host foundation or of host-only Increment 2 (restricted AmiGent adapter with offline simulated MCP). They **must** be reconsidered before admitting physical target execution. This document is intentionally not another general foundation correction cycle.

Related: [`ADR-0010`](../adr/0010-initial-implementation-technology-stack.md), [`host-only-implementation-increment.md`](host-only-implementation-increment.md), [`restricted-amigent-adapter.md`](restricted-amigent-adapter.md), [`physical-stage2-readiness.md`](physical-stage2-readiness.md), [`physical_session.py`](../../src/atestframework/adapt/amigent/physical_session.py).

---

## Residual limitations

1. **Completion checks vs exclusion association**  
   Historical completion inspection should eventually associate exclusion state with the *specific* run being inspected, rather than relying only on per-target lock presence plus run marker status.

2. **Queue reconciliation across interruption**  
   Queue reconstruction preserves pending entries, `RUNNING`→`INCOMPLETE` transitions and completed result history for the simulated foundation, but fuller reconciliation across arbitrary interruption boundaries requires further hardening.

3. **PID-based liveness detection**  
   Distinguishing active from abandoned exclusion holders uses best-effort host PID liveness. PID reuse on some platforms remains a documented limit of the single-host model.

4. **Host durability and filesystem semantics**  
   Persistence uses atomic replace and `fsync` where supported; genuine `fsync` failures propagate. Durability is only as strong as the host filesystem's semantics (including network or fused filesystems).

5. **Exclusive execution scope**  
   Overlapping-execution exclusion is limited to a **single host sharing one state directory** (`O_CREAT|O_EXCL`). It is not distributed locking across hosts or machines.

---

## Live-admission residuals (post–PR #9)

Identified during restricted-adapter acceptance. Items **6–8** are **resolved at the Increment 3 protocol/adapter boundary** ([`restricted-stdio-integration.md`](restricted-stdio-integration.md)); they no longer block further host-only protocol work. Items **1–5** above remain open before physical execution.

6. **Identity uncertainty on wholly malformed baseline responses** — **Resolved (Increment 3).** Malformed / contradictory envelopes and mapping failures record `identity_uncertain` and refuse further ordinary requests.
7. **Persistence failures during blocked-result handling** — **Resolved (Increment 3).** Blocked-path evidence/result/completion failures retain exclusion and classify as host persistence / infrastructure failure without inventing recovery.
8. **Truncation of long raw provider responses** — **Resolved (Increment 3).** Explicit bounded-retention policy (`evidence_limits`); truncation is recorded and completeness is not overclaimed.

---

## Boundary

Do not treat closure of this list as a prerequisite for simulated-foundation acceptance, Increment 2/3/4 host-only acceptance, or automated host CI. Do treat remaining items 1–5 as a gate discussion before physical execution, live adapters with mutating capability, or unattended recovery automation.

---

## Stage 2 restricted-baseline assessment (preparation; R52)

Assessed against a **supervised, single-session, `amiga_baseline`-only** physical discovery model ([`physical-stage2-readiness.md`](physical-stage2-readiness.md)). No distributed locking, sequential-execution redesign, or foundation reopen.

### Authoritative disposition (operational mitigation for items 1, 3, 5)

| Requirement | Approach |
| --- | --- |
| Stable physical target identity | `framework_target_id` on `PhysicalTargetBinding` / `PhysicalSessionLayout` |
| One authoritative persistent disposition store | Single `DispositionStore` root per target (`open_authoritative_store`) |
| Session-specific evidence | Nested under `authoritative_root/sessions/<session_id>/evidence` |
| Inspect before each session | `inspect_before_session` — refuse when not admissible |
| No fresh-directory bypass | `refuse_fresh_dir_bypass` — a new evidence/state directory must not clear prior taint, UNKNOWN, incomplete execution, or unresolved exclusion |
| No concurrent target operations | Operational control: one operator session; no other framework sessions or ordinary AmiGent clients against the same target |
| Unresolved exclusion recovery | Requires the **established recovery and verification procedure**; **manually clearing a stale lock is not sufficient recovery** |
| Distributed coordination / queue reconciliation | **Remain deferred** (item 2); no general foundation redesign |

| Item | Relevance | Risk if deferred | Must resolve before first physical request? | Smallest correction | Verification |
| --- | --- | --- | --- | --- | --- |
| 1 Completion ↔ exclusion | Medium (post-failure review) | Wrong-run attribution; fresh-dir wipe of history | **Yes operationally** (mitigate, do not redesign) | Authoritative store + nested session evidence; refuse fresh-dir bypass | Unit coverage of `refuse_fresh_dir_bypass`; preflight inspect |
| 2 Queue reconciliation | Low | Incomplete queue rebuild if interrupted mid-batch | No (no batch queue for first baseline) | None now — **retain deferred** | N/A for single call |
| 3 PID liveness | Low–medium | Stale exclusion lock misread as clear | **Yes operationally** (mitigate) | Inspect disposition/exclusion before session; abandoned holders → UNKNOWN; **do not treat manual lock delete as recovery** | Preflight checklist + recovery procedure |
| 4 Host durability | Medium | Lost taint/evidence | Fail-closed already present | Retain existing atomic write / persistence failure paths | Existing unit coverage; no change required |
| 5 Exclusive scope | High if shared state | Concurrent sessions | **Yes operationally** | One host, one authoritative store, one operator session; no concurrent AmiGent clients | Preflight checklist |

**Retained Increment 4 residuals (not closed by this assessment):** AF_VSOCK isolation residual (FakeAmiga netns — not a physical-network control); application admission ≠ sandbox; e2e artifact-presence checks ≠ full independent payload audit.

---

## Local Windows MCP EOF intermittency (recorded; not suppressed)

Observed on host Windows while exercising the full unit suite locally during PR #15 operational corrections (head lineage around `0d48397…` / follow-on boundary close-out):

| Observation | Detail |
| --- | --- |
| Failure mode | Nine unit tests failed with `TransportBroken` / `McpError: EOF on stdout (process exit code=None)` in `tests/unit/test_mcp_closeout.py` and `tests/unit/test_mcp_corrections_r41_r46.py` |
| Immediate re-run | Same modules re-run alone: **green** (exit 0) |
| Host CI | Ubuntu/Windows × Python 3.11/3.15 matrix: **8/8 SUCCESS**, **241 passed** per PR matrix job on the reviewed enablement/correction heads |
| Treatment | **Deferred** — recorded here; not quarantined, skipped, or silenced. Not treated as a blocker for the intended **Linux** dedicated execution path (`/home/ami/atestframework-inc4-candidate` + venv). Do **not** start a general Windows debugging project unless further evidence shows a Linux-path blocker. |

This entry does not close items 1–5 above.

**Retained** for the first-physical-session-preparation increment: same qualification applies; do not treat intermittent local Windows MCP EOF as a Linux dedicated-path blocker.

## Provider-lifetime guard unit-test synchronisation (recorded)

One Ubuntu 3.11 push-run failure on `test_provider_lifetime_guard_terminates_subprocess` (`terminated["ok"] is False` while `guard.fired` was True) was investigated as **timer/main-thread synchronisation instability**, not a weakened termination assertion: the close-out test now waits on a `force_terminate` completion Event before asserting process exit. Safety assertion unchanged. Re-run was green.
