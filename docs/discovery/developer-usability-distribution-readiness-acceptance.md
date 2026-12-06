# Acceptance evidence — developer usability and distribution readiness

> **Status:** Delivered for operator review (merge and release reserved)  
> **Objective:** `DEVELOPER_USABILITY_AND_DISTRIBUTION_READINESS` (ADR-0012)  
> **Branch:** `feature/developer-usability-distribution`; implementation commit
> `428648abd5655fe097f12a0caacec34977b71f84`, final correction commit
> `15216c5e97887edcc0f4ed07aac7ab7c09bb97a2`  
> **Purpose:** make the existing capabilities usable by ordinary Amiga developers
> from an installed package. Testing capabilities are not expanded.  
> **Not performed:** WinUAE launches, physical target contact, recovery attempts,
> ApolloOS catalogue expansion, ApolloExplorer product changes, release
> publication.

## Independent-consumer review

The review installed the package as a consumer would (non-editable, outside the
checkout) and worked only from the public CLI, the public Python API and the
documentation. Findings and dispositions:

| Finding | Effect on a consumer | Disposition |
| --- | --- | --- |
| `import atestframework.extensions` (or `atestframework.validate`) as the first import failed with a circular `ImportError`. | The documented extension-module pattern broke in a fresh interpreter. | **Fixed:** lazy loaders in `atestframework.model`; regression test imports each public module first in a fresh interpreter. |
| Missing or malformed tests, manifests and target configurations, unknown adapters and unimportable extensions produced Python tracebacks. | Ordinary mistakes looked like framework crashes. | **Fixed:** `atest: error: <explanation>` and exit status `1`. |
| argparse usage errors exited `2`, the assertion-failure code. | Automation could not distinguish a typo from a failing test. | **Fixed:** usage errors exit `1`. |
| No way to discover the installed version or the operations, assertions and evidence kinds a test may use. | Authors had to read the source. | **Fixed:** `atest --version`, `atest list-capabilities` (includes extension registrations). |
| `project.license` used the deprecated table form (setuptools warning, removal scheduled for 2027-02-18). | Future builds would fail. | **Fixed:** SPDX `license = "MIT"`, `setuptools>=77`; `License-Expression: MIT` in the metadata. |
| Version written in two places (`pyproject.toml`, `__version__`). | Risk of a wheel and `atest --version` disagreeing. | **Fixed:** dynamic version from `atestframework.__version__`. |
| The README quick start used an editable install inside the framework checkout; the consumer guide did not cover results, troubleshooting, capabilities or the post-preview interfaces. | No supported path for an independent developer. | **Fixed:** consumer documentation set (below). |
| The quick-start style test definitions omitted capabilities and environment rules that the validator enforces (found while verifying the new documentation). | Copy-and-paste examples would have been refused. | **Fixed** in the new documentation; documented test definitions are now regression-tested. |
| A suite manifest with an empty or misspelt `tests` list, or a suite whose target was held before any test ran, reported `SUITE_PASS` (also true of `0.1.0rc1`). | A suite could pass without running anything. | **Fixed** in the final correction pass (below). |
| The verification tools recursively deleted their `--workdir` (the ApolloExplorer check also at the start of each run), even when it was an existing user directory. | Pointing `--workdir` at a real directory would destroy it. | **Fixed** in the final correction pass. |
| The quick start told `0.1.0rc1` users to run `atest --version` and `atest list-capabilities`, which `0.1.0rc1` lacks. | First commands after installing the published preview failed. | **Fixed** in the final correction pass. |
| No `LICENSE` file; sdist contains only `src/`; release `0.1.0rc1` has no assets; Pillow note in the `0.1.0rc1` notes; `tools/` not packaged. | Release-level gaps. | **Recorded** in [next developer-preview requirements](../releases/next-developer-preview-requirements.md) (operator decisions). |

## Deliverables

