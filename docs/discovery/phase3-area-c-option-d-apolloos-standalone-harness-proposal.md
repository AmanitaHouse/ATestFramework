# ApolloOS R10 — physical standalone native-harness proposal

> **Complete operational proposal (unissued).** No physical contact, mint,
> deployment, AmiGent EXEC, daemon replacement, persistent S: marker,
> unrestricted MCP, or Area C merge.
> `resource_safe_ready()` stays **false**. PRs #32/#33 remain draft.
> **Daemon development scope frozen** after R97.
**AmiGent tip:** `741b82f00828f8918eedf38e8816025af4e2d41e`.

The runnable harness and full operational contract are:

- Harness source: AmiGent `tests/native/amiga/bounded_output_physical_standalone_harness.c`
- Contract: `phase3-area-c-option-d-apolloos-standalone-operational-contract.md`

## Bound summary

| Item | Value |
| --- | --- |
| Namespace | `RAM:atest-apollo-standalone/` |
| Echo ceiling | 32 |
| Flood ceiling | 64; absolute staged writer path |
| Attestation | `ATTEST_RAM` CLI only (no S: marker) |
| Fail-fast | yes; halt on uncertainty without freeing live handler resources |
| Session | one invocation; ≤10 min stop/escalation boundary |
| Reserve | harness `reserve need=` (rehearsal 312832) |
| Harness SHA-256 | `472461421fb54466dfa9f6af78176cf740516c51d4a5c0c0e1257f5fc7366cf6` (12480 bytes) |
| Writer SHA-256 | `823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7` (2072 bytes) |
| Recovery | reboot on uncertain; never manual FreeSignal of live handler |

## Pass criteria

1. Exclusive reserve + collision refusal on pre-existing namespace  
2. Fail-fast sequencing; materialise Close + exact persisted bytes  
3. Echo oracle within 32 **or** command-unavailable stop  
4. Flood sticky overflow via absolute writer path  
5. Handler ack via `parent_wait_armed` under Forbid (not pointer snapshot alone)  
6. Uncertainty ⇒ halt; owned-only cleanup on success only  

## Disposable rehearsal

Completed on WinUAE disposable (not physical): ALL PASS; collision refused;
fail-stop without ATTEST_RAM. Not a substitute for physical authorisation.
