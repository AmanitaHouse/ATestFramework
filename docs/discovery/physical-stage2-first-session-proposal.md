# First Supervised Physical Session — Authorisation Proposal

> **This document is a proposal only.** It does **not** mint, constitute, or grant execution authorisation.
> Physical contact remains prohibited until a separate operator authorisation is issued under the real issuance procedure and the session is separately claimed/launched.
>
> Operating model: **ADR-0011** (accepted for the initial supervised session only).

## Registered target identity (operator-confirmed; local registration)

| Field | Value |
| --- | --- |
| Framework target id | `apollo-v4-sa-phys-1` |
| Operator hardware identity | Particular site instance: Apollo Computer V4 Vampire / V4SA @ `10.20.20.199` (not the generic model alone) |
| AmiGent roster id / machine selector | `amiga-38581fb312185f6b85f1ab249458af36` / `V4SA` (dedicated single-machine roster) |
| Network endpoint | `10.20.20.199:6801` (amigentd base; TLS dial `6802`) |
| TLS peer identity | `sha256:27053174aa015d45977b65a346478e7da1ff229bb33d792563296cc609472555` (file digest of selected pin) |
| Selected pin alias | `tls-amiga-38581fb312185f6b85f1ab249458af36.pem` (byte-identical to host pin; AmiGent prefers roster id) |

Base port provenance: AmiGent default `PORT=6801`; roster stores host only; operator accepted. **No network probe.**

## Dedicated runtime and configuration

| Field | Value |
| --- | --- |
| Source pin | `f3990b6bcb1c08155da50701eea488d9ecf748ff` |
| Source tree | `3e37e1706c217ed3ee941e4b5e873015d5978423` |
| `src/` digest | `26752f2e0d570f35d2ca7f8148d16575afc0034ffb8d061a145b52d5aa0edd1c` |
| Package | `amigent==1.5.0` from that pin |
| MCP | `mcp==1.30.0` |
| Interpreter | `/home/ami/atestframework-inc4-venv/bin/python` |
| Dedicated `XDG_CONFIG_HOME` | `/home/ami/.config/atestframework-physical-session` |
| Production | Sibling production MCP / production config **untouched** |

Intended env: `AMIGENT_TESTING=1`, `AMIGENT_READ_ONLY=1`, `AMIGENT_REQUIRE_TLS=1`, outbound-update suppression, exact seven-tool restricted/testing intersection.

## Preflight (operator-confirmed console package)

| Item | Value | Stability |
| --- | --- | --- |
| O2 Environment | Workbench | relatively stable |
| O3 OS | ApolloOS 9.5; Kickstart 51.51; Workbench 40.0 | relatively stable |
| O3 Machine | Apollo Computer V4 Vampire | relatively stable |
| O7 Avail | chip `12036376` B; fast `962306760` B; total `974343136` B; reserve adequate | **volatile — refresh immediately before session** |
| O8 | responsive=yes; `RAM:` usable=yes | **volatile — refresh immediately before session** |
| O9 Recovery | console + power + independent observation | relatively stable |
| O10 Binding | operator confirmed | relatively stable |
| Concurrent clients | none | policy |
| O4 / O5 | unavailable (baseline-only; EXEC blocked; daemon TLS unknown) | accepted |

Avail units: **bytes** (Amiga `Avail` numeric fields; confirmed for the admission record).

## Permitted operation

- **One** `amiga_baseline` request only.
- Expected wire ops: CHANNEL (20), SYSINFO (30), VOLUMES (31), COMPRESS (34) as applicable.
- **No** EXEC (21), **no** NOTE (37), no persistent target writes, no additional discovery.
- Known effects: channel open; connect-time SYSINFO packing-rate learning; possible COMPRESS negotiation; not zero-effect.
- No retries, reconnects, fallback, scan, rediscovery, post-loss probes, or automatic recovery.
- No independent preliminary TLS probe — physical TLS compatibility is established during this authorised baseline exchange.

## Lifetime and operation budget (ADR-0011)

| Limit | Value |
| --- | --- |
| Provider lifetime | **120 s** maximum |
| Combined baseline operation | **60 s** including connection and TLS handshake |

## Evidence destinations

- Authoritative disposition root (local): `.atestframework/host-state/physical-enablement/disposition/`
- Session evidence: `sessions/<session_id>/evidence/` (final_disposition, baseline_result, pin_selection, runtime identity)
- Durable single-use authorisation claim under `auth_claims/`; approval under `auth_approvals/`
- Single-use provider launch: `provider_launch_consumed` on the claim

## Stop conditions

Communications loss / uncertain completion; roster or binding mismatch; certificate mismatch or TLS refusal; indispensable preflight missing/negative; disposition unresolved; persistence/finalisation failure (retain exclusion); lifetime or operation budget expiry; any expansion beyond `amiga_baseline`; concurrent clients; fresh-dir bypass; repeated provider launch.

## Supervision and recovery

- Operator supervision **required** for the entire provider lifetime.
- Residual host-egress risk **accepted for this initial supervised session only**.
- Target recovery: physical console only (ADR-0005). Provider termination ≠ target recovery ≠ verified operational baseline.

## Post-session disposition

Successful collection + verified provider termination leaves the target **`PENDING_OPERATOR_CONFIRMATION`** until independent operator confirmation with meaningful observations. Negative/uncertain/unavailable confirmation retains hold. Favourable confirmation does not clear pre-existing taint. Successful baseline collection is **not** itself a verified operational baseline.

## Explicit non-authorisation

Accepting or updating this proposal does **not** mint a session authorisation, claim execution, launch a provider, or enable physical contact. Real issuance requires a separate operator approval attestation bound to an exact session contract.
