# `COMMON_ECHO_DISPOSABLE_LIVE_VALIDATION`

> **Status:** **Closed** (2026-12-13). The one authorised attempt is complete.
> Verdict: **`REJECTED`**. The live budget is exhausted. Qualification halted
> at `Q1I`. The resident Echo application was not contacted. Target
> `amigaos31-a4000-echo-1` remains **`TAINTED`**. Teardown is
> **`COMPLETED_TEARDOWN_VERIFIED`**. Application functional acceptance and
> application reclamation-defect detection were not demonstrated.
>
> **Execution revision:** `dcf6de771418beca8c9560f9d675210cafc9ea04`
> (tree `6f8ad3e4a70b53174b170ef3be9ef9a8c2117bcd`), the squash merge of
> Pull Request #62. Development package `0.1.0rc4.dev0`. Non-editable wheel
> SHA-256 `e67c8286ce2913ea347cd2ba9db181d6389dccf23387176e23102a7b0d0e18cf`
> (509,355 bytes).
>
> **Evidence:** [`fixtures/common-echo-disposable-live-validation/`](fixtures/common-echo-disposable-live-validation/MANIFEST.json).
> Offline integration:
> [`common-echo-disposable-lifecycle.md`](common-echo-disposable-lifecycle.md).

## 1. Authorised budget

One fresh Commodore AmigaOS 3.1 disposable target, one ADR-0015 qualification
sequence, and one resident Echo application lifecycle. No retry and no
replacement target. No physical target contact.

| Item | Identity |
| --- | --- |
| Target | `amigaos31-a4000-echo-1` |
| Endpoint | `127.0.0.1:16823` |
| Objective | `COMMON_ECHO_DISPOSABLE_LIVE_VALIDATION` |
| Qualification plan | `Q-amigaos31-a4000-workbench-newshell` |
| Application command | `Echo ATEST_ORACLE_OK` |
| Application operation | `observe_application_lifecycle` |
| Run | `0277f5b2-6da1-4996-8e60-32b85c3db8c5` |
| Managed session | `disposable-amigaos31-a4000-echo-1-21301af35027` |
| WinUAE SHA-256 | `f3e55700fd811cd543fdfebf6c3221cfaa3d385828f110c6d3eb534c64503123` |
| Configuration SHA-256 | `f1e45afb5e2defaec7a2f717f4ce9dbbe6736d720fca523c92ae4c79b1c139d7` |
| Kickstart ROM SHA-256 | `71236ed62c85394a3ad7d0d8d65405bac7a10083e06ba6b82120dacc7a00fe9a` |
| `amigentd` SHA-256 | `6d5f6d0e9e91b37eeb75c1d5fd379781826e587d82bd93fbf414656bd5d8466a` |

The grant's only application command is `Echo ATEST_ORACLE_OK`. `NewShell` and
`C:Avail` are qualification commands for that plan. Tolerance remains 64 bytes.
The provisioner copied 363 files from the clean Commodore source and refused a
source that contains disk `C/Echo`. Absence of `DH0/C/Echo` on the clone is a
host-backed directory observation of that path, taken before the workload and
again after teardown. It is not a completed live AmigaDOS listing. No
substitute `C:Echo` was installed.

## 2. Preflight

The consumer interpreter was a non-editable install of the wheel above.
`atestframework.__version__` was `0.1.0rc4.dev0`, and the module loaded from
that virtual environment.

The first registered preflight refused launch because AmiGent declares
`mcp>=1.2,<2` and the environment had `mcp` 2.3.0. That check was left in
force. After installing `mcp` 1.30.0, which satisfies the declaration, the
second preflight reported `live_launch_ready=true` and `emulator_launched=false`.

That passing preflight verified the host admission anchor, the new registration,
the Echo grant, an exclusive listener-free endpoint, a clean `HEAD` equal to
`dcf6de771418beca8c9560f9d675210cafc9ea04`, and zero WinUAE processes. An
outside-managed-session probe was refused before contact:

`managed session verification failed for 'amigaos31-a4000-echo-1': ATEST_MANAGED_SESSION_RECORD not set`

## 3. Qualification result

Disposition before qualification was `CLEAN` and admissible. WinUAE was launched
only through the managed-session provider. The plan halted before the
application phase:

`qualification plan 'Q-amigaos31-a4000-workbench-newshell' halted: Q1I: initialisation profile rejected (initialisation retention matches neither the reference signature nor the explicit zero-retention branch)`

| Reading | Chip free | Fast free | Total free |
| --- | ---: | ---: | ---: |
| Profile cold | 2,027,528 | 7,528,808 | 9,556,336 |
| After initialisation | 2,026,488 | 7,528,576 | 9,555,064 |
| Retained | 1,040 | 232 | 1,272 |
| Reference signature | 1,040 | 320 | 1,360 |

