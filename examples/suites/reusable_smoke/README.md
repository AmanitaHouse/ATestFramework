# Reusable smoke suite (independent of ApolloOS catalogue)

This suite demonstrates that **new tests can be authored and executed** using only
public ATestFramework interfaces, without modifying core framework code and without
depending on the ApolloOS native-coverage catalogue.

## What it uses

| Interface | Role |
| --- | --- |
| JSON test definitions | Canonical on-disk format ([`ADR-0010`](../../../docs/adr/0010-initial-implementation-technology-stack.md)) |
| `load_test_file` | Validate-on-load into the format-independent model |
| `SimulatedAdapter` | Replaceable `TargetAdapter` (no AmiGent / physical target) |
| `DispositionStore` | Target disposition / taint gate |
| `SequentialQueue` | Per-target sequential orchestration ([`ADR-0007`](../../../docs/adr/0007-sequential-test-execution-default.md)) |
| Three-dimensional `RunResult` | Functional / infrastructure / cleanup separation ([`ADR-0008`](../../../docs/adr/0008-failure-classification-separation.md)) |

## Run

From the repository root (editable install recommended):

```bash
python -m pip install -e ".[dev]"
atest suite examples/suites/reusable_smoke/suite.manifest.json --adapter simulated
# or the thin public-API driver:
python examples/suites/reusable_smoke/run_suite.py
```

Evidence lands under `.atestframework/host-state/` (gitignored).

## Expected outcome

| Test | Functional | Infrastructure | Cleanup |
| --- | --- | --- | --- |
| `reusable.smoke.echo_roundtrip` | PASS | COMPLETED | CLEAN |
| `reusable.smoke.observe_fixture` | PASS | COMPLETED | CLEAN / NOT_REQUIRED |
| `reusable.smoke.mkdir_cleanup` | PASS | COMPLETED | CLEAN |
| `reusable.smoke.echo_assert_fail` | FAIL | COMPLETED | CLEAN |

Exit code `0` means the suite contract held (including the intentional assertion FAIL).

## Explicitly out of scope here

- ApolloOS physical Shell-route / native coverage catalogue
- AmiGent MCP live adapters
- Extending `KNOWN_OPS` / assertion kinds (that still requires a core change — see the reusability assessment)
