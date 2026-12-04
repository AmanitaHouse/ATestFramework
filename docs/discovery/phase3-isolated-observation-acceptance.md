# Phase 3 — isolated AmiGent / FakeAmiga formal observation acceptance

> **Status:** **Accepted and merged** (PR #23 squash → `main` at
> `956271907515b9703dfc923bfa894943f1577a64`). Reviewed feature tip
> `e155fcfda395dbd2e3e0fdac85fafb73a42a22cd` (R81–R88). Tree identity verified:
> `git diff e155fcf 9562719` empty (identical trees
> `4080c92b058bd78273fc0f88f6fd7d64ac9b5ee9`). Host CI on merge push
> [`47325504308`](https://github.com/AmanitaHouse/ATestFramework/actions/runs/47325504308)
> **4/4 SUCCESS**, **410 passed** in every job log. Feature-tip CI
> [`47324710569`](https://github.com/AmanitaHouse/ATestFramework/actions/runs/47324710569)
> / [`47324703050`](https://github.com/AmanitaHouse/ATestFramework/actions/runs/47324703050)
> also **8/8 SUCCESS**, **410 passed**.
>
> **Claims:** Simulated verification of provider-independent
> `observe_directory_listing` on `LifecycleRunner` through isolated actual
> AmiGent → FakeAmiga (and offline SimulatedMcpExchange). **Not** Observed.
> **Not** a verified operational baseline. No physical contact, operational
> mint, discovery re-run, daemon deploy, EXEC, or Area C work.

## 1. What was accepted

| Item | Result |
| --- | --- |
| Formal op | `observe_directory_listing` with exact `path=RAM:`, `recursive=false` |
| Runner | Existing nine-stage `LifecycleRunner` (R81–R84 snapshot / evidence rules) |
| Adapter | `IsolatedAmigentObservationAdapter` + `AdmittedLifecycleObservationOps` |
| Provider paths | Offline `SimulatedMcpExchange`; Increment 4 isolated AmiGent → FakeAmiga |
| Wire sequence | Exactly one `amiga_baseline`, one `amiga_list(path=RAM:, recursive=False)` |
| Provenance | Distinct `offline_simulated_mcp` / `isolated_amigent_fakeamiga`; still Simulated verification |
| Dual-run example | `examples/tests/observe_directory_listing_ram_pass.json` |
| Failure privacy | Public observation failure categories; no provider text in ordinary diagnostics |
| Durable hold | `ClassifiedLifecycleError` + shared `FailureClassification` disposition (R88) |

Review gates R81–R88 are closed for this host-isolated increment.

## 2. Retained isolated rehearsals

Under [`fixtures/phase3-isolated-observation/`](fixtures/phase3-isolated-observation/):

| Scenario | Fixture | Establishes |
| --- | --- | --- |
| PASS | `scenario_observation_lifecycle_pass.json` | Formal PASS; DIR opcode once; exact bounded opcodes; verified provider exit; public observation only |
| Post-DIR loss | `scenario_observation_lifecycle_post_dir_loss.json` | NOT_EXECUTED; communications/uncertain class; durable non-CLEAN; hold; no further transmit; verified exit |

Harness: `tools/isolated_amigent_integration/run_observation_lifecycle_e2e.py`
(Increment 4 boundary; not ordinary CI).

## 3. Explicit limitations (retained)

- Remains **Simulated verification** — FakeAmiga is not physical ApolloOS.
- Does not contact the registered physical target or mint authorisation.
- Does not relax `amiga_list` admission (`path=RAM:` only).
- Does not claim Observed provenance, write usability, `T:` assignment, EXEC, or Area C.
- Lifecycle admission still refuses non-fictional adapters (`admit_capabilities`);
  physical formal observation requires a separate, honest design (see
  [`phase3-physical-formal-observation-assessment.md`](phase3-physical-formal-observation-assessment.md)).
- Hardening follow-ups recorded in that assessment (provider startup failure
  classification; complete persisted-evidence privacy verification) are **not**
  blockers for this isolated merge.

## 4. Related documents

- Assessment that authorised this increment:
  [`phase3-isolated-observation-bridge-assessment.md`](phase3-isolated-observation-bridge-assessment.md)
- Prior simulated acceptance:
  [`phase3-simulated-observation-acceptance.md`](phase3-simulated-observation-acceptance.md)
- Next design (assessment only):
  [`phase3-physical-formal-observation-assessment.md`](phase3-physical-formal-observation-assessment.md)
