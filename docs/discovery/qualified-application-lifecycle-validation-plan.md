# Qualified application lifecycle validation — live plan

> **Status:** Complete (2026-12-08). Live qualified-environment acceptance
> **`FUNCTIONAL_PASS`** on `amigaos31-a4000-qualified-3`. Record:
> [`qualified-application-lifecycle-validation.md`](qualified-application-lifecycle-validation.md).
> Focused PR returned for merge review — do **not** merge without explicit
> operator authorisation.
>
> Objective `QUALIFIED_APPLICATION_LIFECYCLE_VALIDATION` under ADR-0012.
> Bounded ADR-0015 adoption unchanged. Validation used the corrected
> measurement boundary from PR #48 (`main` `4db4fe3`, tree == `69b1e17`); it is
> not a standalone memory investigation or architectural redesign.
>
> **Prior closed objective:** `QUALIFIED_APPLICATION_LIFECYCLE_ACCEPTANCE`
> remains authentic **`REJECTED`**. Runs `4398759e` and `d843fcbc`, their
> evidence and both **`TAINTED`** dispositions are preserved and must not be
> reclassified. Historical targets `qualified-1` / `qualified-2` must not be
> reused; that two-target budget is exhausted.

## 1. Fixed scope and budget

- At most **one** fresh independently provisioned Commodore AmigaOS 3.1 A4000
  disposable target.
- One `ManagedSession` and one boot. No parallel orchestration, reboot,
  automatic retry, recovery or hold clearance.
- Qualification plan: `Q-amigaos31-a4000-workbench-newshell`
  (`I:newshell`, then `C:newshell:5`).
- Application workload: existing independent-consumer `C:Avail` lifecycle.
- Application reclaim tolerance: **64 bytes** from the sealed application-ready
  baseline. Cold comparison is reported separately and is not a reclaim
  allowance.
- Reference initialisation observation (equivalent-state): Chip **1,040**,
  Fast **320**, total **1,360**. Owner remains unidentified; legitimacy is not
  established.

## 2. Mandatory offline gates (before provisioning)

1. Corrected qualification path against the real specification, adapter and
   runner, including empty qualification prepare.
2. Missing-`RAM:atest` cleanup behaviour:
   - parent absence only via a successful `RAM:` listing;
   - when parent is absent, treat
     `RAM:atest/lifecycle-disposable` as absent without listing the missing
     parent;
   - when parent exists, inspect normally;
   - refuse ambiguous or failed observations;
   - never delete a pre-existing or unowned resource.
3. Regression that models genuine missing-directory errors (not empty
   listings for nonexistent directories).
4. Offline qualification-to-application handoff with empty qualification
   prepare: success path and mandatory halt path.
5. Build and install a non-editable framework wheel from the committed
   execution revision; run the strengthened installed-package and dependency
   preflight for real (exact interpreter, wheel, AmiGent checkout, helpers,
   harness). Retain the preflight records.

Commit and push this plan and any required offline corrections before
provisioning.

## 3. Live sequence

1. Repeat applicable host-only preflight checks; then target-specific checks
   before launching the registered target.
2. Launch only through `ManagedSession` / the qualified harness.
3. Capture and retain the original cold Stage 3 baseline. Do **not** create the
   application lifecycle workspace before qualification.
4. Execute exactly one separately measured initialisation cycle. Assess against
   the approved reference signature or pre-registered zero-retention branch
   using equivalent resource states. Halt on rejection.
5. After acceptable initialisation, execute five complete qualification cycles
   with per-cycle assessment, cumulative 64-byte criteria, resource cleanup
   evidence and immediate stop on mandatory failure.
6. Only after successful qualification and independently verified cleanup,
   capture one fresh application-ready baseline under the existing ADR-0015
   contract, bound to qualification evidence, target, OS, route, boot and
   active `ManagedSession`. Retain the cold baseline alongside it. Do not
   derive it by subtracting the reference initialisation signature.
7. Create the application workspace only during application prepare. Execute
   the `C:Avail` lifecycle with actual command execution, functional
   assertions, independent oracle verification, durable evidence, verified
   health, orderly termination, verified release of framework-owned resources
   and reclaim within 64 bytes.
8. Report cold-start, initialisation, qualification, application acceptance,
   final disposition and teardown separately. Claim qualified-environment
   `FUNCTIONAL_PASS` only when every applicable requirement has genuine
   retained evidence. A qualified application pass does not legitimise the
   first-use allocation.
9. Verified managed-session teardown on every exit path; no WinUAE left
   running.

## 4. Failure handling

If any applicable gate fails: preserve the actual result and complete
evidence; apply existing disposition rules; cease contact when a mandatory
hold requires it; perform verified teardown; report the failure. Do **not**
expand the target budget or provision a replacement. Investigate retained
evidence offline before proposing another live objective. Distinguish
equivalent-state measurements from temporary framework allocations before
attributing any new discrepancy to the operating system.

## 5. Preservation

Preserve the installed authority anchor, complete historical registration and
disposition records, all existing holds, historical evidence, both release
tags and the 64-byte tolerance. No physical ApolloOS contact, historical
target recovery, hold clearance, authority re-establishment, confined or
unrestricted EXEC, AmiGent protocol change or release publication.

## 6. Commands reserved for the live gate

After the committed offline gates and only after the installed-package
preflight passes:

```powershell
python tools/provision_amigaos31_disposable_target.py `
  --machine-id amigaos31-a4000-qualified-3 `
  --target-root <new-target-root> `
  --port 16814 `
  --objective-id QUALIFIED_APPLICATION_LIFECYCLE_VALIDATION `
  --authorised-under ADR-0012

python examples/amigaos31-independent-consumer/qualified_application_lifecycle.py preflight `
  --wheel <exact-wheel> `
  --expected-commit <40-hex-commit> `
  --amigent D:\Development\per\amigent\src `
  --target <registered-target> `
  --out .atestframework\host-state\independent-disposable\qualified-application-lifecycle-validation\preflight-<target>.json

python examples/amigaos31-independent-consumer/qualified_application_lifecycle.py run `
  --wheel <exact-wheel> `
  --expected-commit <40-hex-commit> `
  --preflight .atestframework\host-state\independent-disposable\qualified-application-lifecycle-validation\preflight-<target>.json `
  --amigent D:\Development\per\amigent\src `
  --target <registered-target> `
  --protected amigaos31-a4000-indep-8 `
  --protected amigaos31-a4000-indep-9 `
  --protected amigaos31-a4000-indep-10 `
  --summary .atestframework\host-state\independent-disposable\qualified-application-lifecycle-validation\summary-<target>.json
```

## 7. Deliverable

Focused PR containing: merged framework and installed-package provenance;
actual preflight and dependency verification; offline regression evidence;
this committed validation plan; all attempted invocations, sessions and runs;
initialisation and qualification measurements; application-ready baseline
evidence if established; actual application verdict; complete sanitised
retained evidence with source and fixture digests; final disposition and
verified teardown; complete protected-state preservation verification.

Do **not** merge that PR or commence a subsequent objective without explicit
operator authorisation. If genuine qualified functional acceptance succeeds,
recommend the next substantive ApolloExplorer application testing objective
only.
