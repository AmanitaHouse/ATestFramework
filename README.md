# ATestFramework (Amiga Test Framework)

**ATestFramework** is an AmanitaHouse project establishing a reproducible methodology and
framework for functional, integration, compatibility, stability, and regression testing of
**Amiga-compatible operating systems and their applications**.

> **Project status:** The published developer preview is **`0.1.0rc2`** (GitHub
> pre-release; not on PyPI) — [release notes](docs/releases/0.1.0rc2-developer-preview.md).
> The earlier preview [`0.1.0rc1`](docs/releases/0.1.0rc1-developer-preview.md) remains
> available from its tag. **`0.1.0rc3` is proposed and is not published**
> ([preparation notes](docs/releases/0.1.0rc3-developer-preview.md)). This tree reports
> `0.1.0rc3` so a local build is not mistaken for `0.1.0rc2`; that version string is
> not a release. Host simulated lifecycle runner accepted
> ([`ADR-0010`](docs/adr/0010-initial-implementation-technology-stack.md)). Physical Stage 2
> discovery and Phase 3 formal observation / behavioural paths have produced a substantial
> **ApolloOS validation baseline** (138-case native catalogue accounting; defects retained).
> **Further ApolloOS catalogue expansion is suspended** while development reorients to
> **reusable framework services** for Amiga-compatible targets. See
> [`docs/discovery/phase3-framework-reusability-assessment.md`](docs/discovery/phase3-framework-reusability-assessment.md)
> and [`docs/ROADMAP.md`](docs/ROADMAP.md).

## Overview

ATestFramework is designed to:

- Target **ApolloOS** on physical hardware as the **initial validation** platform, then
  support **AmigaOS** and potentially other Amiga-compatible environments.
- Remain independent of **AmiGent**, consuming AmiGent/MCP initially without coupling the
  core lifecycle to AmiGent internals ([`ADR-0001`](docs/adr/0001-amigent-independence-and-mcp-abstraction.md)).
- Support **human-operated**, **model-assisted**, and **model-independent automated**
  testing, with exploratory testing as a supplementary mode.
- Keep **test specifications** independent of AI models and runner harnesses (JSON on disk;
  format-independent internal model).
- Protect targets by confining writes to `RAM:`, respecting memory reserves, persisting
  evidence on the host, executing sequentially per target, and separating OS failures from
  infrastructure/communications failures.

## What exists today (honest inventory)

| Layer | Status |
| --- | --- |
| Charter, design principles, architecture, ADRs | Foundational docs complete |
| Host lifecycle runner + simulated adapter | Usable for model-independent automated tests |
| Sequential queue + three-dimensional results | Usable via public Python APIs |
| AmiGent / physical Shell-route adapters | Operational for authorised ApolloOS work; not a portable product CLI |
| ApolloOS native behavioural catalogue | **138 cases** accepted as validation baseline; expansion **suspended** |
| Known ApolloOS defects (retained) | NewShell reclaim; ScrollRaster ink destruction |
| AmigaOS target profile | Disposable observation adapter + portable defs demonstrated |
| Multi-adapter CLI + suite runner | `atest run` / `atest suite` / `atest list-adapters` / `atest list-capabilities` / `atest --version` |
| Adapter registration | `register_adapter` (extensions need not edit the factory) |
| Extension registration | `register_operation` / `register_assertion` (trusted code; safety-preserving) |
| Application lifecycle contract | `observe_application_lifecycle` + sealed authorisation ([`ADR-0013`](docs/adr/0013-application-lifecycle-acceptance-contract.md)); offline and disposable WinUAE |
| Managed emulator sessions | `atestframework.session.ManagedSession`: verified teardown on every exit path |
| Out-of-tree consumer | Installed wheel verified on Windows and Linux outside the checkout (`tools/verify_installed_package.py`, Host CI) |
| Real-target portability | Registered disposable targets under ADR-0014; physical confined Echo contact stays refused; key references only |

## Quick start for consumers (simulated — no target contacted)

