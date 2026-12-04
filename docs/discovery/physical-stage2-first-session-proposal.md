# Bounded Bootstrap Discovery — Authorisation Proposal Template

> **This document is a proposal template only.** It does **not** mint, constitute, or grant execution authorisation.
> Fill actual binding, runtime paths and TLS fingerprint only in **local** (gitignored) operational records — never commit those values here.
>
> Operating model: **ADR-0011** (amended) — initial restricted baseline is **bootstrap discovery**.

## Operation class

| Class | This proposal |
| --- | --- |
| Bounded bootstrap discovery | **Yes** — establish current telemetry via one `amiga_baseline` |
| Continuous operator supervision | **Not required** |
| Manual current Avail / RAM: console | **Not required** — obtained by baseline |
| Historical preflight | Retained with timestamps; **not** current |

## Registered target identity (placeholders)

| Field | Proposal / placeholder |
| --- | --- |
| Framework target id | Operator-stable id (authoritative disposition key) |
| Operator hardware identity | Particular site instance label |
| AmiGent roster id / machine selector | Dedicated single-machine roster only |
| Network endpoint | Exact `host:base_port`; TLS dial uses base+1 |
| TLS peer identity | `sha256:` fingerprint of the selected dedicated pin |

## Dedicated runtime identity (placeholders)

| Field | Value |
| --- | --- |
| Source pin / digest | Dedicated Areas A/B candidate |
| Interpreter / XDG | Dedicated candidate venv and session XDG (not production) |
| Intended env | `AMIGENT_TESTING=1`, `AMIGENT_READ_ONLY=1`, `AMIGENT_REQUIRE_TLS=1` |

## Pre-baseline uncertainty (explicit)

Before current memory telemetry exists:

- Current memory and responsiveness are **deferred to `amiga_baseline`**.
- Historical O7/O8 (if present) retain their observation times and are not current.
- Baseline has limited resource effects (channel open; SYSINFO learning; possible COMPRESS).
- O5 daemon identity / physical TLS compatibility remain unknown until the exchange (or unavailable).
- Residual host-egress risk is **accepted for this narrowly bounded unattended bootstrap** under the same time/tool limits (OS allow-list deferred).

## Permitted operation

- **One** `amiga_baseline` only.
- Wire ops as applicable: CHANNEL (20), SYSINFO (30), VOLUMES (31), COMPRESS (34).
- **No** EXEC, NOTE, retries, reconnects, fallback, scan, rediscovery, or automatic recovery.
- No preliminary TLS probe.

## Lifetime (ADR-0011)

| Limit | Value |
| --- | --- |
| Provider lifetime | **120 s** maximum |
| Combined baseline operation | **60 s** including connect/TLS |

## Abnormal conditions (operator unavailable)

Stop target operations; terminate provider; persist evidence; retain hold; defer physical intervention until the operator is available. No automatic retry.

## Post-session disposition

Successful collection + verified provider exit may complete **discovery disposition autonomously**. That is **not** a verified operational baseline. Where independent physical confirmation is genuinely required for that stronger claim, retain pending confirmation until available.

## Approval

Single meaningful execution approval of the exact proposal digest (Cursor-presented). Caller `approved=True` alone is not approval.

## Explicit non-authorisation

Accepting this template does **not** mint authorisation, claim execution, launch a provider, or enable physical contact.
