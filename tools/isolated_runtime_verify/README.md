# Isolated AmiGent Runtime Verification Harness

Host-only helper for replaying the bounded verification recorded in
[`docs/discovery/isolated-amigent-runtime-verification.md`](../../docs/discovery/isolated-amigent-runtime-verification.md).

## Purpose

- Launch a **candidate** AmiGent stdio MCP server from an editable install.
- Drive it against the pinned **FakeAmiga** loopback simulator.
- Capture sanitised MCP metadata and representative envelopes.
- Compare selected results against ATestFramework Increment 2 offline mapping.

This is **not** a general MCP client and **not** a live ATestFramework transport.

## Prerequisites

1. Separate AmiGent checkout at `f3990b6bcb1c08155da50701eea488d9ecf748ff`
   (do not modify the operator's working AmiGent tree).
2. Dedicated Python venv with that checkout installed editable.
3. Private output directory outside version control (default:
   `.atestframework/candidate-runtime/evidence`).

## Typical invocation

```text
python tools/isolated_runtime_verify/verify_candidate.py ^
  --amigent-src D:\path\to\amigent-at-f3990b6 ^
  --python D:\path\to\candidate-venv\Scripts\python.exe ^
  --out .atestframework\candidate-runtime\evidence
```

Sanitised copies intended for the repository are written under
`docs/discovery/fixtures/isolated-runtime-f3990b6/` when `--publish-fixtures`
is passed.

## Isolation

The harness binds FakeAmiga to `127.0.0.1` only, uses a dedicated temporary
XDG config with fictional machine identity, and never loads production rosters
or TLS keys. It does not alter shared host networking.
