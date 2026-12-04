"""Operator preflight record for restricted physical admission (O1–O11).

Represents indispensable vs may-remain-unavailable fields. Does not perform
physical observations. Fictional records are used for host verification.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

Availability = Literal["confirmed", "unavailable", "not_applicable"]


@dataclass(frozen=True)
class PreflightField:
    name: str
    availability: Availability
    value: str = ""
    indispensable: bool = True
    blocks_admission_if_unavailable: bool = True
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "availability": self.availability,
            "value": self.value,
            "indispensable": self.indispensable,
            "blocks_admission_if_unavailable": self.blocks_admission_if_unavailable,
            "notes": self.notes,
        }


@dataclass(frozen=True)
class OperatorPreflightRecord:
    """Completed O1–O11 package (host-persisted; may be fictional in verification)."""

    record_id: str
    framework_target_id: str
    fields: tuple[PreflightField, ...]
    no_concurrent_amigents_confirmed: bool
    fictional: bool = True
    notes: tuple[str, ...] = field(default_factory=tuple)

    def assert_admissible(self) -> None:
        if not self.record_id.strip():
            raise PermissionError("preflight record_id required")
        if not self.no_concurrent_amigents_confirmed:
            raise PermissionError(
                "operator must confirm no concurrent AmiGent clients against the target"
            )
        for f in self.fields:
            if f.availability == "unavailable" and f.blocks_admission_if_unavailable:
                raise PermissionError(
                    f"indispensable preflight field {f.name!r} unavailable; "
                    "admission blocked"
                )
            if f.indispensable and f.availability == "confirmed" and not f.value.strip():
                raise PermissionError(
                    f"indispensable preflight field {f.name!r} confirmed but empty"
                )

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "framework_target_id": self.framework_target_id,
            "fields": [f.to_dict() for f in self.fields],
            "no_concurrent_amigents_confirmed": self.no_concurrent_amigents_confirmed,
            "fictional": self.fictional,
            "notes": list(self.notes),
        }


def fictional_complete_preflight(
    *,
    framework_target_id: str,
    record_id: str = "fictional-preflight-1",
) -> OperatorPreflightRecord:
    """Host-verification preflight with all indispensable fields confirmed."""
    fields = (
        PreflightField("O1_session_header", "confirmed", "fictional-session", True, True),
        PreflightField("O2_environment", "confirmed", "Workbench", True, True),
        PreflightField("O3_os_identity", "confirmed", "ApolloOS-fictional", True, True),
        PreflightField(
            "O4_T_assign",
            "unavailable",
            "",
            True,
            False,
            "baseline-only; EXEC remains blocked",
        ),
        PreflightField(
            "O5_daemon_flags",
            "unavailable",
            "",
            True,
            False,
            "baseline-only; physical TLS unknown accepted for simulated path",
        ),
        PreflightField("O6_host_runtime", "confirmed", "dedicated-f3990b6", True, True),
        PreflightField(
            "O7_memory_and_reserve",
            "confirmed",
            "chip_free=1MiB fast_free=8MiB; operator_reserve=adequate_for_single_baseline",
            True,
            True,
            "no invented ApolloOS numeric threshold; operator judgement recorded",
        ),
        PreflightField(
            "O8_responsiveness_and_ram",
            "confirmed",
            "responsive; RAM: usable",
            True,
            True,
        ),
        PreflightField(
            "O9_physical_recovery",
            "confirmed",
            "console+power available (fictional)",
            True,
            True,
        ),
        PreflightField("O10_binding", "confirmed", framework_target_id, True, True),
        PreflightField("O11_package_seal", "confirmed", "manifest-ok", True, True),
    )
    return OperatorPreflightRecord(
        record_id=record_id,
        framework_target_id=framework_target_id,
        fields=fields,
        no_concurrent_amigents_confirmed=True,
        fictional=True,
        notes=("host verification only; not operator physical observations",),
    )


# Connection-time baseline side-effects (source-grounded; not zero-effect).
BASELINE_RESOURCE_EFFECTS = (
    "CMD_CHANNEL open",
    "connect-time SYSINFO packing-rate learning",
    "possible COMPRESS negotiation (opcode 34)",
    "protocol 5+ deflate measurement on first SYSINFO",
)


__all__ = [
    "BASELINE_RESOURCE_EFFECTS",
    "OperatorPreflightRecord",
    "PreflightField",
    "fictional_complete_preflight",
]
