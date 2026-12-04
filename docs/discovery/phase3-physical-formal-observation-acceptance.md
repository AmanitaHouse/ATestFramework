# Phase 3 — physical formal observation (implementation acceptance)

> **Status:** **Accepted and merged** (PR #25 squash → `main` at
> `694808dd27571b60d151d47ffe02854bb4b53280`). Reviewed tip
> `796045644f7a406b15799cc1f180d0156993db5d` (R89–R91). Tree identity verified:
> `7960456^{tree}` == `694808d^{tree}` == `818f066228ae681afd63df21dbbfd8a935f8f8b1`.
> Host CI on the merge push is recorded in STATE once complete; feature-tip CI
> was **8/8 SUCCESS** with **498 passed** in every job log.
>
> **Claims:** Host-side physical formal observation path is implemented and
> review-accepted through R89–R91. Offline and isolated FakeAmiga rehearsals
> passed (Simulated verification only). **No** physical contact, operational
> mint, discovery re-run, daemon deployment, EXEC, or Area C was performed.
> First physical smoke was later authorised separately and closed out:
> [`phase3-physical-formal-observation-closeout.md`](phase3-physical-formal-observation-closeout.md).

## 1. What was accepted

| Item | Result |
| --- | --- |
| Formal op | `observe_directory_listing` / exact `amiga_list(path=RAM:, recursive=false)` |
| Operation class | `formal_observation` with digest-bound canonical test JSON |
| Ownership | Sealed `FormalObservationExecutionLease`; runner defers completion; physical finaliser sole completion owner |
| Baseline | Retained Observed projection only — no fresh `amiga_baseline` |
| Smoke | `examples/tests/observe_directory_listing_physical_ram_smoke.json` (path/recursion assertions only) |
| Review gates | R89 lease/spec integrity; R90 deferred-launch revalidation; R91 durable finalisation |

## 2. Retained rehearsals

Under [`fixtures/phase3-physical-formal-observation/`](fixtures/phase3-physical-formal-observation/):

| Scenario | Establishes |
| --- | --- |
| Offline 17/17 | Digest binding, direct-invoke refusal, drift refusal, finalisation hold cases |
| Isolated 5/5 | Empty/populated FakeAmiga PASS; post-DIR interruption hold; Simulated provenance |

## 3. Explicit limitations

- FakeAmiga / offline stand-in is **not** Observed physical ApolloOS.
- Smoke verifies integration and request association, **not** RAM: inventory correctness.
- `workbench` is a declared test context, not verified Workbench state.
- Zero resource figures mean no current telemetry, not measured free memory.
- Raw listings may be retained locally under session evidence only; never published.
- Operational mint, claim, `prepare_physical_formal_observation`, and target contact remain gated.

## 4. Related documents

- Assessment: [`phase3-physical-formal-observation-assessment.md`](phase3-physical-formal-observation-assessment.md)
- Implementation note: [`phase3-physical-formal-observation-implementation.md`](phase3-physical-formal-observation-implementation.md)
- Operational proposal (executed): [`phase3-physical-formal-observation-operational-proposal.md`](phase3-physical-formal-observation-operational-proposal.md)
- Physical close-out: [`phase3-physical-formal-observation-closeout.md`](phase3-physical-formal-observation-closeout.md)
- Next assessment: [`phase3-first-apolloos-behavioural-test-assessment.md`](phase3-first-apolloos-behavioural-test-assessment.md)
