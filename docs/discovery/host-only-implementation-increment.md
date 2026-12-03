# Host-Only Implementation Increment 1

> **Status:** **Accepted and merged** (PR #7 squash → `main`). Review corrections R22–R30, the bounded foundation safety close-out, and the final R23/R27 durable-taint and queue-recovery close-out are included. Initial implementation technologies are ratified in [`ADR-0010`](../adr/0010-initial-implementation-technology-stack.md). Automated host verification is defined for GitHub Actions ([`docs/ci/host-ci.yml`](../ci/host-ci.yml); install under `.github/workflows/` once the repository token has Workflows write permission — see [`docs/ci/README.md`](../ci/README.md)).
>
> **Independence:** No runtime dependency on AmiGent, MCP, or AI provider SDKs ([`ADR-0001`](../adr/0001-amigent-independence-and-mcp-abstraction.md), [`ADR-0010`](../adr/0010-initial-implementation-technology-stack.md)). The simulated adapter is explicitly fictional and does **not** authorise equivalent physical operations. AmiGent Area C remains incomplete; general physical EXEC stays blocked.
>
> **Next proposed increment:** Restricted AmiGent adapter (not commenced). Physical capability verification still requires separate operator authorisation. Deferred host hardening before physical execution: [`deferred-host-hardening.md`](deferred-host-hardening.md).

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

Out of scope for this increment (still): physical target contact, live AmiGent/MCP adapter, Area C / EXEC, model providers.

---

## 2. Ratified initial technology choices ([ADR-0010](../adr/0010-initial-implementation-technology-stack.md))

| Choice | Decision |
| --- | --- |
| Language | Python 3.11+ |
| Packaging | `pyproject.toml` / setuptools; package `atestframework` |
| Runtime deps | Standard library for core; pytest for verification |
| Test definitions | JSON on disk; format-independent dataclasses internally |
| Adapter | Offline `SimulatedAdapter` (deterministic fault injection); replaceable `TargetAdapter` |
| Host CI | GitHub Actions (Linux + Windows; Python 3.11 and current supported stable) |

Concrete result schemas, persistence formats, status codes and aggregation policies remain **provisional**.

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
docs/ci/host-ci.yml   # Actions draft → .github/workflows/ when permitted
pyproject.toml
```

Default CLI state/evidence directory: `.atestframework/host-state` (gitignored). Override with `--state-dir`. Completed evidence is never deleted automatically.

---

## 4. Install, test, and example

```bash
python -m pip install -e ".[dev]"
python -m pytest
python -m atestframework.cli examples/tests/echo_pass.json
```

Regression baseline at acceptance: **74** pytest cases (0 skips expected).

---

## 5. Behaviour summary

See the merged Increment 1 implementation and ADR-0010. Key invariants: disposition before adapter contact; exclusive single-host execution markers; evidence fail-closed; cleanup verification; simulated resource accounting; suspended queue authorised resume; single validation path.

---

## 6. Remaining limitations

Recorded for physical-admission gating in [`deferred-host-hardening.md`](deferred-host-hardening.md). Area C / EXEC remain blocked. No live adapter in this increment.
