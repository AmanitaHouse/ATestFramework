# Proposed live contract — common Echo portable validation

Status: **proposal only**. Not authorised. No live contact may proceed under
`PORTABLE_COMPATIBILITY_READINESS`.

## Objective id (future)

`PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION` (name indicative; exact id to be
sealed at authorisation time).

## Common workload

| Field | Value |
| --- | --- |
| Definition | `examples/tests/amiga_dos_echo_oracle_formal.json` |
| Command | `C:Echo ATEST_ORACLE_OK` |
| Functional pass | exact normalised stdout `ATEST_ORACLE_OK` and return code `0` |
| Tolerance | `ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES = 64` (unchanged) |

## Target budget (strictly sequential)

1. At most **one** fresh AmigaOS 3.1 disposable A4000.
2. At most **one** bounded physical ApolloOS session (`apollo-v4-sa-phys-1` or
   successor), only after disposable lane completes or is preserved as a
   terminal failure without retry.

No parallel execution, historical target reuse, automatic retry, Copy, or Sort.

## Shared requirements (both routes)

- Exact registered machine identity on sealed evidence (distinct logical
  consumer workload id permitted).
- Authoritative disposition store (no temporary demo store).
- Externally authorised objective grant; no consumer `objective_authorised`
  self-authorisation.
- Independent functional assessment of stdout/rc.
- Route-specific ownership, termination, cleanup and resource observations.
- Distinguish **functional success** from **lifecycle acceptance**.
- Durable evidence retaining target, session, objective and run identities.

## AmigaOS 3.1 disposable route

- Adapter: registered `disposable_lifecycle` / confined Echo path under host
  registry + ManagedSession.
- Qualification: ADR-0015 profile may apply to the disposable lane only when
  the live objective explicitly requires a qualified application-ready
  baseline; cold-start Echo-only remains an alternative if authorised.
- Cleanup: real reclaim verification (not unconditional adapter pass).
- Teardown: verified; zero WinUAE.

## ApolloOS physical route

- Adapter: `confined_echo_shell` bound via sealed portable Echo physical
  binding to issued session authority and authoritative disposition.
- `physical_admission_enabled` must be true under separate enablement
  authorisation before contact.
- ADR-0011 restricted discovery is **not** Echo authorisation.
- Baseline: explicitly measured and defensible; account for any pre-existing
  dedicated Shell residency inside the measured boundary; **do not** create
  another Shell; **do not** apply ADR-0015 or its AmigaOS 3.1 initialisation
  signature.
- Cleanup: independent evidence required; unconditional `verify_cleanup`
  success is insufficient for lifecycle acceptance.

## Operator prerequisites (genuine / unavoidable)

1. ADR-0012 authorisation of the live objective and sequential budget.
2. Explicit physical admission enablement (currently false) — CLEAN alone is
   insufficient; not a recovery-hold clearance on the inspected CLEAN target.
3. Issued real session approval for ordinary Echo execution.
4. Site readiness (no concurrent AmiGent clients); no production AmiGent
   upgrade or firewall changes unless separately authorised.
5. Declared physical baseline measurement plan including dedicated Shell
   residency accounting.

## Out of scope

- Repeating R3_COPY Copy or historical Sort.
- Hold clearance / historical recovery / authority re-establishment unless a
  future inspection shows an actual held disposition requiring it.
- Unrestricted EXEC / Area C / FreeArgs / release publication.
