# Live consumer portability close-out

> **Status:** Independently verified (2026-12-05)  
> **Preserved:** 138-case ApolloOS catalogue + NewShell / ScrollRaster defects  
> **General EXEC:** not enabled

## Demonstration

Sibling consumer `atest-consumer-demo` installs `atestframework` from the package
URI (no `PYTHONPATH=src`) and runs the standard `atest` CLI only.

| Execution | Class | Result |
| --- | --- | --- |
| Formal Echo | simulated | PASS |
| Confined native `demo_app` | simulated | PASS |
| Formal Echo | live physical ApolloOS | PASS |
| Formal Echo | live disposable AmigaOS (WinUAE) | PASS |
| Confined native `demo_app` | live disposable AmigaOS | PASS |

Reproduce:

```bash
python tools/bootstrap_live_consumer_portability.py
# restores WinUAE, runs consumer CLI, then quits WinUAE
```

## Safety / policy

- Target configs use `key_path` references (no copied session keys).
- `objective_authorised` defaults to false; consumer sets true explicitly.
- No automatic retries after uncertain/failed live outcomes.
- Disposable WinUAE is quit after the run (host CPU).
- Report statuses distinguish `live` / `simulated` / `skipped` / `failed`.
- Evidence and target disposition are **preserved** across invocations (not wiped).
- `LIVE_CONSUMER_PORTABILITY_PASS` requires all mandatory live executions to be
  `live` (physical Echo, disposable Echo, disposable app) — skips count as fail.
- Native `demo_app` targets bind `workload_id`, `expected_binary_sha256` and
  `max_binary_bytes` (trusted target code; not sandboxed).

## Artefacts (local, not committed)

Consumer evidence and disposition under  
`../atest-consumer-demo/.atestframework/host-state/`  
including `LIVE_CONSUMER_PORTABILITY_REPORT.json`.
