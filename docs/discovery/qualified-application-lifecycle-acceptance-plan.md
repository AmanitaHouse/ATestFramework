# Qualified application lifecycle acceptance — live plan

> **Status:** **Closed** (2026-12-08). The two-target budget is exhausted. The
> objective completed with an unsuccessful and incomplete demonstration;
> acceptance verdict **`REJECTED`** with `qualified_environment` scope. No
> qualified environment, application acceptance or `FUNCTIONAL_PASS` was
> demonstrated. Full record:
> [`qualified-application-lifecycle-acceptance.md`](qualified-application-lifecycle-acceptance.md).
>
> **Primary target outcome (2026-12-08):** `amigaos31-a4000-qualified-1`
> (`127.0.0.1:16812`) was provisioned after committed offline work and a
> registered-target preflight that reported `live_launch_ready=true`. The
> ManagedSession launched, then the qualification run halted with
> `runner error: No module named 'PIL'`. The target disposition is
> **TAINTED**; teardown verified; application phase not contacted; protected
> records for `indep-8`/`indep-9`/`indep-10` unchanged. This is a host-side
> package/preflight defect (AmiGent requires Pillow and Capstone; see the
> consumer README), not a qualification or application result. Contact with
> `qualified-1` ceased. Commit `2890000` corrected the preflight to require
> those imports before launch.
>
> **Second target outcome:** `amigaos31-a4000-qualified-2`
> (`127.0.0.1:16813`) passed the corrected registered preflight, then retained
> Chip `1,040`, Fast `688`, total `1,728` during `I:newshell`. This matched
> neither the reference signature (`1,040` / `320` / `1,360`, ±64) nor the
> zero-retention branch. The profile rejected the initialisation and halted
> before qualification cycles, application-ready baseline or application
> contact. Cleanup verification failed; disposition **`TAINTED`**; teardown
> verified and endpoint freed.
>
> **Offline re-analysis for PR #48:** retained `d843fcbc` evidence confirms
> that the live profile compared the cold baseline with an initialisation
> result that still included the temporary framework workspace. Equivalent
> states give the exact reference signature: Chip `1,040`, Fast `320`, total
> `1,360`. Commit `c8d3629` corrects that boundary offline. The live
> **`REJECTED`** outcome, both `TAINTED` holds and the exhausted target budget
> remain unchanged; no environment is now claimed as qualified.

## 1. Fixed scope and budget

- At most **two** fresh independently provisioned AmigaOS 3.1 A4000 targets.
- One `ManagedSession` and one boot per target; no parallel sessions and no
  recovery or hold clearance.
- Qualification plan:
  `Q-amigaos31-a4000-workbench-newshell` (`I:newshell`, then
  `C:newshell:5`).
- Application workload: the existing independent-consumer `C:Avail`
  application lifecycle.
- Application reclaim tolerance: **64 bytes**, measured from the sealed
  application-ready baseline. The cold comparison is reported separately.

## 2. Primary target sequence

1. Run the installed-package preflight against the selected interpreter,
   registered target and intended harness arguments. Any failed check halts
   before launch.
2. Launch the target only through `atestframework.session.cli run`.
3. Capture and durably retain the unchanged cold Stage 3 reading and its live
   provenance.
4. Execute the plan's one explicit initialisation cycle. Assess the
   total/Chip/Fast result against the bounded profile. A rejection stops:
   there is no application-ready reading and no application contact.
5. Execute all five post-initialisation cycles. Each requires complete
   observations, per-cycle and cumulative total/Chip/Fast variation no greater
   than 64 bytes, no downward drift, and no retained framework resource.
   Any failure stops before the application phase.
6. Verify qualification cleanup. The profile may accept its pre-registered
   initialisation signature, but workspace cleanup, unexpected post-
   qualification retention and incomplete observations still fail and taint.
   Preserve the cold comparison without converting it into an application
   reclaim allowance.
7. Capture a fresh live application-ready reading. Seal it once against the
   qualification evidence, profile, target, route, objective, boot and
   `ManagedSession`; retain it beside the cold evidence.
8. Run the existing independent-consumer `C:Avail` lifecycle and verify
   cleanup/reclaim against the application-ready reading at 64 bytes. Report
   the cold delta independently.
9. End the managed session and require verified process-tree termination and
   a completely free endpoint. Teardown failure rejects the objective.

## 3. Decision branches and second target

The second target is not a general retry.

- If target 1 produces a complete qualified `FUNCTIONAL_PASS`, target 2 may be
  used only to reproduce that result under the identical committed plan and
  harness revision.
- If target 1 produces a complete, non-infrastructure negative result, target
  2 may be used only to validate that same observed negative condition under
  the identical plan.
