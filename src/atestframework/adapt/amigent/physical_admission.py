"""Restricted physical admission seal (default: physical contact prohibited).

Admits a single ``amiga_baseline`` under a consumed session authorisation.
This increment verifies the path against TLS-enabled FakeAmiga under Increment 4
isolation (``host_simulated_tls``). ``contact_mode=physical`` remains refused.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from atestframework.adapt.amigent.adapter import RestrictedAmiGentDiscovery
from atestframework.adapt.amigent.binding import TargetBinding
from atestframework.adapt.amigent.compatibility import RuntimeCompatibilityAssertions
from atestframework.adapt.amigent.physical_authorisation import (
    PERMITTED_OPERATION,
    SessionAuthorisation,
)
from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_limits import (
    BASELINE_OPERATION_S,
    PROVIDER_PROCESS_WALL_S,
    SessionDeadline,
)
from atestframework.adapt.amigent.physical_network import NetworkAdmissionContract
from atestframework.adapt.amigent.physical_preflight import OperatorPreflightRecord
from atestframework.adapt.amigent.physical_registration import (
    PhysicalRegistrationStore,
    require_registration_admissible,
    validate_session_id,
)
from atestframework.adapt.amigent.physical_session import session_evidence_paths
from atestframework.adapt.mcp.isolated_amigent import (
    open_isolated_amigent_stdio_exchange,
)
from atestframework.capability.classification import CapabilityTier
from atestframework.disposition.store import DispositionStore

DEFAULT_PHYSICAL_CONTACT_ALLOWED = False


@dataclass
class PhysicalAdmissionSession:
    """Sealed single-operation physical (or host-simulated) admission session."""

    authorisation: SessionAuthorisation
    binding: PhysicalTargetBinding
    store: DispositionStore
    evidence_dir: Path
    network: NetworkAdmissionContract
    deadline: SessionDeadline
    exchange: Any
    adapter: RestrictedAmiGentDiscovery
    _baseline_used: bool = False
    _closed: bool = False
    provider_termination: dict[str, Any] = field(default_factory=dict)

    def physical_contact_allowed(self) -> bool:
        return (
            self.authorisation.contact_mode == "physical"
            and not self.authorisation.fictional
            and DEFAULT_PHYSICAL_CONTACT_ALLOWED
        )

    def discover_baseline_once(self) -> Any:
        if self._closed:
            raise PermissionError("session closed")
        if self._baseline_used:
            raise PermissionError(
                "single amiga_baseline already used; additional target requests "
                "require a separate authorisation"
            )
        self.deadline.raise_if_expired(phase="before_baseline")
        self._baseline_used = True
        return self.adapter.discover_baseline()

    def refuse_further_target_ops(self, operation: str = "amiga_baseline") -> None:
        raise PermissionError(
            f"refused further target operation {operation!r} after single-op session"
        )

    def close(self) -> dict[str, Any]:
        """Terminate provider and verify process exit. Not target recovery."""
        if self._closed:
            return dict(self.provider_termination)
        self._closed = True
        transport = getattr(self.exchange, "transport", None)
        try:
            self.exchange.close()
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
            # Force terminate and re-check.
            if transport is not None and hasattr(transport, "force_terminate"):
                transport.force_terminate()
                if hasattr(transport, "verify_terminated"):
                    self.provider_termination = transport.verify_terminated(
                        wait_s=5.0
                    )
        self.provider_termination["is_target_recovery"] = False
        self.provider_termination["is_verified_operational_baseline"] = False
        return dict(self.provider_termination)

    def to_dict(self) -> dict[str, Any]:
        return {
            "authorisation": self.authorisation.to_dict(),
            "binding": self.binding.to_dict(),
            "evidence_dir": str(self.evidence_dir),
            "network": self.network.to_dict(),
            "deadline": self.deadline.to_dict(),
            "baseline_used": self._baseline_used,
            "closed": self._closed,
            "provider_termination": self.provider_termination,
            "physical_contact_allowed": self.physical_contact_allowed(),
            "default_physical_contact": DEFAULT_PHYSICAL_CONTACT_ALLOWED,
        }


def refuse_default_physical_admission() -> None:
    raise PermissionError(
        "physical admission refused by default: no session authorisation; "
        f"DEFAULT_PHYSICAL_CONTACT_ALLOWED={DEFAULT_PHYSICAL_CONTACT_ALLOWED}"
    )


def open_restricted_physical_admission_session(
    *,
    registration: PhysicalRegistrationStore,
    binding: PhysicalTargetBinding,
    authorisation: SessionAuthorisation,
    preflight: OperatorPreflightRecord,
    identity_path: Path,
    isolation_path: Path,
    xdg_config_home: Path,
    screen_port: int,
    ctl_port: int,
    key: str,
    runtime_identity_digest: str,
    proposed_fresh_root: Path | None = None,
    claim_tier: CapabilityTier = CapabilityTier.SIMULATED_VERIFICATION,
) -> PhysicalAdmissionSession:
    """Seal and open a single-op session. Physical contact_mode is refused."""
    if authorisation.contact_mode == "physical":
        raise PermissionError(
            "contact_mode=physical refused this increment; no physical target contact"
        )
    if authorisation.contact_mode != "host_simulated_tls":
        raise PermissionError(f"unsupported contact_mode {authorisation.contact_mode!r}")

    # Consume first — reuse refused even if later checks fail after partial work.
    authorisation.consume()
    authorisation.assert_matches_binding(binding)
    authorisation.assert_matches_preflight(preflight)
    validate_session_id(authorisation.session_id)

    if authorisation.runtime_identity_digest != runtime_identity_digest:
        raise PermissionError("authorisation runtime_identity_digest mismatch")
    if Path(authorisation.authoritative_root).resolve() != registration.root.resolve():
        raise PermissionError("authorisation authoritative_root mismatch")

    # Registration + disposition.
    registered = registration.load(binding.framework_target_id)
    authorisation.assert_matches_binding(registered.binding)
    disp = require_registration_admissible(
        store=registration,
        framework_target_id=binding.framework_target_id,
        proposed_fresh_root=proposed_fresh_root,
    )

    layout = registration.open_session_layout(
        binding.framework_target_id, authorisation.session_id
    )
    evidence = Path(session_evidence_paths(layout)["evidence_dir"])

    network = NetworkAdmissionContract(
        contact_mode=authorisation.contact_mode,
        authorised_endpoint=binding.network_endpoint,
        tls_peer_identity=binding.tls_peer_identity,
    )
    # Parse host from endpoint for env; host_simulated requires loopback.
    host = NetworkAdmissionContract._host_part(binding.network_endpoint)
    network.assert_host_allowed(host)

    deadline = SessionDeadline(wall_seconds=float(authorisation.process_wall_s))
    op_timeout = deadline.capped(float(authorisation.baseline_operation_s))
    startup_timeout = deadline.capped(min(45.0, PROVIDER_PROCESS_WALL_S / 4))

    # Provider launch under isolation. Target contact occurs only at tools/call;
    # discover_baseline_once acquires exclusive execution before that call.
    exchange = open_isolated_amigent_stdio_exchange(
        identity_path=identity_path,
        isolation_path=isolation_path,
        xdg_config_home=xdg_config_home,
        screen_port=screen_port,
        ctl_port=ctl_port,
        key=key,
        host=host,
        env_extra={"AMIGENT_REQUIRE_TLS": "1"},
        startup_timeout=startup_timeout,
        send_timeout=op_timeout,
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
    )
    # Compatibility inspection uses MCP initialize/list_tools only — no tools/call.
    adapter.assess_compatibility()

    return PhysicalAdmissionSession(
        authorisation=authorisation,
        binding=binding,
        store=disp,
        evidence_dir=evidence,
        network=network,
        deadline=deadline,
        exchange=exchange,
        adapter=adapter,
    )


__all__ = [
    "DEFAULT_PHYSICAL_CONTACT_ALLOWED",
    "PhysicalAdmissionSession",
    "open_restricted_physical_admission_session",
    "refuse_default_physical_admission",
]
