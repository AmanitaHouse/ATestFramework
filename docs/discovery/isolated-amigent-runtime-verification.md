# Isolated AmiGent Runtime Verification (Areas A/B Candidate)

> **Status:** Host-only verification record (R37–R40 close-out applied). Distinguishes **Documented** (pinned source), **Exposed** (actual MCP metadata of this candidate runtime/configuration), and **Simulated verification** (FakeAmiga loopback exchanges). **Observed** remains reserved for separately authorised physical ApolloOS contact — **none occurred**.
>
> **Does not claim:** Production MCP upgrade, sibling `1.4.0` install change, physical Stage 2 commencement, a live ATestFramework MCP transport, or **enforced** host network isolation.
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
| Narrow, independently established isolation confirmation | General networking-isolation project / permanent WSL changes |

---

## 2. Candidate runtime identity

Distinguish **harness-process** identity from **candidate-server** identity.

| Field | Historical run (2026-12-04) | Provenance |
| --- | --- | --- |
| Configured server interpreter | candidate venv python | Launch command used `candidate_python -m amigent.server` |
| Source revision | `f3990b6bcb1c08155da50701eea488d9ecf748ff` | `git rev-parse` on detached worktree (recorded in harness process) |
| Source status | clean | `git status --porcelain` |
| Package / module | `amigent==1.5.0` at candidate worktree `src/amigent` | **Harness-process import** before launch (same interpreter as candidate venv in that run) |
| MCP dependency | `mcp==1.30.0` | Harness-process `importlib.metadata` |
| Initialise `serverInfo.version` | `1.30.0` | **Exposed** MCP initialize (MCP SDK, not package version) |
| Independent candidate-interpreter subprocess probe | **Not performed** in the historical run | Required for future harness runs |

Package version alone does not prove Areas A/B; revision plus `amiga_baseline` / `AMIGENT_TESTING` markers do.

Sanitised capture: [`fixtures/isolated-runtime-f3990b6/runtime_identity.json`](fixtures/isolated-runtime-f3990b6/runtime_identity.json).

---

## 3. Isolation and configuration

### Loopback configuration versus enforced isolation (R37)

| Claim | Established in historical run? |
| --- | --- |
| FakeAmiga / roster configured for `127.0.0.1` only | **Yes** (configuration check) |
| Dedicated temporary XDG; no production roster/TLS keys | **Yes** |
| Shared networking unmodified | **Yes** |
| **Enforced** process/host boundary blocking non-loopback target communication | **No** |

The historical `verify_isolation` helper checked configured addresses and ports. It did **not** establish an effective non-loopback restriction. That over-claim is corrected in the isolation fixture and this record. Stronger isolation was unavailable for this close-out and was **not** implemented; shared networking was not modified; the experiment was **not** repeated solely to correct documentation.

**Future harness prerequisite:** independently establish a narrow boundary preventing non-loopback Amiga contact, then pass `--confirm-non-loopback-blocked`. Without that confirmation the harness records `isolation_prerequisite.json` and stops before launching provider code. Fresh dedicated config directories, candidate-interpreter identity probing, and controlled imports are required before launch.

Capture: [`fixtures/isolated-runtime-f3990b6/isolation.json`](fixtures/isolated-runtime-f3990b6/isolation.json).

### Configuration intent vs effective behaviour

| Switch | Configured | Effective in this run |
| --- | --- | --- |
| `AMIGENT_TESTING` | `1` | Verified by communications-loss markers / hold behaviour |
| `AMIGENT_READ_ONLY` | `1` | Verified by seven-tool `tools/list` and `amiga_exec` refusal |
| `AMIGENT_REQUIRE_TLS` | unset | **Not verified** here (plain FakeAmiga). Physical Stage 2 still requires independent TLS verification |
| `AMIGENT_NO_UPDATE_CHECK` | `1` | Supported by pin; configured only (no outbound update asserted) |

Capture: [`fixtures/isolated-runtime-f3990b6/config_intent_vs_effective.json`](fixtures/isolated-runtime-f3990b6/config_intent_vs_effective.json).

**Physical Stage 2 difference:** later admission needs effective `AMIGENT_REQUIRE_TLS`, an independently established non-loopback (or equivalent) boundary for the real transport, deferred hardening closure, and operator authorisation — this FakeAmiga loopback configuration is **not** that profile.

---

## 4. Actual MCP metadata (Exposed for this candidate)

Captured over stdio (`initialize`, `tools/list`, `resources/list`, `prompts/list`).

