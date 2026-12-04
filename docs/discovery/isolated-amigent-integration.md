# Isolated AmiGent Integration — Host-Only Increment 4

> **Status:** Implemented on `feature/isolated-amigent-integration` (stop at review; do not merge without operator approval). Exercises the restricted discovery path **ATestFramework → MCP stdio → actual AmiGent → FakeAmiga** inside a verified host-local isolation boundary.
>
> **Does not claim:** Physical Stage 2, Observed ApolloOS evidence, production AmiGent/MCP changes, TLS satisfaction, or a general networking-isolation project.
>
> **Related:** [`restricted-stdio-integration.md`](restricted-stdio-integration.md), [`isolated-amigent-runtime-verification.md`](isolated-amigent-runtime-verification.md), [`deferred-host-hardening.md`](deferred-host-hardening.md), fixtures under [`fixtures/isolated-amigent-integration-inc4/`](fixtures/isolated-amigent-integration-inc4/), harness [`tools/isolated_amigent_integration/`](../../tools/isolated_amigent_integration/).

---

## 1. Isolation feasibility and current admission (R47)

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

Verified at feasibility and **revalidated live** immediately before candidate imports/probes and provider launch (`adapt/mcp/isolation_boundary.py`):

- Loopback IPv4 bind/ping works; zero non-loopback interfaces/routes.
- IPv4 external connect → `Network is unreachable`.
- IPv6 sockets → address family not supported.
- Child processes inherit the netns; provider subprocess membership in the established namespace is checked.
- Windows `cmd.exe` interop blocked after binfmt remount (`windows_cmd_blocked` is part of the overall boundary decision). A subprocess **timeout is not** treated as proof that interop is disabled.
- `ATEST_ALREADY_ISOLATED` alone is **not** admission proof. Absent, stale, contradictory or mismatched namespace evidence is refused.
- **Residual:** `AF_VSOCK` sockets may remain creatable inside a netns; scanning common host ports does not establish that every possible communication path is blocked.

This retains the practical namespace approach. It is **not** a general isolation system. Evidence: feasibility record + live `runtime_boundary_check` / `boundary_runtime_check.json`.

The entire framework driver + AmiGent + FakeAmiga path must execute **inside** the boundary (a Windows-side driver alone is not isolated).

---

## 2. Candidate runtime identity (R48)

| Field | Value |
| --- | --- |
| Pinned revision | `f3990b6bcb1c08155da50701eea488d9ecf748ff` |
| Pinned tree | `3e37e1706c217ed3ee941e4b5e873015d5978423` |
| Pinned `src/` digest | `26752f2e0d570f35d2ca7f8148d16575afc0034ffb8d061a145b52d5aa0edd1c` |
| Source status | clean archive checkout; pin/tree/digest tied to the Git revision |
| Interpreter | dedicated Linux venv (`atestframework-inc4-venv`) — **not** the Windows/WSL production install |
| Package | `amigent==1.5.0` from pinned tree |
| MCP | `mcp==1.30.0` |
| Area A/B | `amiga_baseline` present; exact seven-tool READ_ONLY ∩ TESTING intersection |

Preparation records (pin/clean files) are not independent proof that archive contents remain unchanged; admission requires revision + tree + content digest. The live candidate `src/` digest is recomputed at admission and **must** match the fixed pin — missing, unreadable or changed source refuses launch (`digest=None` is not used to suppress failure). The fixed accepted revision cannot be replaced through ordinary factory arguments. Dedicated fresh configuration (`XDG_CONFIG_HOME`) is established before provider imports and identity probing; launch interpreter and `PYTHONPATH` must match the verified candidate. Candidate preparation does **not** import AmiGent outside the verified boundary. Protected/forbidden environment settings cannot select another runtime, roster or production configuration. Production installation remains untouched.

---

## 3. Restricted actual-provider admission

Factory: `open_isolated_amigent_stdio_exchange` → `AuthorisedIsolatedAmiGentExchange` (private seal).

Requires:

- Current live isolation boundary (R47), not historical JSON alone.
- Candidate identity matching pinned revision / tree / digest / seven-tool surface (R48).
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

## 5. Provenance (R49)

FakeAmiga-derived baseline and behavioural evidence is forced to **`simulated_verification`**. Caller-supplied `claim_tier` must not elevate simulated target telemetry to Exposed or Observed. Actual MCP interface enumeration may separately establish Exposed capabilities when the runtime and configuration are verified; those two kinds of evidence remain distinct.

---

## 6. Actual end-to-end results (framework path, R50)

Harness: `tools/isolated_amigent_integration/run_framework_e2e.py` under `enter_isolation.sh`. Scenario success depends on required outcomes (classification, refusal, hold/disposition, roster identity, persistence, opcode scope, controlled shutdown), not merely catching `RestrictedAdapterError` or reaching the final statement. Isolated scenarios were repeated only after corrected isolation and admission gates passed.

| Scenario | Outcome |
| --- | --- |
| Successful baseline | Compatible; normalised baseline; ctl knocks 0; opcodes `{20,30,31,34}` only (`CMD_CHANNEL`/`SYSINFO`/`VOLUMES`/`COMPRESS`); no EXEC(`21`)/NOTE(`37`); persistence + controlled shutdown |
| Sparse baseline | Compatible with unavailable fields retained; same opcode/provenance constraints |
| Connection failure before baseline | `not_attempted`; session held; second + reconstructed ordinary calls refused; durable disposition; persisted result/failure evidence; provider `poll()` exited |
| Interrupt during baseline | Conflicting nested markers; same hold/refusal/persistence/termination checks |
| Nested marker contract | Session hold agrees with adapter classification (not inferred from refuse alone) |

No automatic retries/reconnects/fallback transports/post-loss probes. No EXEC/NOTE or unauthorised follow-up on success opcode observations. Controlled shutdown requires `close()` **and** provider subprocess termination (`poll() is not None`). Reconstruction-admissible only where the reconstruction path was exercised; fixtures do not invent missing evidence.

Provenance: **Simulated verification** (FakeAmiga). Actual AmiGent execution does **not** make FakeAmiga telemetry Observed ApolloOS evidence.

Comparison references: committed PR #10 captures under `fixtures/isolated-runtime-f3990b6/`. Sanitised bounded captures under `fixtures/isolated-amigent-integration-inc4/`.

---

## 7. Differences from deterministic fixture (Increment 3)

| Topic | Fixture path | Isolated AmiGent path |
| --- | --- | --- |
| Child process | `fixture_server` | pinned `amigent.server` |
| Isolation | none required | enforced netns + interop mask |
| Admission seal | `AuthorisedFixtureStdioExchange` | `AuthorisedIsolatedAmiGentExchange` |
| Config | `ATEST_FIXTURE_MODE` | dedicated XDG + FakeAmiga ports |
| CI | in ordinary matrix | **out of** ordinary CI |

---

## 8. Remaining physical-admission requirements

Deferred host-hardening items **1–5** retained ([`deferred-host-hardening.md`](deferred-host-hardening.md)).

Still required before physical Stage 2:

- Physical TLS enforcement / `AMIGENT_REQUIRE_TLS` verification.
- Live target identity (roster id ≠ hardware identity).
- Operator-assisted baseline (`T:`, daemon flags, environment).
- Operational environment verification.
- Explicit operator authorisation for physical contact.

Physical Stage 2 has **not** commenced.
