# Proposed First Host-Only Implementation Increment

> **Status:** Proposal pending operator ratification. This is **not** an accepted ADR and does **not** authorise Phase 3 technology lock-in beyond a bounded host-only spike. It deliberately uses a **simulated target adapter** so ATestFramework can advance while AmiGent Area C is parked and while Areas A/B remain unverified on the installed runtime ([`amigent-capability-integration.md`](amigent-capability-integration.md)).
>
> **Independence:** No runtime dependency on AmiGent packages or AI model providers. Adapters are replaceable ([`ADR-0001`](../adr/0001-amigent-independence-and-mcp-abstraction.md)).

---

## 1. Objective

Deliver a minimal, testable host-side vertical slice that exercises:

1. Declarative **test definitions** and validation.
2. The accepted **nine-stage lifecycle** ([`ADR-0006`](../adr/0006-common-test-lifecycle.md)).
3. **Capability and resource admission** gates (fail closed).
4. **Durable target disposition** and recovery state ([`ADR-0005`](../adr/0005-physical-recovery-and-deferred-automation.md)).
5. **Progressive evidence** collection on the host ([`ADR-0004`](../adr/0004-progressive-evidence-and-host-persistence.md)).
6. **Independent** assertion, execution, infrastructure, and cleanup results ([`ADR-0008`](../adr/0008-failure-classification-separation.md)).
7. **Sequential** per-target orchestration ([`ADR-0007`](../adr/0007-sequential-test-execution-default.md)).

Out of scope for this increment: physical target contact, live AmiGent/MCP adapter, EXEC/Area C, model-provider integration, remote power/video.

---

## 2. Recommended language, layout, and tooling

### 2.1 Language — Python 3.11+ (**proposal**)

| Criterion | Rationale |
| --- | --- |
| Host orchestration | Mature packaging, typing, and asyncio/sync flexibility for sequential runners |
| Test tooling | `pytest` is ubiquitous for host-only acceptance tests of the framework itself |
| Isolation from AmiGent | Core packages need not import `amigent`; a future MCP adapter can live behind an interface |
| Operator environment | Already present on the Windows/WSL host used for AmiGent Stage 1 work |
| Alternatives considered | Rust/Go (strong isolation, slower doc↔code iteration for this spike); TypeScript (good for MCP, weaker fit for offline evidence/file workflows). Deferred unless the spike fails Python’s independence constraints |

A later Phase 3 ADR must ratify or replace this choice before claiming a permanent stack.

### 2.2 Repository layout (**proposal**)

```text
src/atestframework/
  __init__.py
  model/          # test definition schema objects (format-agnostic dataclasses)
  validate/       # static validation of definitions
  lifecycle/      # nine-stage runner
  admit/          # capability + resource gates
  disposition/    # durable taint / recovery state (host filesystem)
  evidence/       # progressive host evidence bundles
  results/        # independent result dimensions + suite aggregation hooks
  orchestrate/    # sequential queue
  adapt/          # TargetAdapter protocol + simulated adapter
tests/
  unit/           # pure host unit tests
  acceptance/     # initial acceptance tests listed in §5
examples/
  tests/          # sample test definitions consumed by acceptance tests
pyproject.toml    # package metadata; no amigent / openai / anthropic dependencies
```

Version-controlled docs remain under `docs/`. Local evidence and STATE stay under `.atestframework/` (gitignored).

### 2.3 Test tooling (**proposal**)

| Tool | Use |
| --- | --- |
| `pytest` | Unit + acceptance |
| `pytest-cov` (optional) | Coverage gate for the spike only if operator wants it |
| No container / no network | Default CI/local runs are offline |

---

## 3. Simulated adapter contract

```text
TargetAdapter (protocol)
  probe_capabilities() -> CapabilitySet          # declared for admission
  read_resources() -> ResourceSnapshot           # memory/volume fakes
  capture_baseline() -> BaselineSnapshot
  prepare(env) / execute(op) / fetch_evidence() / cleanup()
  inject_fault(kind)                             # drop, timeout, refuse-cleanup, …
```

The **simulated** adapter:

- Never opens sockets.
- Can report capabilities that mirror future AmiGent Areas A/B surfaces **as fiction for host tests**, clearly marked simulated.
- Refuses EXEC / volatile ops unless an explicit “unsafe sim” flag is set (default off) — matching Area C blocked posture.
- Can inject communications loss so disposition/taint and independent infrastructure results are tested without AmiGent.

A future `AmiGentMcpAdapter` is a separate increment after Exposed re-verification of Areas A/B.

---

## 4. Behavioural requirements for the spike

| Area | Requirement |
| --- | --- |
| Definitions | Load YAML or JSON test docs into model objects; reject unknown required fields; keep serialisation swappable |
| Lifecycle | Run stages 1→9 in order; skip target-mutating stages when admission fails; always attempt host-side stage 9 |
| Admission | Capability gate + resource gate; composite ops require each child admitted; EXEC denied while Area C incomplete |
| Disposition | Persist per-target state (`clean` / `tainted` / `recovery_required`) across process restarts on the host |
| Evidence | Append-only stage artefacts under a run directory; survive injected mid-run faults |
| Results | Separate booleans/enums for assertion, execution, infrastructure, cleanup — never collapse into a single pass/fail |
| Orchestration | One target queue; sequential runs; suspension record when tainted |

---

## 5. Initial acceptance tests (framework-under-test)

| ID | Scenario | Expectation |
| --- | --- | --- |
| AT-01 | Valid minimal definition | Validates and runs lifecycle to stage 9 with simulated adapter |
| AT-02 | Missing capability | Stage 1 fails closed; no prepare/execute; infrastructure≠OS failure |
| AT-03 | Resource gate fail | Stage 2 fails closed; no mutation |
| AT-04 | Assertion failure | Execution ok, assertion fail; cleanup attempted; dimensions independent |
| AT-05 | Injected link drop at execute | Uncertain/infrastructure failure; target disposition → tainted; evidence partial preserved |
| AT-06 | Cleanup withheld unsafe | Cleanup result records withheld; disposition tainted |
| AT-07 | Durable disposition | Restart process; tainted target refuses new run until recovery authorisation recorded |
| AT-08 | Sequential queue | Two tests; second waits; suite aggregate reflects per-dimension results |
| AT-09 | EXEC request | Admission refuses with Area C / resource-safe blocked marker |
| AT-10 | Progressive evidence | Kill after stage 5; on-disk artefacts for stages 1–5 present |

---

## 6. Suggested delivery sequence inside the increment

1. Model + validation + AT-01 skeleton.
2. Lifecycle shell with simulated adapter (happy path).
3. Admission gates (AT-02, AT-03, AT-09).
4. Results dimensions + AT-04.
5. Evidence + fault injection (AT-05, AT-06, AT-10).
6. Disposition durability + orchestration (AT-07, AT-08).

Stop for review before any live adapter work.

---

## 7. Explicit non-coupling rules

- `pyproject.toml` must not depend on `amigent`, MCP SDKs, or AI vendor SDKs for this increment.
- Simulated capability names must not be presented as Exposed/Observed AmiGent facts in evidence manifests.
- Documentation PRs remain separate from code PRs if the operator prefers; this proposal may ship as docs-only first.

---

## 8. Exit criteria

- Acceptance tests AT-01–AT-10 green offline.
- No network listeners opened by the simulated adapter.
- STATE / evidence paths remain gitignored.
- Follow-up ADR(s) drafted for technology selection if the operator accepts the spike as the basis for Phase 3.
