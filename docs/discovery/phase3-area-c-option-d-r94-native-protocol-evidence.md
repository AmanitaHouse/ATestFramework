# R97 native protocol evidence (disposable WinUAE)

Sanitised summary for ATF PR #29. Local artefacts under
`.atestframework/host-state/physical-enablement/disposable-r92-a4000/evidence/`.

## Verdict

Fresh disposable execution of the **R97 corrected exclusive-admission path** on
private `127.0.0.1:16801`: **14/14 PASS**.
`resource_safe_ready` remains **False**. Physical EXEC blocked.

Prior R94 10/10 is **not** substituted for this tip.

## Cases

| Case | OK |
| --- | --- |
| short_echo_exact | True |
| reservation_release_after_success | True |
| competing_admission_refusal | True |
| reservation_free_after_competitor_hold | True |
| compress_off | True |
| compress_on | True |
| finite_flood_limit | True |
| timeout_orphan | True |
| post_orphan_echo | True |
| interrupted_transfer | True |
| post_interrupt_echo | True |
| exclusive_namespace_collision | True |
| capture_bound_refusal | True |
| capture_overflow_failure | True |

Collision vs bound-refusal are separate cases. Reconnect/post-orphan are
disposable-only and are not an ATF halt-on-uncertainty exception.

## Binary association

```json
{
  "suite": "R97",
  "port": 16801,
  "listen_policy": "127.0.0.1 only from host verifier",
  "physical_endpoint_blocked": "10.20.20.199:6801",
  "key_file": "disposable-r94.key",
  "ram_attestation": "S:amigent.ram-volatile (operator-attested; non-mutating Lock)",
  "source_worktree": "## spike/creq3-option-d-bounded-fh...origin/spike/creq3-option-d-bounded-fh [ahead 1]",
  "binaries": {
    "bounded_output_systemtags_harness": {
      "sha256": "4c338152f1e6449544f1fc321da888a7000d4d53be5ba8e34e335e5380011a5c",
      "size": 13452
    },
    "bounded_flood_writer": {
      "sha256": "823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7",
      "size": 2072
    },
    "bounded_daemon_capture_smoke": {
      "sha256": "800b3e8e602263f7922a76608b9de1ccc4ed1d397f1334efcb20573d437235cb",
      "size": 6452
    },
    "amigentd": {
      "sha256": "64ebab54b6b950a7b213e6b54707993391852d90e3026e7cf1fc88dd52d0272a",
      "size": 128000
    },
    "amigentd.000": {
      "sha256": "40b8b3d7315dd67f05638e8cce74c4636506527da3bb663172f6a9cfb5591d8b",
      "size": 132624
    },
    "amigentd.apollo": {
      "sha256": "71368e1784056a035f3cef0311ac2ae6e6611a63b5a6ee9581b601a4e4e73c93",
      "size": 135672
    }
  },
  "resource_safe_ready": false
}
```

## Verifier procedure

See `phase3-area-c-option-d-r94-protocol-verifier.md` (R97 competing admission +
reservation release polling).

## Next gate

Physical ApolloOS standalone harness proposal (offline):
`phase3-area-c-option-d-apolloos-standalone-harness-proposal.md`.
