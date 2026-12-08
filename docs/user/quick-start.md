# Quick start

Install ATestFramework into your own project, write a test, run it, and read the
result. Everything here uses the **simulated** adapter: no emulator, network target
or Amiga hardware is contacted.

Requires Python 3.11 or later on Windows or Linux.

## 1. Install the package (non-editable)

Create a virtual environment in **your** project directory, not in the framework
checkout:

```bash
python -m venv .venv
# Windows (PowerShell): .venv\Scripts\Activate.ps1
# Linux / macOS:        source .venv/bin/activate
python -m pip install -U pip
```

Then install the framework in one of these ways:

| Source | Command | Notes |
| --- | --- | --- |
| Published developer preview `0.1.0rc3`, release asset (recommended) | `python -m pip install atestframework-0.1.0rc3-py3-none-any.whl` | Download the wheel and `SHA256SUMS` from the [`v0.1.0rc3` release](https://github.com/AmanitaHouse/ATestFramework/releases/tag/v0.1.0rc3) and check the hash first; see the [`0.1.0rc3` release notes](../releases/0.1.0rc3-developer-preview.md#installation-after-publication). |
| Published developer preview `0.1.0rc3`, from the tag | `python -m pip install "atestframework @ git+https://github.com/AmanitaHouse/ATestFramework@v0.1.0rc3"` | Builds locally from the tagged source. |
| Earlier preview `0.1.0rc2` | `python -m pip install "atestframework @ git+https://github.com/AmanitaHouse/ATestFramework@v0.1.0rc2"` | Matches the [`0.1.0rc2` release notes](../releases/0.1.0rc2-developer-preview.md). Does not accept `registered_target`. |
| Earlier preview `0.1.0rc1` | `python -m pip install "atestframework @ git+https://github.com/AmanitaHouse/ATestFramework@v0.1.0rc1"` | Matches the [`0.1.0rc1` release notes](../releases/0.1.0rc1-developer-preview.md). Lacks several later features; see [If you installed `0.1.0rc1`](#if-you-installed-010rc1). |
| Unreleased development (pinned) | `python -m pip install "atestframework @ git+https://github.com/AmanitaHouse/ATestFramework@<commit-sha>"` | Pin a full commit SHA. Read `atest --version`; do not infer publication from the version string. |
| Locally built wheel | `python -m pip install path/to/atestframework-<version>-py3-none-any.whl` | Build the wheel in a framework checkout with `python -m pip install build` and `python -m build`. |

The package has no runtime dependencies. Check the installation; these commands
work with every source:

```bash
python -m pip show atestframework
atest list-adapters
```

`0.1.0rc2` and later (including pinned development commits) also provide:

```bash
atest --version
atest list-capabilities
```

`list-capabilities` prints the operations, assertions, evidence kinds, environments
and write scopes a test may use, including any registered by extensions.

### If you installed `0.1.0rc1`

Steps 2 to 6 below work unchanged with the published `0.1.0rc1`. The following
are only in `0.1.0rc2` and later:

- `atest --version` and `atest list-capabilities` do not exist; `0.1.0rc1` rejects
  them with a usage error (exit `2`). Use `python -m pip show atestframework` and
  `atest list-adapters`; [Writing tests](test-definition-reference.md) lists the
  capability names.
- Invalid test files end with a Python traceback (still exit `1`) instead of an
  `atest: error:` message, and usage errors exit `2` rather than `1`.
- Suite manifests are not validated: an empty or misspelt `tests` list can report
  `SUITE_PASS`. Check that the suite summary's `accounting.total` matches the
  number of tests you listed.
- The `disposable_lifecycle` adapter and the
  [application-lifecycle and managed-session interfaces](application-lifecycle-and-managed-sessions.md)
  are absent.

## 2. Configure a target

Keep target selection out of test definitions. Create `targets/simulated.json`:

```json
{
  "adapter": "simulated",
  "target_id": "my-sim"
}
```

`target_id` names the logical target. Disposition (for example a hold after a
communications loss) is recorded per `target_id`.

## 3. Write a test

Create `tests/echo_pass.json`:

```json
{
  "id": "my.echo_pass",
  "description": "Echo round-trip with RAM: scratch directory and verified cleanup",
  "environment": "cli_without_workbench",
  "required_capabilities": ["sim.echo", "sim.filesystem", "sim.baseline", "sim.cleanup"],
  "resources": {"min_free_bytes": 1024, "max_scratch_bytes": 4096},
  "safety": {"write_scope": "ram_volatile"},
  "prepare": [{"op": "mkdir", "path": "RAM:atest/my/"}],
  "execute": [{"op": "echo", "text": "hello-atest"}],
  "assertions": [{"kind": "output_equals", "value": "hello-atest"}],
  "evidence": [{"kind": "stdout"}, {"kind": "baseline"}],
  "cleanup": [{"op": "rmdir", "path": "RAM:atest/my/"}],
  "cleanup_verify": [
    {"kind": "path_absent", "path": "RAM:atest/my/"},
    {"kind": "memory_restored"}
  ]
}
```

`required_capabilities` must name every capability the test relies on: one per
operation (`echo` needs `sim.echo`, `mkdir`/`rmdir` need `sim.filesystem`),
`sim.baseline` always, and `sim.cleanup` for tests that change the target. If one is
missing, the error message lists it. The full field reference is in
[Writing tests](test-definition-reference.md).

## 4. Run it

```bash
atest run tests/echo_pass.json --target-config targets/simulated.json
```

- **stdout** receives the result as JSON.
- **stderr** receives `run_id=`, `adapter=`, `target_id=`, `machine_id=` and
  `evidence_dir=` lines.
- The **exit status** is `0` when every result dimension succeeded, `2` for an
  assertion failure on an otherwise clean run, and `1` for anything else
  (infrastructure failure, taint, cleanup problem, blocked target or invalid input).

Change the assertion to `"value": "something-else"` and run again: the exit status
becomes `2`, `functional` is `FAIL`, and the stage-6 detail explains the mismatch.

## 5. Inspect the evidence

Evidence is written under `.atestframework/host-state/runs/<run_id>/` in the
current directory (change it with `--state-dir`):

```text
result.json            durable copy of the result printed on stdout
evidence_index.json    one entry per evidence record, each durably_persisted
marker.json            run start/completion record
evidence/NN_<name>.json
```

[Results and evidence](results-and-evidence.md) explains every field.

## 6. Run a suite

Create `suite.manifest.json` next to `tests/`:

```json
{
  "id": "my.suite",
  "tests": ["tests/echo_pass.json"],
  "expected": {"my.echo_pass": {"functional": "PASS"}}
}
```

```bash
atest suite suite.manifest.json --target-config targets/simulated.json
```

The suite prints a JSON summary and ends stderr with a label (`SUITE_PASS`,
`SUITE_ASSERTION_FAIL`, `SUITE_INFRA_FAIL` or `SUITE_CONTRACT_MISMATCH`) that always
agrees with the exit status.

From `0.1.0rc2` the manifest is checked before any test runs: `tests`
must be a non-empty list of paths (relative to the manifest), and every key in
`expected` must be the `id` of a listed test. A suite in which any listed test did not
run, for example because the target is held, reports `SUITE_INFRA_FAIL`.

## Next steps

- A complete runnable consumer project, including a custom extension, an
  infrastructure-fault target and programmatic use, is in
  [`examples/consumer/`](../../examples/consumer/README.md) in the framework repository.
- [Writing tests](test-definition-reference.md),
  [Installation, suites and extensions](installation-and-suites.md),
  [Troubleshooting](troubleshooting.md),
  [Capabilities and limitations](capabilities-and-limitations.md).
- A registered disposable target, when you have your own emulator, OS files and
  AmiGent tree: [Independent disposable onboarding](independent-disposable-onboarding.md).
  The simulated steps above do not contact one.
