# Troubleshooting

Problems are reported as `atest: error: <explanation>` on stderr with exit status
`1`, never as a Python traceback. Usage mistakes (missing arguments, unknown
options) also exit `1`, so exit status `2` always means a genuine assertion failure.
This describes `0.1.0rc2` and later; the earlier `0.1.0rc1` shows tracebacks
for invalid input and exits `2` for usage mistakes (see
[If you installed `0.1.0rc1`](quick-start.md#if-you-installed-010rc1)).

## Installation

| Symptom | Cause and fix |
| --- | --- |
| `invalid choice: 'list-capabilities'` or `the following arguments are required: command` after `atest --version` | You installed `0.1.0rc1`, which predates these commands. Use `atest list-adapters` and `python -m pip show atestframework`, or install `0.1.0rc2`. |
| Downloaded wheel fails its `SHA256SUMS` check | The download is incomplete or is not the published file. Download it again from the release page; never install a file whose hash does not match. |
| `atest` is not recognised | The virtual environment is not activated, or the package was installed into a different interpreter. Activate the environment, or run `python -m atestframework.cli` with the environment's Python. |
| `atest --version` reports an unexpected version | Several installations are visible. Check `python -m pip show atestframework` and `python -c "import atestframework; print(atestframework.__file__)"`. Remove stray `PYTHONPATH` entries pointing at a framework checkout. |
| `pip install` fails with "requires a different Python" | Python 3.11 or later is required. |
| `ModuleNotFoundError: atestframework` inside an extension | The extension runs in the same interpreter as `atest`; install the framework into that environment. |
| Building from source fails with an old setuptools | Building needs `setuptools>=77`; `pip` and `python -m build` fetch it automatically unless build isolation is disabled. |

## Test definitions

| Message | Meaning |
| --- | --- |
| `test definition not found: <path>` | Wrong path; paths are relative to the current directory. |
| `<path>: invalid JSON: ...` | The file is not valid JSON; the message gives line and column. |
| `<path>: invalid test definition: unknown top-level fields refused: [...]` | A misspelt or unsupported field. See [Writing tests](test-definition-reference.md). |
| `... unsupported environment ''` | `environment` is required. |
| `... required_capabilities must declare all applicable capabilities: [...]` | Add the listed capabilities to `required_capabilities`. |
| `... requires write_scope ram_volatile` | The test mutates the target; add `"safety": {"write_scope": "ram_volatile"}`. |
| `... mutating tests require cleanup operations` / `cleanup_verify entries` | Every mutating test must undo and verify its changes. |
| `... unknown operation 'x'` or `unknown assertion kind 'x'` | Not built in and not registered. Check `atest list-capabilities` (with the same `--target-config` / `--extension`). |
| `... physical EXEC operation 'exec' is blocked` | Unrestricted execution is intentionally unavailable. |
| Path errors mentioning `RAM:atest/` | Writes are confined to the `RAM:atest/` workspace. |

## Targets, adapters and extensions

| Message | Meaning |
| --- | --- |
| `target configuration not found: <path>` / `<path>: invalid JSON: ...` | Fix the path or the JSON. |
| `unknown target config fields: [...]` | Allowed fields include `adapter`, `target_id`, `machine_id`, `state_dir`, `extensions`, `adapter_options` and, in the proposed `0.1.0rc3` package, `registered_target`. The published `0.1.0rc2` package does not accept `registered_target`. |
| `unknown adapter 'x'` | Not built in and not registered by a loaded extension. `atest list-adapters` shows what is available. |
| `failed to import extension module 'x'` | The module is not importable. Extensions are imported by module name; the current directory is searched first, so run `atest` from the directory containing the module or install it. |
| `cannot override built-in ...` | Extensions may add operations, assertions and adapters but not replace built-ins. |

## Target held (`PREREQUISITE_BLOCKED`)

A run that ends **tainted** (for example `COMMUNICATIONS_LOST`) puts the target on
hold: `targets/<target_id>.json` shows `"disposition": "RECOVERY_REQUIRED"` and later
runs return `PREREQUISITE_BLOCKED` with the reason in `messages`. This is
deliberate: the framework will not keep testing a target whose state is unknown.

- **Real targets:** recover the target by your established procedure, record the
  independent recovery verification and operator confirmation, then clear the taint
  through `atestframework.disposition.store.DispositionStore`
  (`record_recovery_verification`, `record_operator_confirmation`, `clear_taint`).
  Never edit or delete the disposition record to get past a hold.
- **Simulated targets:** the hold is part of the simulation. Use a fresh
  `--state-dir` (or another `target_id`) for a new simulated scenario.

`machine_id` groups workloads that share one physical machine; use the same
`machine_id` and `state_dir` for every target configuration that addresses the same
machine so holds and exclusive execution are shared.

## Run results

| Observation | Explanation |
| --- | --- |
| `PREREQUISITE_BLOCKED` with `environment mismatch: need 'workbench', adapter reports 'cli_without_workbench'` | The test's `environment` differs from the target's. Fix the test, or set `adapter_options.environment` for a simulated target. |
| Exit `1` with `functional: PASS` | Another dimension failed. `messages` contains "functional PASS does not mask ...". |
| `cleanup: CLEANUP_WITHHELD` | Cleanup was not attempted because the target could not be trusted; the target is tainted and held. |
| `memory_restored` fails in `cleanup_verify` | Free memory did not return to the stage-3 baseline: the software under test (or the test) leaked memory. |
| `evidence_completeness: PARTIAL` | Some evidence could not be retrieved, usually after an infrastructure failure. Check `evidence_index.json`. |
| `<manifest>: invalid suite manifest: ...` | The suite manifest has an unknown field, a wrong type, an empty `tests` list or an `expected` entry for a test not in the suite. Nothing was run. See [Run a suite](installation-and-suites.md#run-a-suite). |
| Suite reports `SUITE_INFRA_FAIL` with `not_executed` | Some listed tests did not run, usually because the target is held (see above). |
| Suite reports `SUITE_CONTRACT_MISMATCH` | The manifest's `expected` values disagree with the results; either the software or the expectation changed. |

## Managed emulator sessions

| Message | Explanation |
| --- | --- |
| `ATEST_MANAGED_SESSION_RECORD not set: run inside a managed session` | A target-contacting tool was started outside a managed session. Launch through `ManagedSession` (see [Application lifecycle and managed sessions](application-lifecycle-and-managed-sessions.md)). |
| Launch refused because the endpoint is occupied | Something else is listening on the session endpoint. The framework refuses rather than terminating a process it did not launch. Close that instance yourself. |
| `SessionTeardownError` | Termination of the process, its descendants or the endpoint release could not be verified. Treat the session as not cleanly finished. |
