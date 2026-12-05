# ApolloOS R10 — standalone native-harness proposal (next gate)

> **Proposal only.** No physical contact, production daemon replacement, mint,
> unrestricted MCP, or Area C merge. `resource_safe_ready()` stays false.
> Physical EXEC remains blocked in ATestFramework.

## Purpose

Refine the ApolloOS R10 plan into a **separate standalone native-harness**
proposal first. This gate does **not** include integrated daemon wire
verification or production `amigentd` replacement on the target.

AmigaOS 3.1 disposable emulator success (module + integrated protocol) does
**not** satisfy ApolloOS R10.

## In scope (initial physical proposal)

| Item | Binding |
| --- | --- |
| Goal | Prove bounded capture module semantics under ApolloOS dos.library / SystemTags |
| Binary | Exact `bounded_output_systemtags_harness` + `bounded_flood_writer` digests from the accepted AmiGent spike tip (record SHA-256 at authorisation time) |
| Staging | Operator-authorised volatile `RAM:` root; host `AMIGENT_EXEC_VOLATILE_OK=1` only after ram-handler attestation |
| Output limits | Tiny finite ceilings (Echo ≤ 32 bytes; flood harness ceiling 64) |
| Reserve | `amigent_bound_echo_reserve()` minimum free-mem reserve before run |
| Termination | Harness exit → Workbench/CLI returned; no production daemon left running |
| Cleanup | Delete harness scratch under authorised RAM:; retain evidence files off-target |
| Recovery | Operator recovery checklist if requesters appear (`pr_WindowPtr=-1` expected) or harness hangs |

## Explicitly out of scope (this proposal)

- Production `amigentd` / `amigentd.apollo` replacement on the physical target
- Full integrated `c_exec` / `send_output` failure matrix on physical hardware
- Classic unconfined EXEC (`arg=0` / T:) on the registered physical target
- Entire emulator failure matrix replay on ApolloOS
- Flipping `resource_safe_ready()`

## Pass criteria (standalone)

1. Ready/dead handler handshake; no requester hang.
2. Exact-limit + spanning Write rejection.
3. Finalize → materialise order; post-handover `final_*` metrics; exact materialised bytes.
4. External Echo oracle **only if** ApolloOS command availability is confirmed independently.
5. Sticky overflow independent of command rc.
6. Budget/ceiling refuse zero, max+1; Echo reserve accounted.

## Follow-on (not this proposal)

Integrated daemon verification on ApolloOS only after this standalone harness is
accepted, with a separate authorisation package.

## Relationship to disposable evidence

Disposable WinUAE integrated protocol 10/10 and residual R94–R96 corrections
remain AmigaOS 3.1 evidence. Reconnect/post-orphan tests are disposable-emulator
verification only and are **not** an exception to ATestFramework
halt-on-uncertainty policy.
