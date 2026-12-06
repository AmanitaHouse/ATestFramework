# Example consumer project

A self-contained project that uses an **installed** `atestframework` package.
Copy this directory anywhere outside the framework checkout, install the
package into a virtual environment, and run the commands below from inside the
copied directory. Everything runs against the **simulated** target; no emulator
or Amiga hardware is needed.

| File | Purpose |
| --- | --- |
| `tests/echo_pass.json` | Passing test with RAM: scratch directory, cleanup and memory checks |
| `tests/echo_assertion_fail.json` | Deliberate assertion failure (exit code `2`) |
| `tests/tag_echo.json` | Uses an operation and assertion registered by `consumer_extensions.py` |
| `tests/app_lifecycle.json` | Offline application lifecycle (startup → orderly shutdown → reclaim) |
| `suite.manifest.json` | Suite of the passing tests with expected outcomes |
| `targets/simulated.json` | Target configuration: simulated adapter plus the consumer extensions |
| `targets/comms_fault.json` | Consumer-registered adapter that loses communications (exit code `1`) |
| `consumer_extensions.py` | Registers `tag_echo`, `output_startswith` and the `consumer_comms_fault` adapter |
| `run_programmatically.py` | Runs tests through the public Python API |

```bash
atest --version
atest list-capabilities --target-config targets/simulated.json

atest run tests/echo_pass.json --target-config targets/simulated.json            # exit 0
atest run tests/echo_assertion_fail.json --target-config targets/simulated.json  # exit 2
atest run tests/echo_pass.json --target-config targets/comms_fault.json          # exit 1
atest suite suite.manifest.json --target-config targets/simulated.json           # exit 0

python run_programmatically.py
```

The communications fault taints `consumer-comms-fault`; running it again is refused
with `PREREQUISITE_BLOCKED` because the target is held as `RECOVERY_REQUIRED`.
Delete `.atestframework/` in this copied directory to start the simulation afresh.

Evidence is written under `.atestframework/host-state/` in this directory.
See the framework's [quick start](../../docs/user/quick-start.md) and
[results and evidence](../../docs/user/results-and-evidence.md) guides.
