# `QUALIFIED_APPLICATION_LIFECYCLE_ACCEPTANCE`

> **Status:** **Closed** (2026-12-08). The authorised objective is complete,
> but the qualified-environment demonstration was **unsuccessful and
> incomplete**. Acceptance verdict: **`REJECTED`** with
> `qualified_environment` scope. No qualified execution environment, application
> acceptance or `FUNCTIONAL_PASS` was demonstrated.
>
> **Offline re-analysis (PR #48 revision):** retained run `d843fcbc` confirms
> that the live comparison crossed a temporary framework-workspace boundary.
> Equivalent-state initialisation is exactly Chip `1,040`, Fast `320`, total
> `1,360`. This confirms a measurement-boundary defect; it does not
> retrospectively pass the live run or qualify the environment.
>
> **Policy:** [`ADR-0015`](../adr/0015-execution-environment-initialisation-and-qualification.md)
> bounded adoption for the AmigaOS 3.1 disposable A4000 profile.
> **Proposal:** [`qualified-application-lifecycle-acceptance-proposal.md`](qualified-application-lifecycle-acceptance-proposal.md).
> **Pre-registered plan:** [`qualified-application-lifecycle-acceptance-plan.md`](qualified-application-lifecycle-acceptance-plan.md).

## 1. Objective and delivered contract

The objective implemented the bounded ADR-0015 profile while retaining
independent cold-start, initialisation, qualification, application-ready,
application lifecycle, disposition and teardown results. It did not introduce
an allowance for initialisation retention or change the 64-byte lifecycle
tolerance.

Offline work completed before live contact:

- the profile `Q-amigaos31-a4000-workbench-newshell`, with one explicit
  `I:newshell` initialisation and five required post-initialisation cycles;
- a digest-bound, once-only application-ready baseline admission;
- a simulated offline rehearsal, including rejection of repeated loss;
- same-session halt and cleanup rules;
- the qualified-scope acceptance evaluator and independent report sections;
- the evidence contract correction: historical nine-artefact records remain
  valid, current cold-baseline runs require ten artefacts, and qualified runs
  require the additional qualified-environment evidence;
- installed-package, source, target, grant, argument, process, endpoint and
  outside-session preflight checks.

The first live attempt exposed a missing package check. Commit `2890000`
strengthened preflight to import `PIL`, `PIL.Image` and `capstone` before any
launch. The second target's registered preflight passed at
`2890000b3c06e060a793836fd4c0dee7b3e84544`.

## 2. Live attempts

| Target | Run and session | Result | Disposition and teardown |
| --- | --- | --- | --- |
| `amigaos31-a4000-qualified-1` (`127.0.0.1:16812`) | Run `4398759e-f619-4e5b-981f-7115a11fa3ef`; session `disposable-amigaos31-a4000-qualified-1-04dbc8721bd9` | Halted before target application contact: `runner error: No module named 'PIL'` | **`TAINTED`**; `COMPLETED_TEARDOWN_VERIFIED` |
| `amigaos31-a4000-qualified-2` (`127.0.0.1:16813`) | Run `d843fcbc-38b7-4c5a-b9c1-812990b6e29b`; session `disposable-amigaos31-a4000-qualified-2-e43782f4c8e8` | Initialisation profile **`REJECTED`**; plan halted at `Q1I`; no application contact | **`TAINTED`** after cleanup verification failed; `COMPLETED_TEARDOWN_VERIFIED` |

Both authorised targets were used. No third target, reboot, recovery, hold
clearance or route substitution was attempted.

### 2.1 Target 1: host package and preflight defect

The target was provisioned only after the offline work was committed and its
registered preflight reported `live_launch_ready=true` at `8b71ec9`. The
qualification harness then failed on the host because AmiGent requires Pillow
and Capstone, but the original preflight did not import them.

This is a host-side package/preflight defect. The application and its lifecycle
were not contacted, so the attempt provides neither a qualification result nor
an application result. Preflight was corrected before the second target was
considered.

### 2.2 Target 2: recorded live result

| Result section | Evidence | Result |
| --- | --- | --- |
| Cold-start comparison | Chip `2,027,528`; Fast `7,528,872`; total `9,556,400` | **`REJECT`**; the cold discrepancy remains visible |
| Explicit initialisation (`I:newshell`) | After init: Chip `2,026,488`; Fast `7,528,184`; total `9,554,672`; retained Chip `1,040`, Fast `688`, total `1,728` | **`REJECT`** |
| Profile comparison | Reference signature: Chip `1,040`, Fast `320`, total `1,360`, each at ±64; alternative zero-retention branch also permitted | Neither branch matched: Fast `688` differs from `320` by `368`, and total `1,728` differs from `1,360` by `368` |
| Qualification cycles | Plan halted at `Q1I` before the five cycles | Incomplete / not executed after halt |
| Application-ready baseline | Admission requires a passing qualification | **`NOT_ESTABLISHED`** |
| Application lifecycle | No application-ready baseline existed | **`NOT_EXECUTED`** |
| Cleanup and disposition | Stage 8 cleanup verification failed | **`TAINTED`** |
| Teardown | Process tree terminated and endpoint freed | **`COMPLETED_TEARDOWN_VERIFIED`** |

The live implementation refused the reported Fast-memory retention under its
then-current boundary. Offline re-analysis shows that report was
boundary-defective, not a genuine initialisation-signature mismatch. The live
result and its **`REJECTED`** verdict nevertheless remain authentic records of
the code used during execution; they are not rewritten as a pass.

## 3. Offline measurement-boundary re-analysis

The retained `d843fcbc` prepare, execute and cleanup diagnostics were decoded
offline without launching an emulator or contacting a target. The following
are independently verified observations:

| Label | Chip free | Fast free | Total free | State note |
| --- | ---: | ---: | ---: | --- |
| `P0_after_baseline` | 2,027,528 | 7,528,872 | 9,556,400 | Cold baseline |
| `P2_after_parent` | 2,027,528 | 7,446,680 | 9,474,208 | Screen connection open; temporary |
| `P3_after_leaf_mkdir` | 2,027,528 | 7,446,560 | 9,474,088 | Workspace leaf created |
| `P4_after_marker_put` | 2,027,528 | 7,446,408 | 9,473,936 | Marker written |
| `P5_after_prepare` | 2,027,528 | 7,528,480 | 9,556,008 | Prepared workspace retained 392 Fast bytes |
| `E1_observation_only` | 2,027,528 | 7,528,480 | 9,556,008 | Equivalent pre-init state |
| `Q1I_after` | 2,026,488 | 7,528,160 | 9,554,648 | Observation's post-init reading |
| `K1` / `K2` / `K3` | 2,026,488 | temporarily lower | temporarily lower | Present; screen connection still open during cleanup |
| `K4_final_observation` | 2,026,488 | 7,528,552 | 9,555,040 | Equivalent cleaned state |

The measured deltas, rather than an assumed workspace size, establish the
boundary error:

| Comparison | Chip | Fast | Total | Interpretation |
| --- | ---: | ---: | ---: | --- |
| Prepare `P0` → `P5` / `E1` | 0 | −392 | −392 | Temporary framework workspace |
| Init `E1` → `Q1I_after` | −1,040 | −320 | −1,360 | Exact reference signature |
| Wrong live boundary `P0` → `Q1I_after` | −1,040 | −712 | −1,752 | Init plus workspace |
| Retained live report `P0` → `Q1I_settle` | −1,040 | −688 | −1,728 | Same defect class; settle was about 7,528,184 Fast |
| Cleanup `Q1I_after` → `K4` | 0 | +392 | +392 | Workspace released |
| Cold `P0` → `K4` | −1,040 | −320 | −1,360 | Exact reference signature at equivalent state |

The reported `368`-byte Fast discrepancy was therefore not a new
operating-system observation once equivalent states were compared. It was the
net artefact of including the measured 392-byte workspace footprint while the
live report used the neighbouring settle reading, 24 bytes above the
observation's post-reading.

Commit `c8d3629` on
`feature/qualified-application-lifecycle-acceptance` corrects the code to:

- prepare no application workspace before environment qualification;
- assess initialisation from the post-prepare observation boundary;
- keep the cold `P0` → final-cleanup comparison independent;
- assess residual workspace release against the observed prepare footprint;
- retain a durable halt after the first failing post-init assessment.

This correction has offline regression coverage only. No target was contacted
to validate it live, and it does not establish a qualified environment.
Sanitised source-bound evidence is retained in
[`fixtures/qualified-application-lifecycle-acceptance/`](fixtures/qualified-application-lifecycle-acceptance/).

## 4. Acceptance verdict

The evidence-derived verdict is **`REJECTED`** with
`qualified_environment` scope:

- cold-start comparison: **`REJECT`**;
- explicit initialisation: **`REJECT`**;
- qualification: incomplete and not executed after the mandatory halt;
- application-ready baseline: **`NOT_ESTABLISHED`**;
- application lifecycle: **`NOT_EXECUTED`**;
- final disposition: **`TAINTED`**, with teardown independently verified.

There is no qualified execution environment, application acceptance or
`FUNCTIONAL_PASS` to carry into a later application objective. The historical
halt remains valid as the outcome produced by the defective boundary, while
the offline diagnosis attributes the apparent signature discrepancy to the
framework rather than to a new operating-system allocation.

## 5. Preservation and safety

| Item | Result |
| --- | --- |
| Installed authority anchor | Present; SHA-256 `d4fa3f88a2c62d2eff4c67940595014360d172f228aea225e36c4df782373577` before and after |
| Registered-target records | All 12 records listed and byte-digest unchanged |
| Complete disposition record set | All 14 records found under the authoritative host-state roots listed and byte-digest unchanged, including the legacy preserved record and physical-target record |
| Protected `indep-8` record | SHA-256 `505611b38bd59b2967d9ec7458f42fbef391afda113a0991bb76ff3bab130a19` before and after |
| Protected `indep-9` record | SHA-256 `d6567df3876530fa78cd24f4b90d8b4fbbbd41af5b521212201279a6e97465a6` before and after |
| Protected `indep-10` record | SHA-256 `5f45543fa8ae083bf1990f6d29af48ec263b47814f4c3fa06f134c1b13d6e08f` before and after |
| Qualified targets | `qualified-1` and `qualified-2` remain byte-digest unchanged and **`TAINTED`**, bound to runs `4398759e` and `d843fcbc` respectively |
| Historical closeout fixtures | Existing `live-outcome-summary.json` and `preflight-dry-run.json` retained byte-for-byte |
| Reclaim tolerance | 64 bytes, unchanged |
| Release tags | Local and remote `v0.1.0rc1` (`a2c483e` → `43efdd7`) and `v0.1.0rc2` (`6c5259a` → `468cf49`) unchanged |
| Target budget | Two of two authorised targets used; no further target provisioned |
| Emulator lifecycle | Both sessions report verified teardown; endpoints freed; zero WinUAE processes before and after offline packaging |

Historical verdicts and holds are unchanged. Neither target was recovered or
contacted after becoming `TAINTED`. The complete before/after digest list is in
[`protected-state-comparison.json`](fixtures/qualified-application-lifecycle-acceptance/preservation/protected-state-comparison.json).

## 6. Disposition and next work

The measurement-boundary hypothesis is confirmed. Ownership and legitimacy of
the underlying 1,360-byte first-use signature remain unchanged from ADR-0015:
the bounded profile does not classify it as benign.

Any fresh live qualification attempt requires a new authorised objective and
target budget. No application testing should proceed on the assumption that
the current environment is qualified, and the historical live **`REJECTED`**
result remains unchanged.

