# Phase 3 — simulated structured observation acceptance

> **Status:** **Accepted and merged** (PR #21 squash → `main` at
> `4f5f7e2fb3e23e084b681d2337bc3aa3926ba85e`). Reviewed feature tip
> `ce2d78baef14f168e3d4ca891db1a57c39002cd5` (R81–R84). Tree identity verified:
> `git diff ce2d78b 4f5f7e2` empty. Host CI on merge push
> [`47316871282`](https://github.com/AmanitaHouse/ATestFramework/actions/runs/47316871282)
> **4/4 SUCCESS**, **373 passed** in every job log.
>
> **Claims:** Simulated verification of provider-independent
> `observe_directory_listing` on `LifecycleRunner` only. **Not** Observed.
> **Not** a verified operational baseline. No physical contact, operational
> mint, discovery re-run, daemon deploy, EXEC, or Area C work.

## 1. What was accepted

| Item | Result |
| --- | --- |
| Formal op | `observe_directory_listing` (`path` + `recursive=false` only) |
| Runner | Existing nine-stage `LifecycleRunner` |
| Adapter | `SimulatedAdapter` fictional fixtures (`RAM:atest/fixture/`) |
| Assertions | Public observation kinds only (path, recursive, emptiness, entry count) |
| Evidence | Authoritative run-local snapshot; observation-only stage-5/7 public payloads (R84) |
| Outcomes | Independent functional / infrastructure / cleanup taxonomy preserved |
| Privacy | No entry names / raw listing bodies in persisted public evidence |

Review gates R81–R84 (authoritative snapshot, strict semantics, run isolation,
observation-only public evidence) are closed.

## 2. Explicit non-claims

- Does not contact AmiGent, FakeAmiga, or physical ApolloOS.
- Does not relax `amiga_list` admission (`path=RAM:` only) or physical boundaries.
- Does not establish write usability, `T:` assignment, EXEC readiness, or Area C.
- Fictional fixture counts are **not** physical Observed RAM: entry counts.

## 3. Related documents

- Assessment that authorised this increment:
  [`phase3-next-functional-test-increment.md`](phase3-next-functional-test-increment.md)
- Isolated formal observation (accepted):
  [`phase3-isolated-observation-acceptance.md`](phase3-isolated-observation-acceptance.md)
- Next proposed increment (assessment only):
  [`phase3-physical-formal-observation-assessment.md`](phase3-physical-formal-observation-assessment.md)
- Example: `examples/tests/observe_directory_listing_pass.json`
