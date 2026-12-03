# Restricted AmiGent Adapter — Host-Only Increment 2

> **Status:** Implemented on branch / PR (awaiting operator review). Offline simulated MCP only.
>
> **Does not claim:** Exposed Area A/B on the installed sibling runtime (`amigent==1.4.0`), physical Observed behaviour, live MCP sessions, or Stage 2 commencement.
>
> **Independence:** Optional package `atestframework.adapt.amigent`. Core lifecycle and Increment 1 simulator have **no** mandatory AmiGent, MCP SDK, or AI provider dependency ([`ADR-0001`](../adr/0001-amigent-independence-and-mcp-abstraction.md), [`ADR-0010`](../adr/0010-initial-implementation-technology-stack.md)).

---

## 1. Architecture

| Layer | Role |
| --- | --- |
| `atestframework.capability` | Provider-independent contracts, classification tiers, normalised baseline types |
| `atestframework.adapt.discovery.TargetDiscovery` | Read-only discovery protocol **alongside** `TargetAdapter` (not forced into mutation lifecycle) |
| `atestframework.adapt.mcp` | Injectable request/response interface + offline `SimulatedMcpExchange` |
| `atestframework.adapt.amigent` | Provider-specific tool names, schema checks, Area A/B mapping, allowlist |

**Interface decision:** Baseline discovery is a small read-only `TargetDiscovery` contract beside `TargetAdapter`. Forcing SYSINFO/VOLUMES-style inspection through `prepare`/`execute`/`cleanup` would conflate discovery with the simulated volatile mutation lifecycle. Disposition, evidence preservation, and infrastructure/functional result dimensions are reused where their semantics fit.

Physical contact remains prohibited (`physical_contact_allowed() -> False`). Live transports are not implemented.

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

1. Runtime identity from initialize metadata.
2. Testing-compatible communications behaviour (`testing_mode=True` in simulated metadata standing for `AMIGENT_TESTING`).
3. Restricted runtime profile (`read_only_mode=True` standing for `AMIGENT_READ_ONLY` / assessed restricted surface).
4. Required tool `amiga_baseline` present with a compatible (non-mutating) input schema.

**`readOnlyHint` alone never establishes operational safety.** Where metadata cannot establish testing communications behaviour or restricted profile, prerequisites are recorded and discovery is refused — assurance is not invented.

Durable disposition (`DispositionStore`) must be admissible before discovery; process-local AmiGent holds are not substitutes for ATestFramework taint.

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

1. **Isolated runtime metadata verification:** Re-verify whichever AmiGent install will be used next for Exposed Area A/B (still recorded as 1.4.0 without A/B).
2. **Stage 2:** Still requires separate operator authorisation; this increment does not commence physical discovery.
3. **Deferred host hardening:** Still required before physical execution ([`deferred-host-hardening.md`](deferred-host-hardening.md)).
4. **Area C / EXEC:** Remains blocked.
5. Live MCP transport: deliberately unimplemented.

---

## 9. Verification

- Existing **74**-test Increment 1 regression retained.
- Focused offline unit suite: `tests/unit/test_restricted_amigent_adapter.py`.
- Host CI matrix: Linux + Windows × Python 3.11 + 3.15 (`.github/workflows/host-ci.yml`).
