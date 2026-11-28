# ATestFramework (Amiga Test Framework)

**ATestFramework** is an AmanitaHouse project establishing a reproducible methodology and framework for functional, integration, compatibility, stability, and regression testing of Amiga-compatible operating systems and their applications.

> **Project status:** Phase 1 — Foundational Design.
> This repository currently contains foundational design documentation and Architectural Decision Records (ADRs) only. Programming languages, test-definition formats, libraries, and implementation tooling have not yet been selected.

## Overview

ATestFramework is designed to:

- Target **ApolloOS** running on physical hardware as its initial development and validation platform, and subsequently support **AmigaOS** and potentially other Amiga-compatible environments.
- Remain independent of **AmiGent**, consuming AmiGent and its Model Context Protocol (MCP) capabilities initially without coupling the framework's longer-term architecture to MCP or to AmiGent's implementation.
- Support **human-operated**, **model-assisted**, and **model-independent automated** testing, alongside **exploratory testing** as a supplementary capability.
- Keep test specifications independent of individual AI models and test harnesses.
- Protect the target system by confining target-side test writes to `RAM:`, respecting target memory reserves, persisting evidence progressively on the host, and cleanly separating operating system failures from infrastructure and communications failures.

## Documentation Structure

Each document has a distinct role to minimise duplication across the repository:

| Document | Purpose |
| --- | --- |
| [`docs/CHARTER.md`](docs/CHARTER.md) | Project mission, objectives, scope boundaries, operating modes, target platform strategy, and open governance questions. |
| [`docs/DESIGN-PRINCIPLES.md`](docs/DESIGN-PRINCIPLES.md) | Authoritative catalogue of the established design principles, their status (`Agreed` or `Proposed`), rationale, and implications. |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Technology-agnostic conceptual architecture, logical boundaries, testing mechanisms, common test lifecycle, fault handling, and safety model. |
| [`docs/TERMINOLOGY.md`](docs/TERMINOLOGY.md) | Shared vocabulary and precise distinctions (including target environments, execution modes, and status classifications). |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Phased design, discovery, prototyping, and expansion roadmap, including deferred capabilities. |
| [`docs/adr/README.md`](docs/adr/README.md) | Architectural Decision Record (ADR) convention, template, and index of founding decisions. |

## Documentation Conventions

- **Language:** Documentation uses Australian English throughout.
- **Epistemic clarity:** Documents explicitly distinguish between **agreed requirements**, **proposals**, **assumptions**, and **unresolved design matters** (defined in [`docs/TERMINOLOGY.md`](docs/TERMINOLOGY.md)).
- **No speculative commitments:** Undocumented ApolloOS or AmiGent capabilities are not assumed, and implementation technologies are intentionally deferred until discovery and specification design are complete.
