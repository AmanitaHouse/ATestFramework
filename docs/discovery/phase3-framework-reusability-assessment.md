# Framework reusability assessment (post ApolloOS 138-case baseline)

> **Status:** Independently verified against public interfaces (2026-12-05)  
> **Decision:** Accept the **138-case ApolloOS campaign** as the current validation baseline;
> **suspend** further ApolloOS catalogue expansion while reorienting to the Charter mission
> (reusable testing for Amiga-compatible OS and applications).  
> **Demonstration:** [`examples/suites/reusable_smoke/`](../../examples/suites/reusable_smoke/)  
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
- CLI `python -m atestframework.cli <test.json>` (simulated only today)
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

**What this does not demonstrate**

- Physical ApolloOS or AmigaOS execution of the same suite.
- Plugging an alternate adapter via CLI flags.
- Authoring a new assertion kind or execute op without a core whitelist change.

## 4. Assessed dimensions (gaps from demonstration, not redesign speculation)

| Dimension | Finding | Evidence |
| --- | --- | --- |
| **Target portability** | Simulated path is OS-agnostic; physical path encodes ApolloOS Shell-route, AmiGent roster/TLS, and ApolloOS-specific ops | Physical adapters under `adapt/amigent/`; no AmigaOS profile |
| **Adapter independence** | Protocol exists; **CLI hardcodes `SimulatedAdapter()`** and has no `--adapter` | Gap probe: `CLI_HARDCODES_SIMULATED True` |
| **Test definition extensibility** | New JSON tests work for **known** ops/assertions; unknown assertion kinds are rejected at load | Gap probe: `unknown assertion kind 'custom_suite_oracle'` |
| **Model-independent execution** | Suite runs deterministically with no AI/MCP in the loop | `run_suite.py` exit 0 |
| **Installation** | `pip install -e ".[dev]"` + `atest` script works for single simulated tests | [`pyproject.toml`](../../pyproject.toml); README examples |
| **User-facing documentation** | README/roadmap still describe “next = first behavioural assessment” and understate the 138-case ApolloOS baseline + reusable runner | Corrected in this change set |

## 5. Outstanding reusability requirements (prioritised by demonstrated gaps)

1. **Documented public suite workflow** — treat `examples/suites/reusable_smoke/` as the reference pattern (done in this increment).
2. **CLI adapter selection** — allow choosing simulated (default) vs future adapters without editing `cli.py` for each suite.
3. **Extensibility policy** — either document that new ops/assertions require a reviewed core change, or provide a supported extension registration path (do not invent one here without ADR).
4. **AmigaOS target profile sketch** — separate ApolloOS operational contracts from portable definition/lifecycle (Phase 5 prep; no catalogue expansion).
5. **User docs refresh** — README/roadmap state actual baseline, suspended ApolloOS expansion, and how to run independent suites (this increment).

## 6. Explicit non-goals of this increment

- No ApolloOS catalogue case additions.
- No reopening of NewShell or ScrollRaster defects.
- No speculative rewrite of the lifecycle or adapter architecture.
- No physical target exercise of the reusable smoke suite (simulated only).