Requires Python 3.11+ on Windows or Linux. Install into **your own** project's
virtual environment:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux: source .venv/bin/activate
python -m pip install "atestframework @ git+https://github.com/AmanitaHouse/ATestFramework@v0.1.0rc2"
atest --version
atest list-capabilities
atest run tests/my_test.json --target-config targets/simulated.json
```

The [`v0.1.0rc2` release](https://github.com/AmanitaHouse/ATestFramework/releases/tag/v0.1.0rc2)
is the published preview. It provides the wheel and sdist with `SHA256SUMS` and
verification reports; the
[release notes](docs/releases/0.1.0rc2-developer-preview.md#installation) show how
to check and install them. A proposed `0.1.0rc3` preview is in preparation and
has no tag and no release assets
([notes](docs/releases/0.1.0rc3-developer-preview.md)). `atest --version` and
`atest list-capabilities` do not exist in the earlier `0.1.0rc1`; the quick start
lists the [other differences](docs/user/quick-start.md#if-you-installed-010rc1).

The [Quick start](docs/user/quick-start.md) walks through writing the target
configuration and the first test. The [consumer documentation](docs/user/README.md)
covers test authoring, results and evidence, suites and extensions, the
application-lifecycle and managed-session interfaces, capabilities and limitations,
and troubleshooting. A complete runnable consumer project is in
[`examples/consumer/`](examples/consumer/README.md).

CLI exit status: `0` entirely successful (all dimensions); `2` assertion FAIL with
clean infrastructure and cleanup; `1` infrastructure, taint, cleanup failure,
uncertainty, a held target, or invalid input. Functional PASS does not mask other
dimension failures. Evidence defaults to `.atestframework/host-state/runs/<run_id>/`.

## Developing the framework

```bash
python -m pip install -e ".[dev]"
python -m pytest
atest run examples/tests/echo_pass.json --adapter simulated
atest suite examples/suites/reusable_smoke/suite.manifest.json --adapter simulated
atest run examples/tests/observe_directory_listing_ram_pass.json --adapter isolated_observation
python -m pip install build
python tools/verify_installed_package.py   # build, install non-editably, run examples/consumer
```

### Out-of-tree installed-package demo

```bash
python tools/bootstrap_out_of_tree_consumer.py
```

Creates a sibling `atest-consumer-demo` project, installs this package into a venv (no
source-tree `PYTHONPATH`), runs a custom-extension suite on `simulated`, and reuses the
same portable observation definition on `isolated_observation`.

Close-outs:
[`docs/discovery/phase3-framework-reusability-closeout.md`](docs/discovery/phase3-framework-reusability-closeout.md),
[`docs/discovery/phase3-real-target-portability-closeout.md`](docs/discovery/phase3-real-target-portability-closeout.md).

```bash
atest suite examples/suites/app_oriented/suite.manifest.json --adapter simulated
python tools/demo_portable_real_targets.py
```

## ApolloOS validation assets (preserved)

| Asset | Notes |
| --- | --- |
| [`docs/discovery/phase3-apolloos-full-catalogue-accounting.md`](docs/discovery/phase3-apolloos-full-catalogue-accounting.md) | 138-case PASS / known FAIL / INCONCLUSIVE / NOT_RUN accounting |
| [`docs/discovery/phase3-apolloos-newshell-reclaim-defect.md`](docs/discovery/phase3-apolloos-newshell-reclaim-defect.md) | Known failing NewShell reclaim defect |
| [`docs/discovery/phase3-apolloos-scrollraster-defect.md`](docs/discovery/phase3-apolloos-scrollraster-defect.md) | Known failing ScrollRaster defect |
| `native/apolloos-coverage/` | Target-side harness used by the catalogue campaign |

These remain evidence of physical methodology; they are not the default path for new
framework consumers.

## Documentation structure

| Document | Purpose |
| --- | --- |
| [`docs/CHARTER.md`](docs/CHARTER.md) | Mission, objectives, scope, operating modes |
| [`docs/DESIGN-PRINCIPLES.md`](docs/DESIGN-PRINCIPLES.md) | Agreed principles `DP-01`–`DP-15` |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Conceptual architecture and 9-stage lifecycle |
| [`docs/CAPABILITY-DISCOVERY.md`](docs/CAPABILITY-DISCOVERY.md) | Staged capability discovery methodology |
| [`docs/TERMINOLOGY.md`](docs/TERMINOLOGY.md) | Shared vocabulary |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Phased roadmap (current priorities) |
| [`docs/user/README.md`](docs/user/README.md) | Consumer documentation (installation, authoring, results, troubleshooting) |
| [`docs/adr/README.md`](docs/adr/README.md) | Architectural Decision Records |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) / [`AGENTS.md`](AGENTS.md) | Contribution and AI-agent governance |

## Licence

MIT — see [`LICENSE`](LICENSE). Copyright (c) 2026 AmanitaHouse.

## Documentation conventions

- **Language:** Australian English.
- **Epistemic clarity:** Distinguish agreed requirements, proposals, assumptions, and
  independently verified observations ([`docs/TERMINOLOGY.md`](docs/TERMINOLOGY.md)).
- **No speculative commitments:** Undocumented ApolloOS or AmiGent capabilities are not
  assumed. Physical work remains operator-authorised under [`ADR-0012`](docs/adr/0012-objective-level-operator-authorisation.md).
