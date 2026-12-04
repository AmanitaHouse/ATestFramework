# ADR-0011: Initial Supervised Physical Stage 2 Operating Model

- **Status:** Accepted
- **Decision Basis:** Agreed Requirement
- **Date:** 2026-12-04

## Context

PR #14 delivered restricted physical admission under host-simulated TLS verification.
Independent review proposed an initial supervised physical operating model. The
operator has now accepted a specific policy for the **first supervised physical
Stage 2 session** only. Future unattended operation remains a separate decision.

## Decision

Agreed requirements for the **initial supervised** physical Stage 2 session:

| Requirement | Approved policy |
| --- | --- |
| Network enforcement | Tightly restricted application-level admission |
| Residual host-egress risk | Accepted for the initial supervised session only |
| OS-level network allow-list | Deferred for consideration before unattended operation |
| Provider lifetime | Maximum 120 seconds |
| Baseline operation | Maximum 60 seconds, including connection and TLS handshake |
| Independent TCP/TLS limits | Previous 10 s / 15 s requirements **withdrawn** for this initial session |
| Preliminary physical TLS probe | Not required |
| Physical TLS compatibility | Established during the first authorised baseline exchange |
| Permitted operation | `amiga_baseline` only |
| Operator supervision | Required |
| Automatic recovery | Prohibited |

These decisions **do not** authorise physical contact, mint a session authorisation,
or flip default physical enablement.

## Rationale

- Application-level admission with explicit residual egress acceptance enables a
  supervised first exchange without a general networking project.
- A single combined 60 s operation budget matches MCP interface limits (no
  independent connect/handshake deadlines without AmiGent changes).
- Establishing TLS compatibility during the authorised baseline avoids a separate
  preliminary probe that would itself be a target contact.
- Deferring OS allow-lists keeps unattended hardening distinct from the first
  supervised session.

## Consequences

### Positive
- Clear ratified limits for enablement implementation and operator procedure.
- Removes obsolete mandatory 10 s / 15 s independent deadline claims for this
  initial session.

### Negative and Trade-Offs
- Residual host-egress risk remains until an OS allow-list (or equivalent) is
  accepted for unattended operation.
- Physical TLS compatibility is only Observed after the authorised first exchange.

## Scope limit

This ADR applies to the **initial supervised** physical Stage 2 session. It does
not ratify unattended execution, production AmiGent upgrades, Area C, or EXEC.
