# ATestFramework (Amiga Test Framework)

**ATestFramework** is an AmanitaHouse project establishing a reproducible methodology and framework for functional, integration, compatibility, stability, and regression testing of Amiga-compatible operating systems and their applications.

> **Project status:** Phase 1 **Complete**. Phase 2 Stage 1 **Complete** (with limitations). Physical Stage 2 has completed Observed `amiga_baseline`, Observed non-recursive `amiga_list` on `RAM:`, and Observed defaults-only `amiga_screen_text` (sanitised close-outs under [`docs/discovery/`](docs/discovery/)); verified operational baseline is **not** claimed. Host-only Increments 1–4 are **accepted**; Phase 3 simulated, isolated, and physical-formal `observe_directory_listing` on `LifecycleRunner` are **accepted** (PR #21 / PR #23 / PR #25). First physical formal smoke **executed and closed out** (run `8dcc16da-…`; [`docs/discovery/phase3-physical-formal-observation-closeout.md`](docs/discovery/phase3-physical-formal-observation-closeout.md)) — first successful physical formal lifecycle test and Observed directory enumeration; **not** RAM: inventory correctness; **not** a verified operational baseline. Next assessed step: first substantive ApolloOS behavioural test ([`docs/discovery/phase3-first-apolloos-behavioural-test-assessment.md`](docs/discovery/phase3-first-apolloos-behavioural-test-assessment.md)). Area C is **parked** and general physical EXEC remains blocked.

## Overview

ATestFramework is designed to:

- Target **ApolloOS** running on physical hardware as its initial development and validation platform, and subsequently support **AmigaOS** and potentially other Amiga-compatible environments.
- Remain independent of **AmiGent**, consuming AmiGent and its Model Context Protocol (MCP) capabilities initially without coupling the framework's longer-term architecture to MCP or to AmiGent's implementation.
- Support **human-operated**, **model-assisted**, and **model-independent automated** testing, alongside **exploratory testing** as a supplementary capability.
- Keep test specifications independent of individual AI models and test harnesses.
- Protect the target system by confining target-side test writes to `RAM:`, respecting target memory reserves, persisting evidence progressively on the host, executing tests sequentially per target with structured queue suspension and resumption, verifying capabilities through a four-stage discovery progression, and cleanly separating operating system failures from infrastructure and communications failures.

## Host runner (simulated foundation)

Initial stack: Python 3.11+, stdlib-first core, `pyproject.toml`, JSON definitions, format-independent model, pytest, GitHub Actions, replaceable adapters ([`ADR-0010`](docs/adr/0010-initial-implementation-technology-stack.md)).

```bash
python -m pip install -e ".[dev]"
python -m pytest
python -m atestframework.cli examples/tests/echo_pass.json
python -m atestframework.cli examples/tests/observe_directory_listing_pass.json
python -m atestframework.cli examples/tests/observe_directory_listing_ram_pass.json
# evidence defaults to .atestframework/host-state/runs/<run_id>/
```

This exercises the **simulated** adapter only. It does not contact physical targets or AmiGent. Observation examples assert on public directory-listing summaries (fictional fixture counts; no entry names). `observe_directory_listing_ram_pass.json` uses exact `path=RAM:` and is also the dual-run contract for the isolated AmiGent observation adapter (offline MCP fixtures / Increment 4 FakeAmiga rehearsal). Provisional CLI exits: `0` entirely successful; `2` assertion FAIL with clean infra/cleanup; `1` infrastructure, taint, cleanup failure, or blocked.

Deferred host-hardening items that must be reconsidered before physical execution are listed in [`docs/discovery/deferred-host-hardening.md`](docs/discovery/deferred-host-hardening.md).

## Documentation Structure

Each document has a distinct role to minimise duplication across the repository:

| Document | Purpose |
| --- | --- |
| [`docs/CHARTER.md`](docs/CHARTER.md) | Project mission, objectives, scope boundaries, operating modes, target platform strategy, and open governance questions. |
| [`docs/DESIGN-PRINCIPLES.md`](docs/DESIGN-PRINCIPLES.md) | Authoritative catalogue of the established design principles, their status (`Agreed` or `Proposed`), rationale, and implications. |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Technology-agnostic conceptual architecture, logical boundaries, testing mechanisms, common test lifecycle, queue orchestration, fault handling, and safety model. |
| [`docs/CAPABILITY-DISCOVERY.md`](docs/CAPABILITY-DISCOVERY.md) | Agreed Phase 2 capability discovery methodology: independent capability classifications, environment-specific verification, four-stage progression, and conceptual capability inventory. |
| [`docs/TERMINOLOGY.md`](docs/TERMINOLOGY.md) | Shared vocabulary and precise distinctions (including target environments, execution modes, orchestration, capability discovery, and status classifications). |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Phased design, discovery, prototyping, and expansion roadmap, including deferred capabilities. |
| [`docs/adr/README.md`](docs/adr/README.md) | Architectural Decision Record (ADR) convention, template, and index of decisions. |

## Documentation Conventions

- **Language:** Documentation uses Australian English throughout.
- **Epistemic clarity:** Documents explicitly distinguish between **agreed requirements**, **proposals**, **assumptions**, and **unresolved design matters** (defined in [`docs/TERMINOLOGY.md`](docs/TERMINOLOGY.md)).
- **No speculative commitments:** Undocumented ApolloOS or AmiGent capabilities are not assumed. Initial host technologies are ratified in ADR-0010; physical Observed claims and live adapters remain separately authorised.
