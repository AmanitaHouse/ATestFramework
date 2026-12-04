# Restricted MCP / Stdio Integration — Host-Only Increment 3

> **Status:** Implemented on `feature/restricted-stdio-integration` (PR #11; awaiting operator approval to merge). Gate 1 (offline fixtures) and Gate 2 (deterministic subprocess) are delivered. R41–R46 review corrections are included. Conditional actual AmiGent/FakeAmiga launch was **not attempted** — isolation blocker recorded below.
>
> **Does not claim:** Physical Stage 2, production AmiGent upgrade, enforced non-loopback isolation, Observed ApolloOS behaviour, or a general MCP client / security sandbox.
>
> **Independence:** Protocol and transport live under optional `atestframework.adapt.mcp`. Framework core and Increment 1 simulator remain free of MCP SDK / AmiGent / AI provider dependencies ([`ADR-0001`](../adr/0001-amigent-independence-and-mcp-abstraction.md)).

Related: [`restricted-amigent-adapter.md`](restricted-amigent-adapter.md), [`isolated-amigent-runtime-verification.md`](isolated-amigent-runtime-verification.md), fixtures under [`fixtures/isolated-runtime-f3990b6/`](fixtures/isolated-runtime-f3990b6/), [`deferred-host-hardening.md`](deferred-host-hardening.md).

---

## 1. Architecture

| Layer | Role |
| --- | --- |
| `adapt/mcp/jsonrpc.py` | JSON-RPC 2.0 validation, typed id correlation, duplicate-key refusal |
| `adapt/mcp/baseline_extract.py` | Conservative baseline extraction; Boolean `isError`; no ignored extra content |
| `adapt/mcp/protocol.py` | Restricted session; terminal auto-hold; `amiga_baseline` + machine only |
| `adapt/mcp/stdio.py` | Bounded NDJSON transport; `open_fixture_stdio_exchange` authorised path |
| `adapt/mcp/captured.py` | Offline exchange replaying committed PR #10 captures (Gate 1) |
| `adapt/mcp/fixture_server.py` | Deterministic local subprocess MCP fixture (Gate 2; no network, no AmiGent) |
| `adapt/mcp/evidence_limits.py` | Bounded raw-evidence / stderr retention with explicit truncation notes |
| `adapt/amigent/adapter.py` | Discovery adapter; Increment 3 exchange admission; durable disposition |

Transport dependencies stay optional and outside the framework core runner. There are **no** automatic retries, reconnects, subprocess restarts, fallback transports, or post-loss probes. A timeout is an interruption, not proof of non-execution. Process termination / `close()` is safe shutdown, **not** target recovery.

---

## 2. Verified implementation guarantees (R41–R46)

These are enforced in code and covered by automated tests:

| ID | Guarantee |
| --- | --- |
| **R41** | Supported adapter path admits only `SimulatedMcpExchange`, `CapturedFixtureExchange`, and `open_fixture_stdio_exchange` (`authorised_fixture=True`). Arbitrary stdio commands and alien exchanges are refused before use. Caller-supplied `RuntimeCompatibilityAssertions` / claim tiers **do not** authorise AmiGent launch or physical contact. Session transmits only `amiga_baseline` with a non-empty machine selector. Fixture-derived claims remain `simulated_verification`. |
| **R42** | Message size enforced **during** stdout accumulation (not after unlimited `readline`). Pending stdout queue, stderr retention, send time, response wait, and shutdown are bounded. `env=None` inherits; `env={}` is a controlled empty environment (does not silently become production `os.environ`). `startup_timeout` bounds time to first send after spawn. |
| **R43** | JSON-RPC ids must be string or true integer (not bool/float); correlation is type-exact. Initialise requires `protocolVersion` / `serverInfo.name` and verified protocol `2025-06-18` before `initialized`. Duplicate JSON keys, malformed tools, non-Boolean `isError`, extra `content` items, and contradictory error `structuredContent` are refused. |
| **R44** | Transport interruption, protocol corruption, JSON-RPC errors, and ambiguous envelopes auto-enter a **terminal** session state (no manual `mark_held`). Further protocol requests including metadata reassessment are refused. Adapter records infrastructure outcomes and durable exclusion where applicable. |
| **R45** | Bounded raw material for success, tool-error, JSON-RPC error, and partial/malformed fragments (when available) plus stderr diagnostics is carried on `McpError` and persisted; truncation / unavailable material is recorded; completeness is not overclaimed. |
| **R46** | Blocked-result evidence persistence failures (including transient once-failures) retain exclusion and classify host persistence failure after a successful prior compatibility evidence write. |

---

## 3. Supported MCP exchange subset

Verified compatibility reference protocol version: **`2025-06-18`**.

Supported methods only:

1. `initialize` → validated result; `serverInfo.version` is **not** AmiGent package identity.
2. `notifications/initialized` (after successful validation only).
3. `tools/list` (duplicate names / malformed descriptors refused).
4. `tools/call` for **`amiga_baseline` only**, with explicit machine selector (session admission).

| Class | Representation | Framework treatment |
| --- | --- | --- |
| JSON-RPC error | `error` object on the response | `PROTOCOL_ERROR` → terminal; not ordinary refusal |
| MCP tool error | `result.isError === true` envelope | `TOOL_ERROR` → Area A marker classification |
| Transport interruption | EOF, timeout, process exit, oversized/unterminated line | `INTERRUPTED` → terminal |

Authorised launcher: `open_fixture_stdio_exchange(...)`. Low-level `StdioProcessTransport` remains reusable internally but is **not** an admission path for AmiGent or physical targets.

---

## 4. Captured response formats (baseline)

Successful and sparse AmiGent captures place identical baseline JSON strings in:

- `content[0].text`
- `structuredContent.result`

Extraction validates both when present and **refuses contradiction**. Assessed alternatives also accepted: direct baseline object (offline simulator) and direct JSON text. Raw provider envelopes are preserved **before** normalisation, under the bounded-retention policy.

---

## 5. Evidence retention

| Limit | Default | Behaviour |
| --- | --- | --- |
| Soft raw evidence cap | 64 000 characters | Truncate with explicit note; completeness → `PARTIAL` |
| Transport message hard cap | 256 000 bytes | Oversized / unterminated → interruption + terminal |
| Stderr diagnostic cap | 64 000 bytes | Truncation indicator `[STDERR_TRUNCATED]` |

Do **not** claim complete evidence when mandatory material was truncated or could not be persisted.

---

## 6. Gate results

### Gate 1 — Offline captured fixtures

- Replay of `docs/discovery/fixtures/isolated-runtime-f3990b6/`.
- Dual-representation consistency; Area A / refusal classifications as previously recorded.

### Gate 2 — Deterministic subprocess

- `fixture_server` via `open_fixture_stdio_exchange` only.
- No network connections; AmiGent is not launched.

### Conditional actual AmiGent / FakeAmiga — **not attempted**

Committed isolation evidence (`fixtures/isolated-runtime-f3990b6/isolation.json`):

- `enforced_non_loopback_block`: **false**
- `enforced_non_loopback_block_established`: **false**

No false isolation assurance. Shared networking was not modified.

---

## 7. Remaining prerequisites (not implementation guarantees)

1. Enforced non-loopback (or stronger) isolation evidence before any actual AmiGent candidate launch.
2. TLS / update-check prerequisites for physical Stage 2.
3. Deferred host hardening items 1–5 ([`deferred-host-hardening.md`](deferred-host-hardening.md)).
4. Area C / EXEC remains blocked.
5. Operator authorisation for physical Stage 2 and production MCP configuration changes.
6. This Increment 3 path is an **application admission boundary**, not a sandbox against arbitrary in-process Python.

---

## 8. Verification

- Prior **150**-test Increment 3 baseline retained; R41–R46 adds focused corrections (suite total **165** collected tests at this close-out).
- Ordinary CI must not require AmiGent install, physical targets, credentials, or external connectivity.
- Tests: `test_mcp_protocol_gate1.py`, `test_mcp_stdio_gate2.py`, `test_mcp_corrections_r41_r46.py`, plus restricted-adapter suite.
- Host CI: Linux + Windows × Python 3.11 + 3.15.
