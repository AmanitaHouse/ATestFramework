"""Shared fail-closed target observation primitives for disposable WinUAE.

Used by both ``DisposableLifecycleAdapter`` and disposable target recovery
verification so recovery checks reuse the exact fail-closed health,
filesystem, task, and resource observation mechanisms rather than weaker
parallel logic.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Callable, Sequence

from atestframework.adapt.amigent.resource_measure import measure_via_channel
from atestframework.adapt.amigent.shell_command_delivery import (
    interactive_shell_active_commands,
    interactive_shell_task_rows,
)

DEFAULT_RESERVE_BYTES = 1024 * 1024

SOFTWARE_FAILURE_TOKENS = (
    "software failure",
    "guru meditation",
    "task held",
    "#80000008",
    "#8000",
)

# Diagnostic messages returned by amigent.screentext.render() when screen text
# was not recorded or could not be read — never healthy screen evidence.
UNOBSERVED_SCREEN_MARKERS = (
    "amigentd records no text",
    "no text recorded on the front screen",
    "screen_text_error:",
)

_ABSENT_PATH_TOKENS = (
    "object not found",
    "not found",
    "no such",
    "couldn't find",
    "could not find",
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def observe_screen_health(
    screen_text_fn: Callable[[], str],
    *,
    observer: str = "disposable.screen_text",
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Observe front-screen text and fail closed on errors, empty, or alerts."""
    try:
        text = screen_text_fn()
    except Exception as exc:  # noqa: BLE001
        raw = {
            "observer": observer,
            "observed_at": utc_now_iso(),
            "observation_quality": "failed",
            "error": str(exc),
            "screen_text_excerpt": "",
            "software_failure_tokens_present": False,
        }
        return raw, {
            "observed": False,
            "healthy": False,
            "software_failure_detected": False,
            "quality": "failed",
            "error": str(exc),
        }

    if text is None or not str(text).strip():
        raw = {
            "observer": observer,
            "observed_at": utc_now_iso(),
            "observation_quality": "empty",
            "screen_text_excerpt": "",
            "software_failure_tokens_present": False,
        }
        return raw, {
            "observed": False,
            "healthy": False,
            "software_failure_detected": False,
            "quality": "empty",
        }

    excerpt = str(text)[:4000]
    lowered = excerpt.lower()
    if any(marker in lowered for marker in UNOBSERVED_SCREEN_MARKERS):
        raw = {
            "observer": observer,
            "observed_at": utc_now_iso(),
            "observation_quality": "no_recording",
            "screen_text_excerpt": excerpt,
            "software_failure_tokens_present": False,
        }
        return raw, {
            "observed": False,
            "healthy": False,
            "software_failure_detected": False,
            "quality": "no_recording",
        }

    sf = any(tok in lowered for tok in SOFTWARE_FAILURE_TOKENS)
    if sf:
        raw = {
            "observer": observer,
            "observed_at": utc_now_iso(),
            "observation_quality": "software_failure",
            "screen_text_excerpt": excerpt,
            "software_failure_tokens_present": True,
        }
        return raw, {
            "observed": True,
            "healthy": False,
            "software_failure_detected": True,
            "quality": "software_failure",
        }

    raw = {
        "observer": observer,
        "observed_at": utc_now_iso(),
        "observation_quality": "verified_healthy",
        "screen_text_excerpt": excerpt,
        "software_failure_tokens_present": False,
    }
    return raw, {
        "observed": True,
        "healthy": True,
        "software_failure_detected": False,
        "quality": "verified_healthy",
    }


