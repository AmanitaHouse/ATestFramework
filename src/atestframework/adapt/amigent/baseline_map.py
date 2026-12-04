"""Map Area B ``amiga_baseline`` JSON into provider-independent baseline.

Pinned source: AmiGent ``f3990b6bcb1c08155da50701eea488d9ecf748ff``.

Unavailable information is listed; malformed information raises
``BaselineMappingError``. Values are never invented. Negative quantities,
Boolean protocol numbers and arbitrary objects coerced into identity strings
are rejected.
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


class BaselineIdentityError(BaselineMappingError):
    """Malformed or missing target identity fields in the baseline payload.

    Distinct from host provenance/schema processing failures and from
    post-map roster binding mismatches checked by the adapter.
    """


# Sources that may record Observed baseline telemetry. Caller-supplied
# CapabilityTier.OBSERVED alone is never enough — the source must attest an
# admitted non-fictional physical observation path. Simulated / FakeAmiga /
# offline fixture sources cannot be promoted.
ADMITTED_PHYSICAL_OBSERVATION_SOURCES: frozenset[str] = frozenset(
    {
        "restricted_physical_observation",
    }
)

SIMULATED_OR_NON_PHYSICAL_SOURCES: frozenset[str] = frozenset(
    {
        "offline_simulated_mcp",
        "isolated_amigent_fakeamiga",
        "restricted_physical_path_verification",
        "restricted_mcp_exchange",  # legacy / ambiguous; not sufficient for Observed
    }
)


def _as_dict(value: Any, *, field: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise BaselineMappingError(f"{field}: expected object, got {type(value).__name__}")
    return value


def _strict_str(value: Any, *, field: str) -> str:
    if not isinstance(value, str):
        raise BaselineMappingError(
            f"{field}: expected string identity, got {type(value).__name__}"
        )
    return value


def _optional_strict_str(value: Any, *, field: str) -> str | None:
    if value is None:
        return None
    return _strict_str(value, field=field)


def _nonneg_int(value: Any, *, field: str, required: bool = False) -> int | None:
    """Parse a non-negative int. Distinguishes missing from malformed."""
    if value is None:
        if required:
            raise BaselineMappingError(f"{field}: required integer missing")
        return None
    # bool is a subclass of int — reject explicitly.
    if type(value) is not int and not (isinstance(value, str) and value.strip() != ""):
        if isinstance(value, bool) or not isinstance(value, (int, str)):
            raise BaselineMappingError(
                f"{field}: malformed quantity ({type(value).__name__})"
            )
    if isinstance(value, str):
        try:
            parsed = int(value)
        except ValueError as e:
            raise BaselineMappingError(f"{field}: malformed integer {value!r}") from e
    else:
        if type(value) is not int:
            raise BaselineMappingError(
                f"{field}: malformed quantity ({type(value).__name__})"
            )
        parsed = value
    if parsed < 0:
        raise BaselineMappingError(f"{field}: negative resource value {parsed}")
    return parsed


def _optional_protocol(value: Any) -> int | None:
    if value is None:
        return None
    if type(value) is not int:
        raise BaselineMappingError(
            f"daemon.protocol must be int or null, got {type(value).__name__}"
        )
    if value < 0:
        raise BaselineMappingError(f"daemon.protocol negative: {value}")
    return value


def parse_baseline_payload(raw: Any) -> dict[str, Any]:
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


def resolve_baseline_provenance_tier(
    *,
    provenance_tier: CapabilityTier,
    provenance_source: str,
) -> CapabilityTier:
    """Decide the recorded provenance tier for mapped baseline evidence.

    Distinguishes:
    - simulated verification (fixtures, FakeAmiga, path-verification)
    - observed physical telemetry (admitted non-fictional physical path only)
    - exposed (never valid for baseline telemetry mapping)

    A caller-supplied Observed tier cannot promote simulated evidence.
    """
    if not isinstance(provenance_source, str) or not provenance_source.strip():
        raise BaselineMappingError("provenance_source required for baseline mapping")

    if provenance_tier is CapabilityTier.EXPOSED:
        raise BaselineMappingError(
            "refusing to mark mapped baseline as exposed; baseline telemetry is "
            "not an Exposed capability claim"
        )

    if provenance_tier is CapabilityTier.OBSERVED:
        if provenance_source not in ADMITTED_PHYSICAL_OBSERVATION_SOURCES:
            raise BaselineMappingError(
                "refusing to mark mapped baseline as observed: provenance_source "
                f"{provenance_source!r} is not an admitted physical observation "
                "path (caller-supplied Observed tier cannot promote simulated "
                "or non-physical evidence)"
            )
        return CapabilityTier.OBSERVED

    if provenance_tier is CapabilityTier.SIMULATED_VERIFICATION:
        return CapabilityTier.SIMULATED_VERIFICATION

    raise BaselineMappingError(
        f"unsupported provenance_tier for baseline mapping: {provenance_tier!r}"
    )


def map_amiga_baseline(
    raw: Any,
    *,
    provenance_tier: CapabilityTier = CapabilityTier.SIMULATED_VERIFICATION,
    provenance_source: str = "offline_simulated_mcp",
) -> ProviderIndependentBaseline:
    """Translate provider ``amiga_baseline`` result without inventing fields."""
    recorded_tier = resolve_baseline_provenance_tier(
        provenance_tier=provenance_tier,
        provenance_source=provenance_source,
    )

    data = parse_baseline_payload(raw)
    required_sections = ("target", "os", "memory", "volumes", "daemon", "unavailable")
    missing_sections = [s for s in required_sections if s not in data]
    if missing_sections:
        raise BaselineMappingError(
            f"baseline missing required sections: {', '.join(missing_sections)}"
        )

    unavailable_raw = data.get("unavailable")
    if not isinstance(unavailable_raw, list):
        raise BaselineMappingError("unavailable: expected list")
    unavailable: list[str] = []
    for i, item in enumerate(unavailable_raw):
        if not isinstance(item, str):
            raise BaselineMappingError(
                f"unavailable[{i}]: expected string, got {type(item).__name__}"
            )
        unavailable.append(item)

    target_raw = _as_dict(data["target"], field="target")
    runtime = target_raw.get("runtime")
    if runtime is None:
        runtime = {}
    elif not isinstance(runtime, dict):
        raise BaselineMappingError("target.runtime must be an object when present")

    target_unavailable: list[str] = []
    if "uptime_seconds" not in runtime:
        uptime = None
    elif runtime.get("uptime_seconds") is None:
        target_unavailable.append("target.uptime")
        uptime = None
    else:
        uptime = _nonneg_int(
            runtime.get("uptime_seconds"), field="target.uptime_seconds"
        )

    try:
        target = TargetIdentity(
            target_id=_optional_strict_str(target_raw.get("id"), field="target.id"),
            name=_optional_strict_str(target_raw.get("name"), field="target.name"),
            address=_optional_strict_str(
                target_raw.get("address"), field="target.address"
            ),
            uptime_seconds=uptime,
            note=(
                _strict_str(target_raw["note"], field="target.note")
                if "note" in target_raw and target_raw["note"] is not None
                else (
                    "Roster id/name/address are host-side; they are not OS, daemon, or "
                    "physical hardware identity."
                )
            ),
            unavailable=tuple(target_unavailable),
        )
    except BaselineMappingError as e:
        raise BaselineIdentityError(str(e)) from e

    os_raw = _as_dict(data["os"], field="os")
    os_fields: dict[str, str] = {}
    for key, value in os_raw.items():
        if not isinstance(key, str):
            raise BaselineMappingError("os: keys must be strings")
        os_fields[key] = _strict_str(value, field=f"os.{key}")
    os_unavailable = tuple(u[3:] for u in unavailable if u.startswith("os."))
    os_identity = OsIdentity(fields=os_fields, unavailable=os_unavailable)

    memory_raw = _as_dict(data["memory"], field="memory")
    if "unit" in memory_raw and memory_raw["unit"] is not None:
        unit = _strict_str(memory_raw["unit"], field="memory.unit")
        if unit != "bytes":
            raise BaselineMappingError(f"memory.unit unsupported: {unit!r}")
    else:
        unit = "bytes"
    memory_classes = _memory_classes(memory_raw)

    volumes_raw = data["volumes"]
    if not isinstance(volumes_raw, list):
        raise BaselineMappingError("volumes: expected list")
    volumes: list[VolumeReport] = []
    for i, row in enumerate(volumes_raw):
        if not isinstance(row, dict):
            raise BaselineMappingError(f"volumes[{i}]: expected object")
        volumes.append(
            VolumeReport(
                name=_optional_strict_str(row.get("name"), field=f"volumes[{i}].name"),
                used_bytes=_nonneg_int(
                    row.get("used_bytes"), field=f"volumes[{i}].used_bytes"
                )
                if "used_bytes" in row
                else None,
                free_bytes=_nonneg_int(
                    row.get("free_bytes"), field=f"volumes[{i}].free_bytes"
                )
                if "free_bytes" in row
                else None,
                capacity_bytes=_nonneg_int(
                    row.get("capacity_bytes"), field=f"volumes[{i}].capacity_bytes"
                )
                if "capacity_bytes" in row
                else None,
                blocksize_bytes=_nonneg_int(
                    row.get("blocksize_bytes"), field=f"volumes[{i}].blocksize_bytes"
                )
                if "blocksize_bytes" in row
                else None,
            )
        )
        # Present-but-null quantity keys: treat as unavailable via leaving None;
        # negative/bool already raised.

    daemon_raw = _as_dict(data["daemon"], field="daemon")
    sysinfo = daemon_raw.get("sysinfo")
    if sysinfo is None:
        sysinfo = {}
    elif not isinstance(sysinfo, dict):
        raise BaselineMappingError("daemon.sysinfo must be an object when present")
    revision = daemon_raw.get("revision")
    if revision is None:
        revision = {}
    elif not isinstance(revision, dict):
        raise BaselineMappingError("daemon.revision must be an object when present")
    protocol = _optional_protocol(daemon_raw.get("protocol"))
    daemon_unavailable = tuple(u for u in unavailable if u.startswith("daemon."))
    daemon = DaemonInfo(
        protocol=protocol,
        sysinfo_fields=dict(sysinfo),
        revision_status=(
            _strict_str(revision["status"], field="daemon.revision.status")
            if "status" in revision and revision["status"] is not None
            else "unavailable"
        ),
        revision_note=(
            _strict_str(revision["note"], field="daemon.revision.note")
            if "note" in revision and revision["note"] is not None
            else (
                "Protocol version and install path do not identify the daemon "
                "binary revision."
            )
        ),
        unavailable=daemon_unavailable,
    )

    assignments = data.get("assignments")
    if assignments is None:
        assignments = {}
    elif not isinstance(assignments, dict):
        raise BaselineMappingError("assignments must be an object when present")
    side_effects_raw = data.get("side_effects") or []
    if not isinstance(side_effects_raw, list):
        raise BaselineMappingError("side_effects: expected list")
    side_effects = tuple(
        _strict_str(s, field=f"side_effects[{i}]") for i, s in enumerate(side_effects_raw)
    )

    machine_label = data.get("machine_label")
    if machine_label is not None:
        machine_label = _strict_str(machine_label, field="machine_label")
    client_warning = data.get("client_warning")
    if client_warning is not None:
        client_warning = _strict_str(client_warning, field="client_warning")

    return ProviderIndependentBaseline(
        target=target,
        os=os_identity,
        memory_classes=tuple(memory_classes),
        memory_unit=unit,
        volumes=tuple(volumes),
        daemon=daemon,
        unavailable=tuple(unavailable),
        assignments_status=(
            _strict_str(assignments["status"], field="assignments.status")
            if "status" in assignments and assignments["status"] is not None
            else "not_provided"
        ),
        assignments_note=(
            _strict_str(assignments["note"], field="assignments.note")
            if "note" in assignments and assignments["note"] is not None
            else (
                "Live assignment resolution (including T:) is not part of this increment."
            )
        ),
        side_effects_documented=side_effects,
        not_inferred=DEFAULT_NOT_INFERRED,
        provenance_tier=recorded_tier.value,
        provenance_source=provenance_source,
        source_units_preserved=True,
        raw_provider_payload=data,
        machine_label=machine_label,
        client_warning=client_warning,
    )


def _memory_classes(memory_raw: dict[str, Any]) -> list[MemoryClassReport]:
    classes = [_one_memory_class(name, memory_raw) for name in ("chip", "fast")]
    total_miss: list[str] = []
    total_free: int | None = None
    if "total_free" not in memory_raw:
        total_miss.append("total_free")
    elif memory_raw.get("total_free") is None:
        total_miss.append("total_free")
    else:
        total_free = _nonneg_int(memory_raw.get("total_free"), field="memory.total_free")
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
        if memory_raw.get(key) is None:
            miss.append(key)
            return None
        return _nonneg_int(memory_raw.get(key), field=f"memory.{key}")

    return MemoryClassReport(
        class_name=name,
        unit=str(memory_raw.get("unit") or "bytes"),
        free=take(free_key),
        total=take(total_key),
        largest=take(largest_key),
        unavailable=tuple(miss),
    )
