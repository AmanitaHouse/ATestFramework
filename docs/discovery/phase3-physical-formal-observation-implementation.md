# Phase 3 — physical formal observation (implementation note)

> **Status:** **Implementation complete — for review.** Not merged by the
> implementer. **No physical contact, operational mint, discovery re-run,
> daemon deployment, EXEC or Area C** was performed or enabled. Operational
> approval for the first physical smoke remains a separate gate after
> implementation acceptance and merge.
>
> Design: [`phase3-physical-formal-observation-assessment.md`](phase3-physical-formal-observation-assessment.md)

| Item | Value |
| --- | --- |
| Branch | `feature/phase3-physical-formal-observation` (from `main` `27478fb`) |
| Pull request | [AmanitaHouse/ATestFramework#25](https://github.com/AmanitaHouse/ATestFramework/pull/25) |
| Implementation HEAD | `4241643` (this note's follow-up commit only fills in these fields) |
| Full pytest (Windows, Python 3.13) | **461 passed** (410 pre-existing unchanged + 51 new) |
| Host CI on `4241643` | **green**: Ubuntu + Windows × Python 3.11 / 3.15 (push and PR runs) |
| Offline rehearsal | **11 / 11** cases OK |
| Isolated FakeAmiga rehearsal (WSL namespace) | **4 / 4** cases OK |

## 1. Ownership model (single run id, single completion owner)

`prepare_physical_formal_observation` (`adapt/amigent/physical_formal_observation.py`)
runs **prepare-without-launch**, in this order:

1. Validate the test definition, the `formal_observation` contract, the test
   specification digest, the exact `RAM:` scope, registration, runtime
   identity, approval/proposal revalidation (real issuance for non-fictional),
   network endpoint, roster and TLS pin, and retained
   `ReadonlyDiscoveryPreEvidence` (always required) — **before any claim**.
2. Claim durably; `DispositionStore.begin_execution(target, test_id)` exactly
   once (the sole run id); associate the claim with the run; seal admission
   ownership (`_claim_and_begin_execution`, shared with single-op admission).
3. Open the restricted physical exchange with `start=False`: the single-use
   provider launch is consumed **before** any subprocess exists.
4. Arm `ProviderLifetimeGuard` and `SessionDeadline`; seal a
   `FormalObservationExecutionLease` (`lifecycle/lease.py`).

`PhysicalFormalObservationSession.run()` calls
`LifecycleRunner.run(defn, execution_lease=lease)`. The runner verifies the
lease (genuine seal, not consumed, target / test id / digest, active exclusion
held by the lease run, run marker `in_progress`, no `result.json`, adapter
ownership), consumes it, uses `lease.run_id`, skips its own disposition check
and `begin_execution`, and **defers completion**. No nested discovery
`RunResult` is written.

The finaliser always runs afterwards and is the only completion owner:

1. Terminate and verify the provider with the lifetime still armed
   (termination is not target recovery), then stop the lifetime.
2. Validate durable associations: `result.json` run / target / test id and
   outcomes, `execution_lease.json`, mandatory evidence payloads, observation
   provenance matching the exchange context, baseline evidence bound to the
   retained baseline and historical only; full-tree privacy canary scan of the
   public run directory.
3. Persist `final_disposition.json` (session evidence and `sessions/<sid>/`)
   and re-read it.
4. Only then `complete_execution`; otherwise the exclusion is retained.

Success requires infrastructure `COMPLETED`, no taint, verified provider exit,
holder run equal to the lease run, tool calls exactly `["amiga_list"]` and zero
requests after hold. A functional assertion **FAIL** with completed
infrastructure completes normally (`functional_fail_is_infrastructure_uncertainty: false`).
No retries, reconnects or automatic recovery anywhere.

## 2. Operation class and digest binding

- New `operation_class="formal_observation"` with a required
  `test_specification_digest` (sha256 of the canonical test JSON,
  `model/digest.py`). It authorises only `amiga_list` with exact
  `{path: "RAM:", recursive: false}`.
- The digest is part of the contract digest and is bound through proposal,
  operator attestation, issued approval, durable claim, admission ownership,
  lease and run evidence (`approved_test_specification.json`,
  `execution_lease.json`).
- Discovery-only contracts cannot authorise formal execution (prepare and the
  adapter refuse), and formal contracts cannot be consumed by single-op
  discovery admission.
- Backward compatibility: the digest key is emitted only when non-empty, so
  existing contracts, proposals, approvals and evidence digests are unchanged.

## 3. Adapter (`physical_formal_observation_adapter.py`)

- Stages 1–2 come from the authorisation; free / reserve / scratch are 0 (no
  fabricated telemetry).
- Stage 3 projects the retained baseline referenced by the pre-evidence —
  **no `amiga_baseline` call** — as historical evidence only
  (`current_run_observation: false`).
- Stage 5 makes exactly one admitted `amiga_list(RAM:, recursive=False)`.
- Stages 4 and 8 are empty.
- `CapabilitySet(fictional=False)` only after the runner's lease was verified
  against genuine non-fictional sealed physical ownership; the admission gate
  re-verifies. Path verification and offline exchanges stay fictional with
  Simulated provenance. Observed observations are refused unless admitted, and
  required when admitted.

## 4. Smoke specification

[`examples/tests/observe_directory_listing_physical_ram_smoke.json`](../../examples/tests/observe_directory_listing_physical_ram_smoke.json):
`workbench`, `write_scope: none`, `min_free_bytes: 0`, `max_scratch_bytes: 0`,
assertions `observation_path_equals: "RAM:"` and
`observation_recursive_equals: false` only, evidence
`directory_listing_observation` + `baseline`. It verifies lifecycle
integration, request association and provenance wiring — **not** `RAM:`
inventory correctness (no entry-count or emptiness oracle).

## 5. Hardening

- Provider startup failures (spawn, early exit, pre-compatibility failure) are
  classified (`provider_startup_failure`), the provider is terminated once via
  the session's cached termination hook, and the session holds. A held
  session with no MCP session no longer lazily re-launches the provider when
  marked held.
- Failure and success paths run a full-tree canary scan
  (`observation_canary_files`) over the persisted public run directory; any hit
  blocks completion.

## 6. Offline test matrix (51 new tests)

`tests/unit/test_formal_observation_contract.py` (24) and
`tests/acceptance/test_physical_formal_observation_offline.py` (27). The
acceptance matrix uses the real restricted physical launcher and a real
subprocess stdlib `amigent.server` stand-in
(`tools/physical_stage2_prep/formal_observation_offline_world.py`).

| Area | Covered by |
| --- | --- |
| Digest binding (canonical, every field, contract, proposal, approval, claim, ownership) | `test_digest_*`, `test_formal_contract_*`, `test_proposal_and_issued_approval_bind_digest`, `test_claim_digest_tamper_breaks_ownership` |
| One run id, one completion owner, no premature release | `test_runner_defers_completion_to_finaliser`, `test_prepare_does_not_launch_and_holds_one_run`, `test_session_runs_once` |
| Empty / populated listings | `test_path_verification_empty_listing_completes`, `test_path_verification_populated_listing_one_dir_no_baseline` |
| No baseline tool call, exactly one DIR | populated test (stand-in request log + `ops.tool_calls`); isolated rehearsal opcode count |
| Refusals: mismatched spec, discovery-only, consumed authorisation, forged lease / provenance, no real issuance | `test_mismatched_specification_refused_before_claim`, `test_discovery_only_contract_cannot_authorise_formal`, `test_formal_contract_cannot_use_single_op_discovery`, `test_consumed_authorisation_refused`, `test_forged_lease_refused`, `test_observed_refused_without_verified_ownership`, `test_offline_exchange_cannot_own_formal_lease`, `test_genuine_without_real_issuance_refused`, gate / runner lease refusals |
| Failures: startup, incompatible, interruption, malformed, tool error, evidence persistence, termination, finalisation persistence, lifetime expiry | `test_startup_failure_*`, `test_incompatible_provider_*`, `test_interruption_*`, `test_malformed_observation_*`, `test_provider_tool_error_redacted`, `test_evidence_persistence_*`, `test_termination_unverified_*`, `test_finalisation_persist_*`, `test_lifetime_expiry_*`, `test_bridge_startup_failure_terminates_once_and_holds` |
| No retry / recovery | `_assert_no_retry_or_recovery` on failure cases |
| No Observed claim for FakeAmiga-class evidence | populated path-verification test, committed fixture test |
| Genuine wiring (Observed provenance only with verified ownership) | `test_genuine_ownership_records_observed_provenance`, `test_public_baseline_observed_requires_verified_ownership` |

All pre-existing tests pass unchanged.

## 7. Rehearsals

Harness: [`tools/physical_stage2_prep/run_physical_formal_observation_verify.py`](../../tools/physical_stage2_prep/run_physical_formal_observation_verify.py).
Fixtures: [`fixtures/phase3-physical-formal-observation/`](fixtures/phase3-physical-formal-observation/)
(outcomes and Booleans only; no run ids, paths, entry names or provider text).

**Offline** (`--mode offline`, Windows host): real launcher + stand-in
subprocess, candidate pins substituted (recorded), path verification.
11 / 11 OK: empty and populated success; refusals of mismatched specification,
discovery-only contract and consumed authorisation with zero added provider
starts; startup failure, interruption during list, malformed listing,
evidence persistence failure, unverified termination and finalisation
persistence failure all hold with the exclusion retained and zero recovery
actions.

**Isolated** (`run_isolated_physical_formal_observation.sh`, WSL Debian inside
the Increment 4 `unshare -Urmn` namespace): pinned AmiGent candidate
(no pin substitution) + FakeAmiga / TlsFront over loopback TLS, path
verification. 4 / 4 OK:

| Case | Outcome |
| --- | --- |
| outer gates | isolation boundary + candidate probe pass |
| empty `RAM:` | PASS / COMPLETED, `entry_count 0`, one DIR opcode (`{20:1, 24:1, 30:1}`), 1 TLS handshake, 0 plaintext knocks, fully complete |
| populated `RAM:` | PASS / COMPLETED, `entry_count 1`, one DIR opcode, fully complete |
| connection failure | NOT_EXECUTED / COMMUNICATIONS_LOST, provider exit verified, exclusion retained |

Both rehearsals are Simulated (`simulated_verification` /
`restricted_physical_path_verification`); neither claims Observed.

## 8. Limitations

- **No physical run.** The genuine non-fictional path was exercised only
  offline (stand-in provider, never-contacted TEST-NET-1 endpoint, temporary
  directories). Its Observed-labelled outputs are wiring proofs, not
  observations; nothing Observed is committed.
- The offline stand-in substitutes candidate pin checks; only the isolated
  rehearsal uses the pinned candidate.
- Retained baselines in tests and rehearsals are synthetic planted evidence.
- The smoke checks integration only, not `RAM:` inventory correctness.
- `interrupt_reason` is set by the lifetime / deadline guard; other failure
  classes are carried by the run classification.
- If provider exit cannot be verified, the exclusion is retained and recovery
  is manual (by design; no automatic recovery).
- Sealed objects (lease, ownership) follow the existing module-private seal
  pattern and are a host-side discipline, not a security boundary against
  in-process code.
- Python 3.11 was not run locally (Host CI covers 3.11 and 3.15 on Ubuntu and
  Windows).
