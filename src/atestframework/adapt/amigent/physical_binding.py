"""Physical Stage 2 target-binding record (preparation only).

This module defines how distinct identity layers are recorded before a
separately authorised physical session. It does **not** enable physical
admission, launch providers, or contact targets.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from atestframework.adapt.paths import validate_target_id

BindingStatus = Literal[
    "draft",
    "operator_confirmed",
    "host_verified",
    "blocked",
]


def _require_nonempty(value: str, *, field_name: str) -> str:
    if type(value) is not str or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value.strip()


@dataclass(frozen=True)
class PhysicalTargetBinding:
    """Separate identity layers for eventual physical Stage 2.

    A roster id alone never establishes hardware identity. Network endpoints
    must be explicit — no scan, default, or sole-machine fallback is implied.
    """

    framework_target_id: str
    amigent_roster_id: str
    machine_selector: str
    network_endpoint: str
    tls_peer_identity: str
    operator_hardware_identity: str
    status: BindingStatus = "draft"
    notes: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        validate_target_id(
            _require_nonempty(self.framework_target_id, field_name="framework_target_id")
        )
        object.__setattr__(
            self,
            "framework_target_id",
            _require_nonempty(self.framework_target_id, field_name="framework_target_id"),
        )
        object.__setattr__(
            self,
            "amigent_roster_id",
            _require_nonempty(self.amigent_roster_id, field_name="amigent_roster_id"),
        )
        object.__setattr__(
            self,
            "machine_selector",
            _require_nonempty(self.machine_selector, field_name="machine_selector"),
        )
        object.__setattr__(
            self,
            "network_endpoint",
            _require_nonempty(self.network_endpoint, field_name="network_endpoint"),
        )
        object.__setattr__(
            self,
            "tls_peer_identity",
            _require_nonempty(self.tls_peer_identity, field_name="tls_peer_identity"),
        )
        object.__setattr__(
            self,
            "operator_hardware_identity",
            _require_nonempty(
                self.operator_hardware_identity, field_name="operator_hardware_identity"
            ),
        )
        if self.status not in {"draft", "operator_confirmed", "host_verified", "blocked"}:
            raise ValueError(f"invalid binding status: {self.status!r}")

    def assert_not_roster_only_hardware_claim(self) -> None:
        if self.operator_hardware_identity == self.amigent_roster_id:
            raise ValueError(
                "operator_hardware_identity must not be identical to roster id; "
                "roster identity does not establish physical hardware identity"
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "framework_target_id": self.framework_target_id,
            "amigent_roster_id": self.amigent_roster_id,
            "machine_selector": self.machine_selector,
            "network_endpoint": self.network_endpoint,
            "tls_peer_identity": self.tls_peer_identity,
            "operator_hardware_identity": self.operator_hardware_identity,
            "status": self.status,
            "notes": list(self.notes),
            "physical_admission_enabled": False,
            "identity_separations": {
                "roster_is_not_hardware": True,
                "endpoint_must_be_explicit": True,
                "no_fleet_scan_or_default": True,
            },
        }


__all__ = ["BindingStatus", "PhysicalTargetBinding"]