Zero-retention is false. The profile records
`reference_signature_is_reclaim_allowance=false`. The prescribed initialisation
boundary is `E1_observation_only` to `Q1I_after`. That retained interval is
Chip `1,040`, Fast `232`, total `1,272`, so the initialisation verdict remains
`REJECT`. This reconciliation does not assign the intervals to a common
allocation owner, and it does not treat the arithmetic as a demonstrated cause.

The retained timeline in `08_cleanup.json`, using free-memory subtraction
(earlier reading minus later reading), is:

| Label | Chip free | Fast free | Total free |
| --- | ---: | ---: | ---: |
| `P0_after_baseline` (Stage 3 / P0) | 2,027,528 | 7,528,872 | 9,556,400 |
| `E1_observation_only` | 2,027,528 | 7,528,808 | 9,556,336 |
| `Q1I_after` | 2,026,488 | 7,528,576 | 9,555,064 |
| `K4_final_observation` | 2,026,488 | 7,528,552 | 9,555,040 |

| Interval | Chip | Fast | Total |
| --- | ---: | ---: | ---: |
| P0 to E1 | 0 | 64 | 64 |
| E1 to `Q1I_after` | 1,040 | 232 | 1,272 |
| `Q1I_after` to K4 | 0 | 24 | 24 |
| P0 to K4 | 1,040 | 320 | 1,360 |

The 64-byte Fast drop from P0 to E1 is the reading already present at
`P1_settling#2` and held through E1. Adding the three successive intervals
gives Chip `1,040`, Fast `320` and total `1,360`, the same figures as P0 to K4.
That final cold-to-cleanup retention equals the historical reference signature.
It does not replace the prescribed E1 to `Q1I_after` measurement. P0 and K4 are
not substituted for that boundary.

The qualification stability record has an empty cycle list, reason
`missing readings`, and verdict `INCOMPLETE`. Its overall qualification verdict
is `REJECT`. The independent cold-start comparison uses the P0 reading and the
K4 reading: delta Chip `-1,040`, Fast `-320`, total `-1,360`; verdict `REJECT`.

The run result is functional `NOT_EXECUTED`, infrastructure `SETUP_FAILED`,
cleanup `CLEANUP_FAILED`. The consumer halt reason is `qualification did not
pass; application phase not contacted`. No application-ready baseline was
sealed and `Echo ATEST_ORACLE_OK` was not executed. No separate Echo process is
claimed.

`K4_final_observation` is present, with the free-memory reading in the table
above. The profile text `fresh post-cleanup memory observation is missing` is
the existing combined diagnostic. It is emitted when the K4 reading is absent
or when the last required qualification-cycle reading is absent. On this run
the K4 reading is present and `Q2C5_after` is absent, so the missing input is
the final qualification-cycle comparison reading. The original runner result,
profile verdict, retained artefacts and `TAINTED` disposition are unchanged.
The taint run is `0277f5b2-6da1-4996-8e60-32b85c3db8c5` and the recorded reason
is `cleanup verification failed`.

## 4. Post-taint refusal and teardown

After the session ended, host-side `verify-prelaunch` for target
`amigaos31-a4000-echo-1` and objective
`COMMON_ECHO_DISPOSABLE_LIVE_VALIDATION` exited `1` and did not launch an
emulator. The retained stdout is:

```json
{
  "status": "refused",
  "target": "amigaos31-a4000-echo-1",
  "reason": "pre-launch admission refused for 'amigaos31-a4000-echo-1': target amigaos31-a4000-echo-1 blocked by authoritative disposition TAINTED: cleanup verification failed"
}
```

The managed-session teardown report is verified. Process `53468` and its
descendants are gone, `127.0.0.1:16823` was released, `TeardownReport.verified`
is true, and the session status is `COMPLETED_TEARDOWN_VERIFIED`. A later
process check found no WinUAE process.

## 5. Preservation

Historical registry records are unchanged. The only registry addition is
`targets/amigaos31-a4000-echo-1.json`. Seventeen historical disposition records
are unchanged. `amigaos31-a4000-indep-1` had no disposition target file before
this run and still has none; its registration record is unchanged. The host
admission anchor SHA-256 remains
`d4fa3f88a2c62d2eff4c67940595014360d172f228aea225e36c4df782373577`.

Published tags are unmoved: `v0.1.0rc1` `a2c483e9` (peeled `43efdd77`),
`v0.1.0rc2` `6c5259a9` (peeled `468cf49d`), and `v0.1.0rc3` `3efce446` (peeled
`be115b8`). No release was published. Phase 5 remains in progress. Physical
Echo contact, formal Sort acceptance and FreeArgs validation were not started.
