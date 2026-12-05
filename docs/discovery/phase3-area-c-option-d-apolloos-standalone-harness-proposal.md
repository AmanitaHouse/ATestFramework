# ApolloOS R10 — physical standalone native-harness proposal

> **Complete operational proposal (unissued).** No physical contact, mint,
> deployment, AmiGent EXEC, daemon replacement, persistent S: marker,
> unrestricted MCP, or Area C merge.
> `resource_safe_ready()` stays **false**. PRs #32/#33 remain draft.
> **Daemon development scope frozen** (R98 harness + capture sync only).
**AmiGent tip:** `1b56403427124ee8e8bfb59da3dc4dca061b2190`.

The runnable harness and full operational contract are:

- Harness source: AmiGent `tests/native/amiga/bounded_output_physical_standalone_harness.c`
- Contract: `phase3-area-c-option-d-apolloos-standalone-operational-contract.md`
- **Approval digest binds the complete contract file** (not this summary): contract §13

## Bound summary

| Item | Value |
| --- | --- |
| Namespace | `RAM:atest-apollo-standalone/` |
| Echo ceiling | 32; oracle rc==0 + `ATEST_ORACLE_OK` |
| Flood ceiling | 64; absolute staged writer path |
| Staging | SELF/WRITER/APPROVED on volatile/read-only paths (**not** `C:`) |
| Attestation | `ATTEST_RAM` CLI only (no S: marker) |
| Fail-fast | yes; always teardown after capture create; halt on uncertainty |
| Session | one invocation; ≤10 min stop/escalation; no automatic retries |
| Reserve | harness `reserve need=` (rehearsal 312832) |
| Harness SHA-256 | `4418fa972c12441c2237287cc5e20c23005f3c81410494f55d5002e65749eab2` (18124 bytes) |
| Writer SHA-256 | `823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7` (2072 bytes) |
| Contract digest (zero-masked) | `80ca68f94da82a80077ffef9e2f2f20e6a3875b9e43d0ce474288699c126ebd2` |
| Recovery | reboot on uncertain; never manual FreeSignal of live handler |

## Pass criteria

1. Exclusive reserve + ordinary collision refusal on pre-existing namespace
2. Fail-fast sequencing; materialise Close + exact persisted bytes; exact lengths 32/6/64
3. Echo oracle rc==0 within 32 **or** command-unavailable stop
4. Flood sticky overflow via absolute writer path
5. Handler ack via `parent_wait_armed` + Forbid-synced `signal_die` (not pointer snapshot alone)
6. Uncertainty ⇒ halt; owned-only cleanup; never ALL PASS on cleanup failure/uncertainty

## Focused disposable rehearsal

Completed on WinUAE disposable (not physical): ALL PASS; ordinary collision refused;
assertion teardown; cleanup-fail ownership retain; C: staging refused.