- If target 1 reveals an implementation, invocation, package, preflight or
  provisioning error, stop. Correct and re-register the plan before any
  remaining target is considered; do not relabel the second target as a retry.
- No branch permits a third target, a reboot, recovery, hold clearance, route
  substitution, command substitution or tolerance change.

## 4. Preflight checklist

The write-once invocation JSON must record:

1. exact non-editable wheel provenance, archive digest, byte-for-byte package
   source match, clean expected Git commit and imported `atestframework`
   location;
2. required imports and host execution capability, including AmiGent host-side
   dependencies `PIL`/`PIL.Image` and `capstone` (refuse launch if absent);
3. the AmiGent source directory containing `amigent/__init__.py`, with the
   imported module resolving beneath that directory;
4. valid registered-target configuration (or the committed dry template before
   provisioning), loopback endpoint and authoritative disposition path;
5. exact objective, qualification plan, required capabilities, permitted
   operations and commands;
6. installed host admission authority presence and authoritative registry;
7. writable, valid authoritative disposition storage;
8. the expected outside-`ManagedSession` refusal before contact;
9. validated harness arguments;
10. no WinUAE process and no listener on the selected endpoint. An unrelated
    process or listener is reported and never killed.

## 5. Halt and disposition rules

- `TAINTED` or `RECOVERY_REQUIRED` at any point stops all further target
  contact. This objective performs no recovery and clears no hold.
- Missing, malformed, non-durable or digest-inconsistent evidence rejects.
- Unexpected initialisation, fewer than five complete cycles, instability,
  retained framework resources or failed workspace cleanup rejects and stops
  before the application phase.
- Missing or invalid application-ready admission stops before application
  execution.
- Application failure or reclaim beyond 64 bytes retains the normal lifecycle
  failure and disposition. Qualification cannot overwrite it.
- The historical cold-start failure and every protected disposition remain
  unchanged. A qualified-environment result is explicitly scoped to the
  profile and never claims unconditional cold-start reclamation.
- Unverified teardown is an objective failure even when all workload phases
  passed.

## 6. Commands reserved for the live gate

After a fresh target has been provisioned and only after the committed
preflight passes:

```powershell
python tools/provision_amigaos31_disposable_target.py `
  --machine-id amigaos31-a4000-qualified-1 `
  --target-root <new-target-root> `
  --port 16812 `
  --objective-id QUALIFIED_APPLICATION_LIFECYCLE_ACCEPTANCE `
  --authorised-under ADR-0012

python examples/amigaos31-independent-consumer/qualified_application_lifecycle.py preflight `
  --wheel <exact-wheel> `
  --expected-commit <40-hex-commit> `
  --amigent D:\Development\per\amigent\src `
  --target <registered-target> `
  --out .atestframework\host-state\independent-disposable\qualified-application-lifecycle\preflight-<target>.json

python examples/amigaos31-independent-consumer/qualified_application_lifecycle.py run `
  --wheel <exact-wheel> `
  --expected-commit <40-hex-commit> `
  --preflight .atestframework\host-state\independent-disposable\qualified-application-lifecycle\preflight-<target>.json `
  --amigent D:\Development\per\amigent\src `
  --target <registered-target> `
  --protected amigaos31-a4000-indep-8 `
  --protected amigaos31-a4000-indep-9 `
  --protected amigaos31-a4000-indep-10 `
  --summary .atestframework\host-state\independent-disposable\qualified-application-lifecycle\summary-<target>.json
```

## 7. Final plan accounting

| Plan item | Final result |
| --- | --- |
| Target budget | Two of two used; exhausted |
| Target 1 | Host package/preflight defect; application not contacted |
| Preflight correction | `PIL`, `PIL.Image` and `capstone` required before launch at `2890000` |
| Target 2 | Initialisation profile rejected; mandatory halt at `Q1I` |
| Five qualification cycles | Not executed after the halt |
| Application-ready baseline | Not established |
| Application lifecycle | Not executed |
| Dispositions | Both targets `TAINTED`; no recovery or further contact |
| Teardown | Both `COMPLETED_TEARDOWN_VERIFIED`; endpoints freed |
| Preservation | Protected records, historical verdicts, tags and 64-byte tolerance unchanged |
| Offline boundary diagnosis | Confirmed: prepare retained 392 Fast bytes; `E1` → `Q1I_after` was exactly −1,040 Chip / −320 Fast / −1,360 total |
| Code correction | `c8d3629`; offline only, with no new target contact or retrospective live pass |

This plan is closed. It does not authorise another target or a diagnostic
investigation.
