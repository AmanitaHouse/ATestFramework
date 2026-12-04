# First Supervised Physical Session — Authorisation Proposal

> **This document is a proposal template only.** It does **not** mint, constitute, or grant execution authorisation.
> Fill actual binding, runtime paths, TLS fingerprint and preflight measurements only in **local** (gitignored) operational records — never commit those values here.
>
> Operating model: **ADR-0011** (accepted for the initial supervised session only).

## Registered target identity (placeholders)

| Field | Proposal / placeholder |
| --- | --- |
| Framework target id | Operator-stable id (authoritative disposition key) |
| Operator hardware identity | Particular site instance label — must not be the generic hardware model alone, and must not duplicate under another framework id |
| AmiGent roster id / machine selector | Dedicated single-machine roster only |
| Network endpoint | Exact `host:base_port` (amigentd base); TLS dial uses base+1 |
| TLS peer identity | `sha256:` fingerprint of the selected dedicated `tls-<alias>.pem` |

## Dedicated runtime identity (placeholders)

| Field | Value |
| --- | --- |
| Source pin | Dedicated Areas A/B candidate pin (see readiness) |
| Source tree / `src/` digest | As verified on the dedicated candidate |
| Package / MCP | Dedicated candidate package versions |
| Interpreter | Dedicated candidate venv (≠ production MCP interpreter) |
| Dedicated `XDG_CONFIG_HOME` | Operator-confirmed session-specific directory (not production) |
| Production | Production AmiGent / MCP configuration **untouched** |

Intended env: `AMIGENT_TESTING=1`, `AMIGENT_READ_ONLY=1`, `AMIGENT_REQUIRE_TLS=1`, outbound-update suppression, exact seven-tool restricted/testing intersection.

## Preflight

| Status | Items |
| --- | --- |
| Console package | Operator-confirmed O1–O11 (O4/O5 may remain unavailable under baseline-only) |
| Volatile | O7 memory/reserve and O8 responsiveness/`RAM:` — refresh immediately before the eventual session |
| Session-time | Continued supervision, no competing clients, unchanged relevant stable conditions; O5 daemon TLS/identity uncertainty accepted for baseline-only |

## Permitted operation

- **One** `amiga_baseline` request only.
- Expected wire ops: CHANNEL (20), SYSINFO (30), VOLUMES (31), COMPRESS (34) as applicable.
- **No** EXEC (21), **no** NOTE (37), no persistent target writes, no additional discovery.
- Known effects: channel open; connect-time SYSINFO packing-rate learning; possible COMPRESS negotiation; not zero-effect.
- No retries, reconnects, fallback, scan, rediscovery, post-loss probes, or automatic recovery.
- No independent preliminary TLS probe — physical TLS compatibility is established during the authorised baseline exchange.

## Lifetime and operation budget (ADR-0011)

| Limit | Value |
| --- | --- |
| Provider lifetime | **120 s** maximum |
| Combined baseline operation | **60 s** including connection and TLS handshake |

## Evidence destinations

- Authoritative disposition root (registration + markers + runs) — local operational path only.
- Session evidence: `sessions/<session_id>/evidence/`
- Durable approval under `auth_approvals/`; single-use claim under `auth_claims/`; atomic launch consume marker.

## Stop conditions

Communications loss / uncertain completion; roster or binding mismatch; certificate mismatch or TLS refusal; indispensable preflight missing/negative; disposition unresolved; persistence/finalisation failure (retain exclusion); lifetime or operation budget expiry; any expansion beyond `amiga_baseline`; concurrent clients; fresh-dir bypass; repeated provider launch.

## Supervision, approval and recovery

- Operator supervision **required** for the entire provider lifetime.
- Residual host-egress risk **accepted for this initial supervised session only**.
- Real issuance requires Cursor to present the **exact** session-contract proposal (digest) and record the operator's **explicit** affirmative response — a caller-constructed `approved=True` flag alone is not approval.
- Target recovery: physical console only (ADR-0005). Provider termination ≠ target recovery ≠ verified operational baseline.

## Post-session disposition

Successful collection + verified provider termination leaves the target **`PENDING_OPERATOR_CONFIRMATION`** until independent operator confirmation with meaningful observations and verified target/run/session/authorisation associations. Negative/uncertain/unavailable confirmation retains hold. Favourable confirmation does not clear pre-existing taint. Successful baseline collection is **not** itself a verified operational baseline.

## Explicit non-authorisation

Accepting or updating this template does **not** mint a session authorisation, claim execution, launch a provider, or enable physical contact.
