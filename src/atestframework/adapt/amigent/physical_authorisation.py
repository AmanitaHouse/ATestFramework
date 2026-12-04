"""Narrowly scoped session authorisation for restricted physical admission.

A generic allow-physical flag is insufficient. Authorisation is single-use and
bound to target, endpoint, TLS peer, runtime, disposition store, preflight,
operation, session id and deadlines. Physical contact authorisation is not
generated during this increment — host verification uses fictional records.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_limits import (
    BASELINE_OPERATION_S,
    PROVIDER_PROCESS_WALL_S,
)
from atestframework.adapt.amigent.physical_preflight import OperatorPreflightRecord
from atestframework.adapt.paths import validate_target_id

ContactMode = Literal["host_simulated_tls", "physical"]
PERMITTED_OPERATION = "amiga_baseline"


@dataclass
class SessionAuthorisation:
    """One-shot authorisation record. Consumed on successful admission seal."""

    authorisation_id: str
    contact_mode: ContactMode
    framework_target_id: str
    amigent_roster_id: str
    machine_selector: str
    network_endpoint: str
    tls_peer_identity: str
    operator_hardware_identity: str
    runtime_identity_digest: str
    authoritative_root: str
    preflight_record_id: str
    session_id: str
    permitted_operation: str = PERMITTED_OPERATION
    process_wall_s: float = PROVIDER_PROCESS_WALL_S
    baseline_operation_s: float = BASELINE_OPERATION_S
    fictional: bool = True
    consumed: bool = False
    secret: str = field(default_factory=lambda: secrets.token_hex(16))

    def __post_init__(self) -> None:
        validate_target_id(self.framework_target_id)
        if self.permitted_operation != PERMITTED_OPERATION:
            raise PermissionError(
                f"only {PERMITTED_OPERATION!r} may be authorised; "
                f"got {self.permitted_operation!r}"
            )
        if self.contact_mode == "physical" and not self.fictional:
            # Real physical authorisation is supplied later; refuse minting here.
            raise PermissionError(
                "this increment does not mint non-fictional physical authorisation"
            )

    def fingerprint(self) -> str:
        payload = {
            "authorisation_id": self.authorisation_id,
            "contact_mode": self.contact_mode,
            "framework_target_id": self.framework_target_id,
            "amigent_roster_id": self.amigent_roster_id,
            "machine_selector": self.machine_selector,
            "network_endpoint": self.network_endpoint,
            "tls_peer_identity": self.tls_peer_identity,
            "operator_hardware_identity": self.operator_hardware_identity,
            "runtime_identity_digest": self.runtime_identity_digest,
            "authoritative_root": str(Path(self.authoritative_root).resolve()),
            "preflight_record_id": self.preflight_record_id,
            "session_id": self.session_id,
            "permitted_operation": self.permitted_operation,
            "secret": self.secret,
        }
        blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(blob).hexdigest()

    def assert_matches_binding(self, binding: PhysicalTargetBinding) -> None:
        checks = (
            ("framework_target_id", self.framework_target_id, binding.framework_target_id),
            ("amigent_roster_id", self.amigent_roster_id, binding.amigent_roster_id),
            ("machine_selector", self.machine_selector, binding.machine_selector),
            ("network_endpoint", self.network_endpoint, binding.network_endpoint),
            ("tls_peer_identity", self.tls_peer_identity, binding.tls_peer_identity),
            (
                "operator_hardware_identity",
                self.operator_hardware_identity,
                binding.operator_hardware_identity,
            ),
        )
        for name, left, right in checks:
            if left != right:
                raise PermissionError(
                    f"authorisation {name} mismatch: {left!r} != {right!r}"
                )

    def assert_matches_preflight(self, preflight: OperatorPreflightRecord) -> None:
        if preflight.record_id != self.preflight_record_id:
            raise PermissionError("authorisation preflight_record_id mismatch")
        if preflight.framework_target_id != self.framework_target_id:
            raise PermissionError("authorisation/preflight target mismatch")
        preflight.assert_admissible()

    def consume(self) -> None:
        if self.consumed:
            raise PermissionError(
                "session authorisation already consumed; reuse refused"
            )
        self.consumed = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "authorisation_id": self.authorisation_id,
            "contact_mode": self.contact_mode,
            "framework_target_id": self.framework_target_id,
            "session_id": self.session_id,
            "permitted_operation": self.permitted_operation,
            "fingerprint": self.fingerprint(),
            "consumed": self.consumed,
            "fictional": self.fictional,
            "process_wall_s": self.process_wall_s,
            "baseline_operation_s": self.baseline_operation_s,
            # secret intentionally omitted from durable exports
        }


def mint_fictional_host_authorisation(
    *,
    binding: PhysicalTargetBinding,
    preflight: OperatorPreflightRecord,
    runtime_identity_digest: str,
    authoritative_root: Path,
    session_id: str,
    authorisation_id: str = "fictional-auth-1",
) -> SessionAuthorisation:
    """Mint a fictional host_simulated_tls authorisation for verification only."""
    return SessionAuthorisation(
        authorisation_id=authorisation_id,
        contact_mode="host_simulated_tls",
        framework_target_id=binding.framework_target_id,
        amigent_roster_id=binding.amigent_roster_id,
        machine_selector=binding.machine_selector,
        network_endpoint=binding.network_endpoint,
        tls_peer_identity=binding.tls_peer_identity,
        operator_hardware_identity=binding.operator_hardware_identity,
        runtime_identity_digest=runtime_identity_digest,
        authoritative_root=str(Path(authoritative_root).resolve()),
        preflight_record_id=preflight.record_id,
        session_id=session_id,
        fictional=True,
    )


__all__ = [
    "PERMITTED_OPERATION",
    "SessionAuthorisation",
    "mint_fictional_host_authorisation",
]
