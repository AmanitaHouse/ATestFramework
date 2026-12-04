# Isolated AmiGent Integration — Host-Only Increment 4

> **Status:** Implemented on `feature/isolated-amigent-integration` (stop at review; do not merge without operator approval). Exercises the restricted discovery path **ATestFramework → MCP stdio → actual AmiGent → FakeAmiga** inside a verified host-local isolation boundary.
>
> **Does not claim:** Physical Stage 2, Observed ApolloOS evidence, production AmiGent/MCP changes, TLS satisfaction, or a general networking-isolation project.
>
> **Related:** [`restricted-stdio-integration.md`](restricted-stdio-integration.md), [`isolated-amigent-runtime-verification.md`](isolated-amigent-runtime-verification.md), [`deferred-host-hardening.md`](deferred-host-hardening.md), fixtures under [`fixtures/isolated-amigent-integration-inc4/`](fixtures/isolated-amigent-integration-inc4/), harness [`tools/isolated_amigent_integration/`](../../tools/isolated_amigent_integration/).

---

## 1. Isolation feasibility (gate)

| Item | Result |
| --- | --- |
| Environment | WSL2 Debian, unprivileged user `ami` |
| Mechanism | Existing Linux namespaces: `unshare -Urmn` (user + root-map + mount + net) |
| Shared WSL networking modified | **No** |
| Persistent firewall modified | **No** |
| Privileged host root required | **No** (`sudo` password required; unused) |

Ephemeral in-namespace steps (host state intact afterwards):

1. Bring up loopback only (`ip link set lo up`).
2. Remount fresh `binfmt_misc` over `/proc/sys/fs/binfmt_misc` (clears WSLInterop **in-ns only**).
3. Bind-mount empty tmpfs over `/run/WSL` and clear `WSL_INTEROP`.
4. Optionally bind-mount empty tmpfs over `/mnt/c`.

Verified:

- Loopback IPv4 bind/ping works; zero non-loopback interfaces/routes.
- IPv4 external connect → `Network is unreachable`.
- IPv6 sockets → address family not supported.
- Child processes inherit the netns; `setns` to host netns denied.
- Windows `cmd.exe` networking bypass blocked after binfmt remount; host interop remains intact outside the namespace.
- AF_VSOCK sockets remain creatable (not netns-scoped); scanned host CID listeners: none open. Primary WSL interop paths are disabled.

A confirmation flag or loopback roster alone is **not** treated as enforced isolation. Evidence: feasibility record + runtime `boundary_runtime_check.json`.

The entire framework driver + AmiGent + FakeAmiga path must execute **inside** the boundary (a Windows-side driver alone is not isolated).

---

## 2. Candidate runtime identity

| Field | Value |
| --- | --- |
| Pinned revision | `f3990b6bcb1c08155da50701eea488d9ecf748ff` |
| Source status | clean (archive checkout with pin file) |
| Interpreter | dedicated Linux venv (`atestframework-inc4-venv`) — **not** the Windows/WSL production install |
| Package | `amigent==1.5.0` from pinned tree |
| MCP | `mcp==1.30.0` |
| Area A/B | `amiga_baseline` present; seven-tool READ_ONLY ∩ TESTING intersection |

Identity is probed via the **actual candidate interpreter** before provider launch. Production rosters, credentials, TLS keys and MCP configs are not reused.

---

## 3. Restricted actual-provider admission

Factory: `open_isolated_amigent_stdio_exchange` → `AuthorisedIsolatedAmiGentExchange` (private seal).

Requires:

- Isolation evidence with `enforced_non_loopback_block=true` (not confirmation-flag-only).
- Candidate identity matching the pinned revision / baseline tool surface.
- Command = verified candidate interpreter `-m amigent.server`.
- Controlled env: `AMIGENT_TESTING=1`, `AMIGENT_READ_ONLY=1`, loopback `AMIGENT_HOST`, fresh `XDG_CONFIG_HOME`, `AMIGENT_NO_UPDATE_CHECK=1` (configured; outbound update not asserted).
- Explicit fictional machine selector + expected roster identity (adapter `TargetBinding`).
- Baseline-only session admission; `physical_contact_allowed` remains false.

Deterministic fixture path (`open_fixture_stdio_exchange`) remains intact. Arbitrary subprocess commands and production runtime selection remain refused. MCP initialise metadata is **not** treated as proof of testing/read-only configuration — `RuntimeCompatibilityAssertions` required.

Plain FakeAmiga transport is used inside the boundary; this does **not** satisfy physical TLS requirements.

---

## 4. Failure-classification consistency

Shared marker grammar lives in `adapt/mcp/failure_contract.py`. Session hold (`tool_error_requires_terminal_hold`) and adapter `classify_provider_failure` use the same tokens.

The adapter classifies the **complete** provider error text, then bounds diagnostic/disposition text (`_brief(500)`). A conflicting marker beyond the 500-character diagnostic window is no longer discarded. Malformed delimiters and unknown/incomplete material remain conservative; durable disposition preserves uncertainty.

---

## 5. Actual end-to-end results (framework path)

Harness: `tools/isolated_amigent_integration/run_framework_e2e.py` under `enter_isolation.sh`.

| Scenario | Outcome |
| --- | --- |
| Successful baseline | Compatible; normalised baseline; ctl knocks 0; no automatic recovery |
| Sparse baseline | Compatible with unavailable fields retained |
| Connection failure before baseline | `not_attempted`; second ordinary call refused |
| Interrupt during baseline | Conflicting nested markers; second call refused |
| Nested marker contract | Session hold agrees with adapter classification |

No automatic retries/reconnects/fallback transports/post-loss probes. No EXEC/NOTE on success opcode observations. Subprocess shutdown via exchange `close()`.

Provenance: **Simulated verification** (FakeAmiga). Actual AmiGent execution does **not** make FakeAmiga telemetry Observed ApolloOS evidence.

Comparison references: committed PR #10 captures under `fixtures/isolated-runtime-f3990b6/`.

---

## 6. Differences from deterministic fixture (Increment 3)

| Topic | Fixture path | Isolated AmiGent path |
| --- | --- | --- |
| Child process | `fixture_server` | pinned `amigent.server` |
| Isolation | none required | enforced netns + interop mask |
| Admission seal | `AuthorisedFixtureStdioExchange` | `AuthorisedIsolatedAmiGentExchange` |
| Config | `ATEST_FIXTURE_MODE` | dedicated XDG + FakeAmiga ports |
| CI | in ordinary matrix | **out of** ordinary CI |

---

## 7. Remaining physical-admission requirements

Deferred host-hardening items **1–5** retained ([`deferred-host-hardening.md`](deferred-host-hardening.md)).

Still required before physical Stage 2:

- Physical TLS enforcement / `AMIGENT_REQUIRE_TLS` verification.
- Live target identity (roster id ≠ hardware identity).
- Operator-assisted baseline (`T:`, daemon flags, environment).
- Operational environment verification.
- Explicit operator authorisation for physical contact.

Physical Stage 2 has **not** commenced.
