# Architectural Decision Records (ADRs)

This directory contains the Architectural Decision Records (ADRs) for ATestFramework. ADRs document significant architectural and methodological decisions, their context, rationale, consequences, underlying assumptions, and unresolved matters.

---

## Convention

### File Naming

Each ADR is stored as an individual Markdown file in `docs/adr/` using a four-digit zero-padded sequence number and a concise kebab-case slug:

```text
NNNN-short-kebab-case-title.md
```

Example: `0001-amigent-independence-and-mcp-abstraction.md`

### Lifecycle Statuses

Every ADR carries a **Status** and a **Decision Basis** to distinguish confirmed requirements from open proposals:

- **Status:**
  - `Proposed` — Drafted and recommended, awaiting stakeholder confirmation.
  - `Accepted` — Confirmed and active.
  - `Superseded` — Replaced by a newer ADR (link the superseding ADR).
  - `Deprecated` — No longer applicable due to changed scope or direction.
  - `Rejected` — Considered and explicitly not adopted (retained for historical record).
- **Decision Basis:**
  - `Agreed Requirement` — Directly implements a confirmed project requirement or established design principle.
  - `Proposal` — Records a recommended default or design direction that has not yet been formally ratified.

### Immutability and Amendments

Once an ADR is `Accepted`, its core decision should not be silently rewritten. Clarifications that do not alter the decision may be noted in place; material changes require a new ADR that explicitly supersedes the previous record.

### Language

All ADRs are written in Australian English and must explicitly distinguish **agreed requirements**, **proposals**, **assumptions**, and **unresolved matters**.

---

## ADR Template

```markdown
# ADR-NNNN: Short Descriptive Title

- **Status:** Proposed | Accepted | Superseded | Deprecated | Rejected
- **Decision Basis:** Agreed Requirement | Proposal
- **Date:** YYYY-MM-DD
- **Supersedes:** *(optional)*
- **Superseded by:** *(optional)*

## Context

Background, forces, constraints, and the problem being addressed.

## Decision

Clear statement of what is decided. Distinguish agreed requirements from any
associated proposals.

## Rationale

Why this decision was chosen and what alternatives were rejected or deferred.

## Consequences

### Positive
- ...

### Negative and Trade-Offs
- ...

### Operational Implications
- ...

## Assumptions

Conditions provisionally treated as true that require verification.

## Unresolved Matters

Open questions, uncertainties, or follow-up decisions intentionally deferred.

## Related Documents

- Links to relevant docs and ADRs.
```

---

## Index of ADRs

| ID | Title | Status | Decision Basis | Date |
| --- | --- | --- | --- | --- |
| [ADR-0001](0001-amigent-independence-and-mcp-abstraction.md) | Independence from AmiGent and MCP Capability Abstraction | Accepted | Agreed Requirement | 2026-11-28 |
| [ADR-0002](0002-target-platform-progression-and-environments.md) | Target Platform Progression and Primary Testing Environments | Accepted | Agreed Requirement | 2026-11-28 |
| [ADR-0003](0003-ram-confinement-and-non-persistent-scope.md) | `RAM:` Write Confinement, Non-Persistent Scope, and Memory Reserve Protection | Accepted | Agreed Requirement | 2026-11-28 |
| [ADR-0004](0004-progressive-evidence-and-host-persistence.md) | Progressive Evidence Retrieval and Host-Side Persistence | Accepted | Agreed Requirement | 2026-11-28 |
| [ADR-0005](0005-physical-recovery-and-deferred-automation.md) | Physical Operator Intervention as Initial Recovery Mechanism | Accepted | Agreed Requirement | 2026-11-28 |
| [ADR-0006](0006-common-test-lifecycle.md) | Nine-Stage Common Test Lifecycle with Fault and Interruption Handling | Accepted | Agreed Requirement | 2026-11-28 |
| [ADR-0007](0007-sequential-test-execution-default.md) | Sequential Test Execution as Initial Default | Accepted | Agreed Requirement | 2026-11-28 |
| [ADR-0008](0008-failure-classification-separation.md) | Separation of Operating System Failures from Infrastructure and Communications Failures | Accepted | Agreed Requirement | 2026-11-28 |
| [ADR-0009](0009-capability-classification-and-staged-discovery.md) | Capability Classification and Staged Discovery Methodology | Accepted | Agreed Requirement | 2026-11-28 |
| [ADR-0010](0010-initial-implementation-technology-stack.md) | Initial Implementation Technology Stack | Accepted | Agreed Requirement | 2026-12-04 |
| [ADR-0011](0011-initial-supervised-physical-operating-model.md) | Initial Supervised Physical Stage 2 Operating Model | Accepted | Agreed Requirement | 2026-12-04 |
| [ADR-0012](0012-objective-level-operator-authorisation.md) | Objective-Level Operator Authorisation | Accepted | Agreed Requirement | 2026-12-05 |
| [ADR-0013](0013-application-lifecycle-acceptance-contract.md) | Application Lifecycle Acceptance Contract | Accepted (offline foundation) | Agreed Requirement | 2026-12-06 |
| [ADR-0014](0014-independent-disposable-target-registration-and-admission.md) | Independent Disposable Target Registration and Admission | Accepted | Agreed Requirement | 2026-12-06 |
| [ADR-0015](0015-execution-environment-initialisation-and-qualification.md) | Execution Environment Initialisation and Qualification | Bounded adoption approved (AmigaOS 3.1 disposable A4000 profile only) | Operator merge authorisation | 2026-12-08 |
| [ADR-0016](0016-confined-echo-physical-execution-contract.md) | Confined Echo Physical Execution Contract | Ratified (contract design; contact not authorised) | Operator ratification | 2026-12-13 |
