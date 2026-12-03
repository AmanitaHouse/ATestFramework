# Host-Only Implementation Increment 1

> **Status:** Implemented on branch `feature/host-runner-foundation` (provisional). Technology choices below are **approved for this increment** and are **not** permanent architectural commitments. A later Phase 3 ADR must ratify or replace them.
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
  validate/       # fail-closed validation
  adapt/          # TargetAdapter protocol + SimulatedAdapter
  admit/          # admission gates
  disposition/    # durable taint / in-progress / recovery
  evidence/       # progressive evidence statuses
  results/        # independent result dimensions
  lifecycle/      # nine-stage runner
  orchestrate/    # sequential queue
  cli.py          # `atest` entry point
examples/tests/   # sample JSON definitions
tests/unit/
tests/acceptance/
pyproject.toml
```

Local state/evidence: pass `--state-dir` or use a temporary directory. Do not commit `.atestframework/` run artefacts.

---

## 4. Install, test, and example

```bash
# From the repository root
python -m pip install -e ".[dev]"
python -m pytest
python -m atestframework.cli examples/tests/echo_pass.json
# or, if Scripts is on PATH:
atest examples/tests/echo_pass.json --state-dir /tmp/atest-state
```

The CLI prints a JSON `RunResult`. Simulated capabilities are fictional only.

---

## 5. Behaviour summary

| Area | Behaviour |
| --- | --- |
| Definitions | Require id, description, environment, capabilities, safety.write_scope (`none` \| `ram_volatile`). Unknown ops/assertions/write scopes fail closed. Physical `exec` / `amiga_exec` refused (Area C). |
| Simulator | Deterministic paths/memory/output; faults via `SimulatedFault`; never opens sockets; `CapabilitySet.fictional=True` always. No “unsafe physical” flag. |
| Lifecycle | Stages 1–9; no stage 4 without durable baseline; stage 9 attempted whenever host can record; cleanup only when safe; withheld reason recorded. |
| Admission | Disposition, environment, capabilities, resource headroom after reserve, per-operation write-scope; composites assessed per op. |
| Disposition | `begin_execution` before target contact; incomplete markers → UNKNOWN on restart; clear taint needs recovery verification **and** operator confirmation. |
| Evidence | Statuses: collected_not_transferred → transferred_not_persisted → durably_persisted; inaccessible; lost. Only durable counts as preserved. Unpersisted target evidence not deleted in cleanup. |
| Results | `functional`, `infrastructure`, `cleanup` independent; evidence completeness separate. PASS may coexist with cleanup failure or later comms loss. |
| Queue | Sequential; continue after ordinary assertion failure when cleanup/infra allow; suspend on taint/comms/unsafe cleanup/infra; retry = new run id after recovery; terminate-without-recovery leaves pending as `skipped_terminated`, not failures. |

---

## 6. Acceptance coverage

`tests/acceptance/test_host_runner.py` and unit validation tests cover AT-01–AT-10 plus: comms loss at stages 1–8; baseline failure; resource breaches; PASS+failed cleanup; PASS+comms in cleanup; evidence transfer / host persist failures; incomplete-run restart detection; recovery gates; sequential continuation; suspend / retry / terminate; invalid definitions; no network flag.

---

## 7. Remaining limitations (review)

- Concrete status names / JSON schemas remain provisional.
- Runtime resource-breach response is a conservative simulated policy, not physical protection.
- No live adapter; no Observed claims.
- Exploratory-session mapping to the lifecycle remains unresolved (ADR-0006).
