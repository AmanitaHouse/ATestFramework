"""Restricted physical admission seal (default: physical contact prohibited).

Admits a single ``amiga_baseline`` under a durable session authorisation claim.
Host-simulated TLS verification uses FakeAmiga under Increment 4 isolation.
Physical contact remains prohibited by default (ADR-0011 enablement path is
capable of accepting a future valid authorisation but does not execute one
while ``DEFAULT_PHYSICAL_CONTACT_ALLOWED`` is False).

Application-level admission — not a comprehensive security sandbox.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from atestframework.adapt.amigent.adapter import RestrictedAmiGentDiscovery
from atestframework.adapt.amigent.binding import TargetBinding
from atestframework.adapt.amigent.compatibility import RuntimeCompatibilityAssertions
from atestframework.adapt.amigent.physical_authorisation import (
    PERMITTED_OPERATION,
    SessionAuthorisation,
    claim_authorisation_durably,
    validate_authorisation_id,
)
from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_limits import (
    PROVIDER_PROCESS_WALL_S,
    ProviderLifetimeGuard,
    SessionDeadline,
    apply_operation_timeouts,
)
from atestframework.adapt.amigent.physical_network import (
    NetworkAdmissionContract,
    amigent_tls_port,
    parse_endpoint,
)
from atestframework.adapt.amigent.physical_preflight import OperatorPreflightRecord
from atestframework.adapt.amigent.physical_registration import (
    PhysicalRegistrationStore,
    require_registration_admissible,
    validate_session_id,
)
from atestframework.adapt.amigent.physical_session import (
    PhysicalSessionLayout,
    session_evidence_paths,
)
from atestframework.adapt.mcp.isolated_amigent import (
    open_isolated_amigent_stdio_exchange,
)
from atestframework.capability.classification import CapabilityTier
from atestframework.disposition.store import DispositionStore
from atestframework.persist import atomic_write_json
from atestframework.results.types import InfrastructureOutcome

DEFAULT_PHYSICAL_CONTACT_ALLOWED = False
PHYSICAL_ADMISSION_TEST_ID = "physical:restricted_admission"


@dataclass
class PhysicalAdmissionSession:
    """Sealed single-operation physical (or host-simulated) admission session.

    Sole owner of execution completion across success and failure paths.
    Adapter and exchange are not exposed for single-op bypass.
    """

    authorisation: SessionAuthorisation
    binding: PhysicalTargetBinding
    store: DispositionStore
    evidence_dir: Path
    network: NetworkAdmissionContract
    deadline: SessionDeadline
    run_id: str
    pin_selection: dict[str, Any]
    runtime_identity: dict[str, Any]
    _exchange: Any = field(repr=False)
    _adapter: RestrictedAmiGentDiscovery = field(repr=False)
    _lifetime: ProviderLifetimeGuard = field(repr=False)
    _baseline_used: bool = False
    _closed: bool = False
    _final_disposition: dict[str, Any] = field(default_factory=dict)
    provider_termination: dict[str, Any] = field(default_factory=dict)
    interrupt_reason: str | None = None
    # Test hook: inject finalisation evidence persistence failure (admission entry).
    fail_finalisation_persist: bool = False
    _operation_timing: dict[str, Any] = field(default_factory=dict)
    _shutdown_timing: dict[str, Any] = field(default_factory=dict)

    def physical_contact_allowed(self) -> bool:
        return (
            self.authorisation.contact_mode == "physical"
            and not self.authorisation.fictional
            and DEFAULT_PHYSICAL_CONTACT_ALLOWED
        )

    @property
    def adapter(self) -> None:
        raise PermissionError(
            "session adapter is not exposed; use discover_baseline_once / close"
        )

    @property
    def exchange(self) -> None:
        raise PermissionError(
            "session exchange is not exposed; use discover_baseline_once / close"
        )

    def discover_baseline_once(self) -> Any:
        if self._closed:
            raise PermissionError("session closed")
        if self._baseline_used:
            raise PermissionError(
                "single amiga_baseline already used; additional target requests "
                "require a separate authorisation"
            )
        if self._lifetime.fired or self.deadline.expired():
            self.interrupt_reason = "provider_lifetime_expired_pre_operation"
            raise TimeoutError(
                "physical session lifetime expired before baseline operation; "
                "conservative interrupt, hold, no retry"
            )
        self.deadline.raise_if_expired(phase="before_baseline")
        # Remaining combined budget already accounts for elapsed setup
        # (connection/handshake occur inside tools/call under AmiGent).
        op_budget = self.deadline.capped(float(self.authorisation.baseline_operation_s))
        applied = apply_operation_timeouts(
            exchange=self._exchange, operation_budget_s=op_budget
        )
        self._baseline_used = True
        op_started = time.monotonic()
        try:
            baseline = self._adapter.discover_baseline()
        except TimeoutError:
            self.interrupt_reason = self.interrupt_reason or "operation_deadline_in_flight"
            raise
        except Exception:
            if self._lifetime.fired:
                self.interrupt_reason = (
                    self.interrupt_reason or "provider_lifetime_expired_in_flight"
                )
            raise
        finally:
            op_elapsed = time.monotonic() - op_started
            self._operation_timing = {
                "elapsed_operation_s": op_elapsed,
                "enforced_budget_s": op_budget,
                "authorised_baseline_operation_s": float(
                    self.authorisation.baseline_operation_s
                ),
                "applied_timeouts": applied,
                "setup_elapsed_before_operation_s": max(
                    0.0, self.deadline.elapsed() - op_elapsed
                ),
            }
        atomic_write_json(
            self.evidence_dir / "baseline_result.json",
            {
                "run_id": self.run_id,
                "session_id": self.authorisation.session_id,
                "framework_target_id": self.authorisation.framework_target_id,
                "baseline": baseline.to_dict()
                if hasattr(baseline, "to_dict")
                else str(baseline),
                "lifetime": self._lifetime.to_dict(),
                "operation_timing": dict(self._operation_timing),
            },
        )
        return baseline

    def refuse_further_target_ops(self, operation: str = "amiga_baseline") -> None:
        raise PermissionError(
            f"refused further target operation {operation!r} after single-op session"
        )

    def _terminate_provider(self) -> dict[str, Any]:
        transport = getattr(self._exchange, "transport", None)
        term: dict[str, Any] = {"verified_exited": False}
        try:
            try:
                self._exchange.close()
            finally:
                if transport is not None and hasattr(transport, "verify_terminated"):
                    term = transport.verify_terminated()
                elif transport is not None:
                    code = transport.poll()
                    term = {
                        "verified_exited": code is not None,
                        "returncode": code,
                        "note": "poll after close; verify_terminated preferred",
                    }
                else:
                    term = {"verified_exited": False, "note": "no transport"}
                if not term.get("verified_exited"):
                    if transport is not None and hasattr(transport, "force_terminate"):
                        transport.force_terminate()
                        if hasattr(transport, "verify_terminated"):
                            term = transport.verify_terminated(wait_s=5.0)
        except Exception as e:  # noqa: BLE001
            term = {"verified_exited": False, "error": f"{type(e).__name__}: {e}"}
            if transport is not None and hasattr(transport, "force_terminate"):
                try:
                    transport.force_terminate()
                    if hasattr(transport, "verify_terminated"):
                        term = transport.verify_terminated(wait_s=5.0)
                except Exception:  # noqa: BLE001
                    pass
        term["is_target_recovery"] = False
        term["is_verified_operational_baseline"] = False
        term["lifetime"] = self._lifetime.to_dict()
        return term

    def _validate_persisted_associations(self) -> dict[str, Any]:
        """Validate durable result/evidence payloads — not mere file presence."""
        result_path = self.store.runs / self.run_id / "result.json"
        if not result_path.is_file():
            raise PermissionError("mandatory result.json missing")
        try:
            data = json.loads(result_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            raise PermissionError(f"result.json unreadable: {e}") from e
        if not isinstance(data, dict):
            raise PermissionError("result.json must be an object")
        if data.get("run_id") != self.run_id:
            raise PermissionError(
                f"result.json run_id {data.get('run_id')!r} != session run {self.run_id!r}"
            )
        if data.get("target_id") != self.authorisation.framework_target_id:
            raise PermissionError(
                f"result.json target_id {data.get('target_id')!r} != "
                f"{self.authorisation.framework_target_id!r}"
            )
        evidence_paths = list(self._adapter.durable_evidence_paths())
        if not evidence_paths:
            raise PermissionError("mandatory durable evidence paths missing")
        for ep in evidence_paths:
            p = Path(ep)
            if not p.is_file():
                raise PermissionError(f"durable evidence missing: {ep}")
            try:
                ev = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as e:
                raise PermissionError(f"evidence unreadable {ep}: {e}") from e
            if isinstance(ev, dict) and "run_id" in ev and ev.get("run_id") != self.run_id:
                raise PermissionError(
                    f"evidence run_id mismatch in {ep}: {ev.get('run_id')!r}"
                )
        baseline_path = self.evidence_dir / "baseline_result.json"
        if baseline_path.is_file():
            base = json.loads(baseline_path.read_text(encoding="utf-8"))
            if base.get("session_id") != self.authorisation.session_id:
                raise PermissionError("baseline_result session_id mismatch")
            if base.get("framework_target_id") != self.authorisation.framework_target_id:
                raise PermissionError("baseline_result framework_target_id mismatch")
            if base.get("run_id") != self.run_id:
                raise PermissionError("baseline_result run_id mismatch")
        return {
            "result_path": str(result_path),
            "result_run_id": data.get("run_id"),
            "result_target_id": data.get("target_id"),
            "durable_evidence_paths": evidence_paths,
            "validated": True,
        }

    def close(self) -> dict[str, Any]:
        """Terminate provider and finalise as sole completion owner.

        Lifetime watchdog stays armed until after termination. Does not complete
        merely because result.json exists. Not target recovery.
        """
        if self._closed:
            return dict(self.provider_termination)
        self._closed = True
        shutdown_started = time.monotonic()
        # Keep lifetime armed through provider termination.
        self.provider_termination = self._terminate_provider()
        shutdown_elapsed = time.monotonic() - shutdown_started
        self._lifetime.stop()
        lifetime_elapsed = self._lifetime.elapsed()
        enforced_deadline = float(self.authorisation.process_wall_s)
        # Overrun past the enforced lifetime deadline (distinct from shutdown wait).
        termination_overrun = max(0.0, lifetime_elapsed - enforced_deadline)
        self._shutdown_timing = {
            "shutdown_elapsed_s": shutdown_elapsed,
            "enforced_deadline_s": enforced_deadline,
            "termination_overrun_s": termination_overrun,
            "lifetime_elapsed_s": lifetime_elapsed,
            "lifetime_fired": bool(self._lifetime.fired),
            "is_target_recovery": False,
            "note": (
                "shutdown_elapsed_s is host provider termination time; "
                "enforced_deadline_s is the authorised lifetime; "
                "termination_overrun_s is elapsed past that deadline. "
                "None of these prove target activity ceased or that the "
                "target recovered."
            ),
        }
        if self._lifetime.fired and not self.interrupt_reason:
            self.interrupt_reason = "provider_lifetime_expired"

        last = self._adapter.last_result()
        result_path = self.store.runs / self.run_id / "result.json"
        marker = self.store._read_marker(self.authorisation.framework_target_id) or {}
        holder_run = marker.get("run_id")
        retain = True
        fully_complete = False
        finalisation_error: str | None = None
        association: dict[str, Any] | None = None
        classification: dict[str, Any] | None = None
        if last is not None:
            classification = {
                "functional": getattr(last.functional, "value", str(last.functional)),
                "infrastructure": getattr(
                    last.infrastructure, "value", str(last.infrastructure)
                ),
                "tainted": bool(last.tainted),
                "messages": list(last.messages),
                "disposition_persist_failed": bool(last.disposition_persist_failed),
            }

        try:
            association = self._validate_persisted_associations()
            associations_ok = True
        except PermissionError as e:
            associations_ok = False
            finalisation_error = str(e)

        success_eligible = (
            last is not None
            and not self.interrupt_reason
            and self.provider_termination.get("verified_exited") is True
            and associations_ok
            and not last.tainted
            and not last.disposition_persist_failed
            and last.infrastructure == InfrastructureOutcome.COMPLETED
            and holder_run == self.run_id
            and not self._adapter.automatic_recovery_action_counts().get(
                "ordinary_requests_after_hold", 0
            )
        )

        # Persist all mandatory finalisation evidence BEFORE exclusion release.
        self._final_disposition = {
            "run_id": self.run_id,
            "session_id": self.authorisation.session_id,
            "framework_target_id": self.authorisation.framework_target_id,
            "authorisation_id": self.authorisation.authorisation_id,
            "fully_complete": False,
            "interrupt_reason": self.interrupt_reason,
            "result_present": result_path.is_file(),
            "result_associated": bool(association),
            "evidence_associated": bool(association),
            "association_validation": association,
            "durable_evidence_paths": list(self._adapter.durable_evidence_paths()),
            "classification": classification,
            "exclusion_holder_before": self.store.marker_holder_state(
                self.authorisation.framework_target_id
            ),
            "holder_run_id": holder_run,
            "provider_termination": dict(self.provider_termination),
            "pin_selection": dict(self.pin_selection),
            "runtime_identity_digest": self.runtime_identity.get("src_content_digest"),
            "recovery_actions": self._adapter.automatic_recovery_action_counts(),
            "operation_timing": dict(self._operation_timing),
            "shutdown_timing": dict(self._shutdown_timing),
            "is_target_recovery": False,
            "is_verified_operational_baseline": False,
        }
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
            # Re-read to prove durability before release.
            stored = json.loads(
                (self.evidence_dir / "final_disposition.json").read_text(encoding="utf-8")
            )
            if stored.get("run_id") != self.run_id:
                raise OSError("final_disposition.json association mismatch after write")
        except OSError as e:
            finalisation_error = str(e)
            retain = True
            success_eligible = False

        if success_eligible and finalisation_error is None:
            try:
                self.store.complete_execution(
                    self.authorisation.framework_target_id, self.run_id
                )
                fully_complete = self.store.is_execution_fully_complete(
                    self.authorisation.framework_target_id, self.run_id
                )
                retain = not fully_complete
            except (OSError, RuntimeError) as e:
                finalisation_error = str(e)
                retain = True
                fully_complete = False
        else:
            retain = True
            fully_complete = False

        self._final_disposition["fully_complete"] = fully_complete
        self._final_disposition["exclusion_retained"] = retain
        self._final_disposition["finalisation_error"] = finalisation_error
        self._final_disposition["exclusion_holder_after"] = self.store.marker_holder_state(
            self.authorisation.framework_target_id
        )
        try:
            if finalisation_error is None and not self.fail_finalisation_persist:
                atomic_write_json(
                    self.evidence_dir / "final_disposition.json", self._final_disposition
                )
        except OSError as e:
            self._final_disposition["finalisation_error"] = str(e)
            if fully_complete:
                # Mandatory post-complete amend failed — exclusion already released;
                # record failure (cannot re-acquire without new run).
                pass

        self.provider_termination["final_disposition"] = dict(self._final_disposition)
        self.provider_termination["shutdown_timing"] = dict(self._shutdown_timing)
        self.provider_termination["operation_timing"] = dict(self._operation_timing)
        return dict(self.provider_termination)

    def to_dict(self) -> dict[str, Any]:
        return {
            "authorisation": self.authorisation.to_dict(),
            "binding": self.binding.to_dict(),
            "evidence_dir": str(self.evidence_dir),
            "network": self.network.to_dict(),
            "deadline": self.deadline.to_dict(),
            "lifetime": self._lifetime.to_dict(),
            "run_id": self.run_id,
            "pin_selection": dict(self.pin_selection),
            "baseline_used": self._baseline_used,
            "closed": self._closed,
            "provider_termination": self.provider_termination,
            "final_disposition": dict(self._final_disposition),
            "physical_contact_allowed": self.physical_contact_allowed(),
            "default_physical_contact": DEFAULT_PHYSICAL_CONTACT_ALLOWED,
            "permitted_operation": PERMITTED_OPERATION,
        }


def refuse_default_physical_admission() -> None:
    raise PermissionError(
        "physical admission refused by default: no session authorisation; "
        f"DEFAULT_PHYSICAL_CONTACT_ALLOWED={DEFAULT_PHYSICAL_CONTACT_ALLOWED}"
    )


def _load_identity(path: Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise PermissionError("runtime identity must be a JSON object")
    required = (
        "src_content_digest",
        "package_file",
        "package_version",
        "mcp_version",
    )
    missing = [k for k in required if k not in data]
    if missing:
        raise PermissionError(f"runtime identity missing fields: {missing}")
    return data


def _force_terminate_exchange(exchange: Any) -> None:
    if exchange is None:
        return
    try:
        exchange.close()
    except Exception:  # noqa: BLE001
        pass
    transport = getattr(exchange, "transport", None)
    if transport is not None and hasattr(transport, "force_terminate"):
        try:
            transport.force_terminate()
            if hasattr(transport, "verify_terminated"):
                transport.verify_terminated(wait_s=5.0)
        except Exception:  # noqa: BLE001
            pass


def open_restricted_physical_admission_session(
    *,
    registration: PhysicalRegistrationStore,
    binding: PhysicalTargetBinding,
    authorisation: SessionAuthorisation,
    preflight: OperatorPreflightRecord,
    identity_path: Path,
    isolation_path: Path,
    xdg_config_home: Path,
    key: str,
    ctl_port: int,
    proposed_fresh_root: Path | None = None,
    claim_tier: CapabilityTier = CapabilityTier.SIMULATED_VERIFICATION,
    screen_port: int | None = None,
) -> PhysicalAdmissionSession:
    """Seal and open a single-op session under durable authorisation.

    Physical contact remains prohibited by default. A future non-fictional
    physical authorisation may be structurally accepted only when
    ``DEFAULT_PHYSICAL_CONTACT_ALLOWED`` is explicitly enabled under operator
    gate — this call still refuses physical execution while that flag is False.
    Fictional authorisation cannot enable real physical contact.
    """
    exchange_holder: dict[str, Any] = {"exchange": None}
    lifetime: ProviderLifetimeGuard | None = None

    try:
        # Validate identifiers before any claim/evidence directory creation.
        validate_authorisation_id(authorisation.authorisation_id)
        validate_session_id(authorisation.session_id)
        authorisation.assert_matches_binding(binding)
        authorisation.assert_matches_preflight(preflight)

        if authorisation.contact_mode == "physical":
            if authorisation.fictional:
                raise PermissionError(
                    "fictional authorisation cannot enable real physical contact"
                )
            if preflight.fictional:
                raise PermissionError(
                    "physical contact requires non-fictional completed preflight"
                )
            if not authorisation.operator_supervision_confirmed:
                raise PermissionError("operator supervision confirmation required")
            if not authorisation.residual_host_egress_acknowledged:
                raise PermissionError("residual host-egress acknowledgement required")
            if not DEFAULT_PHYSICAL_CONTACT_ALLOWED:
                raise PermissionError(
                    "physical contact prohibited by default; "
                    "DEFAULT_PHYSICAL_CONTACT_ALLOWED=False "
                    "(enablement is capable of a future authorised session but "
                    "does not execute physical contact in this increment)"
                )
            # Provenance for real physical must not be simulated.
            if claim_tier == CapabilityTier.SIMULATED_VERIFICATION:
                raise PermissionError(
                    "physical contact must not claim simulated_verification provenance"
                )
        elif authorisation.contact_mode == "host_simulated_tls":
            if claim_tier != CapabilityTier.SIMULATED_VERIFICATION:
                # Host-simulated FakeAmiga evidence stays Simulated.
                claim_tier = CapabilityTier.SIMULATED_VERIFICATION
        else:
            raise PermissionError(
                f"unsupported contact_mode {authorisation.contact_mode!r}"
            )

        if Path(authorisation.authoritative_root).resolve() != registration.root.resolve():
            raise PermissionError(
                "supported session entry requires the configured authoritative "
                "registration root; authorisation authoritative_root mismatch"
            )

        identity = _load_identity(Path(identity_path))
        if authorisation.runtime_identity_digest != str(identity["src_content_digest"]):
            raise PermissionError("authorisation runtime_identity_digest mismatch")
        if authorisation.runtime_package_file != str(identity["package_file"]):
            raise PermissionError("authorisation runtime_package_file mismatch")
        if authorisation.runtime_package_version != str(identity["package_version"]):
            raise PermissionError("authorisation runtime_package_version mismatch")
        if authorisation.runtime_mcp_version != str(identity["mcp_version"]):
            raise PermissionError("authorisation runtime_mcp_version mismatch")

        registered = registration.load(binding.framework_target_id)
        authorisation.assert_matches_binding(registered.binding)
        disp = require_registration_admissible(
            store=registration,
            framework_target_id=binding.framework_target_id,
            proposed_fresh_root=proposed_fresh_root,
        )

        host, base_port = parse_endpoint(authorisation.network_endpoint)
        if screen_port is not None and int(screen_port) != base_port:
            raise PermissionError(
                f"screen_port {screen_port} != authorised base port {base_port}"
            )
        effective_screen = base_port

        network = NetworkAdmissionContract(
            contact_mode=authorisation.contact_mode,
            authorised_endpoint=authorisation.network_endpoint,
            tls_certificate_fingerprint=authorisation.tls_certificate_fingerprint,
        )
        network.assert_endpoint_match(
            host=host,
            base_port=base_port,
            tls_listen_port=amigent_tls_port(base_port),
        )
        roster_entry = network.assert_roster_resolves(
            xdg_config_home=Path(xdg_config_home),
            machine_selector=authorisation.machine_selector,
            roster_id=authorisation.amigent_roster_id,
        )
        # Actual selected pin from dedicated config (AmiGent selection rules).
        pin_selection = network.assert_selected_pin(
            xdg_config_home=Path(xdg_config_home),
            machine_selector=authorisation.machine_selector,
            roster_id=authorisation.amigent_roster_id,
            roster_entry=roster_entry,
        )

        claim_authorisation_durably(
            authoritative_root=registration.root,
            authorisation=authorisation,
        )
        layout = PhysicalSessionLayout(
            authoritative_root=registration.root,
            framework_target_id=binding.framework_target_id,
            session_id=authorisation.session_id,
        )
        evidence = Path(
            session_evidence_paths(layout, require_existing_session_dir=True)[
                "evidence_dir"
            ]
        )
        atomic_write_json(evidence / "preflight.json", preflight.to_dict())
        atomic_write_json(evidence / "binding.json", binding.to_dict())
        atomic_write_json(evidence / "network.json", network.to_dict())
        atomic_write_json(evidence / "runtime_identity.json", identity)
        atomic_write_json(evidence / "pin_selection.json", pin_selection)
        atomic_write_json(
            evidence / "launch_configuration.json",
            {
                "xdg_config_home": str(Path(xdg_config_home).resolve()),
                "host": host,
                "screen_port": effective_screen,
                "ctl_port": ctl_port,
                "tls_port": amigent_tls_port(effective_screen),
                "require_tls": True,
                "runtime_identity_digest": identity["src_content_digest"],
                "pin_selection": pin_selection,
            },
        )

        run_id = disp.begin_execution(
            binding.framework_target_id, PHYSICAL_ADMISSION_TEST_ID
        )
        atomic_write_json(
            evidence / "execution_claim.json",
            {"run_id": run_id, "test_id": PHYSICAL_ADMISSION_TEST_ID},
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

        exchange = open_isolated_amigent_stdio_exchange(
            identity_path=identity_path,
            isolation_path=isolation_path,
            xdg_config_home=xdg_config_home,
            screen_port=effective_screen,
            ctl_port=ctl_port,
            key=key,
            host=host,
            env_extra={"AMIGENT_REQUIRE_TLS": "1"},
            startup_timeout=startup_timeout,
            send_timeout=launch_send,
            start=True,
        )
        exchange_holder["exchange"] = exchange
        # If lifetime expired before the reference was available, do not leave
        # the subsequently launched provider running.
        if lifetime.fired or deadline.expired():
            _force_terminate_exchange(exchange)
            raise TimeoutError(
                "provider lifetime expired during setup; launched provider terminated"
            )

        adapter = RestrictedAmiGentDiscovery(
            exchange=exchange,
            store=disp,
            binding=TargetBinding(
                framework_target_id=binding.framework_target_id,
                machine_selector=binding.machine_selector,
                expected_roster_id=binding.amigent_roster_id,
            ),
            runtime_assertions=RuntimeCompatibilityAssertions(
                testing_comms_behaviour=True,
                restricted_profile=True,
                claim_tier=claim_tier,
                evidence=(str(identity_path), str(isolation_path)),
            ),
            evidence_dir=evidence,
            owned_run_id=run_id,
            defer_completion=True,
        )
        if lifetime.fired or deadline.expired():
            raise TimeoutError("provider lifetime expired during setup")
        adapter.assess_compatibility()

        session = PhysicalAdmissionSession(
            authorisation=authorisation,
            binding=binding,
            store=disp,
            evidence_dir=evidence,
            network=network,
            deadline=deadline,
            run_id=run_id,
            pin_selection=pin_selection,
            runtime_identity=identity,
            _exchange=exchange,
            _adapter=adapter,
            _lifetime=lifetime,
        )
        atomic_write_json(evidence / "admission_opened.json", session.to_dict())
        return session
    except Exception:
        if lifetime is not None:
            lifetime.stop()
        _force_terminate_exchange(exchange_holder.get("exchange"))
        raise


__all__ = [
    "DEFAULT_PHYSICAL_CONTACT_ALLOWED",
    "PHYSICAL_ADMISSION_TEST_ID",
    "PhysicalAdmissionSession",
    "open_restricted_physical_admission_session",
    "refuse_default_physical_admission",
]
