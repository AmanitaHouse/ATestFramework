# ADR-0011: Physical Stage 2 Operating Model (Supervised and Bootstrap)

- **Status:** Accepted (amended)
- **Decision Basis:** Agreed Requirement
- **Date:** 2026-12-04
- **Amended:** 2026-12-04 — autonomous bounded bootstrap discovery

## Context

PR #14 delivered restricted physical admission under host-simulated TLS verification.
ADR-0011 originally ratified the **initial supervised** physical Stage 2 session.
The operator has since rejected continuous physical supervision and repeated manual
collection of telemetry the restricted baseline already obtains. The operating
model is amended to distinguish bounded **bootstrap discovery** from ordinary
test execution and from operations that require physical intervention.

## Decision

### Operation classes

| Class | Purpose | Operator availability |
| --- | --- | --- |
| **Bounded bootstrap discovery** | Establish current target telemetry via one authorised `amiga_baseline` | Unattended; operator may leave; single execution approval |
| **Ordinary test execution** | Later framework tests after bootstrap/discovery evidence exists | As separately authorised |
| **Physical intervention** | Console/power recovery or other human action on the target | Required when held for intervention |

The **initial restricted baseline** is a **bootstrap discovery** operation. It
exists to obtain current identity, OS, memory, volume, daemon and responsiveness
telemetry. It must **not** require the operator to manually obtain the same
telemetry beforehand.

### Shared restricted boundary (all physical contact classes)

| Requirement | Policy |
| --- | --- |
| Network enforcement | Tightly restricted application-level admission |
| Exact target / endpoint / dedicated runtime / TLS pin | Required |
| Provider lifetime | Maximum 120 seconds |
| Baseline operation | Maximum 60 seconds, including connection and TLS handshake |
| Preliminary physical TLS probe | Not required |
| Permitted operation | `amiga_baseline` only (one request) |
| Automatic retry / reconnect / fallback / rediscovery / recovery | Prohibited |
| EXEC / NOTE / additional discovery | Prohibited |
| Single-use authorisation and launch ownership | Required |
| Durable evidence and disposition | Required |

### Bootstrap discovery (amended)

| Requirement | Policy |
| --- | --- |
| Continuous operator supervision | **Not required** |
| Manual current Avail / RAM: console refresh | **Not required** — obtained by `amiga_baseline` |
| Historical preflight observations | Retained with actual timestamps; **not** represented as current |
| Pre-baseline uncertainty | Explicitly recorded (memory/responsiveness unknown until baseline; limited resource effects; O5 daemon TLS/identity unknown) |
| Residual host-egress risk | **Accepted for this narrowly bounded unattended bootstrap** under the same time and tool limits; OS allow-list remains deferred (not a general networking project) |
| On loss / uncertain completion / abnormal condition | Stop target ops; terminate provider; persist evidence; retain hold; **defer physical intervention** until the operator is available |
| Successful collection + provider exit | May complete discovery disposition **autonomously** |
| Verified operational baseline | **Not** implied by successful discovery; retain pending confirmation only where independent physical confirmation is genuinely required for that stronger claim |

### Supervised session (original, retained where applicable)

Operator supervision for the entire provider lifetime remains the policy for
session classes that are not bootstrap discovery (for example physical
intervention follow-up or any future supervised ordinary session that re-adopts
it). Continuous supervision is **not** a bootstrap prerequisite.

## Rationale

- Bootstrap discovery removes contradictory requirements to hand-collect the
  same telemetry the authorised baseline returns.
- Unattended bounded execution matches operator availability without inventing
  automatic recovery.
- Residual egress acceptance for bootstrap is explicit and narrowly scoped;
  it does not ratify general unattended production networking.
- Separating discovery completion from verified operational baseline preserves
  epistemic honesty.

## Consequences

### Positive
- Single meaningful execution approval; exceptional physical intervention only when held.
- Automated telemetry via existing restricted capability.

### Negative and Trade-Offs
- Residual host-egress risk remains during the unattended bootstrap window.
- Physical TLS compatibility and daemon identity remain unknown until the
  authorised exchange (or stay unavailable).
- Verified operational baseline may still wait on later independent confirmation.

## Scope limit

This ADR does not authorise physical contact by itself, mint a live-target
authorisation, flip default physical enablement, upgrade production AmiGent,
open Area C, or commence a general containment/security infrastructure project.
