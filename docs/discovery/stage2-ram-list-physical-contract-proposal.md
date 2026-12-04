# Physical Session Contract Proposal — `amiga_list` on `RAM:`

> **Proposal only.** Does **not** mint authorisation or permit target contact.
> Fill actual binding, runtime paths and TLS fingerprint only in **local** operational records.

## Operation class

| Class | This proposal |
| --- | --- |
| Bounded Stage 2 read-only discovery (`readonly_discovery`) | **Yes** |
| Continuous operator supervision | **Not required** (ADR-0011 autonomous policy) |
| Manual console telemetry | **Not required** |
| Repeat bootstrap `amiga_baseline` | **Not required** — retained Observed baseline stands |

## Permitted operation (exact)

| Field | Value |
| --- | --- |
| Tool | `amiga_list` |
| `path` | `RAM:` |
| `recursive` | `False` |
| Machine selector | Registered target machine selector (exact) |

Refuse SYS:/other paths, recursive listing, additional ops and argument substitution before transmission.

## Reuse (unchanged)

- Registered physical target and dedicated candidate runtime
- TLS pin + `AMIGENT_TESTING` / `AMIGENT_READ_ONLY` / `AMIGENT_REQUIRE_TLS`
- Single-use authorisation and launch consumption
- Provider lifetime ≤ 120 s; operation ≤ 60 s
- Durable evidence + disposition; Observed provenance validation for non-fictional path

## Interpretation limits (after success)

Successful listing establishes that `RAM:` directory enumeration worked at the observation time only.

Do **not** infer: RAM: write usability; `T:` assignment from `RAM:T` presence; cleanup safety; verified operational baseline; EXEC / Area C readiness.

Keep actual directory contents local.

## Host enablement evidence

- Isolated TLS FakeAmiga rehearsal: `docs/discovery/fixtures/physical-stage2-prep/physical_list_verify.json`
- Cases: empty listing, populated listing (DIR opcode 24), wrong-path/recursive refusal, communications-failure hold, provider termination

## Explicit non-authorisation

Accepting this document does **not** mint a session, launch a provider, or enable physical contact.
