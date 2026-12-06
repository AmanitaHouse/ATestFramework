# Writing tests (test-definition reference)

A test is one JSON object. Unknown fields are refused rather than ignored, so a typo
is reported instead of silently weakening a test. Run `atest list-capabilities` to
see the exact operations, assertions and evidence kinds available in your
installation, including those added by extensions.

## Top-level fields

| Field | Required | Meaning |
| --- | --- | --- |
| `id` | yes | Unique test identifier; suites refer to it in `expected`. |
| `description` | yes | Human-readable purpose. |
| `environment` | yes | `cli_without_workbench`, `workbench` or `installed_application`: the environment the test needs. Stage 1 blocks the run when the adapter reports a different one. The `simulated` adapter reports `cli_without_workbench` unless the target configuration sets `adapter_options.environment`. |
| `required_capabilities` | yes | Every capability the test relies on: the capability of each operation in `prepare`, `execute` and `cleanup` (see the table below), `sim.baseline` always, and `sim.cleanup` when `prepare` or `execute` mutates. Undeclared capabilities are refused, and the message lists them. |
| `resources` | no | `min_free_bytes` (free target memory required before starting) and `max_scratch_bytes` (upper bound on scratch the test may consume). |
| `safety` | no | `write_scope`: `none` (default) or `ram_volatile`. `allow_unclassified_writes` exists only to be refused. |
| `prepare` | no | Operations that set up the test environment (stage 4). |
| `execute` | normally | Operations under test (stage 5). |
| `assertions` | no | Checks evaluated after execution (stage 6). No assertions means the functional verdict is PASS when execution succeeds. |
| `evidence` | no | Evidence kinds to retain (stage 7). |
| `cleanup` | required for mutating tests | Operations that undo `prepare`/`execute` (stage 8). |
| `cleanup_verify` | required for mutating tests | Independent checks that cleanup succeeded. |

Operations are written as `{"op": "<name>", <arguments>...}`; assertions and
evidence as `{"kind": "<name>", <arguments>...}`.

## Safety rules enforced at load time

- Writes are confined to the `RAM:atest/` workspace. Paths outside it are refused.
- Any mutating operation (`mkdir`, `write`, `rmdir`, `consume_memory`,
  `observe_application_lifecycle`) requires `"write_scope": "ram_volatile"`.
- A test that mutates in `prepare` or `execute` must declare both `cleanup` and
  `cleanup_verify`.
- `exec`, `amiga_exec` and `physical_exec` are always refused. There is no
  unrestricted command execution.
- Observation tests (`observe_directory_listing`) must be read-only:
  `write_scope` `none`, `max_scratch_bytes` `0`, empty `prepare`/`cleanup`/
  `cleanup_verify`, exactly one execute operation, and only `observation_*`
  assertions with `directory_listing_observation` and `baseline` evidence.

## Built-in operations

| Operation | Capability | Arguments | Mutating | Notes |
| --- | --- | --- | --- | --- |
| `echo` | `sim.echo` | `text` (string), optional `rc` (int) | no | Records `text` as output and `rc` (default 0) as return code. |
| `noop` | `sim.echo` | none | no | Does nothing; useful in `execute` when only setup is tested. |
| `mkdir` | `sim.filesystem` | `path`, optional `bytes` | yes | Creates a directory under `RAM:atest/`. |
| `write` | `sim.filesystem` | `path`, `data` (string), optional `bytes` | yes | Writes a file under `RAM:atest/`. |
| `rmdir` | `sim.filesystem` | `path` | yes | Removes a directory tree under `RAM:atest/`. |
| `consume_memory` | `sim.filesystem` | `bytes` (int ≥ 0) | yes | Consumes scratch memory (resource tests). |
| `observe_directory_listing` | `obs.directory_listing` | `path` (`RAM:` or under `RAM:atest/`), `recursive: false` | no | Read-only directory observation; `execute` only. |
| `observe_application_lifecycle` | `lifecycle.application` | optional `scenario` (string) | yes | Generic application lifecycle; `execute` only. See [Application lifecycle and managed sessions](application-lifecycle-and-managed-sessions.md). |
| `observe_amiga_dos_command`, `observe_amiga_dos_regression`, `observe_apolloos_native_coverage` | `obs.amiga_dos_command` | fixed | no | Locked oracles used by specific real-target adapters; they admit only their documented fixed arguments. |
| `observe_confined_shell_app` | `obs.confined_shell_app` | none | no | Hash-bound native micro-app through `confined_echo_shell`. |

Extension operations declare their own capability; `atest list-capabilities` shows
it.

## Built-in assertions

| Assertion | Arguments | Passes when |
| --- | --- | --- |
| `output_equals` | `value` | The last output equals `value` exactly. |
| `output_contains` | `value` | The last output contains `value`. |
| `return_code_equals` | `value` (int) | The adapter recorded a return code equal to `value`. |
| `path_present` | `path` | The path exists on the target after execution. |
| `path_absent` | `path` | Neither the path nor anything beneath it exists. |
| `observation_entry_count_equals`, `observation_empty_directory_equals`, `observation_path_equals`, `observation_recursive_equals` | `value` | The corresponding field of the directory observation equals `value`. |
| `always_pass`, `always_fail` | none | Fixed outcomes, for exercising tooling. |

Assertions are evaluated in order; the first failure is reported in the stage-6
detail, for example `output_equals: got 'hello-atest' want 'something-else'`.

## Evidence kinds

`stdout`, `baseline`, `paths`, `directory_listing_observation`,
`application_lifecycle`. The runner always records its own stage evidence
(baseline, prepare, execute, assertions, cleanup); the requested kinds are
retrieved at stage 7 into `07_retrieved.json`. See
[Results and evidence](results-and-evidence.md).

## Cleanup verification

| Kind | Arguments | Checks |
| --- | --- | --- |
| `path_absent` | `path` | The path is gone after cleanup. |
| `memory_restored` | none | Free memory returned to the stage-3 baseline. |

## Patterns

**Expected-failure test.** Keep the assertion honest and record the expectation in
the suite manifest instead: `"expected": {"my.test": {"functional": "FAIL"}}`. The
suite then reports `SUITE_ASSERTION_FAIL` with exit status 2, or
`SUITE_CONTRACT_MISMATCH` if the result differs from the expectation.

**Read-only test.** Omit `prepare`/`cleanup`, leave `write_scope` at `none`, and use
non-mutating operations such as `echo` or `observe_directory_listing`.

**Custom operations and assertions.** Register them from a trusted extension module
and load it with `--extension <module>` or the target configuration's `extensions`
list. See [Installation, suites and extensions](installation-and-suites.md#trusted-extensions-not-a-sandbox).
