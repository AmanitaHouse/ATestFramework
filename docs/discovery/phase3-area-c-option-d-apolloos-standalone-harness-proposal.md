# ApolloOS R10 — physical standalone native-harness proposal

> **Proposal only.** No physical contact, operational mint, deployment,
> unrestricted MCP, AmiGent EXEC, or Area C merge.
> `resource_safe_ready()` stays **false**. Physical AmiGent EXEC remains blocked.

## Purpose

Physical-specific **standalone** bounded-capture harness under ApolloOS R10.
This is **not** the disposable emulator binary unchanged, **not** production
`amigentd` replacement, and **not** integrated AmiGent EXEC.

Accepted in principle as the next gate after AmigaOS 3.1 disposable residual
work. This document binds the offline authorisation package.

## Exact bindings (fill digests at authorisation time)

| Item | Binding |
| --- | --- |
| Source revision | AmiGent spike tip SHA (record at authorisation; must include R97 reserve/owned_ok) |
| Build | ApolloCrossDev / documented m68k flags for the physical target CPU |
| Binaries | `bounded_output_systemtags_harness` + `bounded_flood_writer` only — SHA-256 + size recorded before session |
| Namespace | One exclusive authorised volatile RAM root, e.g. `RAM:atest-apollo-standalone/` |
| Paths | All executable staging copies, scratch, and materialise outputs under that single RAM namespace — **no** `DH1:Harness/harness-mat-out`, **no** persistent volume writes |
| Attestation | Operator places non-RAM `S:amigent.ram-volatile` (or successor) only if Handler BSTR identity is unavailable; non-mutating Lock only |
| Command | Independently justified Echo (record absolute path + version probe). Missing command ≠ capture failure — stop and classify as **command unavailable** |
| Cases (finite, one invocation) | (1) reserve/owned exclusivity unit checks (2) exact-limit Write (3) spanning refuse (4) finalize→materialise under RAM namespace (5) flood sticky overflow (6) Echo oracle **if** command available |
| Output limits | Echo ≤ 32 bytes; flood ceiling 64 bytes |
| Resource reserve | Numerical free-mem reserve ≥ staging binaries + sum of case budgets (`amigent_bound_budget_bytes` per case) + `AMIGENT_BOUND_SAFETY_MARGIN` + retained-uncertainty allowance (one capture struct). Record AvailMem before start |
| Duration | Maximum session wall-clock **≤ 10 minutes**; single harness invocation |
| Stop conditions | Uncertainty; requester hang; reserve/owned failure; free-mem below reserve; command unavailable; any case FAIL |
| Retries | **None** after unsafe lifetime uncertainty — halt; no further cases |
| Termination evidence | Harness stdout captured to operator-held host log only (off-target); Workbench/CLI returned; no daemon left running |
| Cleanup | Delete only harness-owned objects under the authorised RAM namespace |
| Recovery | Operator checklist: confirm no leftover handler port; free AllocSignal if uncertain retain; reboot if uncertain_live would block later work |

## Explicitly out of scope

- Production `amigentd` / `amigentd.apollo` on the target
- AmiGent EXEC / TCP protocol / Area C integration
- Full emulator failure-matrix replay
- Fresh baseline telemetry or capability discovery beyond the minimal admission
  checks this experiment itself requires (RAM Handler identity or attested
  marker; free-mem vs reserve; command presence)
- Flipping `resource_safe_ready()`

## Pass criteria

1. Exclusive reserve: owner proceeds; competitor refused; release restores admit.
2. Ready/dead handler handshake; no requester; parent signal freed after ack.
3. Exact-limit + spanning Write rejection; sticky overflow ≠ command rc.
4. Finalize → materialise under the authorised RAM namespace; post-handover `final_*`.
5. Echo exact bytes **or** explicit command-unavailable stop (not scored as capture fail).
6. Uncertainty ⇒ halt; no automatic continuation.

## Relationship to disposable evidence

Disposable WinUAE integrated protocol verifies the **daemon** path. This proposal
is a **separate** physical standalone module proof. Emulator reconnect/post-orphan
success is not an ATF halt-on-uncertainty exception.
