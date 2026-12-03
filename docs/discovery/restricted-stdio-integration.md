# Restricted MCP / Stdio Integration — Host-Only Increment 3

> **Status:** Implemented on `feature/restricted-stdio-integration` (awaiting operator review). Gate 1 (offline fixtures) and Gate 2 (deterministic subprocess) are delivered. Conditional actual AmiGent/FakeAmiga launch was **not attempted** — isolation blocker recorded below.
>
> **Does not claim:** Physical Stage 2, production AmiGent upgrade, enforced non-loopback isolation, Observed ApolloOS behaviour, or unrestricted MCP client functionality.
>
> **Independence:** Protocol and transport live under optional `atestframework.adapt.mcp`. Framework core and Increment 1 simulator remain free of MCP SDK / AmiGent / AI provider dependencies ([`ADR-0001`](../adr/0001-amigent-independence-and-mcp-abstraction.md)).

Related: [`restricted-amigent-adapter.md`](restricted-amigent-adapter.md), [`isolated-amigent-runtime-verification.md`](isolated-amigent-runtime-verification.md), fixtures under [`fixtures/isolated-runtime-f3990b6/`](fixtures/isolated-runtime-f3990b6/), [`deferred-host-hardening.md`](deferred-host-hardening.md).

---

## 1. Architecture

| Layer | Role |
| --- | --- |
| `adapt/mcp/jsonrpc.py` | JSON-RPC 2.0 request/response validation and id correlation |
| `adapt/mcp/baseline_extract.py` | Conservative baseline extraction from MCP tool envelopes |
| `adapt/mcp/protocol.py` | Restricted session: initialise, initialized, tools/list, tools/call |
| `adapt/mcp/stdio.py` | Optional NDJSON stdio process transport (stderr drain, bounded messages) |
| `adapt/mcp/captured.py` | Offline exchange replaying committed PR #10 captures (Gate 1) |
| `adapt/mcp/fixture_server.py` | Deterministic local subprocess MCP fixture (Gate 2; no network, no AmiGent) |
| `adapt/mcp/evidence_limits.py` | Bounded raw-evidence retention with explicit truncation notes |
| `adapt/amigent/adapter.py` | Discovery adapter over any injectable exchange + independent assertions |

Transport dependencies stay optional and outside the framework core runner. There are **no** automatic retries, reconnects, subprocess restarts, fallback transports, or post-loss probes. A timeout is an interruption, not proof of non-execution. Process termination is not target recovery.

---

## 2. Supported MCP exchange subset

Verified compatibility reference protocol version: **`2025-06-18`** (captured AmiGent negotiation).

Supported methods only:

1. `initialize` → result; `serverInfo.version` is **not** AmiGent package identity.
2. `notifications/initialized` (notification; no response id).
3. `tools/list`
4. `tools/call` for the admitted tool `amiga_baseline` only at the adapter admission layer.

Distinguished failure classes:

| Class | Representation | Framework treatment |
| --- | --- | --- |
| JSON-RPC error | `error` object on the response | `PROTOCOL_ERROR` → conservative / not ordinary refusal |
| MCP tool error | `result.isError` envelope | `TOOL_ERROR` → Area A marker classification |
| Transport interruption | EOF, timeout, process exit, malformed/oversized line | `INTERRUPTED` → refuse further ordinary ops |

Newline-delimited JSON-RPC matches the captured AmiGent stdio exchange.

---

## 3. Captured response formats (baseline)

Successful and sparse AmiGent captures place identical baseline JSON strings in:

- `content[0].text`
- `structuredContent.result`

Extraction validates both when present and **refuses contradiction**. Assessed alternatives also accepted: direct baseline object (offline simulator) and direct JSON text. Raw provider envelopes are preserved **before** normalisation, under the bounded-retention policy.

---

## 4. Runtime compatibility contract

Separated concerns:

