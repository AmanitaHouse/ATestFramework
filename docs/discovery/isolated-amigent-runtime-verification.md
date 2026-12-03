# Isolated AmiGent Runtime Verification (Areas A/B Candidate)

> **Status:** Host-only isolated verification record. Distinguishes **Documented** (pinned source), **Exposed** (actual MCP metadata of this candidate runtime/configuration), and **Simulated verification** (FakeAmiga loopback exchanges). **Observed** remains reserved for separately authorised physical ApolloOS contact — **none occurred**.
>
> **Does not claim:** Production MCP upgrade, sibling `1.4.0` install change, physical Stage 2 commencement, or a live ATestFramework MCP transport.
>
> **Related:** [`amigent-capability-integration.md`](amigent-capability-integration.md), [`restricted-amigent-adapter.md`](restricted-amigent-adapter.md), [`deferred-host-hardening.md`](deferred-host-hardening.md), fixtures under [`fixtures/isolated-runtime-f3990b6/`](fixtures/isolated-runtime-f3990b6/), harness [`tools/isolated_runtime_verify/`](../../tools/isolated_runtime_verify/).

---

## 1. Objective and boundary

Establish an identifiable AmiGent host runtime containing accepted Areas A and B, verify its actual MCP interface, and exercise restricted baseline discovery against a **host-local FakeAmiga** only.

| Allowed | Not allowed |
| --- | --- |
| Detached source checkout + dedicated venv | Changing the operator working AmiGent tree / installed production runtime |
| Loopback FakeAmiga + temporary XDG config | Physical Amiga / ApolloOS contact |
| Stdio MCP metadata + `amiga_baseline` / refusal calls | Live ATestFramework transport; Area C; AmiGent source edits |
| Process-scoped isolation | General networking-isolation project / permanent WSL changes |

---

## 2. Candidate runtime identity

| Field | Verified value |
| --- | --- |
| Source revision | `f3990b6bcb1c08155da50701eea488d9ecf748ff` (Area B merge; includes Area A) |
| Working-tree status | clean (detached worktree; operator working tree left on its own branch) |
| Package version | `amigent==1.5.0` (editable install of that revision) |
| Installation method | `pip install -e` into a dedicated candidate venv under `.atestframework/` (gitignored) |
| Python | 3.13.x (candidate venv) |
| MCP dependency | `mcp==1.30.0` |
| Imported module | candidate worktree `src/amigent` (not the sibling wheel `1.4.0`) |
| Executable | candidate venv `amigent-server` / `python -m amigent.server` |
| Area A/B presence | **Not** inferred from version alone: `amiga_baseline` present; `AMIGENT_TESTING` / `TESTING_TOOLS` / failure markers present at this revision |

**Discrepancy note:** FastMCP `initialize.serverInfo.version` reported **`1.30.0`** (MCP SDK), while `amigent.__version__` is **`1.5.0`**. Increment 2 offline fixtures must not treat initialise `serverInfo.version` as AmiGent package identity.

Sanitised capture: [`fixtures/isolated-runtime-f3990b6/runtime_identity.json`](fixtures/isolated-runtime-f3990b6/runtime_identity.json).

---

## 3. Isolation and configuration

### Isolation method (verified before launch)

- **Process-scoped** FakeAmiga bound to `127.0.0.1` only.
- Dedicated temporary `XDG_CONFIG_HOME` with **fictional** roster identity (`SimBox`) and throwaway key material — **no** production roster, TLS pins, or saved target addresses.
- Tripwire listener on the amigactld-style CTL port (zero knocks observed during success path).
- **No** shared-host networking mode change (no WSL `networkingMode` edit); nothing to restore.

Capture: [`fixtures/isolated-runtime-f3990b6/isolation.json`](fixtures/isolated-runtime-f3990b6/isolation.json).

### Configuration intent vs effective behaviour

| Switch | Configured | Effective in this run |
| --- | --- | --- |
| `AMIGENT_TESTING` | `1` | Verified by communications-loss markers / hold behaviour |
| `AMIGENT_READ_ONLY` | `1` | Verified by seven-tool `tools/list` and `amiga_exec` refusal |
| `AMIGENT_REQUIRE_TLS` | unset | **Not verified** here (plain FakeAmiga). Physical Stage 2 still requires independent TLS verification |
| `AMIGENT_NO_UPDATE_CHECK` | `1` | Supported by pin; configured only (no outbound update asserted) |

Capture: [`fixtures/isolated-runtime-f3990b6/config_intent_vs_effective.json`](fixtures/isolated-runtime-f3990b6/config_intent_vs_effective.json).

**Physical Stage 2 difference:** later admission needs effective `AMIGENT_REQUIRE_TLS` (pinned certificates), production-grade isolation assessment for the real transport, and operator authorisation — this FakeAmiga loopback configuration is **not** that profile.

---

## 4. Actual MCP metadata (Exposed for this candidate)

Captured over isolated stdio (`initialize`, `tools/list`, `resources/list`, `prompts/list`).

