"""Provider-independent baseline information (no provider tool names)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class TargetIdentity:
    """Host-roster / target identity as reported by the provider.

    These fields are host-side labels unless otherwise noted; they are not OS
    or daemon binary identity.
    """

    target_id: str | None = None
    name: str | None = None
    address: str | None = None
    uptime_seconds: int | None = None
    note: str = (
        "Roster id/name/address are host-side; they are not OS or daemon identity."
    )
    unavailable: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class OsIdentity:
    """Operating-system / exec identity fields as reported."""

    fields: dict[str, str] = field(default_factory=dict)
    unavailable: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {"fields": dict(self.fields), "unavailable": list(self.unavailable)}


@dataclass(frozen=True)
class MemoryClassReport:
    """One memory class with source units preserved.

    Distinctions such as chip / fast / total are kept separate. Absence is
    recorded; values are never invented. Zero is a valid reported value.
    """

    class_name: str
    unit: str = "bytes"
    free: int | None = None
    total: int | None = None
    largest: int | None = None
    unavailable: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class VolumeReport:
    """Mounted volume telemetry; sizes retain reported byte units."""

    name: str | None = None
    used_bytes: int | None = None
    free_bytes: int | None = None
    capacity_bytes: int | None = None
    blocksize_bytes: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DaemonInfo:
    """Daemon / protocol configuration information without inventing revision."""

    protocol: int | None = None
    sysinfo_fields: dict[str, Any] = field(default_factory=dict)
    revision_status: str = "unavailable"
    revision_note: str = (
        "Protocol version and install path do not identify the daemon binary revision."
    )
    unavailable: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol": self.protocol,
            "sysinfo_fields": dict(self.sysinfo_fields),
            "revision_status": self.revision_status,
            "revision_note": self.revision_note,
            "unavailable": list(self.unavailable),
        }


# Explicit non-inferences retained on every normalised baseline.
DEFAULT_NOT_INFERRED: tuple[str, ...] = (
    "live_assignments_including_T",
    "daemon_binary_revision_from_protocol",
    "cli_versus_workbench_from_identity_memory_alone",
    "verified_operational_baseline_from_identity_and_memory_alone",
)


@dataclass
class ProviderIndependentBaseline:
    """Normalised baseline discovery result.

    ``provenance_tier`` must be ``simulated_verification`` for offline simulated
    MCP responses. It must never be recorded as Exposed or Observed solely
    because a simulator returned a plausible payload.
    """

    target: TargetIdentity
    os: OsIdentity
    memory_classes: tuple[MemoryClassReport, ...]
    memory_unit: str
    volumes: tuple[VolumeReport, ...]
    daemon: DaemonInfo
    unavailable: tuple[str, ...]
    assignments_status: str = "not_provided"
    assignments_note: str = (
        "Live assignment resolution (including T:) is not part of this increment."
    )
    side_effects_documented: tuple[str, ...] = ()
    not_inferred: tuple[str, ...] = DEFAULT_NOT_INFERRED
    provenance_tier: str = "simulated_verification"
    provenance_source: str = "offline_simulated_mcp"
    source_units_preserved: bool = True
    raw_provider_payload: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "target": self.target.to_dict(),
            "os": self.os.to_dict(),
            "memory_classes": [m.to_dict() for m in self.memory_classes],
            "memory_unit": self.memory_unit,
            "volumes": [v.to_dict() for v in self.volumes],
            "daemon": self.daemon.to_dict(),
            "unavailable": list(self.unavailable),
            "assignments_status": self.assignments_status,
            "assignments_note": self.assignments_note,
            "side_effects_documented": list(self.side_effects_documented),
            "not_inferred": list(self.not_inferred),
            "provenance_tier": self.provenance_tier,
            "provenance_source": self.provenance_source,
            "source_units_preserved": self.source_units_preserved,
        }
