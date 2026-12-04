# First Supervised Physical Session — Authorisation Proposal

> **This document is a proposal only.** It does **not** mint, constitute, or grant execution authorisation.
> Physical contact remains prohibited until a separate operator authorisation is issued and `DEFAULT_PHYSICAL_CONTACT_ALLOWED` is explicitly gated under that authorisation.
>
> Operating model: **ADR-0011** (accepted for the initial supervised session only).

## Registered target identity (to be filled from operator-confirmed binding)

| Field | Proposal / placeholder |
| --- | --- |
| Framework target id | Operator-stable id (authoritative disposition key) |
| Operator hardware identity | Console/label/serial — must not duplicate under another framework id |
| AmiGent roster id / machine selector | Dedicated single-machine roster only |
| Network endpoint | Exact `host:base_port` (amigentd base); TLS dial uses base+1 |
| TLS peer identity | `sha256:` fingerprint of the selected dedicated `tls-<alias>.pem` |

## Dedicated runtime identity

| Field | Value |
| --- | --- |
| Source pin | `f3990b6bcb1c08155da50701eea488d9ecf748ff` |
| Source tree | `3e37e1706c217ed3ee941e4b5e873015d5978423` |
| `src/` digest | `26752f2e0d570f35d2ca7f8148d16575afc0034ffb8d061a145b52d5aa0edd1c` |
| Package | `amigent==1.5.0` from that pin |
| MCP | `mcp==1.30.0` |
| Interpreter | Dedicated candidate venv (≠ production MCP interpreter) |
| Production | Sibling `1.4.0` and production MCP configuration **untouched** |

## Preflight

| Status | Items |
| --- | --- |
| Host-autonomous (enablement) | Disposition layout, runtime verify, evidence destination draft, binding draft, dedicated config path identification |
| Outstanding (operator) | O2, O3, O7–O10, concurrent-client confirmation; O4/O5 may remain unavailable under baseline-only policy |

## Permitted operation

- **One** `amiga_baseline` request only.
- No retries, reconnects, fallback transports, post-loss probes, scan, rediscovery, or unrelated target ops.
- Automatic recovery **prohibited**.

## Lifetime and operation budget (ADR-0011)

| Limit | Value |
| --- | --- |
| Provider lifetime | **120 s** maximum |
| Combined baseline operation | **60 s** including connection and TLS handshake |
| Independent TCP/TLS deadlines | **Withdrawn** for this initial supervised session |

## Expected opcodes / effects

- CHANNEL (20), SYSINFO (30), VOLUMES (31), COMPRESS (34) as applicable.
- **No** EXEC (21), **no** NOTE (37).
- Known effects: channel open; connect-time SYSINFO packing-rate learning; possible COMPRESS negotiation; not zero-effect.

## Evidence destinations

- Authoritative disposition root (registration + markers + runs).
- Session evidence: `sessions/<session_id>/evidence/` including final_disposition, baseline_result, pin_selection, runtime identity.
- Durable single-use authorisation claim under `auth_claims/`.

## Stop conditions

Communications loss / uncertain completion; roster or binding mismatch; certificate mismatch or TLS refusal; indispensable preflight missing/negative; disposition unresolved; persistence/finalisation failure (retain exclusion); lifetime or operation budget expiry; any expansion beyond `amiga_baseline`; concurrent clients; fresh-dir bypass.

## Supervision and recovery

- Operator supervision **required** for the entire provider lifetime.
- Residual host-egress risk **accepted for this initial supervised session only** (application-level admission; not an OS allow-list).
- Target recovery: physical console only (ADR-0005). Provider termination ≠ target recovery ≠ verified operational baseline.

## TLS compatibility

Physical TLS compatibility is **established during** the first authorised baseline exchange. No preliminary physical TLS probe is required or authorised by this proposal.

## Success vs verified operational baseline

| Outcome | Meaning |
| --- | --- |
| Successful baseline collection | Compatible `amiga_baseline` result persisted with honest provenance and durable associations |
| Independently verified operational baseline | Separate post-session judgement that the target remains usable/recoverable — **not** implied by provider exit alone |

## Post-session physical observations (disposition)

Operator confirms responsiveness, recovery path still available, and whether disposition may remain CLEAN vs TAINTED/UNKNOWN. Framework records durable disposition; no automatic clear via fresh directories.

## Explicit non-authorisation

Filling or accepting this proposal does **not** enable physical contact, mint a session authorisation, or flip `DEFAULT_PHYSICAL_CONTACT_ALLOWED`.
