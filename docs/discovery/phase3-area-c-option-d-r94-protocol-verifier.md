# Disposable protocol verifier procedure (R94 residual)

Private loopback only: `127.0.0.1:16801`. Never `10.20.20.0/24`.

## Prep

1. Cross-build `amigentd`, harness, smoke, flood writer (ApolloCrossDev / m68k-amigaos-gcc).
2. Stage into disposable DH0/DH1; UAE `A4000Test-R94-disposable.uae` with
   `kickstart_rom_file=D:\Development\per\amiga\amiga-os-310-a4000.rom`,
   `bsdsocket_emu=true`, `sana2=false`.
3. Fresh disposable key → `S:amigent.key` + evidence `disposable-r94.key` (not the physical key).
4. Boot; wait for `DH1:Harness/daemon-ready.txt` and TCP accept on 16801.

## Env (host)

```
AMIGENT_KEY=<disposable>
AMIGENT_TESTING=1
AMIGENT_EXEC_SCRATCH=RAM:atest-r94
AMIGENT_EXEC_VOLATILE_OK=1
AMIGENT_TLS=off
```

Ensure `RAM:atest-r94` exists (`makedir`) before confined EXEC.

## Cases (sanitised JSON keys)

| case | expect |
| --- | --- |
| short_echo_exact | rc=0; exact oracle bytes; cleanup removed/retained/uncertain |
| compress_off / compress_on | same bytes |
| finite_flood_limit | output_limit |
| timeout_orphan | code 2; post_orphan_echo ok (disposable only) |
| interrupted_transfer | reconnect + post_interrupt_echo (disposable only) |
| exclusive_namespace_collision | object exists (separate from bound refusal) |
| capture_bound_refusal | ceiling 0 / max+1 / budget refuse — not collision |
| capture_overflow_failure | ceiling 1 → output_limit |

Write `R94_PROTOCOL_RESULTS.json` with per-case objects `{case, ok, ...}` and
binary digests. No physical secrets.

## Policy note

Reconnect/post-orphan success on the disposable emulator does **not** waive
ATestFramework halt-on-uncertainty for physical / MCP admission.
