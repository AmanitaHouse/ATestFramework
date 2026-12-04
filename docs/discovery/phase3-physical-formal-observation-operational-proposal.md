# Phase 3 — first physical formal observation (operational proposal)

> **Status:** **Executed and closed out.** Proposal prepared offline after PR #25
> (`main` `694808dd…`); operator approved exact proposal digest `87b6fcfb…0e03`;
> one physical formal smoke completed (run `8dcc16da-…`). Sanitised close-out:
> [`phase3-physical-formal-observation-closeout.md`](phase3-physical-formal-observation-closeout.md).
> Do **not** re-issue or repeat this smoke.

## 1. Intent

One formal lifecycle smoke of `observe_directory_listing` against registered
target `apollo-v4-sa-phys-1`, using the merged host implementation and the
canonical specification:

`examples/tests/observe_directory_listing_physical_ram_smoke.json`

**Smoke interpretation:** proves formal lifecycle + physical list admission +
Observed provenance wiring and request association. It does **not** establish
RAM: inventory correctness, verified Workbench state, write usability, `T:`
assignment, EXEC readiness, or a verified operational baseline.

## 2. Digests (exact)

| Artefact | Value |
| --- | --- |
| Test specification digest | `1bfac5987d4557de1cf238b999af1d6274b7135204c686ac0ffd2afcaef5832c` |
| Contract digest | `a7214b8dba565b5a637b5b16dcab6782fa2ce99269a6ceaa34b9660bbff0c845` |
| Proposal digest | `87b6fcfb0972de9c787869faac114d1f569e19e242447a217509c6c9e92a0e03` |
| Proposal id | `proposal-phys1-formal-obs-1` |
| Authorisation id (unissued) | `auth-phys1-formal-obs-1` |
| Session id | `sess-phys1-formal-obs-1` |

Approve reply (exact):

```text
I approve session contract 87b6fcfb0972de9c787869faac114d1f569e19e242447a217509c6c9e92a0e03
```

## 3. Bound contract (redacted)

| Field | Value |
| --- | --- |
| Operation class | `formal_observation` (autonomous; no continuous supervision) |
| Permitted operation | `amiga_list` |
| Permitted arguments | `{path: "RAM:", recursive: false}` |
| Framework target | `apollo-v4-sa-phys-1` |
| Machine selector | `V4SA` |
| Network endpoint | `[redacted host]:6801` |
| TLS fingerprint | `sha256:27053174aa015d45977b65a346478e7da1ff229bb33d792563296cc609472555` |
| Runtime identity digest | `26752f2e0d570f35d2ca7f8148d16575afc0034ffb8d061a145b52d5aa0edd1c` |
| Runtime package / MCP | `1.5.0` / `1.30.0` (pinned candidate) |
| Provider lifetime | 120 s |
| Operation budget | 60 s |
| Retained baseline run | `44d9f78a-9d54-4207-80fe-9aabf564eee6` |
| Observation time | `2026-12-04T05:27:19.548215+00:00` (`recorded_observation_run_start`) |
| Evidence ref | `sessions/sess-phys1-bootstrap-1/evidence/baseline_result.json` (historical reconciled path; file may be absent) |
| Environment | declared `workbench` test context (**not** verified Workbench state) |
| Resources | `min_free_bytes=0`, `max_scratch_bytes=0` (**no** current telemetry) |
| Write scope | `none` |

Canonical specification fields match the smoke JSON (path/recursion assertions
only; evidence `directory_listing_observation` + `baseline`; empty prepare/cleanup).

## 4. Offline validation results

| Check | Result |
| --- | --- |
| Target disposition CLEAN / admissible | OK |
| Registration / TLS pin / dedicated config / runtime interpreter present | OK |
| Smoke scope + digest bind to `formal_observation` authorisation | OK |
| Retained Observed baseline association under formal_observation path | OK (`offline_baseline_validation_ok`) |
| Proposal persisted unissued under authoritative root | OK |
| `prepare_physical_formal_observation` called | **No** |
| Authorisation minted / approval recorded / physical contact | **No** |

## 5. Acknowledgements bound into the proposal

- Unattended formal observation / retained-baseline reuse accepted
- No competing clients policy
- Residual host egress acknowledged
- O5 daemon/TLS uncertainty accepted
- Limited resource effects acknowledged
- Physical recovery known available
- No fresh console telemetry; no re-bootstrap; no fresh `amiga_baseline`
- Automatic retry / reconnect / recovery refused
- Local-only directory contents; sanitised public evidence only
- Smoke is not an inventory oracle; workbench context not verified

## 6. Operational acceptance criteria (success requires all)

1. Valid authoritative **current-run** observation
2. Functional **PASS**
3. Infrastructure **COMPLETED**
4. Cleanup **CLEANUP_NOT_REQUIRED**
5. Evidence completeness **COMPLETE**
6. Verified provider exit
7. Matching approved specification, lease, claim, result and evidence associations
8. Both durable finalisation records consistent
9. Authoritative store completion, **CLEAN** disposition, no retained exclusion
10. No finalisation failure

A functional PASS alone is insufficient. Any disagreement between durable
finalisation records and authoritative store completion requires host-side
reconciliation; do not proceed to another physical operation or repeat the
test automatically.

## 7. Proposed operator approval procedure

1. Review this redacted proposal and the local `PRESENTATION.txt` under the
   physical-enablement formal-observation contract directory.
2. If accepted, reply **exactly** with the approve line in §2.
3. Only after that reply: record the operator attestation and mint real
   issuance (`issue_real_session_approval`) under a separate authorised
   session.
4. Only then may `prepare_physical_formal_observation` + session `run()` be
   invoked (claims exclusion and consumes provider launch).
5. On any incomplete finalisation, hold and reconcile; do not auto-retry.

## 8. Stop condition

**Stop at operational proposal review.** No mint, claim, provider launch, or
target contact until this proposal is accepted and the exact approve reply is
received. No repeated discovery, fresh baseline, manual telemetry, daemon
deployment, EXEC, or Area C.
