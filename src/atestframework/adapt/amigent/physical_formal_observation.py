"""Phase 3 physical formal observation: prepare-without-launch and finalise.

``prepare_physical_formal_observation`` validates the complete contract before
any provider launch (registration, retained ReadonlyDiscoveryPreEvidence,
approval/proposal revalidation, runtime/TLS binding, test specification digest
and scope), claims the authorisation durably, calls
``DispositionStore.begin_execution`` exactly once (the sole run id), seals the
admission ownership, opens the restricted physical exchange with
``start=False`` (consuming the single provider launch before any subprocess
starts), arms the provider lifetime and seals a ``FormalObservationExecutionLease``.

``PhysicalFormalObservationSession.run`` invokes ``LifecycleRunner`` with that
lease (no nested discovery RunResult; the runner defers completion) and then
always calls ``finalise``: terminate and verify the provider first (lifetime
armed throughout), validate result/evidence associations, persist and re-read
``final_disposition.json`` and only then ``complete_execution`` — or retain the
exclusion. Provider termination is not target recovery. A functional assertion
FAIL with completed infrastructure is not infrastructure uncertainty.

No retries, reconnects or automatic recovery.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from atestframework.adapt.amigent.binding import TargetBinding
from atestframework.adapt.amigent.compatibility import RuntimeCompatibilityAssertions
from atestframework.adapt.amigent.observation_privacy import observation_canary_files
from atestframework.adapt.amigent.physical_admission import (
    _claim_and_begin_execution,
    _force_terminate_exchange,
    _validate_session_entry,
    terminate_provider_verified,
)
from atestframework.adapt.amigent.physical_authorisation import (
    AdmittedExecutionOwnership,
    IssuedSessionApproval,
    SessionAuthorisation,
    requires_issued_approval,
)
from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_formal_observation_adapter import (
    PhysicalFormalObservationAdapter,
    validate_formal_observation_scope,
)
from atestframework.adapt.amigent.physical_limits import (
    PROVIDER_PROCESS_WALL_S,
    ProviderLifetimeGuard,
    SessionDeadline,
    apply_operation_timeouts,
)
from atestframework.adapt.amigent.physical_network import NetworkAdmissionContract
from atestframework.adapt.amigent.physical_preflight import (
    OperatorPreflightRecord,
    ReadonlyDiscoveryPreEvidence,
    load_readonly_discovery_pre_evidence,
    validate_readonly_discovery_pre_evidence_for_authorisation,
)
from atestframework.adapt.amigent.physical_registration import (
    PhysicalRegistrationStore,
)
from atestframework.adapt.mcp.physical_launch import (
    open_restricted_physical_stdio_exchange,
)
from atestframework.adapt.observation import (
    OBSERVED_PROVENANCE_TIER,
    PATH_VERIFICATION_PROVENANCE_SOURCE,
    PATH_VERIFICATION_PROVENANCE_TIER,
    PHYSICAL_OBSERVATION_PROVENANCE_SOURCE,
)
from atestframework.capability.classification import CapabilityTier
from atestframework.disposition.store import DispositionStore
from atestframework.lifecycle.lease import (
    FormalObservationExecutionLease,
    seal_formal_observation_execution_lease,
)
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.digest import (
    canonical_test_specification,
    test_specification_digest,
)
from atestframework.model.types import TestDefinition
from atestframework.persist import atomic_write_json
from atestframework.results.types import InfrastructureOutcome, RunResult
from atestframework.validate.validate import validate_test_definition

FORMAL_OBSERVATION_DEFAULT_ENVIRONMENT = "workbench"
REQUIRED_SUCCESS_EVIDENCE = (
    "03_baseline.json",
    "05_execute.json",
    "05_directory_listing_observation.json",
    "06_assertions.json",
    "07_retrieved.json",
)


@dataclass
class PhysicalFormalObservationSession:
    """One prepared formal observation run; the finaliser is the sole completion owner."""

    authorisation: SessionAuthorisation
    binding: PhysicalTargetBinding
    store: DispositionStore
    evidence_dir: Path
    network: NetworkAdmissionContract
    deadline: SessionDeadline
    run_id: str
    pin_selection: dict[str, Any]
    runtime_identity: dict[str, Any]
    test_definition: TestDefinition
    retained_baseline: ReadonlyDiscoveryPreEvidence
    _lease: FormalObservationExecutionLease = field(repr=False)
    _exchange: Any = field(repr=False)
    _lifetime: ProviderLifetimeGuard = field(repr=False)
    _ownership: AdmittedExecutionOwnership = field(repr=False)
    _issued_approval: IssuedSessionApproval | None = field(default=None, repr=False)
    _adapter: PhysicalFormalObservationAdapter | None = field(default=None, repr=False)
    _runner_invoked: bool = False
    _closed: bool = False
    _termination: dict[str, Any] | None = None
    _final_disposition: dict[str, Any] = field(default_factory=dict)
    _operation_timing: dict[str, Any] = field(default_factory=dict)
    interrupt_reason: str | None = None
    # Test hook: inject finalisation evidence persistence failure.
    fail_finalisation_persist: bool = False

    @property
    def lease(self) -> FormalObservationExecutionLease:
        return self._lease

    @property
    def adapter(self) -> PhysicalFormalObservationAdapter:
        assert self._adapter is not None
        return self._adapter

    @property
    def genuine_physical(self) -> bool:
        return requires_issued_approval(self.authorisation)

    @property
    def final_disposition(self) -> dict[str, Any]:
        return dict(self._final_disposition)

    # ---- hooks used by the adapter ------------------------------------------

    def _pre_transmission_guard(self, phase: str) -> None:
        if self._closed:
            raise PermissionError("formal observation session already finalised")
        if self._lifetime.fired or self.deadline.expired():
            self.interrupt_reason = self.interrupt_reason or (
                f"provider_lifetime_expired_before_{phase}"
            )
            raise TimeoutError(
                f"physical session lifetime expired before {phase}; "
                "conservative interrupt, hold, no retry"
            )
        if phase == "list":
            budget = self.deadline.capped(float(self.authorisation.baseline_operation_s))
            applied = apply_operation_timeouts(
                exchange=self._exchange, operation_budget_s=budget
            )
            self._operation_timing = {
                "enforced_budget_s": budget,
                "applied_timeouts": applied,
                "setup_elapsed_before_operation_s": self.deadline.elapsed(),
                "permitted_operation": self.authorisation.permitted_operation,
                "permitted_arguments": dict(self.authorisation.permitted_arguments),
            }

    def _terminate_once(self) -> dict[str, Any]:
        """Terminate + verify the provider once (lifetime stays armed)."""
        if self._termination is None:
            self._termination = terminate_provider_verified(
                self._exchange, self._lifetime
            )
        return dict(self._termination)

    # ---- execution -----------------------------------------------------------

    def run(self) -> tuple[RunResult | None, dict[str, Any]]:
        """Run the approved spec under the lease, then always finalise."""
        if self._runner_invoked:
            raise PermissionError(
                "formal observation session already ran; one runner invocation "
                "per prepared session"
            )
        self._runner_invoked = True
        result: RunResult | None = None
        try:
            runner = LifecycleRunner(
                self.store,
                self.adapter,
                target_id=self.authorisation.framework_target_id,
            )
            result = runner.run(self.test_definition, execution_lease=self._lease)
        finally:
            final = self.finalise(result)
        return result, final

    # ---- finalisation ----------------------------------------------------------

    def _expected_observation_provenance(self) -> tuple[str, str]:
        if self.genuine_physical:
            return OBSERVED_PROVENANCE_TIER, PHYSICAL_OBSERVATION_PROVENANCE_SOURCE
        return PATH_VERIFICATION_PROVENANCE_TIER, PATH_VERIFICATION_PROVENANCE_SOURCE

    def _read_json(self, path: Path, label: str) -> Any:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            raise PermissionError(f"{label} unreadable: {type(e).__name__}") from e

    def _validate_associations(
        self, result: RunResult | None, *, require_success_evidence: bool
    ) -> dict[str, Any]:
        """Validate durable result and evidence payloads — not mere presence."""
        run_dir = self.store.runs / self.run_id
        result_path = run_dir / "result.json"
        if not result_path.is_file():
            raise PermissionError("mandatory result.json missing")
        data = self._read_json(result_path, "result.json")
        if not isinstance(data, dict):
            raise PermissionError("result.json must be an object")
        for key, expected in (
            ("run_id", self.run_id),
            ("target_id", self.authorisation.framework_target_id),
            ("test_id", self.test_definition.id),
        ):
            if data.get(key) != expected:
                raise PermissionError(f"result.json {key} association mismatch")
        if result is not None:
            if data.get("infrastructure") != result.infrastructure.value:
                raise PermissionError("result.json infrastructure differs from run")
            if data.get("functional") != result.functional.value:
                raise PermissionError("result.json functional differs from run")
        lease_record = self._read_json(run_dir / "execution_lease.json", "lease record")
        if lease_record != self._lease.to_public_dict():
            raise PermissionError("execution_lease.json association mismatch")
        evidence_files: list[str] = []
        if require_success_evidence:
            ev_dir = run_dir / "evidence"
            for name in REQUIRED_SUCCESS_EVIDENCE:
                path = ev_dir / name
                if not path.is_file():
                    raise PermissionError(f"mandatory evidence missing: {name}")
                self._read_json(path, name)
                evidence_files.append(name)
            tier, source = self._expected_observation_provenance()
            obs = self._read_json(
                ev_dir / "05_directory_listing_observation.json", "observation"
            ).get("payload") or {}
            if (obs.get("provenance_tier"), obs.get("provenance_source")) != (
                tier,
                source,
            ):
                raise PermissionError(
                    "observation provenance does not match the exchange context"
                )
            if (obs.get("path"), obs.get("recursive")) != ("RAM:", False):
                raise PermissionError("observation is not bound to RAM: non-recursive")
            base = self._read_json(ev_dir / "03_baseline.json", "baseline").get(
                "payload"
            ) or {}
            if base.get("retained_baseline_run_id") != (
                self.retained_baseline.retained_observed_baseline_run_id
            ):
                raise PermissionError(
                    "baseline evidence is not associated with the retained baseline"
                )
            if base.get("current_run_observation") is not False:
                raise PermissionError("baseline evidence must be historical only")
            if base.get("retained_observed_baseline") is not self.genuine_physical:
                raise PermissionError(
                    "retained Observed marker does not match physical ownership"
                )
        return {
            "result_run_id": data.get("run_id"),
            "result_target_id": data.get("target_id"),
            "result_test_id": data.get("test_id"),
            "lease_associated": True,
            "required_evidence": evidence_files,
            "validated": True,
        }

    def finalise(self, result: RunResult | None = None) -> dict[str, Any]:
        """Sole completion owner. Idempotent; never retries or recovers."""
        if self._closed:
            return dict(self._final_disposition)
        self._closed = True
        shutdown_started = time.monotonic()
        termination = self._terminate_once()
        shutdown_elapsed = time.monotonic() - shutdown_started
        self._lifetime.stop()
        if self._lifetime.fired and not self.interrupt_reason:
            self.interrupt_reason = "provider_lifetime_expired"

        target = self.authorisation.framework_target_id
        try:
            marker = self.store._read_marker(target) or {}
        except Exception:  # noqa: BLE001
            marker = {}
        holder_run = marker.get("run_id")
        ops = self.adapter.ops
        tool_calls = list(ops.tool_calls)
        recovery = self.adapter.automatic_recovery_action_counts()

        classification: dict[str, Any] | None = None
        infra_completed = False
        if result is not None:
            classification = {
                "functional": result.functional.value,
                "infrastructure": result.infrastructure.value,
                "cleanup": result.cleanup.value,
                "tainted": bool(result.tainted),
                "disposition_persist_failed": bool(result.disposition_persist_failed),
                "evidence_completeness": result.evidence_completeness.value,
            }
            infra_completed = (
                result.infrastructure == InfrastructureOutcome.COMPLETED
                and not result.tainted
                and not result.disposition_persist_failed
            )

        finalisation_error: str | None = None
        association: dict[str, Any] | None = None
        try:
            association = self._validate_associations(
                result, require_success_evidence=infra_completed
            )
        except PermissionError as e:
            finalisation_error = str(e)
        # Full-tree privacy scan of the persisted public run (every path).
        canary_files = observation_canary_files(self.store.runs / self.run_id)
        if canary_files and finalisation_error is None:
            finalisation_error = "privacy canary present in persisted public run tree"

        success_eligible = bool(
            infra_completed
            and association is not None
            and not canary_files
            and not self.interrupt_reason
            and termination.get("verified_exited") is True
            and holder_run == self.run_id
            and tool_calls == ["amiga_list"]
            and recovery.get("ordinary_requests_after_hold", 0) == 0
        )

        self._final_disposition = {
            "run_id": self.run_id,
            "session_id": self.authorisation.session_id,
            "framework_target_id": target,
            "authorisation_id": self.authorisation.authorisation_id,
            "test_id": self.test_definition.id,
            "test_specification_digest": self._lease.test_specification_digest,
            "contract_digest": self._lease.contract_digest,
            "operation_class": self.authorisation.operation_class,
            "genuine_physical": self.genuine_physical,
            "path_verification": bool(self.authorisation.path_verification),
            "fully_complete": False,
            "completion_authorized": False,
            "exclusion_retained": True,
            "interrupt_reason": self.interrupt_reason,
            "classification": classification,
            "functional_fail_is_infrastructure_uncertainty": False,
            "result_associated": association is not None,
            "association_validation": association,
            "public_tree_canary_files": canary_files,
            "tool_calls": tool_calls,
            "fresh_baseline_tool_calls": tool_calls.count("amiga_baseline"),
            "recovery_actions": recovery,
            "holder_run_id": holder_run,
            "exclusion_holder_before": self.store.marker_holder_state(target),
            "provider_termination": dict(termination),
            "startup_termination": ops.startup_termination,
            "shutdown_elapsed_s": shutdown_elapsed,
            "operation_timing": dict(self._operation_timing),
            "retained_baseline_run_id": (
                self.retained_baseline.retained_observed_baseline_run_id
            ),
            "is_target_recovery": False,
            "is_verified_operational_baseline": False,
            "note": (
                "Provider termination is not target recovery. A functional "
                "assertion FAIL with completed infrastructure is not "
                "infrastructure uncertainty. The listing verifies integration and "
                "request association only, not RAM: inventory correctness."
            ),
        }
        if success_eligible:
            self._final_disposition["completion_authorized"] = True
            self._final_disposition["fully_complete"] = True
            self._final_disposition["exclusion_retained"] = False

        try:
            if self.fail_finalisation_persist:
                raise OSError("injected finalisation evidence persistence failure")
            atomic_write_json(
                self.evidence_dir / "final_disposition.json", self._final_disposition
            )
            atomic_write_json(
                Path(self.authorisation.authoritative_root)
                / "sessions"
                / self.authorisation.session_id
                / "final_disposition.json",
                self._final_disposition,
            )
            stored = json.loads(
                (self.evidence_dir / "final_disposition.json").read_text(
                    encoding="utf-8"
                )
            )
            if stored.get("run_id") != self.run_id:
                raise OSError("final_disposition.json association mismatch after write")
            if stored.get("completion_authorized") != (
                self._final_disposition["completion_authorized"]
            ):
                raise OSError("final_disposition completion_authorized mismatch")
        except OSError as e:
            finalisation_error = finalisation_error or str(e)
            success_eligible = False
            self._final_disposition["completion_authorized"] = False
            self._final_disposition["fully_complete"] = False
            self._final_disposition["exclusion_retained"] = True

        if success_eligible and finalisation_error is None:
            try:
                self.store.complete_execution(target, self.run_id)
                fully = self.store.is_execution_fully_complete(target, self.run_id)
                self._final_disposition["fully_complete"] = fully
                self._final_disposition["exclusion_retained"] = not fully
            except (OSError, RuntimeError, PermissionError) as e:
                finalisation_error = str(e)
                self._final_disposition["fully_complete"] = False
                self._final_disposition["exclusion_retained"] = True

        self._final_disposition["finalisation_error"] = finalisation_error
        self._final_disposition["exclusion_holder_after"] = (
            self.store.marker_holder_state(target)
        )
        return dict(self._final_disposition)

    def to_dict(self) -> dict[str, Any]:
        return {
            "authorisation": self.authorisation.to_dict(),
            "binding": self.binding.to_dict(),
            "evidence_dir": str(self.evidence_dir),
            "network": self.network.to_dict(),
            "deadline": self.deadline.to_dict(),
            "lifetime": self._lifetime.to_dict(),
            "run_id": self.run_id,
            "lease": self._lease.to_public_dict(),
            "pin_selection": dict(self.pin_selection),
            "genuine_physical": self.genuine_physical,
            "runner_invoked": self._runner_invoked,
            "closed": self._closed,
            "provider_launch_consumed": True,
            "provider_started": bool(getattr(self._exchange, "_started", False)),
        }


def prepare_physical_formal_observation(
    *,
    registration: PhysicalRegistrationStore,
    binding: PhysicalTargetBinding,
    authorisation: SessionAuthorisation,
    preflight: OperatorPreflightRecord,
    test_definition: TestDefinition,
    identity_path: Path,
    xdg_config_home: Path,
    key: str,
    ctl_port: int,
    environment: str = FORMAL_OBSERVATION_DEFAULT_ENVIRONMENT,
    proposed_fresh_root: Path | None = None,
    screen_port: int | None = None,
    raw: dict | None = None,
) -> PhysicalFormalObservationSession:
    """Prepare one formal observation run without launching the provider.

    Every validation runs before the durable claim; the provider launch is
    consumed (``start=False``) only after ``begin_execution``. On any failure
    after ``begin_execution`` the exclusion is retained (fail closed).
    """
    exchange_holder: dict[str, Any] = {"exchange": None}
    lifetime: ProviderLifetimeGuard | None = None
    try:
        validate_test_definition(test_definition, raw=raw)
        if not authorisation.is_formal_observation():
            raise PermissionError(
                "formal observation requires a formal_observation contract "
                "(discovery-only contracts do not authorise formal execution)"
            )
        if authorisation.contact_mode != "physical":
            raise PermissionError("formal observation requires contact_mode='physical'")
        if test_specification_digest(test_definition) != (
            authorisation.test_specification_digest
        ):
            raise PermissionError(
                "test specification digest mismatch vs approved contract "
                "(substituted specification refused before launch)"
            )
        validate_formal_observation_scope(
            test_definition, authorisation=authorisation, environment=environment
        )
        entry = _validate_session_entry(
            registration=registration,
            binding=binding,
            authorisation=authorisation,
            preflight=preflight,
            identity_path=identity_path,
            isolation_path=None,
            xdg_config_home=xdg_config_home,
            proposed_fresh_root=proposed_fresh_root,
            claim_tier=CapabilityTier.SIMULATED_VERIFICATION,
            screen_port=screen_port,
        )
        if not entry.use_physical_launch:
            raise PermissionError("formal observation requires the physical launcher")
        retained = load_readonly_discovery_pre_evidence(
            authoritative_root=registration.root,
            session_id=authorisation.session_id,
        )
        validate_readonly_discovery_pre_evidence_for_authorisation(
            retained,
            authorisation_volatile_digest=authorisation.volatile_session_refresh_digest,
            authoritative_root=registration.root,
            authorisation=authorisation,
        )

        claim_path, evidence, run_id, ownership = _claim_and_begin_execution(
            registration=registration,
            binding=binding,
            authorisation=authorisation,
            preflight=preflight,
            entry=entry,
            xdg_config_home=xdg_config_home,
            ctl_port=ctl_port,
            test_id=test_definition.id,
        )
        atomic_write_json(
            evidence / "approved_test_specification.json",
            {
                "test_specification_digest": authorisation.test_specification_digest,
                "canonical_test_specification": canonical_test_specification(
                    test_definition
                ),
            },
        )

        deadline = SessionDeadline(wall_seconds=float(authorisation.process_wall_s))
        startup_timeout = deadline.capped(min(45.0, PROVIDER_PROCESS_WALL_S / 4))
        launch_send = deadline.capped(float(authorisation.baseline_operation_s))

        def _force() -> None:
            _force_terminate_exchange(exchange_holder.get("exchange"))

        lifetime = ProviderLifetimeGuard(
            wall_seconds=float(authorisation.process_wall_s),
            force_terminate=_force,
        )
        lifetime.start()

        # Consumes the single provider launch before any subprocess starts.
        exchange = open_restricted_physical_stdio_exchange(
            authorisation=authorisation,
            identity_path=identity_path,
            xdg_config_home=xdg_config_home,
            screen_port=entry.base_port,
            ctl_port=ctl_port,
            key=key,
            host=entry.host,
            admission_ownership=ownership,
            env_extra={"AMIGENT_REQUIRE_TLS": "1"},
            startup_timeout=startup_timeout,
            send_timeout=launch_send,
            start=False,
        )
        exchange_holder["exchange"] = exchange

        genuine = requires_issued_approval(authorisation)
        lease = seal_formal_observation_execution_lease(
            run_id=run_id,
            target_id=binding.framework_target_id,
            test_id=test_definition.id,
            test_specification_digest=authorisation.test_specification_digest,
            authorisation_id=authorisation.authorisation_id,
            session_id=authorisation.session_id,
            contract_digest=authorisation.contract_digest(),
            claim_path=str(Path(claim_path).resolve()),
            ownership=ownership,
            ownership_record=str(evidence / "admission_ownership.json"),
            fictional=not genuine,
        )
        atomic_write_json(
            evidence / "formal_observation_lease.json",
            {**lease.to_public_dict(), "claim_path": lease.claim_path},
        )
        atomic_write_json(
            registration.root / "runs" / run_id / "execution_lease.json",
            lease.to_public_dict(),
        )

        session = PhysicalFormalObservationSession(
            authorisation=authorisation,
            binding=binding,
            store=entry.disp,
            evidence_dir=evidence,
            network=entry.network,
            deadline=deadline,
            run_id=run_id,
            pin_selection=entry.pin_selection,
            runtime_identity=entry.identity,
            test_definition=test_definition,
            retained_baseline=retained,
            _lease=lease,
            _exchange=exchange,
            _lifetime=lifetime,
            _ownership=ownership,
            _issued_approval=entry.issued_approval,
        )
        session._adapter = PhysicalFormalObservationAdapter(
            exchange=exchange,
            binding=TargetBinding(
                framework_target_id=binding.framework_target_id,
                machine_selector=binding.machine_selector,
                expected_roster_id=binding.amigent_roster_id,
            ),
            authorisation=authorisation,
            retained_baseline=retained,
            admission_ownership=ownership,
            environment=environment,
            runtime_assertions=RuntimeCompatibilityAssertions(
                testing_comms_behaviour=True,
                restricted_profile=True,
                claim_tier=(
                    CapabilityTier.OBSERVED
                    if genuine
                    else CapabilityTier.SIMULATED_VERIFICATION
                ),
                evidence=(str(identity_path),),
            ),
            pre_transmission_guard=session._pre_transmission_guard,
            on_startup_failure=session._terminate_once,
        )
        atomic_write_json(evidence / "formal_observation_opened.json", session.to_dict())
        return session
    except Exception:
        # Lifetime stays armed until after the termination attempt.
        _force_terminate_exchange(exchange_holder.get("exchange"))
        if lifetime is not None:
            lifetime.stop()
        raise


__all__ = [
    "FORMAL_OBSERVATION_DEFAULT_ENVIRONMENT",
    "PhysicalFormalObservationSession",
    "prepare_physical_formal_observation",
]
