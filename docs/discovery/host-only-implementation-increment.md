# Host-Only Implementation Increment 1

> **Status:** Implemented on branch `feature/host-runner-foundation` (provisional), including review corrections R22–R30. Technology choices below are **approved for this increment** and are **not** permanent architectural commitments. A later Phase 3 ADR must ratify or replace them.
>
> **Independence:** No runtime dependency on AmiGent, MCP, or AI provider SDKs ([`ADR-0001`](../adr/0001-amigent-independence-and-mcp-abstraction.md)). The simulated adapter is explicitly fictional and does **not** authorise equivalent physical operations. AmiGent Area C remains incomplete; general physical EXEC stays blocked.

---

## 1. Objective (delivered)

Host-side vertical slice exercising:

1. Declarative JSON test definitions with fail-closed validation.
2. Nine-stage lifecycle ([`ADR-0006`](../adr/0006-common-test-lifecycle.md)) including abnormal paths from [`ARCHITECTURE.md`](../ARCHITECTURE.md) §4.3.
3. Capability, environment, disposition, resource, and write-scope admission.
4. Durable target disposition and recovery gates ([`ADR-0005`](../adr/0005-physical-recovery-and-deferred-automation.md)).
5. Progressive evidence with durable-persist semantics ([`ADR-0004`](../adr/0004-progressive-evidence-and-host-persistence.md)).
6. Independent functional / infrastructure / cleanup dimensions ([`ADR-0008`](../adr/0008-failure-classification-separation.md)).
7. Sequential per-target orchestration ([`ADR-0007`](../adr/0007-sequential-test-execution-default.md)).

Out of scope: physical target contact, live AmiGent/MCP adapter, Area C / EXEC, model providers.

---

## 2. Provisional technology choices (approved for Increment 1)

| Choice | Decision |
| --- | --- |
| Language | Python 3.11+ |
| Packaging | `pyproject.toml` / setuptools; package `atestframework` |
| Layout | `src/atestframework/` |
| Tests | `pytest` (unit + acceptance) |
| Runtime deps | Standard library only in core |
| Test definitions | JSON on disk; format-independent dataclasses internally |
| Adapter | Offline `SimulatedAdapter` (deterministic fault injection) |

---

## 3. Layout

```text
src/atestframework/
  model/          # TestDefinition + JSON loader
  validate/       # fail-closed validation (paths, args, caps)
  adapt/          # TargetAdapter protocol, errors, paths, SimulatedAdapter
  admit/          # disposition (pre-adapter) + stage 1/2 gates
  disposition/    # durable taint / in-progress / recovery
  evidence/       # progressive evidence statuses
  results/        # independent result dimensions
  lifecycle/      # nine-stage runner (protocol only)
  orchestrate/    # sequential queue + authorised_resume
  persist.py      # atomic write + fsync where supported
  cli.py          # `atest` entry point
examples/tests/   # sample JSON definitions (RAM:atest/ workspace)
tests/unit/
tests/acceptance/
pyproject.toml
```

Default CLI state/evidence directory: `.atestframework/host-state` (gitignored). Override with `--state-dir`. Completed evidence is never deleted automatically.

---

## 4. Install, test, and example

```bash
# From the repository root
python -m pip install -e ".[dev]"
python -m pytest
python -m atestframework.cli examples/tests/echo_pass.json
# stderr reports run_id=… and evidence_dir=…
# exit 0 = entirely successful; 2 = assertion FAIL with clean infra/cleanup; 1 = other
```

---

## 5. Behaviour summary (post R22–R30)

| Area | Behaviour |
| --- | --- |
| Definitions | Validate op args/types, resource quantities, capabilities, allowed `RAM:atest/` paths; reject unknown safety/resource fields. `ram_volatile` alone does not authorise `SYS:` or paths outside the workspace. Op-derived capabilities must be declared. Mutating defs require cleanup + cleanup_verify. Physical EXEC refused (Area C). |
| Simulator | Deterministic paths/memory/output under `RAM:atest/`; enforces `max_scratch_bytes` and memory reserve on ordinary ops; refuses foreign/non-owned deletion; faults via `SimulatedFault` only. Never opens sockets. |
| Admission | **R22:** durable disposition checked before any adapter contact (incl. probes). Stage 1 = prerequisites/capabilities; stage 2 = resources/safety. Test-specific vs unresolved target/infra blocks preserved. |
| Lifecycle | Stages 1–9 via `TargetAdapter` only (**R29**). Evidence transfer/persist checked at stages 3–8; failure halts ordinary execution; cleanup withheld when unpersisted target-side evidence remains (**R24**). Stage 9 written into the result before durable write; `complete_execution` only if `result.json` exists (**R23**). |
| Disposition | Exclusive in-progress marker per target in the shared host state dir (not distributed locking). Incomplete markers → UNKNOWN on restart; history retained. Clear taint needs recovery **evidence** (`perform_recovery_checks`) **and** operator confirmation. |
| Cleanup | CLEAN only after baseline/owned-artefact/memory verification succeeds (**R25**). Cleanup disposition independent of target disposition. |
| Resources | Practical simulated accounting; negative allocations refused; further allocation stopped after breach. Policy is provisional — not physical enforcement (**R26**). |
| Queue | Suspended `run()` raises; resume only via `authorised_resume()` after admissible disposition (**R27**). Host persist failure / interruption suspend. Terminate-without-recovery preserves taint and marks pending `skipped_terminated`. |
| Results / CLI | Independent dimensions preserved. Default persistent evidence dir; report `run_id` + `evidence_dir`; do not auto-delete (**R30**). |

---

## 6. Acceptance coverage

`tests/acceptance/test_host_runner.py` and unit validation tests cover AT-01–AT-10 plus R22–R30 regressions: zero adapter calls when tainted; stage 1 vs 2 boundaries; subprocess interrupt + restart detection; result-write failure preserving incomplete state; mid-stage evidence halt; foreign artefact refusal; dirty baseline/memory blocking CLEAN; ordinary scratch-budget breach; suspended queue refusing `run()`; invalid args / non-RAM paths; CLI evidence surviving exit; runner via adapter contract; socket monkeypatch network guard.

---

## 7. Remaining limitations (review)

- Concrete status names / JSON schemas remain provisional.
- Simulated resource enforcement is not physical protection.
- Host overlapping-execution guard is single-host / shared state-dir only — not distributed locking.
- No live adapter; no Observed claims; no general plugin framework.
- Exploratory-session mapping to the lifecycle remains unresolved (ADR-0006).
- Phase 3 ADR still required before treating the stack as permanent.
