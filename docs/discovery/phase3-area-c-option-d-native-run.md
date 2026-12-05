# Native AmigaOS 3.1 feasibility run — R92/R93 harness

**Not ApolloOS R10 verification.** AmigaOS emulator success does not satisfy ApolloOS.

## Environment

| Item | Value |
| --- | --- |
| Emulator | AmiKit XE RabbitHole `winuae.exe` |
| Config | disposable `A4000Test-R92-disposable.uae` (isolated copy; originals untouched) |
| Kickstart ROM | `D:\Development\per\amiga\amiga-os-310-a4000.rom` (KS 40.68 A4000) |
| OS report | Kickstart 40.68, Workbench 40.42 (02/18/94) |
| dos.library | 40.3 (04/01/93); harness: version=40 revision=3 |
| Isolation | `bsdsocket_emu=false`, `sana2=false`, `uaeserial=false`, `scsi=false`; only disposable DH0/DH1 host dirs mounted |
| Network / passthrough | Disabled |

## Binary

| File | SHA-256 | Size |
| --- | --- | --- |
| `bounded_output_systemtags_harness` | `4fd554be310299024ef6399bf56a18e69daed714399bb7f33fb858c7ca10597b` | 7940 |
| `bounded_flood_writer` | `823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7` | 2072 |

## Termination evidence

- `run-marker.txt`: `R92-harness-start` then `R92-harness-done`
- UserStartup invoked `C:uae-configuration SPC_QUIT 1` after harness
- WinUAE process exited cleanly after quit
- Harness stdout final line: `ALL PASS` (AmigaDOS `RETURN_OK`)

## Complete harness stdout

```
bounded_output_systemtags_harness R92/R93 ceiling=64
dos.library version=40 revision=3
CASE alloc_accounting
  store_cap=160 dos_buf=32 handler_band=512 (accounted separately; not double-counted)
CASE dos_exact_span
  case=dos_exact_span rc=0 written=32 rejected=1 tripped=1 writes=2 ends=0 flush=1 cap=32 close=1 shut=1 store=160 dosbuf=0 overhead=512
  case=dos_span rc=0 written=6 rejected=5 tripped=1 writes=2 ends=0 flush=1 cap=6 close=1 shut=1 store=160 dosbuf=0 overhead=512
CASE buffered_flush
  case=buffered_flush rc=0 written=20 rejected=20 tripped=1 writes=2 ends=0 flush=1 cap=20 close=1 shut=1 store=160 dosbuf=32 overhead=512
CASE echo_oracle
  case=echo_oracle rc=0 written=16 rejected=0 tripped=0 writes=2 ends=0 flush=0 cap=16 close=1 shut=1 store=160 dosbuf=0 overhead=512
CASE systemtags_flood_writer
  flood_writer rc=10 (Write-fail != termination)
  case=systemtags_flood_writer rc=10 written=64 rejected=17 tripped=1 writes=6 ends=0 flush=2 cap=64 close=1 shut=1 store=160 dosbuf=0 overhead=512
ALL PASS
```

## Notes

- R92: handler-owned MsgPort; ready/dead handshakes; FH buffer fields as offsets; Close owns FH; no use-after-close; conservative free if shutdown unacked; `pr_WindowPtr=-1` suppresses disk-full requesters.
- R93: DOS Write exact/span via real Write; finite `bounded_flood_writer` via SystemTags; sticky overflow independent of rc; capture inspected from snapshot before Close.
- **Echo distinction (preserve):** unqualified Shell-internal `Echo` under SystemTags produced `writes=0` to the custom FH. The accepted oracle case used external **`C:Echo ATEST_ORACLE_OK`**. Do not treat that plumbing PASS as Shell-internal Echo compatibility.
- Feasibility **accepted**; C-REQ-3 remains open pending daemon integration + ApolloOS R10.
- `resource_safe_ready()` remains **false**. No daemon production deploy, physical ApolloOS, live EXEC, or Area C merge.
