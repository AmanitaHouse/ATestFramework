# ADR-0011: Physical Stage 2 Operating Model (Supervised and Bootstrap)

- **Status:** Accepted (amended)
- **Decision Basis:** Agreed Requirement
- **Date:** 2026-12-04
- **Amended:** 2026-12-04 — autonomous bounded bootstrap discovery
- **Amended:** 2026-12-04 — autonomous Stage 2 read-only discovery (`amiga_list` on `RAM:`)

## Context

PR #14 delivered restricted physical admission under host-simulated TLS verification.
ADR-0011 originally ratified the **initial supervised** physical Stage 2 session.
The operator has since rejected continuous physical supervision and repeated manual
collection of telemetry the restricted baseline already obtains. The operating
model is amended to distinguish bounded **bootstrap discovery** and assessed
**Stage 2 read-only discovery** from ordinary test execution and from operations
that require physical intervention.

## Decision

### Operation classes

| Class | Purpose | Operator availability |
| --- | --- | --- |
| **Bounded bootstrap discovery** | Establish current target telemetry via one authorised `amiga_baseline` | Unattended; operator may leave; single execution approval |
| **Bounded Stage 2 read-only discovery** | One assessed restricted read-only tool under exact argument binding (initially non-recursive `amiga_list` on `RAM:`) | Unattended; same autonomous policy as bootstrap |
| **Ordinary test execution** | Later framework tests after bootstrap/discovery evidence exists | As separately authorised |
| **Physical intervention** | Console/power recovery or other human action on the target | Required when held for intervention |

The **initial restricted baseline** is a **bootstrap discovery** operation. It
exists to obtain current identity, OS, memory, volume, daemon and responsiveness
telemetry. It must **not** require the operator to manually obtain the same
telemetry beforehand. Assessed Stage 2 read-only operations reuse that autonomous
policy and must **not** reintroduce manual console telemetry or continuous
supervision.

### Shared restricted boundary (all physical contact classes)

| Requirement | Policy |
| --- | --- |
| Network enforcement | Tightly restricted application-level admission |
| Exact target / endpoint / dedicated runtime / TLS pin | Required |
| Provider lifetime | Maximum 120 seconds |
| Authorised operation | Maximum 60 seconds, including connection and TLS handshake |
| Preliminary physical TLS probe | Not required |
| Permitted operation | Exactly one contracted tool with exact bound arguments (`amiga_baseline`, `amiga_list` with `path=RAM:` / `recursive=False`, or defaults-only `amiga_screen_text`) |
| Automatic retry / reconnect / fallback / rediscovery / recovery | Prohibited |
| EXEC / NOTE / unassessed discovery | Prohibited |
| Single-use authorisation and launch ownership | Required — scoped as an **objective** ([`ADR-0012`](0012-objective-level-operator-authorisation.md)); not a per-step human digest |
| Durable evidence and disposition | Required |

### Autonomous discovery (bootstrap and Stage 2 read-only)

| Requirement | Policy |
| --- | --- |
| Continuous operator supervision | **Not required** |
| Manual current Avail / RAM: console refresh | **Not required** |
| Historical preflight observations | Retained with actual timestamps; **not** represented as current |
| Pre-operation uncertainty | Explicitly recorded for bootstrap; Stage 2 read-only reuses retained baseline telemetry and does not re-bootstrap solely to re-fetch it |
| Residual host-egress risk | **Accepted for narrowly bounded unattended discovery** under the same time and tool limits; OS allow-list remains deferred |
| On loss / uncertain completion / abnormal condition | Stop target ops; terminate provider; persist evidence; retain hold; **defer physical intervention** until the operator is available |
| Successful collection + provider exit | May complete discovery disposition **autonomously** |
| Verified operational baseline | **Not** implied by successful discovery |
| `amiga_list` interpretation limits | Successful listing establishes enumeration worked at observation time only — not RAM: write usability, `T:` assignment, cleanup safety, EXEC/Area C readiness. Observed RAM: listing closed in [`../discovery/stage2-ram-list-closeout.md`](../discovery/stage2-ram-list-closeout.md). |

### Supervised session (original, retained where applicable)

Operator supervision for the entire provider lifetime remains the policy for
session classes that are not autonomous discovery (for example physical
intervention follow-up or any future supervised ordinary session that re-adopts
it). Continuous supervision is **not** a bootstrap or Stage 2 read-only
discovery prerequisite.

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
