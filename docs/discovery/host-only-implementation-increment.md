# Host-Only Implementation Increment 1

> **Status:** Implemented on branch `feature/host-runner-foundation` (provisional), including review corrections R22–R30, the bounded foundation safety close-out, and the final R23/R27 durable-taint and queue-recovery close-out. Technology choices below are **approved for this increment** and are **not** permanent architectural commitments. A later Phase 3 ADR must ratify or replace them.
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

## 5. Behaviour summary (post R22–R30 + safety close-out)

| Area | Behaviour |
| --- | --- |
| Definitions | Single `load_and_validate` path; strict arg types; unknown fields rejected before construction; ambiguous paths refused; full derived capabilities (incl. baseline/cleanup) must be declared. Physical EXEC refused (Area C). |
| Simulator | Exact per-object allocations; component-boundary paths; foreign create/write cannot confer ownership; cleanup cannot allocate; `max_scratch_bytes=0` means zero allowance. Never opens sockets. |
| Admission | Durable disposition before any adapter contact. Stage 1 vs 2 separated. Capability admission uses the full derived set. |
| Lifecycle | `TargetAdapter` only. Evidence halt retained; host vs transfer failure classified by status; required evidence kinds affect completeness; lost-on-reboot recorded. |
| Disposition | `O_CREAT\|O_EXCL` lock; active vs abandoned via PID; completion records before lock release; unique blocked-run ids; validated target ids. |
| Cleanup | CLEAN only after exact baseline restoration (foreign intact, allocations cleared). |
| Resources | Exact reclaim; reserve + scratch enforced on ordinary ops (provisional — not physical). |
| Queue | Target-wide disposition suspends without consuming pending; `SequentialQueue.load` reconstructs; resume requires operational + infrastructure recovery. |
| Results / CLI | Default `.atestframework/host-state`; exit 0/2/1. |

---

## 6. Acceptance coverage

`tests/acceptance/test_host_runner.py` and unit validation tests cover AT-01–AT-10 plus R22–R30 and safety close-out regressions: foreign create collision; sibling-prefix deletion isolation; exact alloc/reclaim; zero scratch budget; exclusive simultaneous acquisition; injected fsync and completion-record failures; subprocess interrupt with progressive evidence inspection; target-wide queue suspend preserving pending; failed recovery/infrastructure restore; invalid programmatic definitions and ambiguous paths; distinct historical blocked-attempt records; network socket guard.

---

## 7. Remaining limitations (review)

- Concrete status names / JSON schemas remain provisional.
- Simulated resource enforcement is not physical protection.
- Host overlapping-execution guard uses `O_CREAT|O_EXCL` under a single shared state directory — not distributed locking.
- Active vs abandoned holders use best-effort host PID liveness; PID reuse on some platforms is a documented limit of this model.
- Persistence durability depends on host `fsync` semantics; genuine fsync failures propagate. Network/fused filesystems may acknowledge without media commit.
- No live adapter; no Observed claims; no general plugin framework.
- Exploratory-session mapping to the lifecycle remains unresolved (ADR-0006).
- Phase 3 ADR still required before treating the stack as permanent.