| # | Deliverable | Evidence |
| --- | --- | --- |
| 1 | Consumer-perspective review | Table above. |
| 2 | Wheel and sdist built and verified | `tools/verify_installed_package.py`: filename, metadata (name, version, `Requires-Python`, `License-Expression`, README), console script, top-level contents, every source module in both distributions, wheel rebuilt from the sdist with an identical file set. |
| 3 | Clean non-editable install outside the checkout, Windows and Linux | Same tool: fresh virtual environment in a scratch directory outside the checkout, `pip install --no-index --no-deps <wheel>`, imported from the environment's `site-packages`, `direct_url.json` not editable, checkout absent from `sys.path`, `PYTHONPATH` removed. Reports: [Windows](fixtures/developer-usability-distribution/package-verification-windows.json), [Linux](fixtures/developer-usability-distribution/package-verification-linux.json). |
| 4 | Pass, assertion failure, infrastructure failure, suite, evidence inspection, extension registration through public interfaces | Copied [`examples/consumer`](../../examples/consumer/README.md) run with the installed `atest`: pass (exit 0); assertion failure (exit 2, FAIL, CLEAN); extension operation and assertion; application lifecycle (offline, exit 0); communications loss from a consumer-registered adapter (exit 1, NOT_EXECUTED / COMMUNICATIONS_LOST / CLEANUP_WITHHELD, tainted); re-run held (PREREQUISITE_BLOCKED, `RECOVERY_REQUIRED`); invalid input (exit 1, no traceback); suite (`SUITE_PASS`, 3 tests); `result.json` and every `evidence_index.json` payload inspected; `list-capabilities` shows the extension registrations; programmatic API run. |
| 5 | Installed-package smoke verification in Host CI | `.github/workflows/host-ci.yml` runs the verification in all four cells and uploads `package-verification-<os>-py<version>`. Host CI run `47619999224` on `428648a`: 4/4 success (pytest, verification and upload steps all successful). |
| 6 | README and consumer documentation | [`docs/user/`](../user/README.md): quick start, writing tests, results and evidence, installation/suites/extensions (target configuration), troubleshooting, capabilities and limitations. README quick start uses a non-editable install. |
| 7 | Application-lifecycle and managed-session interfaces | [`docs/user/application-lifecycle-and-managed-sessions.md`](../user/application-lifecycle-and-managed-sessions.md). |
| 8 | ApolloExplorer offline compatibility, with the version gate stubbed | [Report](fixtures/developer-usability-distribution/apolloexplorer-offline-compatibility.json), produced by [`tools/verify_apolloexplorer_offline_compat.py`](../../tools/verify_apolloexplorer_offline_compat.py). |
| 9 | Next developer-preview requirements | [`docs/releases/next-developer-preview-requirements.md`](../releases/next-developer-preview-requirements.md). |

## Verification results

| Check | Environment | Result |
| --- | --- | --- |
| Installed-package verification at `15216c5` | Windows 11, CPython 3.13.14 | `PACKAGE_VERIFICATION_PASS` (36/36) |
| Installed-package verification at `15216c5` (fresh clone) | Debian 13 on WSL2, CPython 3.13.5 | `PACKAGE_VERIFICATION_PASS` (36/36) |
| Installed-package verification | Host CI: windows-latest and ubuntu-latest × Python 3.11 and 3.15 | 4/4 success (run recorded in the Pull Request) |
| Full test suite | Windows, CPython 3.13.14 | 754 passed, 0 failed, 1 skipped (symlink creation needs privileges) (`test_git_identity_guards.py` deselected: on this workstation `bash` resolves to WSL, which cannot open Windows paths) |
| Full test suite (fresh clone) | Debian 13 on WSL2, CPython 3.13.5 | 758 passed, 0 failed, 4 skipped (platform-specific), including `test_git_identity_guards.py` |
| Documented examples | Both | Every test definition and suite manifest in `docs/user/` validates; the quick-start and lifecycle examples pass on the simulated target; the commands the quick start offers every installation source exist in `0.1.0rc1` (`tests/unit/test_user_docs_examples.py`). |
| Quick start against `0.1.0rc1` | Source export of the `v0.1.0rc1` tag, Windows | Steps 2 to 6 (target configuration, test, run, evidence, suite) succeed unchanged; `--version` and `list-capabilities` are rejected with exit `2`, invalid JSON gives a traceback, and an empty suite reports `SUITE_PASS`, as the quick start now states. |

## Final correction pass

