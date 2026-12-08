# Proposal — Portable Compatibility Readiness (Phase 5)

Status: **operator-amended proposal** (offline objective authorised
2026-12-08 as `PORTABLE_COMPATIBILITY_READINESS`).  
Epistemic class: **proposal / authorised offline objective**. No live
disposable or physical contact is authorised by this document.

## Purpose

Prepare **common workload** compatibility testing across Commodore AmigaOS 3.1
(disposable) and ApolloOS (physical) by reusing the existing formal Echo
definition — not by pairing dissimilar platform-specific application workloads.

## Context (independently verified / operator-accepted)

- AmigaOS 3.1 sealed `C:Copy` under
  `MULTI_APPLICATION_LIFECYCLE_VALIDATION_R3_COPY` (run `5da95ea3`; PR #56
  merged) remains the substantive AmigaOS application result. **Do not repeat
  Copy** under this objective.
- Historical Sort outcomes (`b1b6a333`, `0f2dd259` with REJECTED acceptance)
  are preserved. **Do not repeat Sort.**
- Phase 3c historically exercised confined ApolloOS Echo and disposable
  observation; that demonstration used `objective_authorised=True` and a
  temporary disposition store and is **not** current authoritative admission.
- ADR-0011's restricted discovery contract is **not** authorisation for ordinary
  Echo execution. Formal observation leases remain list-observation only.
- `PhysicalEchoShellAdapter.verify_cleanup` returning unconditional success is
  **not** sufficient independent cleanup evidence.
- ADR-0015 is bounded to AmigaOS 3.1 disposable qualification and does **not**
  apply to ApolloOS. ApolloOS NewShell cycles are known-lossy (~53 KiB).
- Physical target `apollo-v4-sa-phys-1`: registration present;
  `physical_admission_enabled: false`; disposition CLEAN with
  `recovery_verified: false`. CLEAN does **not** authorise contact.
- Reclaim clamp remains `ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES = 64`.

## Common compatibility workload

| Field | Value |
| --- | --- |
| Definition | `examples/tests/amiga_dos_echo_oracle_formal.json` |
| Command | `C:Echo ATEST_ORACLE_OK` |
| Functional contract | exact normalised stdout `ATEST_ORACLE_OK` and return code `0` |
| Routes | platform-specific adapters permitted; equivalent independently verifiable functional **and** resource-accounting requirements retained |

Copy-on-AmigaOS paired with Echo-on-ApolloOS is **not** treated as common
workload compatibility.

## Authorised objective (exact id)

`PORTABLE_COMPATIBILITY_READINESS`

### Kind

**Strictly offline.** Reuse existing mechanisms; implement the smallest
necessary readiness corrections; Host CI offline gates. No live grants, no new
target authority, no emulator launch, provisioning, physical contact, hold
clearance, historical recovery, production AmiGent upgrade, unrestricted EXEC,
firewall changes, authority re-establishment or release publication.

### Future live budget (NOT authorised here)

Strictly sequential, separate ADR-0012 authorisation required:

1. At most **one** fresh AmigaOS 3.1 disposable — common Echo definition.
2. At most **one** bounded physical ApolloOS session — same Echo definition.

## Offline readiness requirements

1. Bind the confined Echo route to a genuine, externally authorised physical
   session model: exact registered identity, authoritative disposition, bounded
   operations and durable evidence — without enabling live admission.
2. Offline refusal of: disabled admission; held disposition; missing or foreign
   session authority; mismatched target identity; unauthorised command;
   unrelated operations. Legacy demo entry points must not bypass these gates.
3. Drive the shared Echo definition through both intended adapter paths with
   controlled offline helpers; independently verify output and return code;
   retain target/session/objective/run identity; define route-specific
   ownership, termination, cleanup and resource observations.
4. Physical route: explicitly measured and defensible baseline; account for any
   pre-existing dedicated Shell residency; do not create another Shell or hide
   retained allocations; do not assume ADR-0015. Tolerance remains 64 bytes.
5. Genuine offline runner→evidence→assessment regressions. Distinguish
   **functional success** from **lifecycle acceptance**. Do not claim equivalent
   live platform behaviour from simulated observations.

## Physical readiness (inspection only under this objective)

Routine host-side inspection of registration, admission and disposition records
determines whether the physical target is merely contact-disabled or requires
recovery. Report only genuine unavoidable operator prerequisites for a later
live objective. Do not request repeated telemetry already available through
authorised discovery. Retain ADR-0011 autonomous bounded discovery and
ADR-0012 objective-level authorisation.

## Acceptance criteria (offline)

1. Closeout corrections and this amended proposal landed; CI green.
2. Offline readiness implementation demonstrates refusals, dual-path Echo
   assessment wiring and a proposed common Echo live validation contract.
3. R3_COPY evidence and both Sort outcomes preserved without rewrite.
4. Phase 5 remains in progress; no live validation commenced.

## Explicitly out of scope until separately authorised

- Live disposable or physical Echo validation.
- Copy or Sort re-execution.
- Enabling `physical_admission_enabled`, hold clearance, recovery, or new
  authority.
- Merging the readiness **implementation** PR without further authorisation.
