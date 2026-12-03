# Isolated AmiGent Runtime Verification Harness

Host-only helper for the bounded verification recorded in
[`docs/discovery/isolated-amigent-runtime-verification.md`](../../docs/discovery/isolated-amigent-runtime-verification.md).

## Purpose

- Launch a **candidate** AmiGent stdio MCP server from an editable install.
- Drive it against the pinned **FakeAmiga** loopback simulator.
- Capture sanitised MCP metadata and representative envelopes.
- Replay results through ATestFramework Increment 2 offline mapping/classification.

This is **not** a general MCP client and **not** a live ATestFramework transport.

## Prerequisites

1. Separate AmiGent checkout at `f3990b6bcb1c08155da50701eea488d9ecf748ff`
   (do not modify the operator's working AmiGent tree).
2. Dedicated Python venv with that checkout installed editable.
3. Private output directory outside version control.
4. An **independently established** boundary preventing non-loopback target
   communication. Loopback-only FakeAmiga configuration is **not** that boundary.
   The harness does not implement general networking isolation. If the boundary
   is unavailable, do not re-run; record the prerequisite and stop.

## Typical invocation

```text
python tools/isolated_runtime_verify/verify_candidate.py ^
  --amigent-src <path-to-amigent-at-f3990b6> ^
  --python <path-to-candidate-venv-python> ^
  --out .atestframework/candidate-runtime/evidence-new ^
  --confirm-non-loopback-blocked
```

Without `--confirm-non-loopback-blocked`, the harness writes
`isolation_prerequisite.json` and exits before launching provider code.

## Offline close-out (no re-run)

```text
python tools/isolated_runtime_verify/correct_record_from_captures.py ^
  --private-evidence .atestframework/candidate-runtime/evidence ^
  --publish-fixtures docs/discovery/fixtures/isolated-runtime-f3990b6 ^
  --atest-src src
```

## Isolation semantics

| Claim | Meaning |
| --- | --- |
| Loopback-only configuration | Roster/FakeAmiga bind to `127.0.0.1`; dedicated XDG; no production roster/keys |
| Enforced non-loopback block | Independently established outside this harness; confirmed by flag |

The harness prepares a **fresh** dedicated config directory, probes candidate
identity via the **candidate interpreter**, then imports provider/test helpers.
