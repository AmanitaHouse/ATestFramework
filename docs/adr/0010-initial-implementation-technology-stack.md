# ADR-0010: Initial Implementation Technology Stack

- **Status:** Accepted
- **Decision Basis:** Agreed Requirement
- **Date:** 2026-12-04

## Context

Host-only Increment 1 delivered a simulated nine-stage runner on a provisional Python stack ([`host-only-implementation-increment.md`](../discovery/host-only-implementation-increment.md)). That increment is accepted and merged. Phase 3 required an ADR to ratify or replace the provisional choices before treating them as the project's initial implementation stack.

The framework must remain independent of AmiGent, MCP and AI provider SDKs in its core ([`ADR-0001`](0001-amigent-independence-and-mcp-abstraction.md)), keep test definitions format-independent at the model layer, and support automated host verification without physical-target or live-agent connectivity.

## Decision

The following establish the **initial** implementation stack. They do **not** permanently exclude alternative formats, adapters or host languages.

1. **Agreed requirement:** Host framework implementation language is **Python 3.11+**.
2. **Agreed requirement:** Prefer the **Python standard library** for core behaviour wherever practical; third-party runtime dependencies are not required for the simulated foundation.
3. **Agreed requirement:** Package and distribute the host framework with **`pyproject.toml`** (setuptools build backend for this increment).
4. **Agreed requirement:** **JSON** is the initial on-disk declarative test-definition format.
5. **Agreed requirement:** Maintain a **format-independent internal test model** (dataclasses / loaders) so alternate on-disk formats may be added later without rewriting lifecycle logic.
6. **Agreed requirement:** Use **pytest** for framework unit and acceptance verification.
7. **Agreed requirement:** Use **GitHub Actions** for automated host verification across supported host platforms and Python versions.
8. **Agreed requirement:** Target interaction is mediated by **replaceable target adapters** behind the `TargetAdapter` contract; the simulated adapter is the initial implementation.
9. **Agreed requirement:** The framework **core** has **no mandatory dependency** on AmiGent, MCP or AI provider SDKs.

### Explicitly provisional (not ratified here)

Concrete result schemas, persistence layouts, status-code names, CLI exit conventions and aggregation policies remain **provisional** and may evolve without superseding this ADR until separately decided.

## Rationale

- Python 3.11+ matches the Increment 1 delivery, is widely available on Linux and Windows CI runners, and supports the typing and packaging practices used in the host runner.
- A standard-library-first core keeps the simulated foundation free of package-registry or network coupling during acceptance tests (beyond ordinary install of the framework itself).
- `pyproject.toml` is the contemporary Python packaging standard and already shipped with Increment 1.
- JSON is human-readable, widely toolable and sufficient for the initial declarative surface; the internal model already isolates lifecycle code from on-disk encoding.
- pytest is the de facto Python test runner and already holds the 74-test host regression baseline.
- GitHub Actions provides least-privilege, credential-free host CI for this repository without introducing a second automation product.
- Replaceable adapters preserve ADR-0001 independence while allowing a future restricted AmiGent adapter as a separate increment.
- Excluding AmiGent/MCP/AI SDKs from the core prevents accidental coupling and keeps CI offline with respect to physical targets and live agents.

### Alternatives considered

| Alternative | Outcome |
| --- | --- |
| Go / Rust host core | Deferred — higher delivery cost for this stage; may be reconsidered if packaging, concurrency or deployment constraints change. |
| Mandatory pydantic / rich CLI frameworks | Rejected for the core — add only if a later ADR justifies the dependency. |
| YAML or TOML as the sole definition format | Deferred as *initial* format; JSON retained; alternate codecs may be added via the format-independent model. |
| unittest-only or custom harness | Rejected — pytest already invested and clearer for acceptance regressions. |
| Non-GitHub CI only | Deferred — Actions is the initial automated host verifier for this GitHub-hosted project. |
| Embedding AmiGent/MCP in core | Rejected — conflicts with ADR-0001. |

### Conditions for reconsideration

Reconsider one or more choices via a superseding ADR when:

- Host-language or packaging constraints block required platforms or deployment models.
- An alternate definition format is needed for authoring scale or tooling integration.
- A second adapter transport (including restricted AmiGent/MCP) requires shared libraries that must remain optional extras, not core mandates.
- CI product or matrix requirements change (for example, macOS or additional Python versions).

## Consequences

### Positive

- Increment 1 stack is no longer “provisional only”; documentation and CI can treat it as the ratified initial stack.
- Clear boundary between ratified host technologies and still-provisional schemas/status codes.
- Automated multi-OS / multi-Python verification becomes a normal PR gate without physical hardware.

### Negative and Trade-Offs

- Python-centric skills and tooling become the default contribution path.
- JSON-as-initial-format may later require additional codecs; the internal model mitigates but does not eliminate dual-maintenance cost.
- GitHub Actions couples automated verification to GitHub's runner images and Python availability.

### Operational Implications

- Restricted AmiGent adapter work remains a **separate**, explicitly authorised increment and must not pull AmiGent/MCP into the core dependency set.
- Physical capability verification and Observed claims still require separate operator authorisation.
- Deferred host-hardening items ([`deferred-host-hardening.md`](../discovery/deferred-host-hardening.md)) must be reconsidered before admitting physical execution; they do not block this ADR.

## Assumptions

- GitHub Actions continues to provide Linux and Windows runners with CPython 3.11 and a current supported stable CPython (3.15 as of this ADR's date).
- Ordinary package-index access is available to install the development package in CI; acceptance tests themselves require no target or external-service connectivity.
- Automated host verification is installed at [`.github/workflows/host-ci.yml`](../../.github/workflows/host-ci.yml) (see [`docs/ci/README.md`](../ci/README.md)). Installation does not by itself imply a successful Actions run.

## Unresolved Matters

- Exact future on-disk evidence and result schema versioning.
- Whether additional Python versions beyond the CI matrix become required.
- Packaging extras layout for an optional AmiGent adapter (not commenced in this increment).

## Related Documents

- [`ADR-0001`](0001-amigent-independence-and-mcp-abstraction.md)
- [`host-only-implementation-increment.md`](../discovery/host-only-implementation-increment.md)
- [`deferred-host-hardening.md`](../discovery/deferred-host-hardening.md)
- [`ROADMAP.md`](../ROADMAP.md)
- [`ARCHITECTURE.md`](../ARCHITECTURE.md)
