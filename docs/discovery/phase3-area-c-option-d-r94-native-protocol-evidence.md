# R94–R96 native protocol evidence (disposable WinUAE)

Sanitised summary for ATF PR #29. Full local artefacts under
`.atestframework/host-state/physical-enablement/disposable-r92-a4000/evidence/`
(not production secrets; disposable loopback key only).

## Verdict

Integrated daemon protocol verification on private `127.0.0.1:16801`:
**10/10 PASS** (retained at tip `b0360af` / residual baseline).
Residual tip `ebcaf33` applies R94–R96 evidence/lifetime/admit corrections;
host + m68k failure-injection and budget harnesses rebuilt and green.
`resource_safe_ready` remains **False**.
Physical prefixes blocked: `['10.20.20.']`.
Physical EXEC remains blocked. No Area C merge.

## Retained cases (10/10)

| Case | OK |
| --- | --- |
| short_echo_exact | True |
| compress_off | True |
| compress_on | True |
| finite_flood_limit | True |
| timeout_orphan | True |
| post_orphan_echo | True (disposable only) |
| interrupted_transfer | True (disposable only) |
| post_interrupt_echo | True (disposable only) |
| exclusive_namespace_or_bound | True (legacy combined case) |
| capture_overflow_failure | True |

Reconnect/post-orphan success is **disposable-emulator verification only** and
is **not** an exception to ATestFramework halt-on-uncertainty policy.

## Residual verifier split (procedure)

See `phase3-area-c-option-d-r94-protocol-verifier.md`:

| Case | Expect |
| --- | --- |
| exclusive_namespace_collision | object exists |
| capture_bound_refusal | ceiling 0 / max+1 / budget refuse — not collision |

## Residual tip binaries

```json
{
  "port": 16801,
  "listen_policy": "127.0.0.1 only from host verifier",
  "physical_endpoint_blocked": "10.20.20.199:6801",
  "key_file": "disposable-r94.key",
  "binaries": {
    "bounded_output_systemtags_harness": {
      "sha256": "40e0bdcf9c13e3a35f868c0a77198360f22a23ea6b71523d9c7ac956871b8a14",
      "size": 12116
    },
    "bounded_flood_writer": {
      "sha256": "823f88e43e4d0ec115817fda0504a8557ef3486c587413417c8678860b0755f7",
      "size": 2072
    },
    "bounded_daemon_capture_smoke": {
      "sha256": "b1bc1b8dd1f499bdd1003631e4d6b908b385033c12edb194c6c8cb0bbc7f4747",
      "size": 6104
    },
    "amigentd": {
      "sha256": "a8672cb84cadbeb3e9349a79416dae80c202c61f5646ecdef18a30aa98afe98e",
      "size": 128028
    },
    "amigentd.000": {
      "sha256": "cf20b95cd45f573c6d4701b4aedac5bf996c99014cc2f2e7836c1219fa7748e0",
      "size": 132524
    },
    "amigentd.apollo": {
      "sha256": "8f929492d11fd7125ccad31ee3e911adecd8607786f683e05595ce1c7a3b52d7",
      "size": 135676
    }
  },
  "host_harness": {
    "bounded_output_fh": "ok",
    "bounded_budget": "ok",
    "cases": [
      "zero",
      "max",
      "max+1",
      "2^31 twin overflow",
      "u32 wrap"
    ]
  },
  "ram_policy": {
    "path_or_seglist": "verified volatile",
    "empty_handler_seglist_with_task": "create/delete probe required",
    "dol_Task_alone": "not proof of volatility"
  },
  "resource_safe_ready": false,
  "note": "Residual R94-R96 tip binaries; prior protocol 10/10 retained separately"
}
```

## Residual notes

```json
{
  "retained_prior_protocol": "R94_PROTOCOL_RESULTS.json (10/10 at residual baseline tip b0360af)",
  "residual_tip_fixes": [
    "final_* latched only after Flush+Close+handler handover",
    "unexpected Flush/Close \u2192 capture io failure (not EXEC success)",
    "overflow_flush distinguished from unexpected_io_fail",
    "mat_close_ok required before successful send",
    "exact final_store_len vs persisted size before transmission",
    "send_output copies failure category before FreeVec(r)",
    "handler_finish clears parent before dead ack; uncertain detaches parent",
    "AMIGENT_BOUND_CEILING_MAX + overflow-safe budget",
    "exclusive confined_live through runner/orphan; uncertain blocks admits",
    "RAM: path/SegList or create-delete probe; dol_Task alone insufficient"
  ],
  "failure_injection_harness_cases": [
    "unexpected_close_fails_closed",
    "materialise_null_fails",
    "finalize_metrics_after_handover",
    "admit_ceiling_bounds",
    "exclusive_and_uncertain_admit"
  ],
  "verifier_cases_separated": [
    "exclusive_namespace_collision",
    "capture_bound_refusal"
  ],
  "resource_safe_ready": false,
  "physical_contact": false,
  "physical_exec_blocked": true,
  "reconnect_post_orphan": "disposable-emulator verification only; not ATF halt-on-uncertainty exception",
  "apolloos_next_gate": "docs/discovery/phase3-area-c-option-d-apolloos-standalone-harness-proposal.md"
}
```

## Next gate

ApolloOS R10 **standalone** native-harness proposal (not integrated daemon
replacement):
`phase3-area-c-option-d-apolloos-standalone-harness-proposal.md`.
