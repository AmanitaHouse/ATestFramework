# Installation, suite authoring and execution

Consumer guide for the reusable host framework. New users should start with the
[Quick start](quick-start.md); the [consumer documentation index](README.md) lists
the other guides.

## Install

Python 3.11+ required. Install into your own project's virtual environment, not in
editable mode:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Unix:    source .venv/bin/activate
python -m pip install -U pip
# the published 0.1.0rc2 release wheel, after checking it against SHA256SUMS:
python -m pip install atestframework-0.1.0rc2-py3-none-any.whl
# Proposed 0.1.0rc3 has no release asset yet (docs/releases/0.1.0rc3-developer-preview.md).
# or from a tag or commit:
# python -m pip install "atestframework @ git+https://github.com/AmanitaHouse/ATestFramework@<tag-or-commit>"
```

Release assets (wheel, sdist, `SHA256SUMS` and verification reports) are on the
[GitHub release page](https://github.com/AmanitaHouse/ATestFramework/releases);
the [`0.1.0rc2` release notes](../releases/0.1.0rc2-developer-preview.md#installation)
show how to check the hash. The package is not published on PyPI.

The [Quick start](quick-start.md#1-install-the-package-non-editable) compares the
installation sources. Editable installs (`python -m pip install -e ".[dev]"`) are
for developing the framework itself.

Verify:

```bash
python -m pip show atestframework
atest list-adapters
# includes simulated, isolated_observation, disposable_amigaos_observation,
# confined_echo_shell, plus any adapters registered by extensions
```

`0.1.0rc2` and later also list the `disposable_lifecycle` adapter and provide:

```bash
atest --version
atest list-capabilities
# operations, assertions, evidence kinds, environments and write scopes
```

The earlier `0.1.0rc1` rejects these two commands; the
[Quick start](quick-start.md#if-you-installed-010rc1) lists the other differences.

## Target configuration (separate from tests)

Do **not** put adapter credentials or adapter names inside test JSON.

| Field | Default | Meaning |
| --- | --- | --- |
| `adapter` | `simulated` | Adapter name (`atest list-adapters`). |
| `target_id` | `sim-target` | Logical target; results and holds are recorded against it. |
| `machine_id` | `target_id` | Physical or emulated machine; workloads sharing a machine share holds and exclusive execution. |
| `state_dir` | `.atestframework/host-state` under the current directory | Host state and evidence directory. |
| `extensions` | `[]` | Extension modules to import before the run. |
| `adapter_options` | `{}` | Adapter-specific settings (credentials by reference only, for example `amigent_src`). |
| `registered_target` | none | Machine id already registered in the per-user admission registry. Required for `disposable_lifecycle`. Not a host, port or path. |

Unknown fields are refused. Command-line `--adapter`, `--target-id` and
`--state-dir` override the file. They do not choose a different admission
registry. The registry is the one pinned by the per-user host admission
authority. A missing anchor, a foreign machine id, a held disposition and a
run without a managed-session record are refused before contact.
[Independent disposable onboarding](independent-disposable-onboarding.md)
describes that boundary. Port `16801` is only the legacy sentinel for
`disposable-amigaos-a4000`, which remains held. The published `0.1.0rc2` wheel
does not contain `registered_target`.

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

| Field | Required | Meaning |
| --- | --- | --- |
| `tests` | yes | Non-empty list of test definition paths, relative to the manifest. |
| `expected` | no | Map from test `id` to `{"functional": "PASS" \| "FAIL" \| "NOT_EXECUTED"}`. Every key must be the `id` of a listed test. |
| `id`, `description`, `adapter`, `target_id` | no | Strings; informational. |

Unknown fields, wrong types, an empty `tests` list and `expected` entries for tests
not in the suite are refused with `atest: error: <manifest>: invalid suite manifest:
...` (exit `1`) before any test runs. If any listed test does not run (for example
because the target is held), the suite reports `SUITE_INFRA_FAIL` and lists those
tests under `not_executed`. The earlier `0.1.0rc1` performs none of these checks.

## Trusted extensions (not a sandbox)

Python extension modules loaded via `--extension` or target-config `extensions`
are **trusted executable code** in the host process. They can register operations,
assertions and adapters, import arbitrary libraries, and access the filesystem
and network with the privileges of the runner. Treat extension modules like any
other code you choose to run — review them before loading. They are **not**
sandboxed, isolated or capability-restricted beyond the framework's own
operation/assertion safety gates (blocked physical EXEC names, mutating ops
require `ram_volatile`, built-ins cannot be overridden).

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

## Register additional adapters (no core factory edit)

```python
from atestframework.adapt import register_adapter
from atestframework.adapt.simulated import SimulatedAdapter

def _factory(options):
    return SimulatedAdapter(environment=str(options.get("environment", "cli_without_workbench")))

register_adapter("my_lab_sim", _factory)
```

Built-ins already registered: `simulated`, `isolated_observation`,
`disposable_amigaos_observation`, `confined_echo_shell` (locked Echo / confined
native-app Shell-route; no unrestricted EXEC).

### Confined Echo / app target-config (credentials by reference)

```json
{
  "adapter": "confined_echo_shell",
  "target_id": "apollo-v4-sa-phys-1",
  "machine_id": "apollo-v4-sa-phys-1",
  "state_dir": ".atestframework/host-state/apollo-v4-sa-phys-1",
  "adapter_options": {
    "host": "10.20.20.199",
    "port": 6801,
    "roster": "amiga-…",
    "key_path": "/path/to/amigent/key",
    "amigent_src": "/path/to/amigent/src",
    "objective_authorised": true,
    "require_tls": true
  }
}
```

- Prefer `key_path` or `key_env` — do not embed session keys in JSON.
- `objective_authorised` defaults to **false** (fail closed).
- Optional `app_binary_path` enables `observe_confined_shell_app` for a native
  micro-app via the same confined Shell-route (still no `amiga_exec`).
  When set, also require `workload_id`, `expected_binary_sha256`, and optionally
  `max_binary_bytes`. Native apps are **trusted target code**, not sandboxed.
- Non-fictional adapters measure free memory via AmiGent `sysinfo` and refuse
  unverified / fictional resource snapshots.
- Workloads on the same machine must share `machine_id` and preferably the same
  `state_dir` so disposition and exclusive execution ownership are shared.

## Portable observation and Echo

Path/recursion-only observation (portable across fixture and disposable-shaped
adapters):

```bash
atest run examples/tests/portable_observe_ram.json --adapter simulated
atest run examples/tests/portable_observe_ram.json --adapter disposable_amigaos_observation
```

Formal Echo oracle (same JSON on simulated with `adapter_options.environment=workbench`,
and on physical ApolloOS via `confined_echo_shell` target-config — ADR-0012):

```bash
python tools/demo_portable_real_targets.py
```

## Application-oriented suite

```bash
atest suite examples/suites/app_oriented/suite.manifest.json --adapter simulated
```

## Suite labels and exit codes (always agree)

| Label | Exit | Meaning |
| --- | --- | --- |
| `SUITE_PASS` | 0 | All functional PASS; infra COMPLETED; cleanup clean |
| `SUITE_ASSERTION_FAIL` | 2 | At least one functional FAIL with otherwise clean infra/cleanup |
| `SUITE_INFRA_FAIL` | 1 | Infrastructure / taint / cleanup / blocked |
| `SUITE_CONTRACT_MISMATCH` | 1 | Manifest `expected` functional values disagree with results |

The JSON summary includes `accounting`, `label`, and `exit_code` fields that match
the process exit status and stderr label.