def observe_filesystem_path(
    list_dir_fn: Callable[[str], Any],
    path: str,
    *,
    expect_present: bool,
    observer: str = "disposable.amiga_list",
) -> tuple[dict[str, Any], tuple[str, ...]]:
    """Distinguish present / confirmed_absent / empty / communication failure."""
    del expect_present  # Presence vs absence is reported without optimistic default.
    try:
        listing = list_dir_fn(path.rstrip("/"))
    except Exception as exc:  # noqa: BLE001
        err = str(exc).lower()
        if any(tok in err for tok in _ABSENT_PATH_TOKENS):
            raw = {
                "observer": observer,
                "observed_at": utc_now_iso(),
                "path": path,
                "presence_status": "confirmed_absent",
                "listing": None,
                "error": str(exc),
            }
            return raw, ()
        raw = {
            "observer": observer,
            "observed_at": utc_now_iso(),
            "path": path,
            "presence_status": "list_failed",
            "listing": None,
            "error": str(exc),
        }
        return raw, (path,)

    if listing is None:
        entries: list[Any] = []
    elif isinstance(listing, list):
        entries = listing
    else:
        entries = [listing]
    if entries:
        raw = {
            "observer": observer,
            "observed_at": utc_now_iso(),
            "path": path,
            "presence_status": "present",
            "listing": listing,
            "entry_count": len(entries),
        }
        return raw, (path,)

    raw = {
        "observer": observer,
        "observed_at": utc_now_iso(),
        "path": path,
        "presence_status": "empty_listing_ambiguous",
        "listing": listing,
        "entry_count": 0,
    }
    return raw, (path,)


def observe_filesystem_paths_absent(
    list_dir_fn: Callable[[str], Any],
    paths: Sequence[str],
    *,
    observer: str = "disposable.amiga_list",
) -> dict[str, Any]:
    """Fail-closed absence verification across a sequence of target paths."""
    per_path: dict[str, dict[str, Any]] = {}
    still_present: list[str] = []
    errors: dict[str, str] = {}
    ambiguous: list[str] = []
    present: list[str] = []

    for path in paths:
        raw, still = observe_filesystem_path(
            list_dir_fn, path, expect_present=False, observer=observer
        )
        per_path[path] = raw
        status = str(raw.get("presence_status") or "")
        if status == "list_failed":
            errors[path] = str(raw.get("error") or "list_failed")
        elif status == "empty_listing_ambiguous":
            ambiguous.append(path)
        elif status == "present":
            present.append(path)
        if still:
            still_present.append(path)

    if not paths:
        overall_status = "missing"
    elif errors:
        overall_status = "list_failed"
    elif present:
        overall_status = "present"
    elif ambiguous:
        overall_status = "empty_listing_ambiguous"
    elif all(
        per_path[p].get("presence_status") == "confirmed_absent" for p in paths
    ):
        overall_status = "confirmed_absent"
    else:
        overall_status = "incomplete"

    return {
        "observer": observer,
        "observed_at": utc_now_iso(),
        "observed": bool(paths) and not errors,
        "presence_status": overall_status,
        "paths": per_path,
        "still_present": still_present,
        "residue_present": present,
        "residue_ambiguous": ambiguous,
        "errors": errors,
    }


def observe_tasks_state(
    read_tasks_fn: Callable[[], list[str]],
    *,
    forbidden_needles: Sequence[str] = (
        "apolloexplorer",
        "aediscoverythread",
        "aeclientthread",
    ),
    observer: str = "disposable.tasks",
) -> dict[str, Any]:
    """Fail-closed task-list observation (refuses errors and empty lists)."""
    try:
        raw_rows = read_tasks_fn()
    except Exception as exc:  # noqa: BLE001
        return {
            "observer": observer,
            "observed_at": utc_now_iso(),
            "observed": False,
            "tasks_observation_ok": False,
            "task_count": 0,
            "tasks_error": str(exc),
            "forbidden_tasks_observed": [],
            "active_shell_commands": [],
            "interactive_shell_tasks": [],
            "tasks_snapshot": [],
        }

    if not isinstance(raw_rows, list) or not raw_rows:
        return {
            "observer": observer,
            "observed_at": utc_now_iso(),
            "observed": False,
            "tasks_observation_ok": False,
            "task_count": len(raw_rows) if isinstance(raw_rows, list) else 0,
            "tasks_error": (
                "tasks() returned empty list"
                if isinstance(raw_rows, list)
                else "tasks() did not return a list"
            ),
            "forbidden_tasks_observed": [],
            "active_shell_commands": [],
            "interactive_shell_tasks": [],
            "tasks_snapshot": [],
        }

    rows = [str(r) for r in raw_rows]
    needles = tuple(n.lower() for n in forbidden_needles)
    forbidden = [r for r in rows if any(n in r.lower() for n in needles)]
    shell_rows = interactive_shell_task_rows(rows)
    active_shell_cmds = interactive_shell_active_commands(rows)
    return {
        "observer": observer,
        "observed_at": utc_now_iso(),
        "observed": True,
        "tasks_observation_ok": True,
        "task_count": len(rows),
        "tasks_error": "",
        "forbidden_tasks_observed": forbidden,
        "active_shell_commands": active_shell_cmds,
        "interactive_shell_tasks": shell_rows,
        "tasks_snapshot": rows[:40],
    }


