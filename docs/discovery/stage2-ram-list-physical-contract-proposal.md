# Physical Session Contract Proposal — `amiga_list` on `RAM:`

> **Proposal only.** Does **not** mint authorisation or permit target contact.
> Fill actual binding, runtime paths and TLS fingerprint only in **local** operational records.

## Operation class

| Class | This proposal |
| --- | --- |
| Bounded Stage 2 read-only discovery (`readonly_discovery`) | **Yes** (do **not** relabel as `bootstrap_discovery`) |
| Continuous operator supervision | **Not required** (ADR-0011 autonomous policy) |
| Manual console telemetry (fresh O7/O8) | **Not required** |
| Repeat bootstrap `amiga_baseline` | **Not required** — retained Observed baseline stands |

## Pre-operation evidence (durable)

| Field | Requirement |
| --- | --- |
| Record type | `ReadonlyDiscoveryPreEvidence` under the authoritative root |
| Retained baseline | Observed `amiga_baseline` run id + **actual** observation timestamp |
| Underlying evidence | `sessions/<session>/evidence/baseline_result.json` + sibling `final_disposition.json` + `runs/<run>/result.json` resolved under the authoritative store |
| Associations | Target identity, registration digest, successful collection, Observed physical provenance_source |
| Provenance | Must remain `observed` — do not rewrite historical evidence |
| Fresh console refresh | Refused |
| Re-bootstrap solely for telemetry | Refused |

Reference (local STATE; not minted here): run `44d9f78a-9d54-4207-80fe-9aabf564eee6`.

### Historical digest compatibility

Pre-list baseline proposals that omit `permitted_arguments` remain **readable** for provenance (digest recomputed without inventing the key). They are **historical-only**: not rewritten and not reusable for new `amiga_list` authorisations, which require exact immutable arguments.

## Permitted operation (exact, immutable)

| Field | Value |
| --- | --- |
| Tool | `amiga_list` |
| `path` | `RAM:` (string) |
| `recursive` | `False` (**strict Boolean** — refuse `0` / `0.0` / `None` / strings / missing / extras) |
| Machine selector | Registered target machine selector (exact) |

Bound arguments are frozen after construction. Refuse SYS:/other paths, recursive listing, additional ops and argument substitution before transmission. At approval boundaries, validate the **proposal's** and **attestation's** own operation/argument fields (not only the authorisation copy), rejecting numeric Boolean substitutes, missing keys and extras.

## Reuse (unchanged)

- Registered physical target and dedicated candidate runtime
- TLS pin + `AMIGENT_TESTING` / `AMIGENT_READ_ONLY` / `AMIGENT_REQUIRE_TLS`
- Explicit uncertainty acceptance (`o5_daemon_tls_uncertainty_accepted`)
- Single-use authorisation and launch consumption
- Provider lifetime ≤ 120 s; operation ≤ 60 s
- Durable evidence + disposition; Observed provenance validation for non-fictional path
- Conservative hold on loss / uncertain / abnormal completion

## Interpretation limits (after success)

Successful listing establishes that `RAM:` directory enumeration worked at the observation time only.

Do **not** infer: RAM: write usability; `T:` assignment from `RAM:T` presence; cleanup safety; verified operational baseline; EXEC / Area C readiness.

Keep actual directory contents local.

## Host enablement evidence

- Isolated TLS FakeAmiga rehearsal: `docs/discovery/fixtures/physical-stage2-prep/physical_list_verify.json`
- Cases: empty listing, populated listing (DIR opcode 24), wrong-path/recursive refusal, communications-failure hold, provider termination
- Approval-lifecycle unit coverage: `tests/unit/test_stage2_readonly_discovery_approval.py`

## Explicit non-authorisation

Accepting this document does **not** mint a session, launch a provider, or enable physical contact.
