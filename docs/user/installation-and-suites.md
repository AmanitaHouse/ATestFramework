# Installation, suite authoring and execution

Concise consumer guide for the reusable host framework (Phase 3b).

## Install

Python 3.11+ required.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Unix:    source .venv/bin/activate
python -m pip install -U pip
python -m pip install "atestframework @ file:///absolute/path/to/ATestFramework"
# or editable while developing the framework itself:
# python -m pip install -e "/absolute/path/to/ATestFramework[dev]"
```

Verify:

```bash
atest list-adapters
# {"adapters": ["isolated_observation", "simulated"]}
```

## Target configuration (separate from tests)

Do **not** put adapter credentials or adapter names inside test JSON.

`targets/simulated.json`:

```json
{
  "adapter": "simulated",
  "target_id": "sim-portable",
  "extensions": []
}
```

`targets/isolated_observation.json`:

```json
{
  "adapter": "isolated_observation",
  "target_id": "iso-obs-target",
  "adapter_options": {
    "framework_target_id": "iso-obs-target",
    "machine_selector": "Box",
    "expected_roster_id": "id-box"
  }
}
```

## Author a test

Use the public JSON schema (`prepare` / `execute` / `assertions` / `cleanup`). Example:

```json
{
  "id": "my.echo",
  "description": "Echo round-trip",
  "environment": "cli_without_workbench",
  "required_capabilities": ["sim.echo", "sim.filesystem", "sim.baseline", "sim.cleanup"],
  "resources": {"min_free_bytes": 1024, "max_scratch_bytes": 4096},
  "safety": {"write_scope": "ram_volatile"},
  "prepare": [{"op": "mkdir", "path": "RAM:atest/my/"}],
  "execute": [{"op": "echo", "text": "ok"}],
  "assertions": [{"kind": "output_equals", "value": "ok"}],
  "evidence": [{"kind": "stdout"}, {"kind": "baseline"}],
  "cleanup": [{"op": "rmdir", "path": "RAM:atest/my/"}],
  "cleanup_verify": [
    {"kind": "path_absent", "path": "RAM:atest/my/"},
    {"kind": "memory_restored"}
  ]
}
```

## Run one test

```bash
atest run tests/echo.json --target-config targets/simulated.json
# backward compatible:
atest tests/echo.json --adapter simulated
```

## Run a suite

`suite.manifest.json`:

```json
{
  "id": "my.suite",
  "tests": ["tests/a.json", "tests/b.json"],
  "expected": {
    "my.a": {"functional": "PASS"},
    "my.b": {"functional": "FAIL"}
  }
}
```

```bash
atest suite suite.manifest.json --target-config targets/simulated.json
```

## Register custom operations / assertions

Create a module imported via `--extension` or target-config `extensions`:

```python
from atestframework.extensions import register_assertion, register_operation
from atestframework.extensions.registry import require_workspace_path

def _validate_tag(op, field):
    tag = op.args.get("tag")
    if not isinstance(tag, str) or not tag:
        raise ValueError(f"{field}: tag_echo requires tag string")

def _simulate(adapter, op, *, phase, max_scratch_bytes, cleanup_mode, outputs):
    text = f"TAG:{op.args['tag']}"
    adapter.last_output = text
    adapter.last_rc = 0
    outputs.append(text)

register_operation(
    "tag_echo",
    capability="consumer.tag_echo",
    mutating=False,
    write_scope="none",
    validate=_validate_tag,
    simulate=_simulate,
)

def _eval_startswith(spec, output, view, observation):
    prefix = str(spec.args.get("value", ""))
    if not output.startswith(prefix):
        return False, f"output_startswith: missing prefix {prefix!r}"
    return True, "ok"

register_assertion("output_startswith", evaluate=_eval_startswith)
```

Safety preserved: physical EXEC names refused; mutating ops require `ram_volatile`;
built-ins cannot be overridden; unknown kinds still fail closed until registered.

```bash
atest suite suite.manifest.json \
  --target-config targets/simulated.json \
  --extension consumer_extensions
```

## Portable observation (simulated + isolated)

The same definition `examples/tests/observe_directory_listing_ram_pass.json` runs against:

```bash
atest run observe_directory_listing_ram_pass.json --adapter simulated
atest run observe_directory_listing_ram_pass.json --adapter isolated_observation
```

`isolated_observation` is the verified offline FakeAmiga-style MCP observation path
(not physical ApolloOS). Physical ApolloOS catalogue work remains a separate
validation asset and is not required for suite authoring.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | All functional PASS; infrastructure COMPLETED; cleanup clean |
| 2 | At least one functional FAIL with otherwise clean infra/cleanup |
| 1 | Infrastructure / taint / cleanup / blocked / suite contract mismatch |
