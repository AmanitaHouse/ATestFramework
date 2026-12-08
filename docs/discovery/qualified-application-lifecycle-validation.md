# `QUALIFIED_APPLICATION_LIFECYCLE_VALIDATION`

> **Status:** Closed / accepted (2026-12-08). Authorised under ADR-0012 with
> ADR-0015 bounded adoption unchanged. Live qualified-environment acceptance
> verdict **`FUNCTIONAL_PASS`**. PR #49 squash-merged → `main` `201bb09`
> (tree == reviewed `9972e71`). Cold-start rejection and unidentified first-use
> allocation remain separately reported and are not generalised beyond the
> demonstrated AmigaOS 3.1 disposable profile.
>
> **Prior objective:** `QUALIFIED_APPLICATION_LIFECYCLE_ACCEPTANCE` remains
> authentic **`REJECTED`**. Runs `4398759e` and `d843fcbc`, their evidence and
> both **`TAINTED`** dispositions are preserved and were not reclassified.

## 1. Scope

Demonstrate genuine live qualification and independent-consumer `C:Avail`
application lifecycle acceptance using the corrected empty-prepare /
equivalent-state initialisation boundary from PR #48.

- Budget: one fresh AmigaOS 3.1 A4000 disposable target; one `ManagedSession`;
  one boot.
- Target: `amigaos31-a4000-qualified-3` at `127.0.0.1:16814`.
- Execution revision: `f92cff24e5668bf8af7557cdf4b9d44ca0d0cf1f`.
- Plan:
  [`qualified-application-lifecycle-validation-plan.md`](qualified-application-lifecycle-validation-plan.md).

## 2. Offline gates

- Nested absence verification for empty qualification prepare: parent absence
  only via a successful `RAM:` listing; never list nonexistent `RAM:atest`;
  refuse ambiguous or failed observations; never delete unowned resources.
- Regressions model genuine missing-directory errors.
- Qualification-to-application handoff offline: success and mandatory halt.
- Installed non-editable wheel SHA-256
  `09296bda3821b72203ef3868af43e7f6405257bb00fae34e3d517c4d84780c2c`.
- Dry-template preflight: 13/13 host checks, `ready=true`,
  `live_launch_ready=false`.
- Registered-target preflight: 13/13 checks, `live_launch_ready=true`.

## 3. Live results

| Phase | Result |
| --- | --- |
| Cold Stage 3 | Chip `2,027,528` / Fast `7,528,872` / total `9,556,400` |
| Equivalent-state initialisation | Retained Chip `1,040` / Fast `320` / total `1,360` — **ACCEPT** (`reference_signature`) |
| Cold comparison | Independent **REJECT** (signature not a reclaim allowance; not overwritten) |
| Five qualification cycles | **STABLE** / **ACCEPT** (per-cycle and cumulative within 64 bytes) |
| Qualification run | `29ae734d-a8ea-43a3-9828-5e3de3425c91` — PASS / COMPLETED / CLEAN |
| Application-ready baseline | Established once from fresh live reading `9,555,040` total; bound to qualification evidence, target, route, boot and session |
| Application run | `cc42b040-cbb5-4e95-b6c4-61999e6acafe` — PASS / COMPLETED / CLEAN; Stage 8 reclaim delta **0** vs sealed baseline (tolerance 64) |
| Disposition | **CLEAN** |
| Session | `disposable-amigaos31-a4000-qualified-3-f9e85b978429` — `COMPLETED_TEARDOWN_VERIFIED`; endpoint freed; 0 WinUAE |
| Acceptance | **`FUNCTIONAL_PASS`** with `qualified_environment` scope |

The unidentified first-use allocation remains unidentified. A qualified
application pass does **not** resolve or legitimise it.

## 4. Preservation

Complete offline preservation comparison against
`.atestframework/qala-preservation-before.json`:

- installed authority anchor unchanged (`d4fa3f88…3577`);
- all 12 historical registry records unchanged; `qualified-3` added as the
  authorised new registration;
- all 14 historical disposition records unchanged (including protected
  `indep-8` / `indep-9` / `indep-10` and both prior qualified `TAINTED` holds);
  `qualified-3` **CLEAN** added;
- historical acceptance closeout fixtures unchanged by git blob identity;
- release tags `v0.1.0rc1` / `v0.1.0rc2` unchanged locally and on `origin`;
- 64-byte reclaim tolerance source unchanged; WinUAE process count 0.

Sanitised fixtures:
[`fixtures/qualified-application-lifecycle-validation/`](fixtures/qualified-application-lifecycle-validation/),
including
`preservation/protected-state-comparison.json`.

## 5. Recommendation

Next substantive objective (not commenced): ApolloExplorer application testing
against a trustworthy qualified AmigaOS 3.1 disposable environment under a
separate ADR-0012 authorisation.
