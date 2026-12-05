# Disposable protocol verifier procedure (R97)

Private loopback only: `127.0.0.1:16801`. Never `10.20.20.0/24`.

## Prep

1. Cross-build tip `amigentd`, harness, smoke, flood writer.
2. Stage into disposable DH0/DH1; place `S:amigent.ram-volatile` attestation.
3. UAE `A4000Test-R94-disposable.uae` with Kickstart 3.1 ROM; `bsdsocket_emu=true`.
4. Fresh disposable key → `S:amigent.key`.
5. Boot; wait for `DH1:Harness/daemon-ready.txt` and TCP accept on 16801.

## Env

```
AMIGENT_KEY=<disposable>
AMIGENT_TESTING=1
AMIGENT_EXEC_SCRATCH=RAM:atest-r94
AMIGENT_EXEC_VOLATILE_OK=1
AMIGENT_TLS=off
```

## Required cases (fresh tip — do not reuse prior JSON)

| case | expect |
| --- | --- |
| short_echo_exact | rc=0; exact oracle; cleanup |
| reservation_release_after_success | two sequential Echo OK |
| competing_admission_refusal | second EXEC → `exec capture busy` while hold alive |
| reservation_free_after_competitor_hold | Echo OK after orphan release (poll) |
| compress_off / compress_on | exact bytes |
| finite_flood_limit | output_limit |
| timeout_orphan | code 2 |
| post_orphan_echo | Echo OK after poll |
| interrupted_transfer / post_interrupt_echo | reconnect Echo OK |
| exclusive_namespace_collision | object exists |
| capture_bound_refusal | ceiling refuse (not collision) |
| capture_overflow_failure | output_limit |

Write `R97_PROTOCOL_RESULTS.json` with per-case objects and binary digests.

## Policy

Reconnect/post-orphan disposable success ≠ ATF halt-on-uncertainty exception.
`resource_safe_ready` stays false.
