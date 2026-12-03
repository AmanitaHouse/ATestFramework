# Deferred Host Hardening (Post–Increment 1)

> **Status:** Recorded and **retained**. These residual limitations do **not** prevent acceptance of the simulated host foundation or of host-only Increment 2 (restricted AmiGent adapter with offline simulated MCP). They **must** be reconsidered before admitting physical target execution. This document is intentionally not another general foundation correction cycle.

Related: [`ADR-0010`](../adr/0010-initial-implementation-technology-stack.md), [`host-only-implementation-increment.md`](host-only-implementation-increment.md), [`restricted-amigent-adapter.md`](restricted-amigent-adapter.md).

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

Identified during restricted-adapter acceptance. They **do not** reopen acceptance of the simulated Increment 2 adapter, but must be addressed or explicitly resolved before live admission:

6. **Identity uncertainty on wholly malformed baseline responses**  
   When an entire `amiga_baseline` payload is malformed, identity uncertainty must remain a hold — not an ordinary mapping failure that permits another target request.

7. **Persistence failures during blocked-result handling**  
   Evidence / result / completion-record persistence failures during blocked paths must continue to classify as infrastructure failures while retaining exclusion and any known communications outcome (amend-after-completion-failure remains the Increment 1 pattern).

8. **Truncation of long raw provider responses**  
   Long provider texts may be truncated in persisted evidence; live admission needs an explicit policy for preserving enough raw material for audit without unbounded storage.

---

## Boundary

Do not treat closure of this list as a prerequisite for simulated-foundation acceptance, Increment 2 acceptance, or automated host CI. Do treat it as a gate discussion before physical execution, live adapters with mutating capability, or unattended recovery automation.
