# Acceptance evidence — genuine disposable WinUAE lifecycle observation

> **Status:** Prepared for operator review (independently verified disposable run).  
> **Objective:** `GENUINE_DISPOSABLE_LIFECYCLE_OBSERVATION`  
> **Target:** Disposable WinUAE AmigaOS 3.1 (shell-route AmiGent loopback).  
> **Not claimed:** Physical ApolloOS; ApolloExplorer resume; FakeAmiga acceptance.

## Verified run

| Field | Value |
| --- | --- |
| Run id | `d21072d1-9b6c-4df1-963a-ba6a452b2efb` |
| Functional | PASS |
| Infrastructure | COMPLETED |
| Cleanup | CLEAN |
| Target disposition | CLEAN |
| Post-runner artefact reload | ok (9 artefacts; digests re-verified) |
| Harness | `tools/run_disposable_lifecycle_acceptance.py` |

Local (excluded) report path:
`.atestframework/host-state/disposable-lifecycle-acceptance/GENUINE_DISPOSABLE_LIFECYCLE_REPORT.json`

## Workload (application-independent)

1. Prepare: acquire `RAM:atest/lifecycle-disposable/` + owned marker (verified acquisition artefact).
2. Execute: locked `C:Echo ATEST_ORACLE_OK` via confined Shell-route; retain raw artefacts for health, termination, filesystem, resources with run/target/stage binding; semantic fields validated against evidence.
3. Cleanup: authorised `rmdir` of owned path only.
4. Post-cleanup final verification + durable persist.
5. After runner exit: reload durable artefact store from disk and re-verify digests.

## Observations demonstrated

| Domain | Independent observation | Raw artefact |
| --- | --- | --- |
| Process termination | Echo Shell-route rc/stdout/steps; tasks() confirms Echo absent | `process_termination` |
| Target health | screen_text Software Failure / Guru tokens absent | `target_health` |
| Ownership / filesystem | list of owned path; cleanup removes it | `filesystem` |
| Resources | sysinfo free_bytes vs framework baseline within sealed clamp | `resources` |

## Investigation notes (reclaim clamp)

Disposable Echo Shell-route (NewShell open/close + staging) produces tens-of-KB
`free_bytes` jitter versus stage-3 baseline. Owned-path reclaim is verified by
filesystem absence; absolute free_bytes reclaim uses a sealed clamp of
**65536** bytes for this disposable objective only (`ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES`).
This is recorded as an independently measured disposable property — not ignored.

## Explicit exclusions

- FakeAmiga / offline fixtures did **not** satisfy this acceptance.
- No ApolloExplorer execution.
- No physical ApolloOS contact.
- No unrestricted EXEC; no catalogue expansion; `v0.1.0rc1` unmoved.
