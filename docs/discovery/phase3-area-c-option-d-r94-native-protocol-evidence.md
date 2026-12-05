# R94–R96 native protocol evidence (disposable WinUAE)

Sanitised summary for ATF PR #29. Full local artefacts under
`.atestframework/host-state/physical-enablement/disposable-r92-a4000/evidence/`
(not production secrets; disposable loopback key only).

## Verdict

Integrated daemon protocol verification on private `127.0.0.1:16801`:
**10/10 PASS**.
`resource_safe_ready` reported **False**.
Physical prefixes blocked: `['10.20.20.']`.

## Cases

| Case | OK |
| --- | --- |
| short_echo_exact | True |
| compress_off | True |
| compress_on | True |
| finite_flood_limit | True |
| timeout_orphan | True |
| post_orphan_echo | True |
| interrupted_transfer | True |
| post_interrupt_echo | True |
| exclusive_namespace_or_bound | True |
| capture_overflow_failure | True |

## Plan separation

See `phase3-area-c-option-d-apolloos-r10-plan.md`: standalone native compatibility
vs integrated daemon verification. No classic unconfined EXEC on the registered
physical ApolloOS target.

## Binary association

```json
{
  "port": 16801,
  "listen_policy": "127.0.0.1 only from host verifier",
  "physical_endpoint_blocked": "10.20.20.199:6801",
  "key_file": "disposable-r94.key",
  "binaries": {
    "bounded_output_systemtags_harness": {
      "sha256": "cd7cb08c61c8430d1ee31c02ef0f1c28d760f20d6e88e6fba6a2acb8d99abe0c",
      "size": 9716
    },
    "bounded_flood_writer": {
      "sha256": "823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7",
      "size": 2072
    },
    "bounded_daemon_capture_smoke": {
      "sha256": "a545c81eeba09f4b16171d48986273a5ccb0c81cf863241d08573958bda7b2b0",
      "size": 6012
    },
    "amigentd": {
      "sha256": "7436d05cb6817a5674581aeff2a62f3ef587c69989d2dcd1dd2115f503a1a184",
      "size": 126648
    }
  },
  "note": "ROM-resident RAM: SegList accepted as volatile ram-handler",
  "ram_probe": {
    "handler_bptr": 0,
    "seglist": 0,
    "acceptance": "dol_Task live handler"
  }
}
```
