# Framework reusability close-out (Phase 3b practical increment)

> **Status:** **Accepted** Phase 3b consumer workflow milestone (2026-12-05)  
> **Prior assessment:** [`phase3-framework-reusability-assessment.md`](phase3-framework-reusability-assessment.md)  
> **Follow-on:** [`phase3-real-target-portability-closeout.md`](phase3-real-target-portability-closeout.md)  
> **Preserved:** 138-case ApolloOS baseline + NewShell / ScrollRaster defect reports

## Demonstrated resolutions (not documentation-only)

| Prior gap | Resolution | Evidence |
| --- | --- | --- |
| CLI hardcodes simulated adapter | `atest run` / `atest suite` / `atest list-adapters` with `--adapter` and `--target-config` | Unit tests + out-of-tree consumer |
| Custom assertions require core edits | `register_assertion` / `register_operation` with safety gates | Out-of-tree `consumer_extensions.py` |
| No installed-package consumer path | Sibling project installs wheel; no `PYTHONPATH=src` | `tools/bootstrap_out_of_tree_consumer.py` → `OUT_OF_TREE_CONSUMER_PASS` |
| Portable defs across adapters | Same `observe_ram` JSON on `simulated` and `isolated_observation` | Consumer dual-adapter run |
| Target config mixed into tests | `TargetConfig` JSON separate from test defs | `targets/*.json` in consumer |

## User documentation

[`docs/user/installation-and-suites.md`](../user/installation-and-suites.md)

## Reproduce out-of-tree demo

```bash
python tools/bootstrap_out_of_tree_consumer.py
# creates ../atest-consumer-demo, venv-installs package, runs suite + isolated observe
```

## Explicitly unchanged

- ApolloOS 138-case catalogue and defect reports (not reopened, not expanded).
- Physical ApolloOS Shell-route remains an authorised validation asset, not the default consumer path.