| Item | Result |
| --- | --- |
| Protocol | `2025-06-18` (negotiated) |
| Server name | `amigent` |
| `serverInfo.version` | `1.30.0` (**MCP SDK**, not package `1.5.0`) |
| Instructions | Read-only instructions naming the seven-tool surface including `amiga_baseline` |
| Capabilities | tools / prompts / resources advertised; resources and prompts lists empty |
| Tool surface | Exactly seven: `amiga_baseline`, `amiga_list`, `amiga_screen_text`, `amiga_tasks`, `amiga_loaded`, `amiga_notes`, `amiga_installs` |
| Annotations | `readOnlyHint: true` on listed tools |
| Machine selector | `amiga_baseline.inputSchema.properties.machine.type == "string"` (default `""`) |

**Not invented as initialise fields:** `testing_mode` / `read_only_mode` remain absent from the real initialise result (Increment 2 simulated assertions stay fictional for offline fixtures).

Fixtures: [`mcp_initialize.json`](fixtures/isolated-runtime-f3990b6/mcp_initialize.json), [`mcp_tools_list.json`](fixtures/isolated-runtime-f3990b6/mcp_tools_list.json).

---

## 5. Host-local FakeAmiga exchanges (Simulated verification)

| Scenario | Outcome |
| --- | --- |
| Successful `amiga_baseline` with explicit `machine` | JSON report; SYSINFO + VOLUMES (+ CMD_CHANNEL, COMPRESS); **no** EXEC / NOTE |
| Sparse baseline (protocol 4, minimal SYSINFO) | Missing fields listed under `unavailable`; revision unavailable |
| Connection failure before transmission | `AMIGENT_TESTING_ERR=not_attempted`; subsequent call `AMIGENT_TESTING_ERR=held` |
| Interrupt during baseline collection | Drop during delayed SYSINFO → error text containing nested `uncertain_completion` / `not_attempted`; subsequent call `held` |
| Outside restricted surface (`amiga_exec`) | `AMIGENT_READ_ONLY: amiga_exec is not offered by this server` (READ_ONLY gate precedes TESTING unsupported) |

Wire scope on success path matched Area B documentation: connect / CMD_CHANNEL, SYSINFO (including packing-related residual), VOLUMES, optional COMPRESS. No automatic reconnect, rediscovery, EXEC, NOTE, or unauthorised follow-up observed on the FakeAmiga opcode counters for the success session (`ctl` tripwire knocks = 0).

Fixtures: `baseline_success.json`, `baseline_sparse.json`, `connection_failure.json`, `interrupt_during_baseline.json`, `outside_surface_refusal.json`, `comparison_increment2.json`.

---

## 6. Comparison with Increment 2 offline assumptions

| Topic | Finding |
| --- | --- |
| Seven-tool surface | **Accurate** — matches `COMBINED_RESTRICTED_TESTING_TOOLS` |
| Machine selector schema | **Accurate** — string `machine` property |
| Baseline JSON shape | **Accurate** for mapping (`target`/`os`/`memory`/`volumes`/`daemon`/`unavailable`/`side_effects`/`assignments`) |
| Initialise testing/read-only flags | Still **fictional** in simulator; real initialise does not expose them |
| `serverInfo.version` | **Difference** — real server reports MCP SDK version; offline fixture used `sim-area-b` |
| Protocol version in fixture | Offline default `2024-11-05` vs negotiated `2025-06-18` — compatibility should prefer actual negotiation |
| Outside-tool refusal under combined modes | **READ_ONLY** text wins; Increment 2 ordinary-refusal path is appropriate; do not require `unsupported` when READ_ONLY applies first |
| Failure envelopes | Connection-failure / hold markers match Area A. Interrupt path can **nest** markers in one tool-error string — framework conflict/malformed handling remains safety-relevant |
| Structured content | FastMCP may also return `structuredContent` duplicating the JSON text — offline mapper already accepts JSON text/object |
| Target binding | Explicit `machine` required for adapter policy; real server still allows default/sole-machine omission — adapter must keep refusing omission |
| Mapping replay | Sanitised success payload mapped offline via `map_amiga_baseline` under **simulated_verification** provenance |

### Smallest subsequent integration changes (recommended)

1. Optionally refresh offline initialise fixture protocol / server version notes without claiming Exposed package identity from `serverInfo.version`.
2. Keep refusal classification tolerant of READ_ONLY-first combined-mode refusals (already present).
3. Treat nested Area A markers in a single tool-error string as ambiguous/conflicting when both loss classes appear (already conservative).
4. **Do not** add a live MCP transport in this increment; when authorised later, reuse this candidate identity checklist and TLS verification gap list.
5. Before live admission, resolve deferred host-hardening items in [`deferred-host-hardening.md`](deferred-host-hardening.md) § “Live-admission residuals (post–PR #9)”.

---

## 7. Epistemic classification reminder (ADR-0009)

| Tier | This record |
| --- | --- |
| Documented | Pinned `f3990b6` sources and published Area A/B contracts |
| Exposed | Stdio MCP metadata of **this** editable candidate under the recorded env |
| Simulated verification | All FakeAmiga exchanges and offline mapping replay |
| Observed | **None** — loopback simulator is not ApolloOS behaviour |

---

## 8. Reproducibility

Harness: [`tools/isolated_runtime_verify/`](../../tools/isolated_runtime_verify/). Private candidate venv/config/evidence remain under `.atestframework/` (gitignored). Candidate MCP processes were stopped after verification.
