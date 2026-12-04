# Physical Session Contract Proposal — `amiga_list` on `RAM:`

> **Status:** This contract was approved and executed once; the Observed listing
> milestone is **closed** ([`stage2-ram-list-closeout.md`](stage2-ram-list-closeout.md)).
> Retained here as the historical proposal text. Do **not** reuse the consumed
> authorisation. Further contact requires a new session contract.
>
> Original proposal framing (pre-execution): did **not** mint authorisation by
> itself. Binding, runtime paths and TLS fingerprint remain **local** only.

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
| Retained baseline | Observed `amiga_baseline` run id + **actual** observation-time association |
| Underlying evidence | `sessions/<session>/evidence/baseline_result.json` (when present) + sibling `final_disposition.json` + `runs/<run>/result.json` resolved under the authoritative store |
| Associations | Target identity, registration digest, successful collection, Observed physical provenance_source |
| Provenance | Must remain `observed` — do not rewrite historical evidence |
| Fresh console refresh | Refused |
| Re-bootstrap solely for telemetry | Refused |

Reference (local STATE; not minted here): run `44d9f78a-9d54-4207-80fe-9aabf564eee6`.

### Observation-time association (exact vs recorded run start)

| Kind | When | Source | Not accepted |
| --- | --- | --- | --- |
| Exact observation timestamp | `baseline_result.json` includes `observed_at_utc` | That field, matched to the pre-evidence stamp | Fabricated / backfilled values |
| Recorded observation run start | Historical writer omitted `observed_at_utc` | Contemporaneous run `marker.started_at`, and when reconciled also `original_observation_at_utc` | `reconciled_at_utc`, `corrected_at_utc`, `approved_at_utc`, other completion times |

No new freshness threshold. Historical records are not rewritten.

### Authoritative completion for host-processing-reconciled retention

When the retained physical run never wrote `baseline_result.json` (mapping failed before return) and the durable marker is `host_processing_reconciled` with the original `SETUP_FAILED` result preserved:

- Successful Observed collection is established from the offline mapped baseline + host-processing reconciliation + CLEAN / operator-confirmed target disposition + registration binding.
- The preserved historical `result.json` and `successful_baseline_collection=false` final disposition remain as written and are not treated as current failure for readonly reuse.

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
