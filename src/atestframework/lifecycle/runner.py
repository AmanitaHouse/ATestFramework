from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from atestframework.adapt.errors import (
    AdapterError,
    BaselineError,
    ClassifiedLifecycleError,
    CleanupError,
    CommunicationsError,
    ResourceBreach,
)
from atestframework.adapt.observation import (
    ObservationError,
    bind_observation_to_request,
    build_observation_only_execute_evidence,
    build_observation_retrieved_evidence,
    build_public_baseline_payload,
    is_observed_observation,
    observation_supports_exact_count_assertions,
    validate_public_directory_listing_observation,
)
from atestframework.adapt.paths import is_path_under, validate_target_id
from atestframework.adapt.protocol import BaselineSnapshot, TargetAdapter
from atestframework.admit.gates import (
    AdmissionError,
    admit_capabilities,
    admit_resources_and_safety,
    check_disposition,
)
from atestframework.disposition.store import (
    DispositionStore,
    OverlappingExecutionError,
    TargetDisposition,
)
from atestframework.evidence.bundle import EvidenceBundle, EvidenceStatus
from atestframework.lifecycle.application_lifecycle import (
    LifecycleEvidenceBinding,
    LifecycleObjectiveAuthorisation,
    SessionOwnershipLedger,
    VerificationStage,
    disposition_for_lifecycle_issues,
    is_genuine_lifecycle_authorisation,
    lifecycle_required,
    validate_application_lifecycle_evidence,
)
from atestframework.lifecycle.lease import (
    FormalObservationExecutionLease,
    is_genuine_execution_lease,
)
from atestframework.model.digest import test_specification_digest
from atestframework.model.types import TestDefinition
from atestframework.persist import atomic_write_json
from atestframework.results.types import (
    CleanupDisposition,
    EvidenceCompleteness,
    FunctionalVerdict,
    InfrastructureOutcome,
    RunResult,
    StageRecord,
)
from atestframework.extensions.registry import get_assertion, is_mutating_op
from atestframework.validate.validate import (
    OBSERVATION_ASSERTIONS,
    validate_test_definition,
)

STAGE_NAMES = {
    1: "capability_and_prerequisite_checks",
    2: "resource_and_safety_checks",
    3: "capture_initial_state",
    4: "prepare_test_environment",
    5: "execute_test",
    6: "evaluate_assertions",
    7: "retrieve_evidence",
    8: "cleanup_and_verify",
    9: "record_result",
}


def _ops_mutate(ops) -> bool:
    return any(is_mutating_op(op.op) for op in ops)


def _load_json_if_object(path: Path) -> dict[str, Any] | None:
    """Load a JSON object or return ``None`` for absent/invalid content."""
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def evaluate_assertions(
    defn, output: str, view, *, observation: dict | None = None,
) -> tuple[bool, str]:
    """Stage-6 assertion evaluation (also recomputed by the formal finaliser)."""
    if not defn.assertions:
        return True, "no assertions"
    for a in defn.assertions:
        if a.kind == "always_pass":
            continue
        if a.kind == "always_fail":
            return False, "always_fail"
        if a.kind == "output_equals":
            expected = str(a.args.get("value", ""))
            if output != expected:
                return False, f"output_equals: got {output!r} want {expected!r}"
        elif a.kind == "output_contains":
            needle = str(a.args.get("value", ""))
            if needle not in output:
                return False, f"output_contains: missing {needle!r}"
        elif a.kind == "return_code_equals":
            expected_rc = a.args.get("value")
            actual_rc = getattr(view, "last_rc", None)
            if actual_rc is None:
                return False, "return_code_equals: adapter did not record last_rc"
            if actual_rc != expected_rc:
                return False, (
                    f"return_code_equals: got {actual_rc!r} want {expected_rc!r}"
                )
        elif a.kind == "path_absent":
            path = str(a.args.get("path", ""))
            if any(is_path_under(p, path) for p in view.paths):
                return False, f"path_absent: {path} still present"
        elif a.kind == "path_present":
            path = str(a.args.get("path", ""))
            if path not in view.paths and (path.rstrip("/") + "/") not in view.paths:
                return False, f"path_present: {path} missing"
        elif a.kind in OBSERVATION_ASSERTIONS:
            if observation is None:
                # Integrity path should have refused earlier; treat as mismatch guard.
                return False, "observation assertion without observation"
            field_map = {
                "observation_entry_count_equals": "entry_count",
                "observation_empty_directory_equals": "empty_directory",
                "observation_path_equals": "path",
                "observation_recursive_equals": "recursive",
            }
            field = field_map[a.kind]
            actual = observation.get(field)
            expected = a.args.get("value")
            if actual != expected:
                # Public mismatch detail only — never dump observation bodies.
                return False, (
                    f"{a.kind}: field {field} mismatch "
                    f"(expected {expected!r}, got {actual!r})"
                )
        elif a.kind == "avail_memory_table_valid":
            from atestframework.amiga_dos_oracle import evaluate_avail_oracle

            actual_rc = getattr(view, "last_rc", 0)
            ok, detail, _rep = evaluate_avail_oracle(
                output,
                0 if actual_rc is None else int(actual_rc),
                min_chip_maximum=int(a.args.get("min_chip_maximum", 1)),
                min_fast_maximum=int(a.args.get("min_fast_maximum", 0)),
            )
            if not ok:
                return False, f"avail_memory_table_valid: {detail}"
        elif a.kind == "file_bytes_equals":
            path = str(a.args.get("path", ""))
            stored = getattr(view, "last_file_bytes", None) or {}
            actual = stored.get(path)
            if actual is None:
                return False, f"file_bytes_equals: no retrieved bytes for {path!r}"
            if "data_hex" in a.args:
                try:
                    expected = bytes.fromhex(str(a.args["data_hex"]))
                except ValueError:
                    return False, "file_bytes_equals: invalid data_hex"
            else:
                expected = str(a.args.get("value", "")).encode("iso-8859-1")
            if actual != expected:
                if len(actual) != len(expected):
                    return False, (
                        f"file_bytes_equals: {path} length {len(actual)} "
                        f"!= expected {len(expected)}"
                    )
                return False, (
                    f"file_bytes_equals: {path} content mismatch "
                    f"(length {len(actual)})"
                )
        else:
            ext = get_assertion(a.kind)
            if ext is None:
                return False, f"unknown assertion kind {a.kind!r}"
            ok, detail = ext.evaluate(a, output, view, observation)
            if not ok:
                return False, detail
    return True, "assertions satisfied"


