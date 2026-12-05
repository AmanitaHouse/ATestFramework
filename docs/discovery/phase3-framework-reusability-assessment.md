# Framework reusability assessment (post ApolloOS 138-case baseline)

> **Status:** Independently verified against public interfaces (2026-12-05)  
> **Decision:** Accept the **138-case ApolloOS campaign** as the current validation baseline;
> **suspend** further ApolloOS catalogue expansion while reorienting to the Charter mission
> (reusable testing for Amiga-compatible OS and applications).  
> **Demonstration:** [`examples/suites/reusable_smoke/`](../../examples/suites/reusable_smoke/)  
> **Practical close-out:** [`phase3-framework-reusability-closeout.md`](phase3-framework-reusability-closeout.md)
> (CLI, extensions, out-of-tree installed consumer — **demonstrated**, not documentation-only).  
> **Preserved assets:** ApolloOS catalogue accounting + NewShell / ScrollRaster defect reports
> remain validation evidence; they are **not** reopened here.

## 1. Charter / Architecture alignment (current implementation)

| Charter / Architecture expectation | Current state | Epistemic class |
| --- | --- | --- |
| Model- & harness-independent test specs | JSON defs + format-independent `TestDefinition` model ([`ADR-0010`](../adr/0010-initial-implementation-technology-stack.md)) | **Independently verified** |
| 9-stage lifecycle + progressive evidence | `LifecycleRunner` + host evidence under `.atestframework/host-state/` | **Independently verified** (simulated path) |
| Adapter boundary (AmiGent independence) | `TargetAdapter` protocol; simulated + optional AmiGent/MCP adapters | **Agreed design**; physical still AmiGent-heavy |
| Three outcome dimensions (DP-14) | `RunResult` functional / infrastructure / cleanup | **Independently verified** by reusable smoke suite |
| Sequential per-target queue (DP-13) | `SequentialQueue` | **Independently verified** by suite runner |
| `RAM:` confinement + reserve (DP-06/09) | Simulated + physical Shell-route practice; AllocMem reserve probe in ApolloOS catalogue | **Partially verified** (sim + ApolloOS campaign) |
| Human / model-assisted / automated modes | Automated + operator-authorised physical paths exist; human/exploratory UX thin | **Gap** (docs/CLI) |
| AmigaOS subsequent portability (DP-03) | No AmigaOS target profile; ApolloOS operational contracts dominate physical adapters | **Gap** (demonstrated by coupling inventory below) |

## 2. Reusable framework services vs ApolloOS-specific assets

### Reusable (intended public surface)

- `atestframework.model` — load/validate definitions
- `atestframework.lifecycle.LifecycleRunner`
- `atestframework.orchestrate.SequentialQueue`
- `atestframework.adapt.protocol.TargetAdapter` + `SimulatedAdapter`
- `atestframework.disposition.DispositionStore`
- `atestframework.results.RunResult` (three dimensions)
- CLI `atest run` / `atest suite` / `atest list-adapters` with `--adapter` /
  `--target-config` / `--extension`
- `atestframework.extensions` — `register_operation` / `register_assertion`
- `atestframework.target_config` + `adapt.factory` (`simulated`, `isolated_observation`)
- Host evidence layout under `.atestframework/host-state/`

### ApolloOS / campaign-specific (validation assets — preserve, do not expand for now)

| Asset | Role |
| --- | --- |
| `native/apolloos-coverage/` | Target-side native behavioural harness |
| `src/atestframework/apolloos_native_coverage.py` | Catalogue expectations / accounting |
| `src/atestframework/adapt/amigent/native_coverage_shell_route.py` | ADR-0012 Shell-route for physical ApolloOS |
| `docs/discovery/phase3-apolloos-*` + fixtures | Campaign close-outs, accounting, RTG/DOS/ARexx evidence |
| Defect reports | `phase3-apolloos-newshell-reclaim-defect.md`, ScrollRaster defect + fixtures |
| Ops `observe_apolloos_native_coverage` / DOS regression formal ops | ApolloOS behavioural vertical slices |

These remain valuable **validation** of physical methodology; they are not the reusable product surface for third-party suite authors.

## 3. Practical demonstration (reusable smoke suite)

Executed without modifying core framework code:

```text
PYTHONPATH=src python3 examples/suites/reusable_smoke/run_suite.py
→ SUITE_PASS
  3× functional PASS, 1× intentional FAIL
  all infrastructure COMPLETED; cleanup CLEAN / NOT_REQUIRED; no taint
```

**What this demonstrates**

- New tests can be added as JSON under an example suite directory.
- Suite orchestration uses public `SequentialQueue` + `SimulatedAdapter`.
- Assertion FAIL does not collapse infrastructure/cleanup (DP-14).
- No import of ApolloOS catalogue modules is required.

**What the smoke suite alone did not demonstrate** (closed in the practical close-out)

- Plugging an alternate adapter via CLI flags → **closed** (`--adapter` /
  `--target-config`).
- Authoring a new assertion/op without a core whitelist change → **closed**
  (`register_*` + `--extension`).
- Out-of-tree installed-package consumer → **closed**
  (`tools/bootstrap_out_of_tree_consumer.py`).
- Physical ApolloOS / AmigaOS execution of the same suite → **still deferred**
  (portable defs demonstrated on `simulated` + verified `isolated_observation`).

## 4. Assessed dimensions (updated after practical close-out)

| Dimension | Finding | Evidence |
| --- | --- | --- |
| **Target portability** | Portable observation defs run on `simulated` and `isolated_observation`; physical ApolloOS / AmigaOS profiles still deferred | Dual-adapter unit + consumer demo |
| **Adapter independence** | CLI selects adapters; target config separate from tests | `atest list-adapters`; `target_config.py` |
| **Test definition extensibility** | Supported registration for ops/assertions; built-ins / physical EXEC still fail-closed | Out-of-tree `consumer_extensions.py` |
| **Model-independent execution** | Suite runs deterministically with no AI/MCP in the loop | `run_suite.py` / `atest suite` exit 0 |
| **Installation** | Installed-package path demonstrated without source-tree imports | `OUT_OF_TREE_CONSUMER_PASS` |
| **User-facing documentation** | Installation + suite authoring guide shipped | [`docs/user/installation-and-suites.md`](../user/installation-and-suites.md) |

## 5. Outstanding items (not Phase 3b blockers)

1. AmigaOS physical target profile sketch (Phase 5 prep).
2. Additional non-MCP adapters beyond simulated + isolated observation.
3. Physical ApolloOS exercise of portable suites (authorised validation asset only).

## 6. Explicit non-goals (preserved)

- No ApolloOS catalogue case additions.
- No reopening of NewShell or ScrollRaster defects.
- No speculative rewrite of the lifecycle or adapter architecture.