| Item | Result |
| --- | --- |
| Protocol | `2025-06-18` (negotiated) |
| Server name | `amigent` |
| `serverInfo.version` | `1.30.0` (**MCP SDK**, not package `1.5.0`) |
| Instructions | Read-only instructions naming the seven-tool surface including `amiga_baseline` |
| Capabilities | tools / prompts / resources advertised |
| Resources list | `[]` (captured) |
| Prompts list | `[]` (captured) |
| Resource templates | **Not collected** in the historical capture (not invented) |
| Tool surface | Exactly seven: `amiga_baseline`, `amiga_list`, `amiga_screen_text`, `amiga_tasks`, `amiga_loaded`, `amiga_notes`, `amiga_installs` |
| Annotations | `readOnlyHint: true` on listed tools |
| Machine selector | `amiga_baseline.inputSchema.properties.machine.type == "string"` (default `""`) |

**Not invented as initialise fields:** `testing_mode` / `read_only_mode` remain absent from the real initialise result.

Fixtures: `mcp_initialize.json`, `mcp_tools_list.json`, `mcp_resources.json`, `mcp_prompts.json`, `mcp_resource_templates.json`.

---

## 5. Host-local FakeAmiga exchanges (Simulated verification)

| Scenario | Outcome |
| --- | --- |
| Successful `amiga_baseline` with explicit `machine` | JSON report; SYSINFO + VOLUMES (+ CMD_CHANNEL, COMPRESS); **no** EXEC / NOTE; MCP envelope included captured `structuredContent` |
| Sparse baseline (protocol 4, minimal SYSINFO) | Missing fields listed under `unavailable`; captured envelope included `structuredContent` |
| Connection failure before transmission | `AMIGENT_TESTING_ERR=not_attempted`; subsequent call `AMIGENT_TESTING_ERR=held` |
| Interrupt during baseline collection | Nested `uncertain_completion` / `not_attempted` in one tool-error string; subsequent call `held` |
| Outside restricted surface (`amiga_exec`) | `AMIGENT_READ_ONLY: amiga_exec is not offered by this server` |

Wire scope on success path matched Area B documentation. No EXEC/NOTE on the success session opcode counters (`ctl` tripwire knocks = 0).

Sanitised envelopes: `baseline_success_envelope.json`, `baseline_sparse_envelope.json`, `connection_failure.json`, `interrupt_during_baseline.json`, `outside_surface_refusal.json`.

---

## 6. Comparison with Increment 2 and offline replay

| Topic | Finding |
| --- | --- |
| Seven-tool surface | **Accurate** |
| Machine selector schema | **Accurate** |
| Baseline JSON shape | **Accurate** for mapping |
| Initialise testing/read-only flags | Still fictional in simulator |
| `serverInfo.version` | Real server reports MCP SDK version |
| Outside-tool refusal under combined modes | READ_ONLY text wins |
| Nested interrupt markers | Offline classifier treats conflicting markers conservatively |
| Structured content | **Captured** on success/sparse envelopes (not hypothetical) |

Offline replay (from private captures; no re-run):

- Baseline mapping via `map_amiga_baseline` under `simulated_verification`.
- Actual captured error texts replayed through `classify_provider_failure` with `tool_error` envelopes; results recorded beside the mapping in [`mapping_replay.json`](fixtures/isolated-runtime-f3990b6/mapping_replay.json).

### Smallest subsequent integration changes (recommended)

1. Optionally refresh offline initialise fixture notes without claiming package identity from `serverInfo.version`.
2. Keep refusal classification tolerant of READ_ONLY-first combined-mode refusals.
3. Keep nested Area A markers conservative (already).
4. Do not add a live MCP transport here.
5. Before live admission: deferred hardening + post–PR #9 residuals + independently established non-loopback (or equivalent) boundary + TLS.

---

## 7. Epistemic classification reminder (ADR-0009)

| Tier | This record |
| --- | --- |
| Documented | Pinned `f3990b6` sources and published Area A/B contracts |
| Exposed | Stdio MCP metadata of **this** editable candidate under the recorded env |
| Simulated verification | FakeAmiga exchanges + offline mapping/classifier replay |
| Observed | **None** |

---

## 8. Record acceptance checks

[`summary.json`](fixtures/isolated-runtime-f3990b6/summary.json) records explicit checks. The record is accepted only when those checks are true — not merely because a harness reached its final print statement. The R37–R40 close-out corrected fixtures offline from private captures without re-launching AmiGent.

## 9. Reproducibility

Harness: [`tools/isolated_runtime_verify/`](../../tools/isolated_runtime_verify/). Private candidate venv/config/evidence remain under `.atestframework/` (gitignored). Candidate MCP processes from the historical run were stopped after verification.
