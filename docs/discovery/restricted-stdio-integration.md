# Restricted MCP / Stdio Integration — Host-Only Increment 3

> **Status:** Implemented on `feature/restricted-stdio-integration` (PR #11; awaiting operator approval to merge). Gate 1/2 delivered; R41–R46 corrections plus bounded close-out (sealed fixture admission, auto session hold, prompt transport failure/evidence) included. Conditional actual AmiGent/FakeAmiga launch was **not attempted** — isolation blocker recorded below.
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
| **R41 + close-out** | Admission only via `SimulatedMcpExchange`, `CapturedFixtureExchange`, or factory-built `AuthorisedFixtureStdioExchange` (`open_fixture_stdio_exchange`). A forged `authorised_fixture` flag / arbitrary command is refused **before launch**; launch command and `PYTHONPATH` are validated; `env_extra` cannot override protected import-path keys. The same restriction applies to public `assess_restricted_compatibility`. Session transmits only `amiga_baseline` with a machine selector. Fixture claims remain `simulated_verification`. |
| **R42 + close-out** | Message size enforced during accumulation; oversize is reported as soon as the limit is exceeded (does not wait for a terminating newline). Pending stdout, stderr, send, response wait, and shutdown are bounded. Send timeout cancels the writer and requests child shutdown (not recovery). Short writes are handled. `env=None` inherits; `env={}` is controlled empty. |
| **R43** | Typed exact JSON-RPC id correlation; initialise requires verified protocol before `initialized`; duplicate keys / malformed tools / non-Boolean `isError` / extra content / contradictory error structured content refused. Wrong-id and validation failures preserve available raw evidence. |
| **R44 + close-out** | Transport interruption, protocol corruption, JSON-RPC errors, ambiguous envelopes, and **provider communications-loss / ambiguous tool-errors** auto-enter a **terminal** session hold without caller `mark_held`. Metadata and `tools/call` are refused afterwards. Initialise/enumeration failures inside discovery produce structured infrastructure results (`SETUP_FAILED` when pre-operation) with durable exclusion as required. `close()` is shutdown, not recovery. |
| **R45 + close-out** | Bounded raw material (success, tool-error, JSON-RPC error, partial/malformed fragments, stderr) on `McpError` and persistence; truncation / unavailable material recorded; disposition reasons and result messages use brief text (no unrestricted raw dumps). |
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

Authorised launcher: `open_fixture_stdio_exchange(...)` → `AuthorisedFixtureStdioExchange` (private seal + validated launch config). Low-level `StdioProcessTransport` / `StdioMcpExchange` remain reusable primitives but are **not** authorised discovery paths.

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

- Prior **165**-test R41–R46 baseline retained; bounded close-out adds focused regressions (**173** collected tests at this close-out).
- Ordinary CI must not require AmiGent install, physical targets, credentials, or external connectivity.
- Tests: `test_mcp_protocol_gate1.py`, `test_mcp_stdio_gate2.py`, `test_mcp_corrections_r41_r46.py`, `test_mcp_closeout.py`, plus restricted-adapter suite.
- Host CI: Linux + Windows × Python 3.11 + 3.15.
