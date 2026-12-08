# PORTABLE_COMPATIBILITY_READINESS — offline record

Status: **offline readiness complete (review PR)** — live validation **not**
authorised.

## Objective

- Id: `PORTABLE_COMPATIBILITY_READINESS`
- Kind: strictly offline
- Common workload: `examples/tests/amiga_dos_echo_oracle_formal.json`
  (`C:Echo ATEST_ORACLE_OK` → exact normalised stdout + rc 0)
- R3_COPY Copy evidence retained; Sort outcomes preserved; neither repeated

## Offline results

| Gate | Result |
| --- | --- |
| Disabled physical admission refused | pass |
| Held disposition refused | pass |
| Missing / foreign session authority refused | pass |
| Mismatched target identity refused | pass |
| Unauthorised command refused | pass |
| Unrelated operations refused | pass |
| Legacy demo self-authorisation refused | pass (`tools/_run_physical_echo_cli_demo.py`, `demo_portable_real_targets.py`) |
| CLI `confined_echo_shell` without `registered_target` refused | pass |
| Dual-path offline Echo (simulated + confined helper) | functional success on both; lifecycle acceptance distinguished |
| Unconditional `verify_cleanup` | no longer treated as independent cleanup evidence |
| Physical host inspection | contact-disabled; CLEAN ≠ authorisation |
| WinUAE | zero |

Evidence / fixtures:
[`fixtures/portable-compatibility-readiness/`](fixtures/portable-compatibility-readiness/).

## Physical readiness (inspection)

[`fixtures/portable-compatibility-readiness/physical-readiness-inspection.json`](fixtures/portable-compatibility-readiness/physical-readiness-inspection.json)

`apollo-v4-sa-phys-1` has `physical_admission_enabled: false` and disposition
CLEAN with `recovery_verified: false` from historical host-mapping
reconciliation. This is **contact-disabled**, not an active recovery hold.
Enabling admission and issuing session authority remain separate
authorisations. No telemetry re-collection requested from the operator.

## Proposed live contract

See
[`portable-compatibility-echo-live-validation-contract.md`](portable-compatibility-echo-live-validation-contract.md).
Future budget: ≤1 fresh AmigaOS 3.1 disposable then ≤1 bounded physical
ApolloOS session, sequential. **Not authorised by this objective.**