def observe_resources_state(
    open_channel_fn: Callable[[], Any],
    *,
    reserve_bytes: int = DEFAULT_RESERVE_BYTES,
    scratch_used_bytes: int = 0,
    observer: str = "disposable.sysinfo",
) -> dict[str, Any]:
    """Fail-closed resource observation via established ``measure_via_channel``."""
    try:
        snap, source = measure_via_channel(
            open_channel_fn,
            scratch_used_bytes=scratch_used_bytes,
            reserve_bytes=reserve_bytes,
        )
    except Exception as exc:  # noqa: BLE001
        return {
            "observer": observer,
            "observed_at": utc_now_iso(),
            "observed": False,
            "verified": False,
            "free_bytes": 0,
            "reserve_bytes": int(reserve_bytes),
            "reserve_ok": False,
            "scratch_used_bytes": int(scratch_used_bytes),
            "source": "",
            "volumes": {},
            "error": str(exc),
        }

    free_bytes = int(snap.free_bytes)
    res_bytes = int(snap.reserve_bytes)
    verified = bool(snap.verified)
    reserve_ok = bool(verified and free_bytes > 0 and free_bytes >= res_bytes)
    return {
        "observer": observer,
        "observed_at": utc_now_iso(),
        "observed": True,
        "verified": verified,
        "free_bytes": free_bytes,
        "reserve_bytes": res_bytes,
        "reserve_ok": reserve_ok,
        "scratch_used_bytes": int(snap.scratch_used_bytes),
        "source": source,
        "volumes": dict(snap.volumes),
        "error": "",
    }


