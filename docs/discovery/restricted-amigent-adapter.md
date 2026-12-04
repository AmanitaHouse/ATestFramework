# Restricted AmiGent Adapter — Host-Only Increment 2

> **Status:** Accepted and merged (PR #9). Increment 3 extends the same adapter over captured fixtures and optional stdio transport — see [`restricted-stdio-integration.md`](restricted-stdio-integration.md).
>
> **Does not claim:** Exposed Area A/B on the installed sibling runtime (`amigent==1.4.0`), physical Observed behaviour, enforced non-loopback isolation, or Stage 2 commencement. A separate isolated candidate runtime at `f3990b6` was verified outside this adapter — see [`isolated-amigent-runtime-verification.md`](isolated-amigent-runtime-verification.md).
>
> **Independence:** Optional package `atestframework.adapt.amigent`. Core lifecycle and Increment 1 simulator have **no** mandatory AmiGent, MCP SDK, or AI provider dependency ([`ADR-0001`](../adr/0001-amigent-independence-and-mcp-abstraction.md), [`ADR-0010`](../adr/0010-initial-implementation-technology-stack.md)).

---

## 1. Architecture

| Layer | Role |
| --- | --- |
| `atestframework.capability` | Provider-independent contracts, classification tiers, normalised baseline types |
| `atestframework.adapt.discovery.TargetDiscovery` | Read-only discovery protocol **alongside** `TargetAdapter` (not forced into mutation lifecycle) |
| `atestframework.adapt.mcp` | Injectable request/response interface; offline `SimulatedMcpExchange`; captured fixtures; optional NDJSON stdio transport |
| `atestframework.adapt.amigent` | Provider-specific tool names, schema checks, Area A/B mapping, allowlist, independent runtime assertions |

**Interface decision:** Baseline discovery is a small read-only `TargetDiscovery` contract beside `TargetAdapter`. Forcing SYSINFO/VOLUMES-style inspection through `prepare`/`execute`/`cleanup` would conflate discovery with the simulated volatile mutation lifecycle. Disposition, evidence preservation, and infrastructure/functional result dimensions are reused where their semantics fit.

Physical contact remains prohibited (`physical_contact_allowed() -> False`). General MCP client features beyond the restricted discovery subset are not implemented. The Increment 3 adapter admits only simulated, captured-fixture, and `open_fixture_stdio_exchange` paths; session-level transmission is limited to `amiga_baseline` with an explicit machine selector ([`restricted-stdio-integration.md`](restricted-stdio-integration.md)).

---

## 2. Capability classification

| Tier | Increment 2 use |
| --- | --- |
| **Documented** | AmiGent Area A/B committed sources (pins below) |
| **Exposed** | **Not claimed** for the operator install; simulated enumeration is not Exposed |
| **Observed** | **Not claimed**; no physical target contact |
| **Simulated verification** | All offline adapter tests and simulated MCP responses |

Simulated verification must never be recorded as Exposed or Observed.

---

## 3. Source revisions (AmiGent)

| Area | Merge SHA | Subject |
| --- | --- | --- |
| A | `df51a3167c099ed63eb00e669c626e7b7d70fd5d` | `AMIGENT_TESTING` communications-loss mode |
| B | `f3990b6bcb1c08155da50701eea488d9ecf748ff` | `amiga_baseline` SYSINFO/VOLUMES telemetry |
| C | parked | Do not develop / do not depend |

Installed sibling runtime previously recorded as **1.4.0** is **not** assumed upgraded.

---

## 4. Operation allowlist

**Admitted (target-communicating) for this increment:** `amiga_baseline` only (framework id `restricted_baseline_inspect`).

**Documented future candidates (not admitted merely because enumerated):** `amiga_list`, `amiga_loaded`, `amiga_tasks`, `amiga_screen_text`, `amiga_notes`, `amiga_installs`, `amiga_status`.

**Refused:** general EXEC, file create/transfer/delete, graphical interaction, application execution, assignment changes, recovery/restart, unassessed composites, unrestricted tool forwarding.

---

## 5. Compatibility and admission

Before any baseline `tools/call`, the adapter requires an explicit compatibility assessment:

1. **Actual MCP metadata** from initialize (`protocol_version`, server name/version, instructions, capabilities). Verified reference protocol: `2025-06-18`.
2. **Simulated compatibility assertions** (`testing_mode` / `read_only_mode`) — fictional offline fixture inputs, **not** verified fields of the pinned AmiGent initialise response.
3. **Independent `RuntimeCompatibilityAssertions`** — required for non-simulated exchanges; never manufactured into initialise metadata.
4. When the restricted/testing profile is asserted, contradictions against the pinned **seven-tool** surface are **compatibility refusals**. The positive fixture also requires a compatible `machine` string selector schema on `amiga_baseline` (`amiga_status` is not in that surface).
5. **Later runtime-verification prerequisites** (recorded, not established here): `AMIGENT_REQUIRE_TLS`, update-check behaviour.

**`readOnlyHint` alone never establishes operational safety.** Where simulated assertions cannot establish testing communications behaviour or restricted profile, prerequisites are recorded and discovery is refused — assurance is not invented.

### Durable discovery safety (R31)

Discovery reuses `DispositionStore.begin_execution` / incomplete-run / taint mechanisms without the mutation lifecycle:

- In-progress discovery is persisted **before** any target-communicating `tools/call`.
- Discovery and ordinary test execution cannot overlap on the same target.
- Process interruption leaves detectable incomplete state.
- Failed durable taint or result persistence **retains** exclusion.
- Disposition and hold are checked at every public entry point; compatibility reassessment after a hold is refused (not a post-loss probe).

### Explicit target binding (R32)

`TargetBinding` requires `machine_selector` and `expected_roster_id`. AmiGent default machine resolution is refused. Returned roster identity is verified against the binding; mismatches record uncertainty without another probe. Roster identity is not physical hardware identity.

---

## 6. Baseline mapping

Provider `amiga_baseline` JSON → `ProviderIndependentBaseline`:

- Target identity (host-side roster fields separated).
- OS identity fields present in the payload.
- Memory classes **chip / fast / total** with source units preserved; zero retained; missing listed.
- Volumes with byte fields.
- Daemon protocol / sysinfo configuration; revision explicitly unavailable.
- `unavailable`, documented side effects, assignments `not_provided`.

**Not inferred:** live `T:` / assignments; daemon binary revision from protocol; CLI vs Workbench from identity/memory alone; verified operational baseline from identity and memory telemetry alone.

---

## 7. Failure-marker interpretation (Area A)

| Marker | Framework handling |
| --- | --- |
| `AMIGENT_TESTING_ERR=uncertain_completion` | Communications loss; uncertain target state; durable `UNKNOWN`; refuse further ordinary ops |
| `AMIGENT_TESTING_ERR=not_attempted` | Communications loss before known send; durable `TAINTED`; refuse further ordinary ops |
| `AMIGENT_TESTING_ERR=held` | Prior hold notice; refuse further ordinary ops; reinforce durable taint |
| `AMIGENT_TESTING_ERR=unsupported` | Scope refusal — **not** communications loss; no durable taint from this alone |
| Ordinary refusal (read-only / daemon code) | Infrastructure prerequisite block; no comms taint |
| Unknown / malformed / ambiguous / interrupted | Conservative: treat as communications uncertainty; durable hold |

Functional verdict stays `NOT_EXECUTED` — infrastructure classifications do not replace functional results.

**Adapter guarantees:** zero automatic retries, reconnects, fallback transports, or post-loss probes. Previously preserved evidence remains available. After a communications-loss hold, no further ordinary MCP `tools/call` is issued until the recovery boundary is satisfied (durable disposition clear + operator-authorised recovery — not implemented as automatic resume here).

---

## 8. Remaining uncertainties and follow-ups

1. **Isolated candidate runtime:** `f3990b6` editable candidate verified host-side ([`isolated-amigent-runtime-verification.md`](isolated-amigent-runtime-verification.md)); sibling `1.4.0` unchanged. Increment 4 established enforced loopback-only isolation and launched the actual candidate through the restricted stdio transport against FakeAmiga ([`isolated-amigent-integration.md`](isolated-amigent-integration.md)). TLS still unverified on the FakeAmiga profile; physical Stage 2 has not commenced.
2. **Stage 2:** Still requires separate operator authorisation; this increment does not commence physical discovery.
3. **Deferred host hardening items 1–5:** Still required before physical execution ([`deferred-host-hardening.md`](deferred-host-hardening.md)). Residuals 6–8 resolved in Increment 3.
4. **Area C / EXEC:** Remains blocked.

---

## 9. Verification

- Increment 1 **74**-test and Increment 2 **118**-test regression baselines retained; Increment 3 adds Gate 1/2 coverage (see [`restricted-stdio-integration.md`](restricted-stdio-integration.md)).
- Focused suites: `tests/unit/test_restricted_amigent_adapter.py`, `test_mcp_protocol_gate1.py`, `test_mcp_stdio_gate2.py`.
- Host CI matrix: Linux + Windows × Python 3.11 + 3.15 (`.github/workflows/host-ci.yml`).
