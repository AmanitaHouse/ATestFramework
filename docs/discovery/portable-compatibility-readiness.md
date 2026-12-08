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
| Missing / foreign / consumed / malformed session authority refused | pass |
| Mismatched target / endpoint / TLS identity refused | pass |
| Unauthorised command refused | pass |
| Unrelated operations refused | pass |
| Legacy demo self-authorisation refused | pass (`tools/_run_physical_echo_cli_demo.py`, `demo_portable_real_targets.py`) |
| CLI `confined_echo_shell` without `registered_target` refused | pass |
| `PORTABLE_COMPATIBILITY_READINESS` never authorises live contact | pass (distinct from proposed LIVE objective) |
| Non-loopback contact without genuine authority | refused with zero transport transmissions |
| Dedicated ATEST-FW Shell only (no NewShell/EndShell) | pass; absent Shell refused |
| Dual-path LifecycleRunner + controlled transports | observed stdout/rc on both intended routes; incorrect output / retained staging / excess reclaim / missing evidence / invalid authority rejected |
| Cleanup acceptance | derived from retained observations (not a caller boolean); 64-byte tolerance; process termination not claimed from window/command completion alone |
| Physical host inspection | contact-disabled; CLEAN ≠ authorisation; no recovery merely because admission is disabled |
| WinUAE | zero |

Evidence / fixtures:
[`fixtures/portable-compatibility-readiness/`](fixtures/portable-compatibility-readiness/)
(including `offline-dual-path-assessments.json`, explicitly offline observations).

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
