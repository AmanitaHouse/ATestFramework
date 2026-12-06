# Next developer preview — remaining requirements

> **Status:** Ratified and addressed by
> [`0.1.0rc2`](0.1.0rc2-developer-preview.md): version `0.1.0rc2`, MIT licence
> (Copyright (c) 2026 AmanitaHouse), GitHub Releases with wheel, sdist,
> `SHA256SUMS` and verification reports; PyPI deferred. See the
> [release acceptance record](0.1.0rc2-release-acceptance.md). The text below is
> retained as written before ratification.  
> **Prepared under:** `DEVELOPER_USABILITY_AND_DISTRIBUTION_READINESS`
> ([acceptance](../discovery/developer-usability-distribution-readiness-acceptance.md))  
> **Published preview:** [`0.1.0rc1`](0.1.0rc1-developer-preview.md) (tag
> `v0.1.0rc1` → `43efdd7`, pre-release, no attached assets; installs from the git
> tag). It is not changed by this document.

## What is already in place

- **Single-sourced version.** `pyproject.toml` reads the version dynamically from
  `atestframework.__version__`; the wheel and sdist metadata and `atest --version`
  agree, and the installed-package verification checks this (`version_identity`).
- **Standards-compliant metadata.** SPDX licence expression (`License-Expression:
  MIT`, Metadata 2.4) with `setuptools>=77`; the build is free of deprecation
  warnings.
- **Reproducible distribution verification.** `tools/verify_installed_package.py`
  builds (or takes `--dist-dir`) the wheel and sdist, checks their contents and
  metadata, rebuilds the wheel from the sdist, installs the wheel non-editably and
  offline into a fresh virtual environment outside the checkout, and runs the
  consumer example. It runs in every Host CI matrix cell (Windows and Linux;
  Python 3.11 and 3.15) and uploads a JSON report.
- **Consumer documentation** in [`docs/user/`](../user/README.md) and a runnable
  [`examples/consumer/`](../../examples/consumer/README.md) project.

## Required before the next preview

| # | Item | Why | Owner |
| --- | --- | --- | --- |
| 1 | **Choose the next version identity** (for example `0.1.0rc2`, or `0.2.0rc1` given the new public interfaces) and set `__version__` in the release commit. | `main` still reports `0.1.0rc1`, so locally built wheels carry the published preview's name with different contents. | *Operator decision* |
| 2 | **Add the licence text.** The metadata declares MIT, but neither the repository nor the distributions contain a `LICENSE` file or copyright line. Add `LICENSE` with the copyright holder and declare it via `license-files`. | MIT requires the notice to accompany copies. | *Operator decision* (holder and year) |
| 3 | **Decide the distribution channel and assets.** Recommended: attach the wheel, the sdist, a `SHA256SUMS` file and the Windows and Linux verification reports to the GitHub pre-release. PyPI publication is a separate decision. | `0.1.0rc1` has no assets, so consumers must build from git. | *Operator decision* |
| 4 | **Release notes** for the new version, including the compatibility notes below and the [capabilities and limitations](../user/capabilities-and-limitations.md). | Consumers need to know what changed since `0.1.0rc1`. | Release objective |
| 5 | **Correct the Pillow note.** The `0.1.0rc1` notes suggest installing Pillow for "AmiGent screen-text helpers", but the package never imports Pillow; one adapter only handles a Pillow image if AmiGent returns one. State that it is an AmiGent-side optional dependency, or declare an extra if a framework feature ever needs it. | Avoids installing an unnecessary dependency. | Release objective |
| 6 | **Verify the exact release artefacts.** Build once from the tagged commit, then run `python tools/verify_installed_package.py --dist-dir <dir>` on Windows and Linux against those same files, and record the SHA-256 values. | Guarantees that the attached files are the verified ones. | Release objective |
| 7 | **Annotated tag** `v<version>` as AmanitaHouse via `tools/tag-annotated.sh`, on the squash-merged `main` commit, with green post-merge Host CI. | Repository governance ([`AGENTS.md`](../../AGENTS.md), Section 3). | Release objective, operator-authorised |

## Recommended (not blocking)

- **sdist scope.** The sdist contains only `src/`, `README.md` and the build
  configuration. Including `tests/`, `examples/` and `LICENSE` (via
  `MANIFEST.in`) would let downstream packagers run the test suite from the sdist.
- **Project URLs.** Add `[project.urls]` (source, documentation, issues) so
  `pip show` and package indexes link back to the repository.
- **Repository tools.** `tools/disposable_winuae_session.py` and the bootstrap
  scripts are not in the wheel. If consumers need the WinUAE session wrapper
  without a checkout, expose it as a console script in a later objective; the
  documented API already allows consumers to build their own.

## Compatibility notes since `0.1.0rc1`

- **New public interfaces:** `atestframework.lifecycle` (generic application
  lifecycle, [ADR-0013](../adr/0013-application-lifecycle-acceptance-contract.md)),
  `atestframework.session` (managed sessions), the `disposable_lifecycle` adapter,
  `atest --version` and `atest list-capabilities`.
- **CLI behaviour change:** command-line usage errors now exit `1` instead of
  argparse's `2`, so exit status `2` always means an assertion failure. Invalid
  input (missing or malformed files, invalid definitions, unknown adapters,
  unimportable extensions) is reported as `atest: error: ...` with exit status `1`
  instead of a Python traceback.
- **Suite behaviour change:** suite manifests are validated before any test runs
  (unknown fields, wrong types, an empty `tests` list and `expected` entries for
  tests not in the suite are refused with exit `1`). A suite in which any listed
  test did not run reports `SUITE_INFRA_FAIL`; `0.1.0rc1` could report
  `SUITE_PASS` for an empty or entirely blocked suite.
- **Import robustness:** `atestframework.extensions` and
  `atestframework.validate` can now be imported first (previously a circular
  import failed). `from atestframework.model import load_test_file` continues to
  work.

## Acceptance evidence to carry forward

- Host CI on the release commit, including the installed-package verification.
- Installed-package verification reports for the attached artefacts (item 6).
- ApolloExplorer offline compatibility against the release wheel (no live
  execution), with the stubbed version gate disclosed; it is not a claim of
  unconditional compatibility while ApolloExplorer pins an earlier commit.
- Unchanged: the 138-case ApolloOS catalogue accounting, the retained ApolloOS
  defects, the ApolloExplorer 209,728-byte reclaim finding, and the authoritative
  `TAINTED` disposition of `disposable-amigaos-a4000`. A release does not require,
  and does not authorise, live execution or target recovery.