def verify_disposable_runtime_environment(
    *,
    open_channel_fn: Callable[[], Any],
    screen_text_fn: Callable[[], str],
    ui_tree_fn: Callable[[], Any],
    list_dir_fn: Callable[[str], Any],
    read_tasks_fn: Callable[[], list[str]],
    reserve_bytes: int = DEFAULT_RESERVE_BYTES,
) -> dict[str, Any]:
    """Fail-closed pre-application verification of OS runtime, AmiGent capabilities, health, and resources.

    Returns a structured dictionary suitable for durable evidence retention, or
    raises ``ValueError`` when any observation is missing, empty, unhealthy, or
    incomplete.
    """
    # 1. OS runtime via AmigaChannel.sysinfo() and volumes().
    ch = open_channel_fn()
    try:
        sysinfo = ch.sysinfo()
        volumes = ch.volumes()
    finally:
        try:
            ch.close()
        except Exception:  # noqa: BLE001
            pass

    if not isinstance(sysinfo, dict) or not sysinfo:
        raise ValueError("runtime verification failed: sysinfo() returned empty/non-dict")
    os_markers = {
        k: str(sysinfo[k])
        for k in (
            "kickstart",
            "exec",
            "workbench",
            "os",
            "os_version",
            "cpu",
            "fpu",
            "chipset",
            "chip_free",
            "fast_free",
            "total_free",
            "chip_total",
            "fast_total",
        )
        if k in sysinfo and sysinfo[k] is not None and str(sysinfo[k]).strip() != ""
    }
    if not any(k in os_markers for k in ("kickstart", "exec", "os", "os_version", "cpu", "total_free")):
        raise ValueError(
            f"runtime verification failed: sysinfo() lacks OS/memory identity keys ({sorted(sysinfo)})"
        )

    if not volumes or not isinstance(volumes, (list, dict)):
        raise ValueError("runtime verification failed: volumes() returned empty/unverifiable result")
    vol_summary: list[Any]
    if isinstance(volumes, dict):
        vol_summary = [{"name": str(k), "info": v} for k, v in volumes.items()]
    else:
        vol_summary = list(volumes)[:32]
    if not vol_summary:
        raise ValueError("runtime verification failed: no mounted volumes reported")

    # 2. Screen health and UI tree capability.
    health_raw, health_obs = observe_screen_health(
        screen_text_fn, observer="disposable.runtime.screen_text"
    )
    if not health_obs.get("observed") or not health_obs.get("healthy"):
        raise ValueError(
            f"runtime verification failed: target screen unhealthy or unobserved "
            f"(quality={health_obs.get('quality')!r}, error={health_obs.get('error')!r})"
        )

    ui_nodes = ui_tree_fn()
    if not isinstance(ui_nodes, list) or not ui_nodes:
        raise ValueError("runtime verification failed: ui_tree() returned empty/non-list")

    # 3. Volatile RAM: directory listing capability.
    ram_entries = list_dir_fn("RAM:")
    if not isinstance(ram_entries, list):
        raise ValueError("runtime verification failed: list_dir('RAM:') did not return a list")

    # 4. Task enumeration capability and absence of forbidden tasks.
    tasks_obs = observe_tasks_state(read_tasks_fn, observer="disposable.runtime.tasks")
    if not tasks_obs.get("tasks_observation_ok"):
        raise ValueError(
            f"runtime verification failed: tasks() check failed ({tasks_obs.get('tasks_error')!r})"
        )
    if tasks_obs.get("forbidden_tasks_observed"):
        raise ValueError(
            f"runtime verification failed: forbidden tasks running: "
            f"{tasks_obs['forbidden_tasks_observed']}"
        )

    # 5. Resource baseline.
    res_obs = observe_resources_state(
        open_channel_fn,
        reserve_bytes=reserve_bytes,
        observer="disposable.runtime.resources",
    )
    if not res_obs.get("observed") or not res_obs.get("reserve_ok"):
        raise ValueError(
            f"runtime verification failed: resource baseline insufficient or unverified "
            f"(free={res_obs.get('free_bytes')}, error={res_obs.get('error')!r})"
        )

    return {
        "verified_at": utc_now_iso(),
        "os_sysinfo": sysinfo,
        "os_identity_markers": os_markers,
        "volumes": vol_summary,
        "amigent_capabilities_verified": [
            "sysinfo",
            "volumes",
            "tasks",
            "list_dir",
            "screen_text",
            "ui_tree",
        ],
        "screen_health": {
            "quality": health_obs.get("quality"),
            "healthy": health_obs.get("healthy"),
            "excerpt": str(health_raw.get("screen_text_excerpt") or "")[:500],
        },
        "ui_window_count": sum(
            1 for n in ui_nodes if isinstance(n, dict) and n.get("kind") == "window"
        ),
        "ram_entry_count": len(ram_entries),
        "tasks": {
            "task_count": tasks_obs.get("task_count"),
            "interactive_shell_tasks": tasks_obs.get("interactive_shell_tasks"),
        },
        "resource_baseline": {
            "free_bytes": res_obs.get("free_bytes"),
            "reserve_bytes": res_obs.get("reserve_bytes"),
            "source": res_obs.get("source"),
        },
    }
