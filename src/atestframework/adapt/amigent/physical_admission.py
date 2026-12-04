"""Restricted physical admission seal (default: physical contact prohibited).

Admits a single ``amiga_baseline`` under a durable session authorisation claim.
This increment verifies the path against TLS-enabled FakeAmiga under Increment 4
isolation (``host_simulated_tls``). ``contact_mode=physical`` remains refused.

Application-level admission — not a comprehensive security sandbox.
"""

from __future__ import annotations

import json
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
    _tls_fingerprint,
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

DEFAULT_PHYSICAL_CONTACT_ALLOWED = False
PHYSICAL_ADMISSION_TEST_ID = "physical:restricted_admission"


@dataclass
class PhysicalAdmissionSession:
    """Sealed single-operation physical (or host-simulated) admission session.

    Adapter and exchange are private — ordinary session methods must not expose
    them for bypass of the single-operation contract (R58).
    """

    authorisation: SessionAuthorisation
    binding: PhysicalTargetBinding
    store: DispositionStore
    evidence_dir: Path
    network: NetworkAdmissionContract
    deadline: SessionDeadline
    run_id: str
    _exchange: Any = field(repr=False)
    _adapter: RestrictedAmiGentDiscovery = field(repr=False)
    _lifetime: ProviderLifetimeGuard = field(repr=False)
    _baseline_used: bool = False
    _closed: bool = False
    _final_disposition: dict[str, Any] = field(default_factory=dict)
    provider_termination: dict[str, Any] = field(default_factory=dict)
    interrupt_reason: str | None = None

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
            self.interrupt_reason = "provider_lifetime_expired"
            raise TimeoutError(
                "physical session lifetime expired before baseline; "
                "conservative interrupt, hold, no retry"
            )
        self.deadline.raise_if_expired(phase="before_baseline")
        op_budget = self.deadline.capped(float(self.authorisation.baseline_operation_s))
        apply_operation_timeouts(exchange=self._exchange, operation_budget_s=op_budget)
        self._baseline_used = True
        try:
            baseline = self._adapter.discover_baseline()
        except TimeoutError:
            self.interrupt_reason = self.interrupt_reason or "operation_deadline"
            raise
        except Exception:
            if self._lifetime.fired:
                self.interrupt_reason = "provider_lifetime_expired"
            raise
        atomic_write_json(
            self.evidence_dir / "baseline_result.json",
            {
                "run_id": self.run_id,
                "baseline": baseline.to_dict()
                if hasattr(baseline, "to_dict")
                else str(baseline),
                "lifetime": self._lifetime.to_dict(),
            },
        )
        return baseline

    def refuse_further_target_ops(self, operation: str = "amiga_baseline") -> None:
        raise PermissionError(
            f"refused further target operation {operation!r} after single-op session"
        )

    def close(self) -> dict[str, Any]:
        """Terminate provider, verify exit, establish final disposition association.

        Does not release exclusive ownership before disposition checks. Not target
        recovery.
        """
        if self._closed:
            return dict(self.provider_termination)
        self._closed = True
        self._lifetime.stop()
        transport = getattr(self._exchange, "transport", None)
        try:
            try:
                self._exchange.close()
            finally:
                if transport is not None and hasattr(transport, "verify_terminated"):
                    self.provider_termination = transport.verify_terminated()
                elif transport is not None:
                    code = transport.poll()
                    self.provider_termination = {
                        "verified_exited": code is not None,
                        "returncode": code,
                        "note": "poll after close; verify_terminated preferred",
                    }
                else:
                    self.provider_termination = {
                        "verified_exited": False,
                        "note": "no transport",
                    }
                if not self.provider_termination.get("verified_exited"):
                    if transport is not None and hasattr(transport, "force_terminate"):
                        transport.force_terminate()
                        if hasattr(transport, "verify_terminated"):
                            self.provider_termination = transport.verify_terminated(
                                wait_s=5.0
                            )
        except Exception as e:  # noqa: BLE001
            self.provider_termination = {
                "verified_exited": False,
                "error": f"{type(e).__name__}: {e}",
            }
            if transport is not None and hasattr(transport, "force_terminate"):
                try:
                    transport.force_terminate()
                    if hasattr(transport, "verify_terminated"):
                        self.provider_termination = transport.verify_terminated(
                            wait_s=5.0
                        )
                except Exception:  # noqa: BLE001
                    pass

        self.provider_termination["is_target_recovery"] = False
        self.provider_termination["is_verified_operational_baseline"] = False
        self.provider_termination["lifetime"] = self._lifetime.to_dict()
        if self._lifetime.fired:
            self.interrupt_reason = self.interrupt_reason or "provider_lifetime_expired"

        # Final disposition association while exclusion still held.
        result_path = self.store.runs / self.run_id / "result.json"
        fully_complete = False
        try:
            if (
                result_path.is_file()
                and not self.interrupt_reason
                and self.provider_termination.get("verified_exited")
            ):
                self.store.complete_execution(
                    self.authorisation.framework_target_id, self.run_id
                )
                fully_complete = self.store.is_execution_fully_complete(
                    self.authorisation.framework_target_id, self.run_id
                )
            else:
                # Retain exclusion / incomplete — do not release for another op.
                fully_complete = False
        except OSError as e:
            fully_complete = False
            self.provider_termination["disposition_error"] = str(e)

        self._final_disposition = {
            "run_id": self.run_id,
            "fully_complete": fully_complete,
            "interrupt_reason": self.interrupt_reason,
            "result_present": result_path.is_file(),
            "exclusion_holder": self.store.marker_holder_state(
                self.authorisation.framework_target_id
            ),
            "provider_termination": dict(self.provider_termination),
        }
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
        self.provider_termination["final_disposition"] = dict(self._final_disposition)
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
    tls_certificate_material: bytes | str | None = None,
    proposed_fresh_root: Path | None = None,
    claim_tier: CapabilityTier = CapabilityTier.SIMULATED_VERIFICATION,
    screen_port: int | None = None,
) -> PhysicalAdmissionSession:
    """Seal and open a single-op session. Physical contact_mode is refused.

    Durable authorisation claim is required before provider launch. Exclusive
    discovery exclusion is held from admission through final disposition.
    """
    exchange: Any = None
    lifetime: ProviderLifetimeGuard | None = None
    run_id: str | None = None
    disp: DispositionStore | None = None

    try:
        if authorisation.contact_mode == "physical":
            raise PermissionError(
                "contact_mode=physical refused this increment; no physical target contact"
            )
        if authorisation.contact_mode != "host_simulated_tls":
            raise PermissionError(
                f"unsupported contact_mode {authorisation.contact_mode!r}"
            )

        validate_session_id(authorisation.session_id)
        authorisation.assert_matches_binding(binding)
        authorisation.assert_matches_preflight(preflight)

        identity = _load_identity(Path(identity_path))
        if authorisation.runtime_identity_digest != str(identity["src_content_digest"]):
            raise PermissionError("authorisation runtime_identity_digest mismatch")
        if authorisation.runtime_package_file != str(identity["package_file"]):
            raise PermissionError("authorisation runtime_package_file mismatch")
        if authorisation.runtime_package_version != str(identity["package_version"]):
            raise PermissionError("authorisation runtime_package_version mismatch")
        if authorisation.runtime_mcp_version != str(identity["mcp_version"]):
            raise PermissionError("authorisation runtime_mcp_version mismatch")

        if Path(authorisation.authoritative_root).resolve() != registration.root.resolve():
            raise PermissionError("authorisation authoritative_root mismatch")

        registered = registration.load(binding.framework_target_id)
        authorisation.assert_matches_binding(registered.binding)
        # One authoritative registration — refuse alternate root bypass.
        disp = require_registration_admissible(
            store=registration,
            framework_target_id=binding.framework_target_id,
            proposed_fresh_root=proposed_fresh_root,
        )

        # Fingerprint of actual certificate material when provided.
        if tls_certificate_material is not None:
            fp = _tls_fingerprint(tls_certificate_material)
            if fp != authorisation.tls_certificate_fingerprint:
                raise PermissionError(
                    "tls_certificate_material fingerprint != authorised fingerprint"
                )
            if fp != binding.tls_peer_identity:
                raise PermissionError(
                    "binding.tls_peer_identity must be the certificate fingerprint"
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
        network.assert_roster_resolves(
            xdg_config_home=Path(xdg_config_home),
            machine_selector=authorisation.machine_selector,
            roster_id=authorisation.amigent_roster_id,
        )

        # Durable single-use claim BEFORE launch (R54).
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

        # Exclusive ownership from admission (R58) — reuse discovery exclusion.
        run_id = disp.begin_execution(
            binding.framework_target_id, PHYSICAL_ADMISSION_TEST_ID
        )
        atomic_write_json(
            evidence / "execution_claim.json",
            {"run_id": run_id, "test_id": PHYSICAL_ADMISSION_TEST_ID},
        )

        deadline = SessionDeadline(wall_seconds=float(authorisation.process_wall_s))
        startup_timeout = deadline.capped(min(45.0, PROVIDER_PROCESS_WALL_S / 4))
        # Initial send_timeout for startup MCP; baseline resets via apply_operation_timeouts.
        launch_send = deadline.capped(float(authorisation.baseline_operation_s))

        def _force() -> None:
            transport = getattr(exchange, "transport", None) if exchange else None
            if transport is not None and hasattr(transport, "force_terminate"):
                transport.force_terminate()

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
        # Compatibility inspection uses MCP initialize/list_tools only — no tools/call.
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
            _exchange=exchange,
            _adapter=adapter,
            _lifetime=lifetime,
        )
        atomic_write_json(evidence / "admission_opened.json", session.to_dict())
        return session
    except Exception:
        # Setup failure must not leak the provider process (R58).
        if lifetime is not None:
            lifetime.stop()
        if exchange is not None:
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
        raise


__all__ = [
    "DEFAULT_PHYSICAL_CONTACT_ALLOWED",
    "PHYSICAL_ADMISSION_TEST_ID",
    "PhysicalAdmissionSession",
    "open_restricted_physical_admission_session",
    "refuse_default_physical_admission",
]
