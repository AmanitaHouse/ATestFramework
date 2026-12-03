"""Map Area B ``amiga_baseline`` JSON into provider-independent baseline.

Pinned source: AmiGent ``f3990b6bcb1c08155da50701eea488d9ecf748ff``
(``baseline.py`` / ``amiga_baseline`` tool).
"""

from __future__ import annotations

import json
from typing import Any

from atestframework.capability.baseline import (
    DEFAULT_NOT_INFERRED,
    DaemonInfo,
    MemoryClassReport,
    OsIdentity,
    ProviderIndependentBaseline,
    TargetIdentity,
    VolumeReport,
)
from atestframework.capability.classification import CapabilityTier


class BaselineMappingError(ValueError):
    """Provider payload missing, malformed, or incompatible with Area B shape."""


def _as_dict(value: Any, *, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise BaselineMappingError(f"{field}: expected object, got {type(value).__name__}")
    return value


def _optional_int(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip() != "":
        try:
            return int(value)
        except ValueError:
            return None
    return None


def parse_baseline_payload(raw: Any) -> dict[str, Any]:
    """Accept JSON text or dict; refuse non-object top-level payloads."""
    if isinstance(raw, dict):
        return dict(raw)
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as e:
            raise BaselineMappingError(f"baseline payload is not valid JSON: {e}") from e
        if not isinstance(parsed, dict):
            raise BaselineMappingError(
                f"baseline JSON root must be an object, got {type(parsed).__name__}"
            )
        return parsed
    raise BaselineMappingError(
        f"baseline payload must be JSON text or object, got {type(raw).__name__}"
    )


def map_amiga_baseline(
    raw: Any,
    *,
    provenance_tier: CapabilityTier = CapabilityTier.SIMULATED_VERIFICATION,
    provenance_source: str = "offline_simulated_mcp",
) -> ProviderIndependentBaseline:
    """Translate provider ``amiga_baseline`` result without inventing fields."""
    data = parse_baseline_payload(raw)
    required_sections = ("target", "os", "memory", "volumes", "daemon", "unavailable")
    missing_sections = [s for s in required_sections if s not in data]
    if missing_sections:
        raise BaselineMappingError(
            f"baseline missing required sections: {', '.join(missing_sections)}"
        )

    target_raw = _as_dict(data["target"], field="target")
    runtime = target_raw.get("runtime") or {}
    if runtime is not None and not isinstance(runtime, dict):
        raise BaselineMappingError("target.runtime must be an object when present")
    runtime = runtime or {}
    target_unavailable: list[str] = []
    uptime = _optional_int(runtime.get("uptime_seconds"))
    if "uptime_seconds" in runtime and uptime is None and runtime.get("uptime_seconds") is not None:
        target_unavailable.append("target.uptime")

    target = TargetIdentity(
        target_id=str(target_raw["id"]) if target_raw.get("id") is not None else None,
        name=str(target_raw["name"]) if target_raw.get("name") is not None else None,
        address=(
            str(target_raw["address"]) if target_raw.get("address") is not None else None
        ),
        uptime_seconds=uptime,
        note=str(
            target_raw.get("note")
            or "Roster id/name/address are host-side; they are not OS or daemon identity."
        ),
        unavailable=tuple(target_unavailable),
    )

    os_raw = _as_dict(data["os"], field="os")
    os_fields = {str(k): str(v) for k, v in os_raw.items()}
    unavailable = [str(x) for x in (data.get("unavailable") or [])]
    os_unavailable = tuple(u[3:] for u in unavailable if u.startswith("os."))
    os_identity = OsIdentity(fields=os_fields, unavailable=os_unavailable)

    memory_raw = _as_dict(data["memory"], field="memory")
    unit = str(memory_raw.get("unit") or "bytes")
    memory_classes = _memory_classes(memory_raw, unavailable)

    volumes_raw = data["volumes"]
    if not isinstance(volumes_raw, list):
        raise BaselineMappingError("volumes: expected list")
    volumes: list[VolumeReport] = []
    for i, row in enumerate(volumes_raw):
        if not isinstance(row, dict):
            raise BaselineMappingError(f"volumes[{i}]: expected object")
        volumes.append(
            VolumeReport(
                name=None if row.get("name") is None else str(row.get("name")),
                used_bytes=_optional_int(row.get("used_bytes")),
                free_bytes=_optional_int(row.get("free_bytes")),
                capacity_bytes=_optional_int(row.get("capacity_bytes")),
                blocksize_bytes=_optional_int(row.get("blocksize_bytes")),
            )
        )

    daemon_raw = _as_dict(data["daemon"], field="daemon")
    sysinfo = daemon_raw.get("sysinfo") or {}
    if not isinstance(sysinfo, dict):
        raise BaselineMappingError("daemon.sysinfo must be an object when present")
    revision = daemon_raw.get("revision") or {}
    if revision is not None and not isinstance(revision, dict):
        raise BaselineMappingError("daemon.revision must be an object when present")
    revision = revision or {}
    protocol = daemon_raw.get("protocol")
    if protocol is not None and not isinstance(protocol, int):
        # Do not coerce malformed protocol into an int silently.
        raise BaselineMappingError(
            f"daemon.protocol must be int or null, got {type(protocol).__name__}"
        )
    daemon_unavailable = tuple(
        u for u in unavailable if u.startswith("daemon.")
    )
    daemon = DaemonInfo(
        protocol=protocol,
        sysinfo_fields=dict(sysinfo),
        revision_status=str(revision.get("status") or "unavailable"),
        revision_note=str(
            revision.get("note")
            or "Protocol version and install path do not identify the daemon binary revision."
        ),
        unavailable=daemon_unavailable,
    )

    assignments = data.get("assignments") or {}
    if assignments is not None and not isinstance(assignments, dict):
        raise BaselineMappingError("assignments must be an object when present")
    assignments = assignments or {}
    side_effects = tuple(str(s) for s in (data.get("side_effects") or []))

    if provenance_tier is CapabilityTier.OBSERVED:
        # Guard: callers must not mark simulated payloads as Observed here.
        raise BaselineMappingError(
            "refusing to mark mapped baseline as Observed from adapter mapping alone"
        )

    return ProviderIndependentBaseline(
        target=target,
        os=os_identity,
        memory_classes=tuple(memory_classes),
        memory_unit=unit,
        volumes=tuple(volumes),
        daemon=daemon,
        unavailable=tuple(unavailable),
        assignments_status=str(assignments.get("status") or "not_provided"),
        assignments_note=str(
            assignments.get("note")
            or "Live assignment resolution (including T:) is not part of this increment."
        ),
        side_effects_documented=side_effects,
        not_inferred=DEFAULT_NOT_INFERRED,
        provenance_tier=provenance_tier.value,
        provenance_source=provenance_source,
        source_units_preserved=True,
        raw_provider_payload=data,
    )


def _memory_classes(
    memory_raw: dict[str, Any], unavailable: list[str]
) -> list[MemoryClassReport]:
    """Preserve chip / fast / total distinctions; never invent missing counters."""
    del unavailable  # provider unavailable list retained on the outer baseline
    classes = [_one_memory_class(name, memory_raw) for name in ("chip", "fast")]
    total_miss: list[str] = []
    total_free: int | None = None
    if "total_free" not in memory_raw:
        total_miss.append("total_free")
    else:
        raw = memory_raw.get("total_free")
        total_free = _optional_int(raw)
        if raw is None or total_free is None:
            total_miss.append("total_free")
            total_free = None
    classes.append(
        MemoryClassReport(
            class_name="total",
            unit=str(memory_raw.get("unit") or "bytes"),
            free=total_free,
            total=None,
            largest=None,
            unavailable=tuple(total_miss),
        )
    )
    return classes


def _one_memory_class(name: str, memory_raw: dict[str, Any]) -> MemoryClassReport:
    free_key = f"{name}_free"
    total_key = f"{name}_total"
    largest_key = f"{name}_largest"
    miss: list[str] = []

    def take(key: str) -> int | None:
        if key not in memory_raw:
            miss.append(key)
            return None
        raw = memory_raw.get(key)
        if raw is None:
            miss.append(key)
            return None
        value = _optional_int(raw)
        if value is None:
            miss.append(key)
            return None
        return value

    return MemoryClassReport(
        class_name=name,
        unit=str(memory_raw.get("unit") or "bytes"),
        free=take(free_key),
        total=take(total_key),
        largest=take(largest_key),
        unavailable=tuple(miss),
    )