1. **Actual MCP initialise metadata** — protocol, serverInfo, instructions, capabilities. Never invents `testing_mode` / `read_only_mode` into this metadata.
2. **Enumerated tools and schemas** — pinned seven-tool combined restricted/testing surface.
3. **Independently established runtime identity** — `RuntimeCompatibilityAssertions` (not MCP fields).
4. **Effective runtime configuration** — recorded outside initialise (see PR #10 fixtures).
5. **Verified communications behaviour** — independent assertion required before target-communicating ops on non-simulated exchanges.
6. **Simulated verification** — offline fixtures and deterministic subprocess only claim this tier here.

Non-simulated exchanges require `RuntimeCompatibilityAssertions` before initialise/list/call. Explicit `TargetBinding` machine selector and expected roster identity remain mandatory. No generic unrestricted `tools/call` forwarding.

---

## 5. Evidence retention

| Limit | Value | Behaviour |
| --- | --- | --- |
| Soft raw evidence cap | 64 000 characters | Truncate with explicit note; completeness → `PARTIAL` |
| Transport message hard cap | 256 000 bytes | Oversized inbound/outbound → interruption |

Do **not** claim complete evidence when mandatory material was truncated or could not be persisted. DispositionStore exclusion is retained on blocked-path persistence failures (residuals 6–8 addressed at this boundary; items 1–5 of deferred hardening remain open).

---

## 6. Gate results

### Gate 1 — Offline captured fixtures

- Replay of `docs/discovery/fixtures/isolated-runtime-f3990b6/`.
- Successful / sparse baseline extraction with dual-representation consistency.
- Classifications: connection failure → `not_attempted`; held after connection failure → `held`; nested interrupt markers → `conflicting_markers`; held after interruption → `held`; READ_ONLY outside-surface → `ordinary_refusal`.
- JSON-RPC / transport failures with familiar marker text do **not** become harmless tool refusals.

### Gate 2 — Deterministic subprocess

- `fixture_server` exercises initialise, tools/list, success/sparse envelopes, captured-style errors, wrong/missing ids, invalid JSON, contradictory content/structuredContent, oversized messages, response timeout, unexpected exit, force-terminate interruption, stderr drain, controlled shutdown, and refusal after uncertainty.
- No network connections; AmiGent is not launched.

### Conditional actual AmiGent / FakeAmiga — **not attempted**

Committed isolation evidence (`fixtures/isolated-runtime-f3990b6/isolation.json`) records:

- `enforced_non_loopback_block`: **false**
- `enforced_non_loopback_block_established`: **false**
- Method: loopback-only FakeAmiga **configuration** + dedicated XDG tree — **not** enforced network isolation.

Per Increment 3 rules, the previous harness confirmation flag is an assertion of external isolation, not enforcement. No false isolation assurance was manufactured. Shared networking was not modified. Gate 1 and deterministic Gate 2 remain valid deliverables.

**Blocker to lift later:** independently establish and evidence a boundary preventing non-loopback target communication; then re-verify candidate revision `f3990b6…`, fresh dedicated config, controlled env/import paths, fictional loopback identities only, and sanitised captures before any actual candidate launch.

---

## 7. Post–PR #9 residuals resolved here

| # | Residual | Resolution |
| --- | --- | --- |
| 6 | Wholly malformed baseline → identity uncertainty | `BaselineExtractionError` / mapping failure → `identity_uncertainty` hold; further ordinary requests refused |
| 7 | Persistence failures on blocked paths | Retain exclusion; classify `HOST_PERSISTENCE_FAILED` without inventing recovery |
| 8 | Long raw provider responses | Explicit bounded retention + truncation recorded; completeness not overclaimed |

Deferred hardening items 1–5 are **unchanged** and still apply before physical execution.

---

## 8. Verification

- Prior **118**-test regression retained; Increment 3 adds focused Gate 1/2 coverage (suite total **150** collected tests at delivery).
- Ordinary CI must not require AmiGent install, physical targets, credentials, or external connectivity (`.github/workflows/host-ci.yml` unchanged in intent).
- Tests: `tests/unit/test_mcp_protocol_gate1.py`, `tests/unit/test_mcp_stdio_gate2.py`, plus existing restricted-adapter suite.

---

## 9. Remaining admission requirements

1. Enforced non-loopback (or stronger) isolation evidence before actual AmiGent candidate launch.
2. TLS / update-check prerequisites still unmet for physical Stage 2.
3. Deferred host hardening 1–5.
4. Area C / EXEC remains blocked.
5. Operator authorisation for physical Stage 2 and any production MCP configuration change.
