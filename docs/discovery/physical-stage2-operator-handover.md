# Physical Stage 2 — Operator Handover (observations only)

> **Status:** Host-autonomous preparation complete for PR #15 corrections.  
> **Not authorised:** physical network contact, TLS probe, session execution, or authorisation mint.  
> Full procedure (accepted): [`physical-stage2-operator-preflight-instructions.md`](physical-stage2-operator-preflight-instructions.md).

## Intended runtime (host-verified)

| Item | Path / value |
| --- | --- |
| AmiGent source | `/home/ami/atestframework-inc4-candidate` @ `f3990b6…` |
| Interpreter | `/home/ami/atestframework-inc4-venv/bin/python` |
| Digest | `26752f2e…` (live archive match) |
| Package / MCP | `amigent==1.5.0` / `mcp==1.30.0` |
| Tool surface | Exact seven-tool restricted/testing intersection via MCP registry |
| Dedicated XDG (draft) | Operator must confirm session-specific directory (not production) |

Production AmiGent 1.4.0 and production MCP configuration remain untouched.

## Host-side TLS / auth material (no secrets printed)

Before a future authorised session the operator must approve use of **existing** operator-owned material under the dedicated XDG only:

1. Selected `tls-<alias>.pem` pin file for the intended machine (fingerprint to bind).
2. AmiGent key file for that host/roster id (if used).
3. Single-machine `amigas.json` roster entry (host = authorised endpoint).

Do **not** copy entire production config directories. Do not transfer credentials without explicit approval.

## Indispensable operator observations (when separately scheduled)

| # | Observe | Record | Blocks if |
| --- | --- | --- | --- |
| O2 | Display environment | Workbench / CLI-without-WB / uncertain | Unresolved uncertain |
| O3 | OS / machine strings | Operator-confirmed text | Missing |
| O7 | Memory (`Avail`) + reserve judgement | Figures+units; adequate for one baseline? | Missing / inadequate |
| O8 | Responsiveness + `RAM:` usable | yes/no | No |
| O9 | Physical recovery path | console/power available | No |
| O10 | Hardware vs binding | Confirmed identity; roster ≠ hardware alone | Mismatch |
| — | No concurrent AmiGent clients | Confirmed | Any concurrent client |

O4 (`T:`) / O5 (daemon flags) may remain unavailable under baseline-only policy.

## Confirmations still required before any session authorisation

1. Dedicated session `XDG_CONFIG_HOME` path.
2. Exact endpoint `host:base_port` and TLS pin alias/fingerprint.
3. Framework target id + operator hardware identity (stable; no duplicate registration).
4. Separate non-fictional authorisation mint (not this PR).