| Correction | Behaviour now | Regression tests |
| --- | --- | --- |
| Suite manifest validation | Unknown fields, non-string `id`/`description`/`adapter`/`target_id`, a missing, non-list or empty `tests`, blank or non-string paths, a non-object `expected`, empty or unknown-key entries, `functional` outside `PASS`/`FAIL`/`NOT_EXECUTED`, and `expected` IDs that are not loaded tests are refused with `atest: error: <manifest>: invalid suite manifest: ...` and exit `1` before any test runs. A suite in which any listed test was not executed reports `SUITE_INFRA_FAIL` (exit `1`) and lists `not_executed`; an empty result set can never be `SUITE_PASS`. | `tests/unit/test_suite_manifest_validation.py` (15 invalid manifests, held target, shipped example manifests) |
| Scratch-directory ownership | [`tools/owned_scratch.py`](../../tools/owned_scratch.py), used by both verification tools: a requested `--workdir` must not exist (symlinks included) and its parent must; it is created exclusively and must not overlap the framework, ApolloExplorer or AmiGent checkouts, the dist directory or the report. Cleanup removes only a directory whose random ownership marker still matches. The package verifier now writes a `FAIL` report instead of losing it when a step aborts. | `tests/unit/test_verification_tool_safety.py` |
| ApolloExplorer verdict | `evaluate()` fails the run on: failures not attributable to the stubbed version gate, pytest errors or abnormal exit, no passing tests, a non-`SUITE_PASS` suite, missing or changed protected evidence, a changed working tree, or the framework not imported from the fresh environment. Exit `1` with each problem listed; otherwise `COMPATIBLE_WITH_VERSION_GATE_STUBBED` with a fixed disclosure. | Same file (verdict mutations of the recorded report) |
| `0.1.0rc1` quick start | Install checks that work with every source (`pip show`, `list-adapters`) are separated from development-only commands; a dedicated section lists what `0.1.0rc1` lacks. README, installation guide and troubleshooting guide agree. | `tests/unit/test_user_docs_examples.py` |

The wheels built on Windows and Linux have different SHA-256 values (archive
timestamps): builds are not byte-reproducible. A release must therefore verify the
exact files it attaches (requirement 6 of the next-preview list).

## ApolloExplorer offline compatibility

ApolloExplorer `d6b8583` (squash-merge of its PR #2) was checked against a wheel
built from `15216c5` (first checked at `428648a`, with the same outcome) and
installed into a fresh virtual environment. ApolloExplorer's own pinned environment
(`36c762a`) was not modified and still passes its 11 unit tests.

Verdict: **`COMPATIBLE_WITH_VERSION_GATE_STUBBED`**, no problems listed. The report
carries this disclosure: ApolloExplorer's adoption harness accepts only its pinned
framework commit, the check stubs that version gate, and the result is therefore
not a claim of unconditional compatibility.

| Check | Result |
| --- | --- |
| Offline unit tests, unmodified | 9 passed. 2 refused by ApolloExplorer's pinned-installation gate, which by design accepts only the non-editable VCS install of `36c762a`: `test_installed_framework_verification_checks_pinned_commit` and `test_harness_refuses_tainted_target_before_launching_emulator` (blocked at the gate, before the disposition check and before any launch). |
| Offline unit tests, only the pin gate stubbed | 10 passed, including the tainted-target refusal before any emulator launch. The one remaining failure is the pinned-commit identity test itself. |
| Simulated suite through ApolloExplorer's `consumer_extensions` | `SUITE_PASS` (2/2), scratch `--state-dir`. |
| Protected evidence (`atest/evidence/{adoption,review,raw}`, `atest/artifacts`) | 207 files byte-identical before and after (manifest SHA-256 `4c423284…`). |
| ApolloExplorer working tree | Unchanged (only the three long-standing untracked local paths). |

**Interpretation:** with only the version gate stubbed, ApolloExplorer's offline
consumer tests and simulated suite work with the new framework code. This is not
unconditional compatibility: as shipped, ApolloExplorer refuses this build at its
version gate, because its adoption harness is deliberately pinned to `36c762a`.
Adopting a later framework version requires a consumer-side pin update under a
separate objective.

## Preserved

- `v0.1.0rc1` (pre-release, `43efdd7`, no assets) is unmoved; the version string
  is unchanged at `0.1.0rc1`.
- Safety contracts: no unrestricted EXEC, `RAM:atest/` confinement, fail-closed
  validation, sealed lifecycle authorisation, 64-byte reclaim clamp, managed
  session teardown.
- Historical evidence, including ApolloExplorer's, and the authoritative
  `TAINTED` disposition of `disposable-amigaos-a4000`.

## Reproduce

```bash
python -m pip install build
python tools/verify_installed_package.py --report package-report.json
python tools/verify_apolloexplorer_offline_compat.py \
  --consumer <ApolloExplorer checkout> --amigent <AmiGent checkout> \
  --report apolloexplorer-offline-compatibility.json
```

Both tools create their own scratch directory (or a `--workdir` that does not exist
yet) and remove only that directory.
