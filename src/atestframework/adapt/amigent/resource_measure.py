"""Verified resource measurement via AmiGent channel sysinfo (fail-closed)."""
from __future__ import annotations

from typing import Any, Callable

from atestframework.adapt.errors import CommunicationsError
from atestframework.adapt.protocol import ResourceSnapshot


def parse_int(raw: Any) -> int | None:
    if raw is None:
        return None
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return None


def snapshot_from_sysinfo(
    info: dict[str, Any],
    *,
    volumes: dict[str, int] | None = None,
    scratch_used_bytes: int = 0,
    reserve_bytes: int = 0,
) -> tuple[ResourceSnapshot, str]:
    """Build a verified ResourceSnapshot from channel sysinfo fields.

    Raises CommunicationsError when free-memory fields are absent.
    """
    total = parse_int(info.get("total_free"))
    chip = parse_int(info.get("chip_free"))
    fast = parse_int(info.get("fast_free"))
    if total is not None:
        free = total
        source = "sysinfo.total_free"
    elif chip is not None or fast is not None:
        free = (chip or 0) + (fast or 0)
        source = "sysinfo.chip_free+fast_free"
    else:
        raise CommunicationsError(
            "sysinfo returned no free-memory fields "
            "(chip_free/fast_free/total_free)"
        )
    return (
        ResourceSnapshot(
            free_bytes=free,
            reserve_bytes=reserve_bytes,
            scratch_used_bytes=scratch_used_bytes,
            volumes=dict(volumes or {}),
            verified=True,
        ),
        source,
    )


def measure_via_channel(
    open_channel: Callable[[], Any],
    *,
    scratch_used_bytes: int = 0,
    reserve_bytes: int = 0,
    on_sysinfo: Callable[[dict[str, Any]], None] | None = None,
) -> tuple[ResourceSnapshot, str]:
    """Open a channel, read sysinfo (+ optional volumes), close, return snapshot.

    ``on_sysinfo`` receives the raw reply the snapshot is computed from.
    """
    ch = open_channel()
    try:
        info = ch.sysinfo()
        if not isinstance(info, dict):
            raise CommunicationsError("sysinfo did not return a mapping")
        if on_sysinfo is not None:
            on_sysinfo(dict(info))
        volumes: dict[str, int] = {}
        try:
            for row in ch.volumes():
                if not isinstance(row, dict):
                    continue
                name = str(row.get("name") or row.get("volume") or "")
                vol_free = parse_int(row.get("free") or row.get("free_bytes"))
                if name and vol_free is not None:
                    volumes[name] = vol_free
        except Exception:  # noqa: BLE001 — volumes optional
            pass
        return snapshot_from_sysinfo(
            info,
            volumes=volumes,
            scratch_used_bytes=scratch_used_bytes,
            reserve_bytes=reserve_bytes,
        )
    finally:
        try:
            ch.close()
        except Exception:  # noqa: BLE001
            pass
