# PORTABLE_COMPATIBILITY_READINESS — offline record

Status: **offline gates exercised; genuine physical Echo contact BLOCKED** —
live validation **not** authorised. Review PR only; do not merge without further
authorisation.

## Objective

- Id: `PORTABLE_COMPATIBILITY_READINESS`
- Kind: strictly offline (never authorises live contact)
- Common workload: `examples/tests/amiga_dos_echo_oracle_formal.json`
  (`C:Echo ATEST_ORACLE_OK` → exact normalised stdout + rc 0)
- R3_COPY Copy evidence retained; Sort outcomes preserved; neither repeated

## Readiness classification

| Dimension | Classification |
| --- | --- |
| Offline refusal gates (disabled, held, foreign, consumed, fictional, simulated, bad command, legacy demo, CLI) | pass |
| Dual-path LifecycleRunner offline (disposable adapter + physical offline-sim) | pass (controlled transports; offline observations) |
| Genuine physical contact authority | **BLOCKED** — existing issuer policy has no ratified confined Echo execution contract (`PERMITTED_OPERATIONS` / `formal_observation`=`amiga_list` only). See [`portable-compatibility-echo-execution-contract-proposal.md`](portable-compatibility-echo-execution-contract-proposal.md). |
| Live validation | not authorised |

Fictional / simulated / path-verification / unit-test-nominal approvals are
refused for `physical_contact_allowed`. Controlled transports do not confer
real contact permission. Offline simulated execution is sealed separately.

## Offline results

| Gate | Result |
| --- | --- |
| Disabled physical admission refused | pass |
| Held disposition refused | pass |
| Missing / foreign / consumed / malformed session authority refused | pass |
| Fictional / simulated issuance refused for real contact | pass |
| Unauthorised command refused | pass |
| Unrelated operations refused | pass |
| Legacy demo self-authorisation refused | pass |
| CLI `confined_echo_shell` without `registered_target` refused | pass |
| `PORTABLE_COMPATIBILITY_READINESS` never authorises live contact | pass |
| Non-loopback without genuine authority / without offline-sim seal | refused; zero transmissions |
| Dedicated ATEST-FW Shell mandatory for portable Echo contract | pass |
| Dual-path LifecycleRunner + controlled transports | disposable + physical offline-sim; runner evidence; incorrect output / retained staging / excess reclaim / missing evidence / foreign identity / invalid authority exercised |
| Cleanup | observations collected at lifecycle/execute boundaries; 64-byte tolerance; process termination not claimed from window/command completion |
| Physical host inspection | contact-disabled; CLEAN ≠ authorisation; no recovery merely because admission is disabled |
| WinUAE | zero |

Evidence / fixtures:
[`fixtures/portable-compatibility-readiness/`](fixtures/portable-compatibility-readiness/)
(including `offline-dual-path-assessments.json`, explicitly offline observations).

## Physical readiness (inspection)

[`fixtures/portable-compatibility-readiness/physical-readiness-inspection.json`](fixtures/portable-compatibility-readiness/physical-readiness-inspection.json)

`apollo-v4-sa-phys-1` has `physical_admission_enabled: false` and disposition
CLEAN. This is **contact-disabled**, not an active recovery hold.

## Proposed live contract

See
[`portable-compatibility-echo-live-validation-contract.md`](portable-compatibility-echo-live-validation-contract.md)
and the Echo execution contract proposal above. Future budget: ≤1 fresh AmigaOS
3.1 disposable then ≤1 bounded physical ApolloOS session, sequential, only after
the Echo execution contract is ratified and disposable-lane stop criteria allow
physical execution. **Not authorised by this objective.**
