# Supported capabilities and limitations

This page describes what an installed ATestFramework package can do for a
consumer today, and what it deliberately does not do. `atest list-capabilities`
prints the exact operations, assertions, evidence kinds, environments and write
scopes of your installation.

## Host platforms

| Item | Support |
| --- | --- |
| Python | 3.11 or later. Host CI covers 3.11 and 3.15; the installed-package verification also ran on 3.13. |
| Operating systems | Windows and Linux hosts are tested in Host CI and by the installed-package verification. Managed emulator sessions require Windows or Linux. |
| Runtime dependencies | None. The package uses only the standard library. |
| Distribution | GitHub release assets (wheel, sdist, `SHA256SUMS`, verification reports), a git tag or commit, or a locally built wheel. Not published on PyPI. |
| Licence | MIT, Copyright (c) 2026 AmanitaHouse; `LICENSE` is included in the wheel and the sdist. |

## Adapters

| Adapter | Contacts | Needs | Use |
| --- | --- | --- | --- |
| `simulated` | nothing | nothing | Authoring and CI. Deterministic simulated Amiga with `RAM:`, memory accounting and fault injection (`SimulatedAdapter.inject`). Supports the generic application lifecycle with a fictional authorisation. |
| `isolated_observation` | nothing (in-process MCP fixture) | nothing | Read-only directory observation through the AmiGent-style protocol path. |
| `disposable_amigaos_observation` | nothing (in-process MCP fixture) | nothing | Same observation path with an AmigaOS-shaped `RAM:` listing; portable observation tests. |
| `confined_echo_shell` | nothing, for genuine non-loopback contact | AmiGent source tree and a key reference when a future contract allows contact | Genuine non-loopback confined Echo contact is unconditionally refused in this package. Offline simulated execution is a separate seal and is not live contact. |
| `disposable_lifecycle` | a registered loopback WinUAE endpoint, only inside a `ManagedSession` that owns it | AmiGent source tree, `registered_target`, the per-user admission anchor, authoritative disposition `CLEAN`, a live managed session | Application-lifecycle observation on an independently registered disposable target. See [Independent disposable onboarding](independent-disposable-onboarding.md). |

Further adapters can be added from extension modules with `register_adapter`
without changing the framework.

## Capabilities

- **Nine-stage lifecycle** for every test: capability and prerequisite checks,
  resource and safety checks, baseline, prepare, execute, assertions, evidence,
  cleanup with independent verification, durable result.
- **Separate result dimensions** (functional, infrastructure, cleanup, evidence,
  taint) with a non-masking exit status. See [Results and evidence](results-and-evidence.md).
- **Target disposition**: tainted targets are held until recovery is verified and
  confirmed; sequential, exclusive execution per target and per machine.
- **Suites** with expected outcomes and consistent labels and exit status.
- **Extensions**: custom operations, assertions and adapters from trusted Python
  modules, loaded with `--extension` or the target configuration.
- **Application lifecycle** contract (startup, readiness, execution, shutdown,
  reclamation) and **managed emulator sessions** with verified teardown. See
  [Application lifecycle and managed sessions](application-lifecycle-and-managed-sessions.md).
- **Programmatic API**: `LifecycleRunner`, `DispositionStore`, `create_adapter`,
  `load_test_file`, `SequentialQueue` and the result types, as used in
  [`examples/consumer/run_programmatically.py`](../../examples/consumer/run_programmatically.py).

## Deliberate restrictions

- No unrestricted command execution: `exec`, `amiga_exec` and `physical_exec` are
  always refused. Real-target adapters run only locked oracles or hash-bound,
  authorised workloads.
- No genuine non-loopback confined Echo contact. Membership of an operation name
  in the physical permit list does not enable it. Offline simulated Echo
  execution is not live compatibility.
- Target writes are confined to the `RAM:atest/` workspace and require
  `write_scope: ram_volatile`, cleanup and cleanup verification.
- Physical targets are contacted only with an explicit authorisation flag and
  credential references, never inline secrets.
- Reclaim tolerance for application-lifecycle memory checks is capped at
  64 bytes; unexplained memory loss is reported, not hidden.
- Extension modules and native applications are **trusted code**. Registration is
  a trust boundary, not a sandbox.

## Current limitations

- **No CLI for clearing a held target.** Clearing taint uses the
  `DispositionStore` API after verified recovery and operator confirmation.
- **Directory observation is non-recursive** (`recursive: false` only).
- **Real-target adapters depend on AmiGent**, which is not bundled. Physical
  ApolloOS work is governed by operator authorisation
  ([ADR-0012](../adr/0012-objective-level-operator-authorisation.md)).
- **Repository tools are not packaged.** Scripts under `tools/` (for example
  `tools/disposable_winuae_session.py`) are available from a framework checkout
  only; the wheel contains the `atestframework` package and the `atest` command.
- **The sdist contains only the package source**, the README, `LICENSE` and the
  build configuration; tests, examples and documentation are in the repository.
- **Builds are not byte-reproducible.** Check release files against the published
  `SHA256SUMS` rather than against a local build.
- **ApolloOS catalogue expansion is suspended.** The 138-case validation baseline
  and its known defects are preserved as evidence, not as a consumer feature.
- **AmigaOS 3.1 disposable Echo uses the resident Shell command.** Clean `SYS:C`
  has no disk-resident `Echo`. The production disposable lifecycle command is
  `Echo ATEST_ORACLE_OK`, with the same semantic oracle as `C:Echo ATEST_ORACLE_OK`
  (normalised stdout `ATEST_ORACLE_OK`, return code 0). The framework does not
  install a substitute `C:Echo`. Omitting the lifecycle command still means
  `C:Echo` and is not rewritten. Offline controlled-transport evidence is
  simulated. One authorised disposable live validation,
  `COMMON_ECHO_DISPOSABLE_LIVE_VALIDATION`, ran on a fresh AmigaOS 3.1 target
  and was rejected at qualification before Echo
  ([`common-echo-disposable-live-validation.md`](../discovery/common-echo-disposable-live-validation.md)).
  Genuine non-loopback Echo contact remains refused. The 64-byte reclaim
  tolerance is unchanged.

### Version identity

The package version is defined once, in `atestframework.__version__`, and the wheel
metadata is derived from it. This tree's development identity is `0.1.0rc4.dev0`.
It is not a release and has no tag. The published developer preview remains `0.1.0rc3`
([release notes](../releases/0.1.0rc3-developer-preview.md),
[GitHub pre-release](https://github.com/AmanitaHouse/ATestFramework/releases/tag/v0.1.0rc3)).
Earlier previews `0.1.0rc2` and `0.1.0rc1` remain available from their tags.
Historical live runs that reported `0.1.0rc3.dev0` used development wheels; they
did not execute the published `0.1.0rc3` release wheel. Pin a commit when
installing unreleased development.
