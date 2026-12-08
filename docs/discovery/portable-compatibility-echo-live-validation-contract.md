# Proposed live contract — common Echo portable validation

Status: **proposal only**. Not authorised. No live contact may proceed under
`PORTABLE_COMPATIBILITY_READINESS`. That offline readiness objective is
explicitly distinct from this proposed future live objective and never
authorises live physical contact.

## Objective id (future)

`PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION` (name indicative; exact id to be
sealed at authorisation time).

## Executable routes (actual)

| Lane | Adapter / entry | Admission |
| --- | --- | --- |
| Disposable | Registered `disposable_lifecycle` confined Echo path under host registry + `ManagedSession` | ADR-0014 registered disposable + loopback binding |
| Physical | `confined_echo_shell` (`PhysicalEchoShellAdapter`) | Sealed portable Echo binding resolving existing registration, disposition and issued session approval stores |

Common definition: `examples/tests/amiga_dos_echo_oracle_formal.json` via
`LifecycleRunner` (preparation, command delivery, output retrieval, cleanup,
resource measurement, durable evidence, independent assessment).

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
   successor), only after the disposable lane reaches an accepted stop criterion
   below.

No parallel execution, historical target reuse, automatic retry, Copy, or Sort.

## Explicit stop criteria

- **Disposable lane failure stops physical execution.** Any shared
  infrastructure, admission or evidence-integrity failure on the disposable
  lane must prevent physical contact; do not proceed to the physical lane.
- Disposable lane success (functional + lifecycle acceptance with durable
  evidence) is required before physical admission enablement is even considered
  under a separate live authorisation.
- Physical lane stop: functional oracle fail, cleanup observations missing /
  unbound / contradictory, reclaim outside 64-byte tolerance, absent /
  ambiguous / unrelated dedicated Shell, or authority refusal — terminate the
  objective without retry.
- Process termination must not be claimed where only window or command
  completion is observable.

## Shared requirements (both routes)

- Exact registered machine identity on sealed evidence (distinct logical
  consumer workload id permitted).
- Authoritative disposition store (no temporary demo store).
- Externally authorised objective grant; no consumer `objective_authorised`
  self-authorisation.
- Independent functional assessment of **observed** stdout/rc (never
  pre-assigned).
- Cleanup acceptance derived from retained observations of owned paths,
  baseline/final resources and route termination or quiescence — not from a
  caller boolean.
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
  binding that resolves independently from existing physical registration,
  disposition and issued-session-approval stores (no parallel authority
  system; no caller-sealed enablement/disposition).
- Requires the separately ratified confined Echo execution contract
  ([proposal](portable-compatibility-echo-execution-contract-proposal.md));
  existing `formal_observation`/`amiga_list` authority is insufficient.
- Fictional, simulated, path-verification and unit-test-nominal approvals are
  refused for real contact. Controlled offline transports do not confer
  `physical_contact_allowed`.
- Contact boundaries (`read_resources`, channel helper bind, execute route and
  supporting ops) require genuine physical authority for every non-loopback
  target; registered-disposable loopback protections retained.
- Dedicated ATEST-FW-only execution is **mandatory** under this contract (not
  an optional caller flag).
- `physical_admission_enabled` must be true under separate enablement
  authorisation before contact.
- ADR-0011 restricted discovery is **not** Echo authorisation.
- Dedicated ATEST-FW Shell only: verify existing Shell identity and ownership;
  refuse absent, ambiguous or unrelated Shells; **do not** create a replacement
  Shell; **do not** terminate a pre-existing dedicated Shell under this
  contract. Account for Shell residency inside the measured baseline.
- If required observations cannot be obtained through existing production
  AmiGent capabilities, report that limitation — do not invent acceptance.
- Baseline: explicitly measured and defensible; **do not** apply ADR-0015 or
  its AmigaOS 3.1 initialisation signature.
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
- Live contact under `PORTABLE_COMPATIBILITY_READINESS`.