class LifecycleRunner:
    def __init__(
        self,
        store: DispositionStore,
        adapter: TargetAdapter,
        *,
        target_id: str = "sim-target",
        machine_id: str | None = None,
    ) -> None:
        self.store = store
        self.adapter = adapter
        self.target_id = validate_target_id(target_id)
        # Disposition and exclusive execution ownership are keyed by machine.
        # Workloads that target the same machine share holds and taint.
        self.ownership_id = validate_target_id(machine_id or target_id)
        # Set per run: a sealed lease defers completion to the physical finaliser.
        self._defer_completion = False
        # Set only after stage-1 admission verified formal-observation ownership.
        self._observed_admitted = False

    def run(
        self,
        defn: TestDefinition,
        *,
        raw: dict | None = None,
        execution_lease: FormalObservationExecutionLease | None = None,
        lifecycle_authorisation: LifecycleObjectiveAuthorisation | None = None,
    ) -> RunResult:
        """Run one lifecycle.

        With ``execution_lease`` (formal observation): the lease's run already
        holds the exclusion, so disposition/begin_execution are skipped, the
        lease's run_id is used and ``complete_execution`` is deferred to the
        physical finaliser (single completion owner).

        Lifecycle workloads require a sealed ``LifecycleObjectiveAuthorisation``
        (explicitly passed or sealed by a trusted adapter helper). Adapter
        opt-in flags alone are insufficient.

        A registered loopback binding is admission for this run only: it is
        revoked when the run ends, whether by completion, refusal,
        interruption or exception.
        """
        try:
            return self._run_bound(
                defn,
                raw=raw,
                execution_lease=execution_lease,
                lifecycle_authorisation=lifecycle_authorisation,
            )
        finally:
            self._revoke_registered_loopback()

    def _run_bound(
        self,
        defn: TestDefinition,
        *,
        raw: dict | None,
        execution_lease: FormalObservationExecutionLease | None,
        lifecycle_authorisation: LifecycleObjectiveAuthorisation | None,
    ) -> RunResult:
        self._defer_completion = False
        self._observed_admitted = False
        self._lifecycle_ownership_ledger: SessionOwnershipLedger | None = None
        self._live_run_id: str | None = None
        self._live_run_started_at: datetime | None = None
        self._live_admission: Any = None
        validate_test_definition(defn, raw=raw)

        # Real-target transports on loopback bind to the registered target's
        # authoritative disposition and objective before anything else (ADR-0014).
        refusal = self._bind_registered_loopback(defn)
        if refusal is not None:
            return self._blocked_without_adapter(defn, refusal, test_specific=False)

        # Adapter-specific scope / identity binding before disposition or contact (R85).
        validate_scope = getattr(self.adapter, "validate_run_scope", None)
        if callable(validate_scope):
            try:
                validate_scope(defn)
            except AdmissionError as e:
                return self._blocked_without_adapter(
                    defn, str(e), test_specific=e.test_specific
                )
            except Exception as e:  # noqa: BLE001 — map any scope refusal to blocked
                return self._blocked_without_adapter(
                    defn, str(e), test_specific=True
                )
        verify_store = getattr(self.adapter, "verify_authoritative_store", None)
        if callable(verify_store):
            try:
                verify_store(self.store, ownership_id=self.ownership_id)
            except Exception as e:  # noqa: BLE001
                return self._blocked_without_adapter(
                    defn, str(e), test_specific=False
                )
        bound = getattr(self.adapter, "framework_target_id", None)
        if isinstance(bound, str) and bound != self.target_id:
            return self._blocked_without_adapter(
                defn,
                (
                    f"LifecycleRunner target_id {self.target_id!r} does not match "
                    f"adapter TargetBinding.framework_target_id {bound!r}"
                ),
                test_specific=True,
            )

        if execution_lease is not None:
            refusal = self._verify_execution_lease(defn, execution_lease)
            if refusal is not None:
                return self._blocked_without_adapter(
                    defn, refusal, test_specific=False
                )
            execution_lease.consume()
            run_id = execution_lease.run_id
            self._defer_completion = True
        else:
            self.store.detect_incomplete()

            # R22: disposition before ANY adapter contact (machine ownership).
            try:
                check_disposition(self.store, self.ownership_id)
            except AdmissionError as e:
                return self._blocked_without_adapter(
                    defn, str(e), test_specific=e.test_specific
                )

            run_id = self.store.begin_execution(self.ownership_id, defn.id)
        self._attach_registered_run(run_id)
        result = RunResult(run_id=run_id, test_id=defn.id, target_id=self.target_id)
        evidence = EvidenceBundle(
            self.store.runs / run_id,
            required_kinds=tuple(e.kind for e in defn.evidence),
        )
        if not self.adapter.host_persist_ok():
            evidence.host_persist_blocked = True

        baseline: BaselineSnapshot | None = None
        mutated = False
        lifecycle_stateful = lifecycle_required(defn)
        lifecycle_evidence_payload: dict | None = None
        lifecycle_auth = lifecycle_authorisation
        ownership_ledger: SessionOwnershipLedger | None = None
        assertions_done = False
        durable_complete = False

        try:
            # ---- Stage 1: prerequisites (probe only after disposition OK) ----
            try:
                caps = self.adapter.probe_capabilities()
                if lifecycle_stateful and not caps.fictional:
                    # Offline foundation accepted (ADR-0013). Genuine non-fictional
                    # lifecycle is admitted only for disposable WinUAE observation.
                    disposable_ok = (
                        getattr(
                            self.adapter,
                            "disposable_lifecycle_observation",
                            False,
                        )
                        is True
                    )
                    if not disposable_ok:
                        raise AdmissionError(
                            "non-fictional lifecycle.application execution is "
                            "disabled outside disposable WinUAE lifecycle "
                            "observation (physical ApolloOS / AE remain blocked)",
                            test_specific=False,
                        )
                if lifecycle_stateful:
                    if lifecycle_auth is None:
                        if not caps.fictional:
                            raise AdmissionError(
                                "non-fictional lifecycle.application requires "
                                "externally supplied LifecycleObjectiveAuthorisation "
                                "(adapters must not authorise themselves)",
                                test_specific=False,
                            )
                        # Fictional offline harness only: adapter may seal a
                        # simulated authorisation. Trusted extensions remain
                        # outside any sandbox guarantee.
                        seal_fn = getattr(
                            self.adapter, "seal_lifecycle_authorisation", None
                        )
                        if callable(seal_fn):
                            try:
                                # Seal against disposition ownership (registered
                                # machine_id when distinct from logical workload id).
                                lifecycle_auth = seal_fn(
                                    defn, target_id=self.ownership_id
                                )
                            except Exception as exc:  # noqa: BLE001
                                raise AdmissionError(
                                    f"lifecycle authorisation seal failed: {exc}",
                                    test_specific=False,
                                ) from exc
                    if not is_genuine_lifecycle_authorisation(lifecycle_auth):
                        raise AdmissionError(
                            "lifecycle.application requires sealed "
                            "LifecycleObjectiveAuthorisation",
                            test_specific=False,
                        )
                    assert lifecycle_auth is not None
                    if lifecycle_auth.target_id != self.ownership_id:
                        raise AdmissionError(
                            "lifecycle authorisation target_id "
                            f"{lifecycle_auth.target_id!r} does not match "
                            f"runner ownership_id {self.ownership_id!r}",
                            test_specific=False,
                        )
                    lifecycle_auth.bind_run(run_id)
                    ownership_ledger = SessionOwnershipLedger(
                        session_id=lifecycle_auth.session_id,
                        run_id=run_id,
                    )
                    self._lifecycle_ownership_ledger = ownership_ledger
                    bind_ctx = getattr(
                        self.adapter, "bind_lifecycle_run_context", None
                    )
                    if callable(bind_ctx):
                        prepare_writes = tuple(
                            str(op.args.get("path"))
                            for op in lifecycle_auth.permitted_prepare
                            if str(op.op).lower() == "write"
                            and op.args.get("path")
                        )
                        bind_ctx(
                            run_id=run_id,
                            objective_id=lifecycle_auth.objective_id,
                            target_id=lifecycle_auth.target_id,
                            session_id=lifecycle_auth.session_id,
                            max_reclaim_tolerance_bytes=(
                                lifecycle_auth.max_reclaim_tolerance_bytes
                            ),
                            permitted_prepare_write_paths=prepare_writes,
                        )
                admit_capabilities(
                    defn,
                    caps,
                    adapter=self.adapter,
                    execution_lease=execution_lease,
                    lifecycle_authorisation=lifecycle_auth,
                    # Lifecycle identity is the registered ownership machine,
                    # which may differ from the logical workload target_id.
                    target_id=self.ownership_id if lifecycle_auth is not None else self.target_id,
                )
                # Admission refuses non-fictional caps without verified ownership.
                self._observed_admitted = caps.fictional is False
                if execution_lease is not None:
                    execution_lease.mark_admitted()
                self._stage(result, 1, "completed")
                if lifecycle_stateful:
                    # Session ownership: stateful lifecycle always mutates.
                    mutated = True
            except CommunicationsError as e:
                self._comms_early(result, evidence, 1, str(e))
                return self._finish(result, evidence, run_id, durable_complete)
            except AdmissionError as e:
                result.infrastructure = InfrastructureOutcome.PREREQUISITE_BLOCKED
                result.messages.append(str(e))
                self._stage(result, 1, "failed", str(e))
                for s in range(2, 9):
                    self._stage(result, s, "skipped", "stage 1 blocked")
                result.cleanup = CleanupDisposition.CLEANUP_NOT_REQUIRED
                return self._finish(result, evidence, run_id, durable_complete)

            # ---- Stage 2: resources and safety ----
            try:
                resources = self.adapter.read_resources()
                admit_resources_and_safety(
                    defn,
                    resources,
                    fictional_capabilities=caps.fictional,
                )
                self._stage(result, 2, "completed")
            except CommunicationsError as e:
                self._comms_early(result, evidence, 2, str(e))
                return self._finish(result, evidence, run_id, durable_complete)
            except AdmissionError as e:
                result.infrastructure = InfrastructureOutcome.PREREQUISITE_BLOCKED
                result.messages.append(str(e))
                self._stage(result, 2, "failed", str(e))
                for s in range(3, 9):
                    self._stage(result, s, "skipped", "stage 2 blocked")
                result.cleanup = CleanupDisposition.CLEANUP_NOT_REQUIRED
                return self._finish(result, evidence, run_id, durable_complete)

            # ---- Stage 3 ----
            try:
                baseline = self.adapter.capture_baseline()
                item = evidence.add_collected(
                    "baseline", 3, self._public_baseline_payload(baseline),
                )
                if not self._persist_item(result, evidence, item, stage=3):
                    for s in range(4, 9):
                        self._stage(result, s, "skipped", "baseline unavailable")
                    return self._finish(result, evidence, run_id, durable_complete)
                self._seal_live_baseline_admission(run_id, baseline, item.payload)
                self._seal_application_ready_baseline_admission(
                    run_id, baseline, item.payload
                )
                self._stage(result, 3, "completed")
            except ClassifiedLifecycleError as e:
                self._classified_failure(
                    result, evidence, 3, e, mutated=False
                )
                return self._finish(result, evidence, run_id, durable_complete)
            except CommunicationsError as e:
                self._comms_mid(result, evidence, 3, str(e), mutated=False)
                return self._finish(result, evidence, run_id, durable_complete)
            except BaselineError as e:
                result.infrastructure = InfrastructureOutcome.SETUP_FAILED
                result.messages.append(str(e))
                self._stage(result, 3, "failed", str(e))
                for s in range(4, 9):
                    self._stage(result, s, "skipped", "baseline capture failed")
                return self._finish(result, evidence, run_id, durable_complete)
            except ResourceBreach as e:
                result.infrastructure = InfrastructureOutcome.RESOURCE_BREACH
                result.messages.append(str(e))
                self._stage(result, 3, "failed", str(e))
                self._taint(result, "resource breach during baseline")
                for s in range(4, 9):
                    self._stage(result, s, "skipped", "resource breach")
                return self._finish(result, evidence, run_id, durable_complete)

            max_scratch = defn.resources.max_scratch_bytes

            # ---- Stage 4 ----
            try:
                prep = self.adapter.prepare(defn.prepare, max_scratch_bytes=max_scratch)
                mutated = mutated or _ops_mutate(defn.prepare)
                self._sync_lifecycle_ledger(ownership_ledger)
                item = evidence.add_collected("prepare", 4, prep)
                if not self._persist_item(result, evidence, item, stage=4):
                    self._halt_after_evidence_fail(
                        result, evidence, defn, mutated=mutated, baseline=baseline,
                    )
                    return self._finish(result, evidence, run_id, durable_complete)
                self._stage(result, 4, "completed")
            except CommunicationsError as e:
                self._comms_mid(
                    result, evidence, 4, str(e),
                    mutated=mutated or _ops_mutate(defn.prepare),
                )
                return self._finish(result, evidence, run_id, durable_complete)
            except ResourceBreach as e:
                result.infrastructure = InfrastructureOutcome.RESOURCE_BREACH
                result.messages.append(str(e))
                self._stage(result, 4, "failed", str(e))
                mutated = mutated or _ops_mutate(defn.prepare)
                self._taint(result, "resource breach during prepare")
                self._attempt_cleanup(
                    result, evidence, defn, baseline,
                    mutated=mutated, skip_if_unpersisted=True,
                )
                return self._finish(result, evidence, run_id, durable_complete)
            except AdapterError as e:
                result.infrastructure = InfrastructureOutcome.SETUP_FAILED
                result.messages.append(str(e))
                self._stage(result, 4, "failed", str(e))
                mutated = mutated or _ops_mutate(defn.prepare)
                self._attempt_cleanup(
                    result, evidence, defn, baseline, mutated=mutated,
                )
                return self._finish(result, evidence, run_id, durable_complete)

            # ---- Stage 5 ----
            execute_mutates = _ops_mutate(defn.execute)
            needs_observation = any(
                op.op.lower() == "observe_directory_listing" for op in defn.execute
            )
            # Authoritative run-local observation snapshot (not adapter cache).
            run_observation: dict | None = None
            try:
                exe = self.adapter.execute(defn.execute, max_scratch_bytes=max_scratch)
                mutated = mutated or execute_mutates
                if needs_observation:
                    try:
                        run_observation = self._authoritative_observation_from_execute(
                            defn, exe,
                        )
                        # Observation-only: validated snapshot + framework metadata.
                        # Do not retain generic adapter output / scratch fields.
                        public_exec = build_observation_only_execute_evidence(
                            run_observation,
                        )
                    except ObservationError as e:
                        return self._observation_integrity_failure(
                            result,
                            evidence,
                            defn,
                            baseline,
                            run_id,
                            durable_complete,
                            mutated=mutated,
                            stage=5,
                            detail="observation integrity failure during collection",
                            error=e,
                        )
                else:
                    public_exec = self._legacy_public_execute_payload(exe)

                self._sync_lifecycle_ledger(ownership_ledger)
                if lifecycle_stateful and isinstance(exe, dict):
                    raw_life = exe.get("application_lifecycle")
                    if isinstance(raw_life, dict):
                        lifecycle_evidence_payload = dict(raw_life)
                        public_exec["application_lifecycle"] = dict(raw_life)
                    elif raw_life is None:
                        lifecycle_evidence_payload = None
                    else:
                        lifecycle_evidence_payload = {"_malformed": True}

                item = evidence.add_collected("execute", 5, public_exec)
                if not self._persist_item(result, evidence, item, stage=5):
                    if needs_observation:
                        result.functional = FunctionalVerdict.NOT_EXECUTED
                    self._halt_after_evidence_fail(
                        result, evidence, defn, mutated=mutated, baseline=baseline,
                    )
                    return self._finish(result, evidence, run_id, durable_complete)

                if lifecycle_stateful:
                    life_item = evidence.add_collected(
                        "application_lifecycle",
                        5,
                        lifecycle_evidence_payload,
                    )
                    if not self._persist_item(
                        result, evidence, life_item, stage=5,
                    ):
                        self._halt_after_evidence_fail(
                            result,
                            evidence,
                            defn,
                            mutated=mutated,
                            baseline=baseline,
                        )
                        return self._finish(
                            result, evidence, run_id, durable_complete
                        )

                if needs_observation:
                    # Durable authoritative observation before any assertion evaluation.
                    obs_item = evidence.add_collected(
                        "directory_listing_observation",
                        5,
                        dict(run_observation) if run_observation is not None else None,
                    )
                    if run_observation is None or not self._persist_item(
                        result, evidence, obs_item, stage=5,
                    ):
                        result.functional = FunctionalVerdict.NOT_EXECUTED
                        if result.infrastructure == InfrastructureOutcome.NOT_ATTEMPTED:
                            result.infrastructure = (
                                InfrastructureOutcome.HOST_PERSISTENCE_FAILED
                                if evidence.host_persist_blocked
                                else InfrastructureOutcome.EVIDENCE_TRANSFER_FAILED
                            )
                        detail = "authoritative observation not durably persisted"
                        result.messages.append(detail)
                        self._halt_after_evidence_fail(
                            result, evidence, defn, mutated=mutated, baseline=baseline,
                        )
                        return self._finish(result, evidence, run_id, durable_complete)
                self._stage(result, 5, "completed")
            except ClassifiedLifecycleError as e:
                mutated = mutated or execute_mutates
                self._classified_failure(
                    result, evidence, 5, e, mutated=mutated
                )
                return self._finish(result, evidence, run_id, durable_complete)
            except ObservationError as e:
                mutated = mutated or execute_mutates
                return self._observation_integrity_failure(
                    result,
                    evidence,
                    defn,
                    baseline,
                    run_id,
                    durable_complete,
                    mutated=mutated,
                    stage=5,
                    detail="observation integrity failure during collection",
                    error=e,
                )
            except CommunicationsError as e:
                self._comms_mid(
                    result, evidence, 5, str(e), mutated=mutated or execute_mutates,
                )
                return self._finish(result, evidence, run_id, durable_complete)
            except AdapterError as e:
                mutated = mutated or execute_mutates
                msg = str(e)
                result.infrastructure = InfrastructureOutcome.SETUP_FAILED
                result.messages.append(msg)
                self._stage(result, 5, "failed", msg)
                if "CLEANUP-FAIL" in msg:
                    result.cleanup = CleanupDisposition.CLEANUP_FAILED
                    self._taint(result, msg)
                elif "UNCERTAIN" in msg:
                    result.cleanup = CleanupDisposition.UNCERTAIN
                    self._taint(result, msg)
                else:
                    self._attempt_cleanup(
                        result, evidence, defn, baseline, mutated=mutated,
                        skip_if_unpersisted=True,
                    )
                return self._finish(result, evidence, run_id, durable_complete)
            except ResourceBreach as e:
                result.infrastructure = InfrastructureOutcome.RESOURCE_BREACH
                result.messages.append(str(e))
                self._stage(result, 5, "failed", str(e))
                mutated = mutated or execute_mutates
                self._taint(result, "resource breach during execution")
                self._attempt_cleanup(
                    result, evidence, defn, baseline, mutated=mutated,
                    skip_if_unpersisted=True,
                )
                return self._finish(result, evidence, run_id, durable_complete)

            # ---- Stage 6 ----
            try:
                self.adapter.signal_stage(6)
                view = self.adapter.state_view()
                if needs_observation:
                    if run_observation is None:
                        return self._observation_integrity_failure(
                            result,
                            evidence,
                            defn,
                            baseline,
                            run_id,
                            durable_complete,
                            mutated=mutated,
                            stage=6,
                            detail="authoritative observation unavailable for assertions",
                            error=ObservationError("missing run observation snapshot"),
                        )
                    try:
                        # Re-validate snapshot; never read mutable adapter.last_observation.
                        observation = validate_public_directory_listing_observation(
                            run_observation
                        )
                        if any(
                            a.kind
                            in {
                                "observation_entry_count_equals",
                                "observation_empty_directory_equals",
                            }
                            for a in defn.assertions
                        ) and not observation_supports_exact_count_assertions(
                            observation
                        ):
                            raise ObservationError(
                                "incomplete/unparsed listing cannot satisfy exact "
                                "count or emptiness assertions"
                            )
                    except ObservationError as e:
                        return self._observation_integrity_failure(
                            result,
                            evidence,
                            defn,
                            baseline,
                            run_id,
                            durable_complete,
                            mutated=mutated,
                            stage=6,
                            detail="observation integrity failure before assertions",
                            error=e,
                        )
                    passed, detail = self._evaluate(
                        defn, view.last_output, view, observation=observation,
                    )
                else:
                    passed, detail = self._evaluate(
                        defn, view.last_output, view, observation=None,
                    )
                assertions_done = True
                result.functional = (
                    FunctionalVerdict.PASS if passed else FunctionalVerdict.FAIL
                )
                lifecycle_detail = ""
                if lifecycle_stateful:
                    ledger_paths = (
                        ownership_ledger.owned_paths
                        if ownership_ledger is not None
                        else ()
                    )
                    binding = (
                        self._lifecycle_binding(lifecycle_auth)
                        if lifecycle_auth is not None
                        else None
                    )
                    baseline_free = (
                        baseline.free_bytes if baseline is not None else None
                    )
                    life_issues = validate_application_lifecycle_evidence(
                        lifecycle_evidence_payload,
                        binding=binding,
                        verification_stage=VerificationStage.EXECUTE,
                        authoritative_owned_paths=ledger_paths,
                        framework_baseline_free_bytes=baseline_free,
                        max_tolerance_bytes=(
                            lifecycle_auth.max_reclaim_tolerance_bytes
                            if lifecycle_auth is not None
                            else 0
                        ),
                        require_filesystem_clean=False,
                        require_resource_reclaim=False,
                        artefact_store=self._artefact_store(),
                    )
                    if life_issues:
                        passed = False
                        result.functional = FunctionalVerdict.FAIL
                        lifecycle_detail = "; ".join(life_issues)
                        detail = (
                            f"{detail}; lifecycle contract failed: "
                            f"{lifecycle_detail}"
                            if detail
                            else f"lifecycle contract failed: {lifecycle_detail}"
                        )
                        self._taint_lifecycle(result, life_issues)
                self._stage(result, 6, "completed" if passed else "failed", detail)
                item = evidence.add_collected(
                    "assertions",
                    6,
                    {
                        "passed": passed,
                        "detail": detail,
                        **(
                            {"lifecycle_issues": lifecycle_detail}
                            if lifecycle_detail
                            else {}
                        ),
                    },
                )
                if not self._persist_item(result, evidence, item, stage=6):
                    # Functional verdict already recorded; halt further ops.
                    self._halt_after_evidence_fail(
                        result, evidence, defn, mutated=mutated, baseline=baseline,
                    )
                    return self._finish(result, evidence, run_id, durable_complete)
            except CommunicationsError as e:
                if not assertions_done:
                    result.functional = FunctionalVerdict.NOT_EXECUTED
                self._comms_mid(result, evidence, 6, str(e), mutated=mutated)
                return self._finish(result, evidence, run_id, durable_complete)

            # ---- Stage 7 ----
            try:
                kinds = tuple(e.kind for e in defn.evidence) or ("stdout",)
                if needs_observation:
                    # Contact stage 7 for communications-loss semantics, but do not
                    # merge arbitrary adapter fetch payloads into public evidence.
                    self.adapter.signal_stage(7)
                    if run_observation is None:
                        return self._observation_integrity_failure(
                            result,
                            evidence,
                            defn,
                            baseline,
                            run_id,
                            durable_complete,
                            mutated=mutated,
                            stage=7,
                            detail="authoritative observation missing during consolidate",
                            error=ObservationError("missing run observation snapshot"),
                        )
                    try:
                        baseline_payload = None
                        if "baseline" in kinds:
                            if baseline is None:
                                raise ObservationError(
                                    "baseline evidence required but baseline missing"
                                )
                            # Reuse stage-3 snapshot via explicitly permitted shape.
                            baseline_payload = self._public_baseline_payload(
                                baseline, as_observation_error=True,
                            )
                        payload = build_observation_retrieved_evidence(
                            observation=run_observation,
                            baseline=baseline_payload,
                            include_observation=(
                                "directory_listing_observation" in kinds
                            ),
                            include_baseline=("baseline" in kinds),
                            allow_observed_retained=self._observed_admitted,
                            live_admission=self._live_admission,
                        )
                    except ObservationError as e:
                        return self._observation_integrity_failure(
                            result,
                            evidence,
                            defn,
                            baseline,
                            run_id,
                            durable_complete,
                            mutated=mutated,
                            stage=7,
                            detail="observation integrity failure during evidence consolidate",
                            error=e,
                        )
                else:
                    payload = self.adapter.fetch_evidence(kinds)
                item = evidence.add_collected("retrieved", 7, payload)
                if not self._persist_item(result, evidence, item, stage=7):
                    self._halt_after_evidence_fail(
                        result, evidence, defn, mutated=mutated, baseline=baseline,
                    )
                    return self._finish(result, evidence, run_id, durable_complete)
                self._stage(result, 7, "completed")
            except ObservationError as e:
                return self._observation_integrity_failure(
                    result,
                    evidence,
                    defn,
                    baseline,
                    run_id,
                    durable_complete,
                    mutated=mutated,
                    stage=7,
                    detail="observation integrity failure during evidence consolidate",
                    error=e,
                )
            except CommunicationsError as e:
                if "lost" in str(e).lower() or "reboot" in str(e).lower():
                    evidence.mark_lost("retrieved", 7, str(e))
                else:
                    evidence.mark_inaccessible("retrieved", 7, str(e))
                self._comms_mid(result, evidence, 7, str(e), mutated=mutated)
                return self._finish(result, evidence, run_id, durable_complete)

            # ---- Stage 8 ----
            self._attempt_cleanup(
                result, evidence, defn, baseline, mutated=mutated,
            )

            # Post-cleanup final verification is mandatory before overall success.
            # When execute-stage lifecycle already failed, do not override that
            # disposition via a later final check.
            if (
                lifecycle_stateful
                and result.functional == FunctionalVerdict.PASS
            ):
                final_issues = self._verify_lifecycle_post_cleanup(
                    result,
                    evidence,
                    defn,
                    baseline,
                    lifecycle_auth=lifecycle_auth,
                    ownership_ledger=ownership_ledger,
                )
                if final_issues:
                    # Preserve dimension separation: assertions may have passed,
                    # but overall success is refused.
                    result.functional = FunctionalVerdict.FAIL
                    self._taint_lifecycle(result, final_issues)
                    if result.infrastructure == InfrastructureOutcome.NOT_ATTEMPTED:
                        result.infrastructure = InfrastructureOutcome.COMPLETED
                    durable_complete = True
                    return self._finish(result, evidence, run_id, durable_complete)

            if result.infrastructure == InfrastructureOutcome.NOT_ATTEMPTED:
                result.infrastructure = InfrastructureOutcome.COMPLETED
            durable_complete = True
            return self._finish(result, evidence, run_id, durable_complete)

        except OverlappingExecutionError:
            raise
        except OSError as e:
            result.messages.append(f"host persistence error: {e}")
            result.infrastructure = InfrastructureOutcome.HOST_PERSISTENCE_FAILED
            self._taint(result, f"host persistence error: {e}")
            return self._finish(result, evidence, run_id, durable_complete)
        except Exception as e:  # noqa: BLE001
            result.messages.append(f"runner error: {e}")
            result.infrastructure = InfrastructureOutcome.INTERRUPTED
            self._taint(result, f"runner error: {e}")
            return self._finish(result, evidence, run_id, durable_complete)

    def _bind_registered_loopback(self, defn: TestDefinition) -> str | None:
        """Bind a loopback real-target run; return a refusal reason or None."""
        adapter = self.adapter
        if not getattr(type(adapter), "real_target_transport", False):
            return None
        adapter.registered_loopback_binding = None
        host = getattr(adapter, "host", None)
        if not isinstance(host, str):
            return f"real-target adapter {type(adapter).__name__} exposes no host"
        from atestframework.admit.disposable_registry import is_loopback_host

        if not is_loopback_host(host):
            return None
        from atestframework.admit.registered_binding import bind_registered_loopback_run

        try:
            binding = bind_registered_loopback_run(
                adapter_name=str(
                    getattr(adapter, "registered_adapter_name", type(adapter).__name__)
                ),
                host=host,
                port=int(getattr(adapter, "port", -1)),
                store=self.store,
                ownership_id=self.ownership_id,
                defn=defn,
                machine_id=getattr(adapter, "expected_machine_id", None),
                objective_id=getattr(adapter, "authorised_objective_id", None),
            )
        except Exception as e:  # noqa: BLE001 — any binding failure refuses before contact
            return str(e)
        adapter.registered_loopback_binding = binding
        return None

    def _attach_registered_run(self, run_id: str) -> None:
        self._live_run_id = run_id
        self._live_run_started_at = datetime.now(timezone.utc)
        binding = getattr(self.adapter, "registered_loopback_binding", None)
        if binding is None:
            return
        from atestframework.admit.registered_binding import (
            attach_binding_to_run,
            revoke_binding,
        )

        try:
            attach_binding_to_run(binding, run_id)
        except Exception:  # noqa: BLE001 — an unattached binding refuses all contact
            revoke_binding(binding)

    def _revoke_registered_loopback(self) -> None:
        if not getattr(type(self.adapter), "real_target_transport", False):
            return
        binding = getattr(self.adapter, "registered_loopback_binding", None)
        if binding is not None:
            from atestframework.admit.registered_binding import revoke_binding

            revoke_binding(binding)
        self.adapter.registered_loopback_binding = None

    def _blocked_without_adapter(
        self, defn: TestDefinition, message: str, *, test_specific: bool,
    ) -> RunResult:
        """Zero adapter calls: host-only blocked result with unique run id."""
        run_id = self.store.allocate_blocked_run_id(self.ownership_id, defn.id)
        result = RunResult(run_id=run_id, test_id=defn.id, target_id=self.target_id)
        result.infrastructure = InfrastructureOutcome.PREREQUISITE_BLOCKED
        result.messages.append(message)
        result.cleanup = CleanupDisposition.CLEANUP_NOT_REQUIRED
        self._stage(result, 1, "failed", message)
        for s in range(2, 10):
            self._stage(result, s, "skipped", "blocked before adapter contact")
        out = self.store.runs / run_id
        result.evidence_completeness = EvidenceCompleteness.NONE
        atomic_write_json(out / "result.json", result.to_dict())
        return result

    def _persist_item(
        self, result: RunResult, evidence: EvidenceBundle, item, *, stage: int,
    ) -> bool:
        try:
            status = evidence.transfer_and_persist(
                item, transfer_ok=self.adapter.transfer_ok(),
            )
        except OSError as e:
            result.infrastructure = InfrastructureOutcome.HOST_PERSISTENCE_FAILED
            result.messages.append(f"evidence index/persist failed: {e}")
            self._stage(result, stage, "failed", str(e))
            self._taint(result, "evidence persistence failed")
            return False
        if status != EvidenceStatus.DURABLY_PERSISTED:
            if status == EvidenceStatus.TRANSFERRED_NOT_PERSISTED or evidence.host_persist_blocked:
                result.infrastructure = InfrastructureOutcome.HOST_PERSISTENCE_FAILED
            else:
                result.infrastructure = InfrastructureOutcome.EVIDENCE_TRANSFER_FAILED
            result.messages.append(f"evidence not durably persisted at stage {stage}")
            self._stage(result, stage, "failed", status.value)
            self._taint(result, "unpersisted evidence")
            return False
        return True

    def _halt_after_evidence_fail(
        self, result, evidence, defn, *, mutated, baseline,
    ) -> None:
        for s in range(max((x.stage for x in result.stages), default=0) + 1, 9):
            if s == 8:
                continue
            if not any(st.stage == s for st in result.stages):
                self._stage(result, s, "skipped", "halted after evidence failure")
        self._attempt_cleanup(
            result, evidence, defn, baseline,
            mutated=mutated, skip_if_unpersisted=True,
        )

    def _authoritative_observation_from_execute(
        self, defn: TestDefinition, exe: object,
    ) -> dict:
        """Validate execute observation and bind it to the requested operation."""
        listing_ops = [
            op for op in defn.execute if op.op.lower() == "observe_directory_listing"
        ]
        if len(listing_ops) != 1:
            raise ObservationError("expected exactly one observe_directory_listing op")
        requested = listing_ops[0]
        if not isinstance(exe, dict):
            raise ObservationError("execute result must be an object")
        raw_obs = exe.get("observation")
        if raw_obs is None:
            raise ObservationError("execute result missing observation")
        req_path = requested.args["path"]
        req_recursive = requested.args["recursive"]
        if not isinstance(req_path, str) or not isinstance(req_recursive, bool):
            raise ObservationError("requested observation arguments have invalid types")
        bound = bind_observation_to_request(
            raw_obs,
            requested_path=req_path,
            requested_recursive=req_recursive,
        )
        observed = is_observed_observation(bound)
        if observed and not self._observed_admitted:
            raise ObservationError(
                "Observed observation provenance refused without verified "
                "formal-observation ownership"
            )
        if self._observed_admitted and not observed:
            raise ObservationError(
                "verified physical ownership requires Observed observation provenance"
            )
        return bound

    def _public_baseline_payload(
        self, baseline: BaselineSnapshot, *, as_observation_error: bool = False,
    ) -> dict:
        """Public baseline evidence from the snapshot plus adapter metadata.

        Ordinary adapters provide no metadata (fictional simulated baseline).
        Formal observation adapters describe a projected retained baseline.
        Registered disposable adapters describe a current-run live reading,
        which is published only after the runner verifies it independently.
        """
        fictional: Any = True
        retained: Any = None
        live: Any = None
        meta_fn = getattr(self.adapter, "public_baseline_metadata", None)
        try:
            if callable(meta_fn):
                meta = meta_fn()
                if meta is not None:
                    if not isinstance(meta, dict):
                        raise ObservationError("baseline metadata must be an object")
                    fictional = meta.get("fictional", True)
                    retained = meta.get("retained")
                    live = meta.get("live")
            if live is not None:
                self._live_admission = self._verify_live_baseline(live, baseline)
            return build_public_baseline_payload(
                free_bytes=baseline.free_bytes,
                paths=baseline.paths,
                owned_paths=baseline.owned_paths,
                environment=baseline.environment,
                fictional=fictional,
                retained=retained,
                allow_observed_retained=self._observed_admitted,
                live=live,
                live_admission=self._live_admission if live is not None else None,
            )
        except ObservationError as e:
            if as_observation_error:
                raise
            raise BaselineError(f"baseline evidence integrity failure: {e}") from e

    def _verify_live_baseline(self, live: Any, baseline: BaselineSnapshot) -> Any:
        """Independently admit a current-run live baseline or refuse it."""
        from atestframework.adapt.live_baseline import LiveBaselineError, verify_live_baseline
        from atestframework.admit.registered_binding import require_bound_loopback_contact

        adapter = self.adapter
        binding = getattr(adapter, "registered_loopback_binding", None)
        store = getattr(adapter, "artefact_store", None)

        def verify_session(b: Any) -> Any:
            return require_bound_loopback_contact(
                host=str(getattr(adapter, "host", "")),
                port=int(getattr(adapter, "port", -1)),
                adapter_name=str(
                    getattr(adapter, "registered_adapter_name", type(adapter).__name__)
                ),
                binding=b,
            )

        try:
            return verify_live_baseline(
                live,
                run_id=self._live_run_id or "",
                free_bytes=baseline.free_bytes,
                binding=binding,
                artefact_root=getattr(store, "root", None),
                verify_session=verify_session,
                started_at=self._live_run_started_at,
            )
        except LiveBaselineError as e:
            raise ObservationError(str(e)) from e

    def _seal_live_baseline_admission(
        self, run_id: str, baseline: BaselineSnapshot, payload: Any,
    ) -> None:
        """Durably seal current-run live baseline admission beside Stage 3 evidence.

        The independent consumer evaluator uses this sealed record, together with
        the durable artefact and Stage 3 markers, so current-format evidence
        cannot be silently downgraded to the historical nine-artefact contract
        merely by removing the artefact and rewriting the Stage 3 markers.
        """
        admission = getattr(self, "_live_admission", None)
        if admission is None or not run_id:
            return
        from atestframework.adapt.live_baseline import (
            LIVE_BASELINE_ADMISSION_SCHEMA,
            is_genuine_live_admission,
        )
        from atestframework.persist import atomic_write_json

        if not is_genuine_live_admission(admission):
            return
        if not isinstance(payload, dict) or payload.get("fictional") is not False:
            return
        binding = getattr(self.adapter, "registered_loopback_binding", None)
        evidence_dir = self.store.runs / run_id / "evidence"
        evidence_dir.mkdir(parents=True, exist_ok=True)
        markers = dict(getattr(admission, "markers", {}) or {})
        sealed = {
            "schema": LIVE_BASELINE_ADMISSION_SCHEMA,
            "run_id": run_id,
            "target_id": getattr(binding, "machine_id", None)
            or markers.get("live_baseline_target_id"),
            "session_id": getattr(binding, "session_id", None)
            or markers.get("live_baseline_session_id"),
            "objective_id": getattr(binding, "objective_id", None),
            "free_bytes": int(baseline.free_bytes),
            "markers": markers,
        }
        atomic_write_json(evidence_dir / "live_baseline_admission.json", sealed)

    def _seal_application_ready_baseline_admission(
        self, run_id: str, baseline: BaselineSnapshot, payload: Any,
    ) -> None:
        """Seal a genuine qualified application-ready admission beside Stage 3."""
        from atestframework.adapt.application_ready_baseline import (
            APPLICATION_READY_ADMISSION_FILENAME,
            APPLICATION_READY_ADMISSION_SCHEMA,
            is_genuine_application_ready_admission,
            validate_application_ready_record,
        )

        admission = getattr(self.adapter, "application_ready_admission", None)
        artefact = getattr(self.adapter, "application_ready_artefact", None)
        if admission is None and artefact is None:
            return
        if (
            not is_genuine_application_ready_admission(admission)
            or not isinstance(artefact, dict)
        ):
            raise BaselineError("application-ready baseline admission is not genuine")
        record = validate_application_ready_record(admission.record)
        if int(record["reading"]["total_free"]) != int(baseline.free_bytes):
            raise BaselineError(
                "application-ready reading does not match the fresh Stage 3 baseline"
            )
        store = self._artefact_store()
        issues = (
            store.verify(
                artefact_id=str(artefact.get("artefact_id") or ""),
                expected_digest=str(artefact.get("content_digest") or ""),
                domain="application_ready_baseline",
            )
            if store is not None
            else ["application-ready durable artefact store missing"]
        )
        if issues:
            raise BaselineError(
                f"application-ready baseline artefact verification failed: {issues}"
            )
        live_admission = _load_json_if_object(
            self.store.runs / run_id / "evidence" / "live_baseline_admission.json"
        )
        if live_admission is None:
            raise BaselineError(
                "application-ready baseline requires sealed current-run Stage 3 provenance"
            )
        sealed = {
            "schema": APPLICATION_READY_ADMISSION_SCHEMA,
            "application_run_id": run_id,
            "record": record,
            "artefact": dict(artefact),
            "live_baseline_admission": live_admission,
            "qualified_environment_admission": dict(
                getattr(self.adapter, "qualified_environment_admission", {}) or {}
            ),
        }
        atomic_write_json(
            self.store.runs
            / run_id
            / "evidence"
            / APPLICATION_READY_ADMISSION_FILENAME,
            sealed,
        )

    def _application_ready_free_bytes(self) -> int | None:
        getter = getattr(self.adapter, "application_ready_baseline_free_bytes", None)
        if not callable(getter):
            return None
        value = getter()
        return (
            int(value)
            if isinstance(value, int) and not isinstance(value, bool) and value >= 0
            else None
        )

    def _verify_execution_lease(
        self, defn: TestDefinition, lease: object,
    ) -> str | None:
        """Return a refusal reason, or None when the lease owns this exact run."""
        prefix = "execution lease refused: "
        if not is_genuine_execution_lease(lease):
            return prefix + "genuine sealed FormalObservationExecutionLease required"
        assert isinstance(lease, FormalObservationExecutionLease)
        if lease.consumed:
            return prefix + "lease already consumed (no reuse)"
        try:
            same_store = Path(lease.authoritative_root).resolve() == Path(
                self.store.root
            ).resolve()
        except (OSError, TypeError, ValueError):
            same_store = False
        if not same_store:
            return prefix + "lease belongs to a different disposition store"
        if lease.target_id != self.target_id:
            return prefix + "target_id mismatch"
        if lease.test_id != defn.id:
            return prefix + "test_id mismatch"
        if lease.test_specification_digest != test_specification_digest(defn):
            return prefix + (
                "test specification digest mismatch (substituted specification)"
            )
        try:
            marker = self.store._read_marker(self.target_id)
            holder = self.store.marker_holder_state(self.target_id)
        except Exception as e:  # noqa: BLE001
            return prefix + f"exclusion marker unreadable: {type(e).__name__}"
        if not isinstance(marker, dict):
            return prefix + "no exclusion held for target"
        if (
            marker.get("run_id") != lease.run_id
            or marker.get("target_id") != self.target_id
            or marker.get("status") != "in_progress"
        ):
            return prefix + "exclusion is not held by the lease run"
        if holder != "active":
            return prefix + f"exclusion holder is {holder!r}, not active"
        run_dir = self.store.runs / lease.run_id
        try:
            run_marker = json.loads(
                (run_dir / "marker.json").read_text(encoding="utf-8")
            )
        except (OSError, json.JSONDecodeError):
            return prefix + "run marker missing or unreadable"
        if not isinstance(run_marker, dict) or run_marker.get("status") != "in_progress":
            return prefix + "run marker is not in_progress"
        if (run_dir / "result.json").exists():
            return prefix + "run already has a result"
        verify = getattr(self.adapter, "verify_execution_lease", None)
        if not callable(verify):
            return prefix + "adapter cannot verify execution leases"
        try:
            verify(lease, defn)
        except Exception as e:  # noqa: BLE001
            return prefix + f"adapter verification failed: {e}"
        return None

    def _legacy_public_execute_payload(self, exe: object) -> dict:
        """Non-observation execute evidence: explicit safe subset only."""
        if not isinstance(exe, dict):
            return {"phase": "execute"}
        out: dict = {"phase": exe.get("phase", "execute")}
        for key in (
            "output",
            "rc",
            "command",
            "destination_file",
            "paths",
            "owned_paths",
            "allocations",
            "scratch_used_bytes",
            "free_bytes",
            "route_outcome",
            "route_reason",
            "oracle_ok",
            "oracle_detail",
            "echo_route",
            "echo_capture",
            "return_code_capture",
            "shell_observation",
            "cases",
            "application_lifecycle",
            "adapter_declared_success",
            "session_ownership",
            "reclamation_diagnostic",
            "environment_qualification",
        ):
            if key in exe:
                out[key] = exe[key]
        return out

    def _observation_integrity_failure(
        self,
        result: RunResult,
        evidence: EvidenceBundle,
        defn: TestDefinition,
        baseline: BaselineSnapshot | None,
        run_id: str,
        durable_complete: bool,
        *,
        mutated: bool,
        stage: int,
        detail: str,
        error: ObservationError,
    ) -> RunResult:
        """Observation integrity failure — never fabricate a functional verdict."""
        result.functional = FunctionalVerdict.NOT_EXECUTED
        result.infrastructure = InfrastructureOutcome.SETUP_FAILED
        result.messages.append(detail)
        # Preserve already-safe public observation failure categories (R86).
        err_text = str(error)
        if err_text.startswith("restricted directory observation failed:"):
            result.messages.append(err_text)
        self._stage(result, stage, "failed", detail)
        for s in range(stage + 1, 9):
            if not any(st.stage == s for st in result.stages):
                if s == 8:
                    continue
                self._stage(result, s, "skipped", "observation integrity failure")
        item = evidence.add_collected(
            "observation_integrity",
            stage,
            {
                "detail": detail,
                "observation_error": type(error).__name__,
                **(
                    {"public_failure_message": err_text}
                    if err_text.startswith(
                        "restricted directory observation failed:"
                    )
                    else {}
                ),
            },
        )
        try:
            self._persist_item(result, evidence, item, stage=stage)
        except Exception:  # noqa: BLE001
            pass
        self._attempt_cleanup(
            result, evidence, defn, baseline, mutated=mutated,
        )
        return self._finish(result, evidence, run_id, durable_complete)

    def _evaluate(
        self, defn, output: str, view, *, observation: dict | None = None,
    ) -> tuple[bool, str]:
        return evaluate_assertions(defn, output, view, observation=observation)

    def _lifecycle_binding(
        self, auth: LifecycleObjectiveAuthorisation,
    ) -> LifecycleEvidenceBinding:
        require_store = getattr(
            self.adapter, "lifecycle_require_artefact_verification", False
        ) is True
        return LifecycleEvidenceBinding(
            run_id=auth.run_id or "",
            objective_id=auth.objective_id,
            target_id=auth.target_id,
            session_id=auth.session_id,
            allow_simulated=auth.fictional,
            require_retained_artefact_verification=require_store,
            max_artefact_staleness_seq=int(
                getattr(self.adapter, "lifecycle_max_artefact_staleness_seq", 0) or 0
            ),
        )

    def _artefact_store(self) -> Any | None:
        return getattr(self.adapter, "artefact_store", None)

    def _sync_lifecycle_ledger(
        self, ledger: SessionOwnershipLedger | None,
    ) -> None:
        """Record only verified authorised acquisitions — never raw adapter paths."""
        if ledger is None:
            return
        report = getattr(self.adapter, "verified_session_acquisitions", None)
        if not callable(report):
            return
        store = self._artefact_store()
        for acq in report() or ():
            path = getattr(acq, "path", None)
            artefact_id = getattr(acq, "artefact_id", None)
            digest = getattr(acq, "content_digest", None)
            op_name = getattr(acq, "authorised_op", None)
            if not (path and artefact_id and digest and op_name):
                continue
            if store is not None:
                issues = store.verify(
                    artefact_id=str(artefact_id),
                    expected_digest=str(digest),
                    domain="filesystem",
                )
                if issues:
                    continue
            from atestframework.lifecycle.application_lifecycle import (
                VerifiedAcquisition,
            )

            ledger.acquire_verified(
                VerifiedAcquisition(
                    path=str(path),
                    artefact_id=str(artefact_id),
                    content_digest=str(digest),
                    authorised_op=str(op_name),
                )
            )

    def _taint_lifecycle(self, result: RunResult, issues: list[str]) -> None:
        detail = "; ".join(issues)
        disp_name = disposition_for_lifecycle_issues(issues)
        disp = (
            TargetDisposition.UNKNOWN
            if disp_name == "UNKNOWN"
            else TargetDisposition.TAINTED
        )
        self._taint(
            result,
            f"application lifecycle evidence failed: {detail}",
            disposition=disp,
        )

    def _verify_lifecycle_post_cleanup(
        self,
        result: RunResult,
        evidence: EvidenceBundle,
        defn: TestDefinition,
        baseline: BaselineSnapshot | None,
        *,
        lifecycle_auth: LifecycleObjectiveAuthorisation | None,
        ownership_ledger: SessionOwnershipLedger | None,
    ) -> list[str]:
        """Final health/termination/reclamation check after framework cleanup."""
        ledger_paths = (
            ownership_ledger.owned_paths if ownership_ledger is not None else ()
        )
        collect = getattr(self.adapter, "collect_lifecycle_final_verification", None)
        final_payload: dict | None = None
        if callable(collect):
            try:
                final_payload = collect(
                    owned_paths=ledger_paths,
                    baseline_free_bytes=(
                        self._application_ready_free_bytes()
                        if self._application_ready_free_bytes() is not None
                        else (baseline.free_bytes if baseline is not None else None)
                    ),
                )
            except Exception as exc:  # noqa: BLE001
                return [f"post-cleanup lifecycle verification failed: {exc}"]
        else:
            return ["post-cleanup lifecycle verification collector missing"]

        binding = (
            self._lifecycle_binding(lifecycle_auth)
            if lifecycle_auth is not None
            else None
        )
        issues = validate_application_lifecycle_evidence(
            final_payload,
            binding=binding,
            verification_stage=VerificationStage.POST_CLEANUP,
            authoritative_owned_paths=ledger_paths,
            framework_baseline_free_bytes=(
                self._application_ready_free_bytes()
                if self._application_ready_free_bytes() is not None
                else (baseline.free_bytes if baseline is not None else None)
            ),
            max_tolerance_bytes=(
                lifecycle_auth.max_reclaim_tolerance_bytes
                if lifecycle_auth is not None
                else 0
            ),
            require_filesystem_clean=True,
            require_resource_reclaim=True,
            artefact_store=self._artefact_store(),
        )
        item = evidence.add_collected(
            "application_lifecycle_final",
            8,
            {
                "evidence": final_payload,
                "issues": issues,
                "cleanup_disposition": result.cleanup.value
                if hasattr(result.cleanup, "value")
                else str(result.cleanup),
                "runner_session_owned_paths": list(ledger_paths),
            },
        )
        try:
            transfer_ok = self.adapter.transfer_ok()
            if getattr(self.adapter, "lifecycle_block_final_persist", False) is True:
                transfer_ok = False
            status = evidence.transfer_and_persist(
                item, transfer_ok=transfer_ok,
            )
            if status != EvidenceStatus.DURABLY_PERSISTED:
                issues.append(
                    "post-cleanup lifecycle evidence not durably persisted: "
                    f"{status.value}"
                )
                if result.infrastructure == InfrastructureOutcome.NOT_ATTEMPTED:
                    if status == EvidenceStatus.TRANSFERRED_NOT_PERSISTED:
                        result.infrastructure = (
                            InfrastructureOutcome.HOST_PERSISTENCE_FAILED
                        )
                    else:
                        result.infrastructure = (
                            InfrastructureOutcome.EVIDENCE_TRANSFER_FAILED
                        )
        except OSError as exc:
            issues.append(
                f"post-cleanup lifecycle evidence persistence failed: {exc}"
            )
            if result.infrastructure == InfrastructureOutcome.NOT_ATTEMPTED:
                result.infrastructure = InfrastructureOutcome.HOST_PERSISTENCE_FAILED
        if issues:
            result.messages.append(
                "post-cleanup lifecycle verification failed: " + "; ".join(issues)
            )
        return issues

    def _attempt_cleanup(
        self,
        result: RunResult,
        evidence: EvidenceBundle,
        defn: TestDefinition,
        baseline: BaselineSnapshot | None,
        *,
        mutated: bool,
        skip_if_unpersisted: bool = False,
    ) -> None:
        # Stateful lifecycle workloads require cleanup even with empty lists.
        if lifecycle_required(defn):
            mutated = True
        if not mutated and not defn.cleanup:
            result.cleanup = CleanupDisposition.CLEANUP_NOT_REQUIRED
            self._stage(result, 8, "skipped", "no target mutation")
            return

        if skip_if_unpersisted and evidence.has_unpersisted_target_side():
            result.cleanup = CleanupDisposition.CLEANUP_WITHHELD
            self._stage(
                result, 8, "withheld",
                "unpersisted target-side evidence must not be deleted",
            )
            self._taint(result, "cleanup withheld: unpersisted evidence")
            return

        safe, reason = self.adapter.cleanup_safe()
        if not safe:
            result.cleanup = CleanupDisposition.CLEANUP_WITHHELD
            self._stage(result, 8, "withheld", reason)
            item = evidence.add_collected("cleanup_withheld", 8, {"reason": reason})
            try:
                evidence.transfer_and_persist(item, transfer_ok=self.adapter.transfer_ok())
            except OSError:
                pass
            self._taint(result, reason)
            return

        try:
            # Cleanup ops must be declared and authorised — never synthesised from
            # unverified adapter-reported ownership.
            cleanup_ops = defn.cleanup
            payload = self.adapter.cleanup(cleanup_ops)
            verify_ok = True
            details: list[str] = []
            if baseline is None:
                verify_ok = False
                details.append("no baseline for cleanup verification")
            else:
                app_ready_free = self._application_ready_free_bytes()
                if app_ready_free is None:
                    ok, vdetails = self.adapter.verify_cleanup(baseline)
                else:
                    ok, vdetails = self.adapter.verify_cleanup(
                        baseline,
                        reclaim_baseline_free_bytes=app_ready_free,
                    )
                if not ok:
                    verify_ok = False
                    details.extend(vdetails)
            for v in defn.cleanup_verify:
                if v.kind == "path_absent":
                    path = str(v.args.get("path", ""))
                    view = self.adapter.state_view()
                    if any(is_path_under(p, path) for p in view.owned_paths):
                        verify_ok = False
                        details.append(f"owned path still present: {path}")
                elif v.kind == "memory_restored" and baseline is not None:
                    view = self.adapter.state_view()
                    if view.free_bytes != baseline.free_bytes:
                        verify_ok = False
                        details.append("free_bytes not restored to baseline")
            item = evidence.add_collected(
                "cleanup", 8, {"result": payload, "verify": details},
            )
            try:
                status = evidence.transfer_and_persist(
                    item, transfer_ok=self.adapter.transfer_ok(),
                )
                if status != EvidenceStatus.DURABLY_PERSISTED:
                    verify_ok = False
                    details.append("cleanup evidence not durably persisted")
                    if result.infrastructure == InfrastructureOutcome.NOT_ATTEMPTED:
                        if status == EvidenceStatus.TRANSFERRED_NOT_PERSISTED:
                            result.infrastructure = (
                                InfrastructureOutcome.HOST_PERSISTENCE_FAILED
                            )
                        else:
                            result.infrastructure = (
                                InfrastructureOutcome.EVIDENCE_TRANSFER_FAILED
                            )
            except OSError as e:
                verify_ok = False
                details.append(str(e))
                result.infrastructure = InfrastructureOutcome.HOST_PERSISTENCE_FAILED

            # Cleanup disposition is independent of target disposition.
            if verify_ok:
                result.cleanup = CleanupDisposition.CLEAN
                self._stage(result, 8, "completed")
            else:
                result.cleanup = CleanupDisposition.CLEANUP_FAILED
                self._stage(result, 8, "failed", "; ".join(details))
                self._taint(result, "cleanup verification failed")
        except CommunicationsError as e:
            result.cleanup = CleanupDisposition.UNCERTAIN
            self._stage(result, 8, "failed", str(e))
            if result.infrastructure == InfrastructureOutcome.NOT_ATTEMPTED:
                result.infrastructure = InfrastructureOutcome.COMMUNICATIONS_LOST
            self._taint(
                result, str(e),
                disposition=TargetDisposition.RECOVERY_REQUIRED,
            )
        except CleanupError as e:
            result.cleanup = CleanupDisposition.CLEANUP_FAILED
            self._stage(result, 8, "failed", str(e))
            self._taint(result, f"cleanup failed: {e}")

    def _comms_early(
        self, result: RunResult, evidence: EvidenceBundle, stage: int, msg: str,
    ) -> None:
        result.infrastructure = InfrastructureOutcome.COMMUNICATIONS_LOST
        result.messages.append(msg)
        self._stage(result, stage, "failed", msg)
        for s in range(stage + 1, 9):
            self._stage(result, s, "skipped", "communications lost")
        result.cleanup = CleanupDisposition.CLEANUP_NOT_REQUIRED
        self._taint(result, msg, disposition=TargetDisposition.UNKNOWN)

    def _classified_failure(
        self,
        result: RunResult,
        evidence: EvidenceBundle,
        stage: int,
        exc: ClassifiedLifecycleError,
        *,
        mutated: bool,
    ) -> None:
        """Apply shared FailureClassification without collapsing to COMMS_LOST."""
        cls = exc.classification
        msg = str(exc)
        result.infrastructure = cls.infrastructure
        result.functional = cls.functional
        result.cleanup = cls.cleanup
        result.messages.append(msg)
        self._stage(result, stage, "failed", msg)
        for s in range(stage + 1, 9):
            if s == 8:
                if cls.cleanup == CleanupDisposition.CLEANUP_WITHHELD:
                    self._stage(result, 8, "withheld", "classified terminal failure")
                else:
                    self._stage(result, 8, "skipped", "classified failure")
            else:
                self._stage(result, s, "skipped", "classified failure")
        if cls.is_communications_loss or cls.kind.value in {
            "interrupted",
            "uncertain_completion",
            "not_attempted",
            "held",
            "conflicting_markers",
            "malformed_marker",
            "unknown_ambiguous",
        }:
            evidence.mark_inaccessible(f"stage_{stage}", stage, msg)
        if cls.refuse_further_ordinary_ops:
            disposition = cls.durable_disposition or TargetDisposition.UNKNOWN
            if mutated and disposition == TargetDisposition.UNKNOWN:
                disposition = TargetDisposition.RECOVERY_REQUIRED
            self._taint(result, msg, disposition=disposition)

    def _comms_mid(
        self, result: RunResult, evidence: EvidenceBundle, stage: int, msg: str,
        *, mutated: bool,
    ) -> None:
        result.infrastructure = InfrastructureOutcome.COMMUNICATIONS_LOST
        result.messages.append(msg)
        self._stage(result, stage, "failed", msg)
        for s in range(stage + 1, 9):
            if s == 8:
                result.cleanup = CleanupDisposition.CLEANUP_WITHHELD
                self._stage(result, 8, "withheld", "target unreachable")
            else:
                self._stage(result, s, "skipped", "communications lost")
        evidence.mark_inaccessible(f"stage_{stage}", stage, msg)
        self._taint(
            result, msg,
            disposition=TargetDisposition.RECOVERY_REQUIRED if mutated
            else TargetDisposition.UNKNOWN,
        )

    def _taint(
        self,
        result: RunResult,
        reason: str,
        disposition: TargetDisposition = TargetDisposition.TAINTED,
    ) -> bool:
        """Record taint. Returns True if durable disposition persistence succeeded."""
        result.tainted = True
        result.taint_reason = reason
        try:
            self.store.mark_tainted(
                self.ownership_id, reason, disposition=disposition, run_id=result.run_id
            )
            return True
        except OSError as e:
            # Keep in-memory taint; exclusion must remain until durable disposition exists.
            result.disposition_persist_failed = True
            result.messages.append(f"could not durably record taint: {e}")
            if result.infrastructure in {
                InfrastructureOutcome.NOT_ATTEMPTED,
                InfrastructureOutcome.COMPLETED,
            }:
                result.infrastructure = InfrastructureOutcome.HOST_PERSISTENCE_FAILED
            return False

    def _stage(self, result: RunResult, stage: int, status: str, detail: str = "") -> None:
        result.stages.append(StageRecord(
            stage=stage, name=STAGE_NAMES[stage], status=status, detail=detail,
        ))

    def _finish(
        self,
        result: RunResult,
        evidence: EvidenceBundle,
        run_id: str,
        prefer_complete: bool,
    ) -> RunResult:
        from atestframework.results.success import annotate_non_masking

        result.evidence_completeness = evidence.completeness()
        # Build stage 9 into the result *before* durable write so persisted == returned.
        stage9_status = "completed"
        stage9_detail = ""
        can_write_result = True
        can_complete = True
        if evidence.host_persist_blocked or not self.adapter.host_persist_ok():
            can_write_result = False
            can_complete = False
            stage9_status = "failed"
            stage9_detail = "host persistence blocked"
            result.infrastructure = (
                result.infrastructure
                if result.infrastructure != InfrastructureOutcome.NOT_ATTEMPTED
                else InfrastructureOutcome.HOST_PERSISTENCE_FAILED
            )
            result.evidence_completeness = EvidenceCompleteness.UNVERIFIED
            self._taint(result, "host persistence failed during record")
        if can_write_result and not self.adapter.result_write_ok():
            can_write_result = False
            can_complete = False
            stage9_status = "failed"
            stage9_detail = "result write failed"
            result.infrastructure = InfrastructureOutcome.HOST_PERSISTENCE_FAILED
            self._taint(result, "result write failed")

        # Durable taint failure: never release exclusion / never mark complete (R23).
        # result.json may still be written for audit when the host allows it.
        if result.disposition_persist_failed:
            can_complete = False
            stage9_status = "failed"
            stage9_detail = "durable taint persistence failed; exclusion retained"
            result.infrastructure = InfrastructureOutcome.HOST_PERSISTENCE_FAILED

        self._stage(result, 9, stage9_status, stage9_detail)

        path = self.store.runs / run_id / "result.json"
        if can_write_result:
            try:
                atomic_write_json(path, result.to_dict())
            except OSError as e:
                result.messages.append(f"stage 9 result persist failed: {e}")
                result.stages[-1].status = "failed"
                result.stages[-1].detail = str(e)
                result.infrastructure = InfrastructureOutcome.HOST_PERSISTENCE_FAILED
                self._taint(result, "host persistence failed during record")
                annotate_non_masking(result)
                return result

        if not can_complete:
            # Incomplete exclusion retained (taint and/or write failure).
            annotate_non_masking(result)
            if can_write_result:
                try:
                    atomic_write_json(path, result.to_dict())
                except OSError:
                    pass
            return result

        if self._defer_completion:
            # Lease run: the physical finaliser is the sole completion owner.
            annotate_non_masking(result)
            if can_write_result:
                try:
                    atomic_write_json(path, result.to_dict())
                except OSError:
                    pass
            return result

        try:
            self.store.complete_execution(self.ownership_id, run_id)
        except OSError as e:
            result.messages.append(f"completion-record persist failed: {e}")
            result.stages[-1].status = "failed"
            result.stages[-1].detail = str(e)
            result.infrastructure = InfrastructureOutcome.HOST_PERSISTENCE_FAILED
            self._taint(result, "completion-record persistence failed")
            annotate_non_masking(result)
            # Rewrite result so inspection cannot treat this as a full success.
            if can_write_result:
                try:
                    atomic_write_json(path, result.to_dict())
                except OSError as e2:
                    result.messages.append(
                        f"could not amend result after completion failure: {e2}"
                    )
            # Exclusion and incomplete marker remain.
            return result
        annotate_non_masking(result)
        if can_write_result:
            try:
                atomic_write_json(path, result.to_dict())
            except OSError:
                pass
        return result
