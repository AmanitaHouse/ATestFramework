"""Map measured disposable-target state into fail-closed recovery evidence.

Generic (not ApolloExplorer-specific). Callers must supply structured,
independently measured task, health, filesystem, and resource observations;
incomplete, missing, unverified, or failed observations in any domain are
refused (never mapped to recovery success).
"""

from __future__ import annotations

from typing import Any, Mapping

from atestframework.lifecycle.application_lifecycle import (
    ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
)

HISTORIC_DISPOSABLE_TAINTED_RUN = "e0186352-c5d0-41d6-8fac-dd9729bf9ca2"


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _assess_tasks(measured: Mapping[str, Any]) -> tuple[bool, bool, list[str]]:
    """Return (complete, ok, issues) for task observation."""
    issues: list[str] = []
    tasks = measured.get("tasks")
    if not isinstance(tasks, Mapping):
        return False, False, ["tasks_observation_missing"]
    if tasks.get("observed") is not True or tasks.get("tasks_observation_ok") is not True:
        err = str(tasks.get("tasks_error") or "tasks_observation_failed")
        issues.append(f"tasks_incomplete:{err}")
        return False, False, issues
    count = tasks.get("task_count")
    if not _is_int(count) or count <= 0:
        issues.append("tasks_empty_or_uncounted")
        return False, False, issues
    if tasks.get("tasks_error"):
        issues.append(f"tasks_error:{tasks.get('tasks_error')}")
        return False, False, issues

    ok = True
    forbidden = list(tasks.get("forbidden_tasks_observed") or [])
    if forbidden:
        issues.append(f"forbidden_tasks_present:{len(forbidden)}")
        ok = False
    active_shell = list(tasks.get("active_shell_commands") or [])
    if active_shell:
        issues.append(f"active_shell_commands_present:{active_shell}")
        ok = False
    return True, ok, issues


def _assess_health(measured: Mapping[str, Any]) -> tuple[bool, bool, bool, list[str]]:
    """Return (complete, healthy_ok, software_failure, issues)."""
    issues: list[str] = []
    health_raw = measured.get("health_raw")
    health = measured.get("health")
    if not isinstance(health, Mapping) or not isinstance(health_raw, Mapping):
        return False, False, False, ["health_observation_missing"]

    quality = str(health_raw.get("observation_quality") or health.get("quality") or "")
    sf = bool(
        health.get("software_failure_detected")
        or health_raw.get("software_failure_tokens_present")
        or quality == "software_failure"
    )
    if sf:
        issues.append("software_failure_detected")
        return True, False, True, issues

    if health.get("observed") is not True or quality != "verified_healthy":
        err = str(health.get("error") or health_raw.get("error") or quality or "failed")
        issues.append(f"health_incomplete:{err}")
        return False, False, False, issues

    excerpt = str(health_raw.get("screen_text_excerpt") or "")
    if not excerpt.strip():
        issues.append("health_empty_screen_excerpt")
        return False, False, False, issues

    if health.get("healthy") is not True:
        issues.append("health_reported_unhealthy")
        return True, False, False, issues

    return True, True, False, issues


def _assess_filesystem(
    measured: Mapping[str, Any],
) -> tuple[bool, bool, list[str], list[str]]:
    """Return (complete, clean_ok, owned_remaining, issues)."""
    issues: list[str] = []
    fs = measured.get("filesystem")
    if not isinstance(fs, Mapping):
        return False, False, [], ["filesystem_observation_missing"]

    paths = fs.get("paths")
    if not isinstance(paths, Mapping) or not paths:
        issues.append("filesystem_paths_missing")
        return False, False, [], issues

    errors = dict(fs.get("errors") or {})
    still = list(fs.get("still_present") or [])
    ambiguous = list(fs.get("residue_ambiguous") or [])
    present = list(fs.get("residue_present") or [])

    if fs.get("observed") is not True or errors:
        issues.append(f"filesystem_list_failed:{sorted(errors) or 'unobserved'}")
        return False, False, sorted(set(still) | set(errors)), issues

    for path, raw in paths.items():
        if not isinstance(raw, Mapping):
            issues.append(f"filesystem_malformed_entry:{path}")
            return False, False, sorted(set(still) | {str(path)}), issues
        st = str(raw.get("presence_status") or "")
        if st == "list_failed":
            issues.append(f"filesystem_list_failed:{path}")
            return False, False, sorted(set(still) | {str(path)}), issues

    overall = str(fs.get("presence_status") or "")
    all_confirmed_absent = all(
        str(raw.get("presence_status") or "") == "confirmed_absent"
        for raw in paths.values()
    )
    if ambiguous:
        issues.append(f"filesystem_empty_listing_ambiguous:{ambiguous}")
    if present or still:
        issues.append(f"filesystem_residue_present:{sorted(set(present) | set(still))}")
    if overall != "confirmed_absent" or not all_confirmed_absent:
        if not issues:
            issues.append(f"filesystem_not_confirmed_absent:{overall or 'unknown'}")
        remaining = sorted(set(still) | set(present) | set(ambiguous))
        if not remaining:
            remaining = [
                str(p)
                for p, r in paths.items()
                if str(r.get("presence_status") or "") != "confirmed_absent"
            ]
        return True, False, remaining, issues

    return True, True, [], issues


def _assess_resources(
    measured: Mapping[str, Any],
) -> tuple[bool, bool, int, int, int, list[str]]:
    """Return (complete, reserve_ok, free_bytes, reserve_bytes, scratch_used_bytes, issues)."""
    issues: list[str] = []
    res = measured.get("resources")
    if not isinstance(res, Mapping):
        return False, False, 0, 0, 0, ["resources_observation_missing"]

    raw_free = res.get("free_bytes")
    raw_reserve = res.get("reserve_bytes")
    raw_scratch = res.get("scratch_used_bytes", 0)
    free_bytes = int(raw_free) if _is_int(raw_free) else 0
    reserve_bytes = int(raw_reserve) if _is_int(raw_reserve) else 0
    scratch_used = int(raw_scratch) if _is_int(raw_scratch) else 0

    if (
        res.get("observed") is not True
        or res.get("verified") is not True
        or bool(res.get("error"))
        or not _is_int(raw_free)
        or not _is_int(raw_reserve)
        or not _is_int(raw_scratch)
    ):
        err = str(res.get("error") or "resource_observation_unverified")
        issues.append(f"resources_incomplete:{err}")
        return False, False, free_bytes, reserve_bytes, scratch_used, issues

    if free_bytes <= 0:
        issues.append(f"resources_nonpositive_free_bytes:{free_bytes}")
        return False, False, free_bytes, reserve_bytes, scratch_used, issues

    if reserve_bytes < 0:
        issues.append(f"resources_invalid_reserve_bytes:{reserve_bytes}")
        return False, False, free_bytes, reserve_bytes, scratch_used, issues

    reserve_ok = free_bytes >= reserve_bytes and res.get("reserve_ok") is True
    if not reserve_ok:
        issues.append(
            f"resources_below_reserve:free={free_bytes},reserve={reserve_bytes}"
        )
    if scratch_used != 0:
        issues.append(f"resources_scratch_remaining:{scratch_used}")

    return True, reserve_ok, free_bytes, reserve_bytes, scratch_used, issues


def _assess_reclaim(
    free_bytes: int,
    resources_complete: bool,
    reclaim_baseline: Mapping[str, Any] | None,
) -> tuple[bool, dict[str, Any], list[str]]:
    """Return (reclaim_verified, detail, issues) against the tainting run's pre-run baseline.

    Application exit and absent RAM paths are not recovery: free memory must
    return to the baseline recorded before the tainting run, within its clamp.
    """
    if not isinstance(reclaim_baseline, Mapping):
        return False, {}, ["reclaim_baseline_missing"]
    baseline = reclaim_baseline.get("baseline_free_bytes")
    tolerance = reclaim_baseline.get("tolerance_bytes")
    detail: dict[str, Any] = {
        "source_run_id": reclaim_baseline.get("source_run_id"),
        "baseline_free_bytes": baseline,
        "tolerance_bytes": tolerance,
        "measured_free_bytes": free_bytes if resources_complete else None,
    }
    if (
        not _is_int(baseline)
        or baseline <= 0
        or not _is_int(tolerance)
        or not 0 <= tolerance <= ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES
        or not reclaim_baseline.get("source_run_id")
    ):
        return False, detail, ["reclaim_baseline_invalid"]
    if not resources_complete:
        return False, detail, ["reclaim_unmeasured"]
    delta = baseline - free_bytes
    detail["delta_bytes"] = delta
    if abs(delta) > tolerance:
        return False, detail, [
            f"reclaim_not_restored:baseline={baseline},free={free_bytes},"
            f"delta={delta},tolerance={tolerance}"
        ]
    return True, detail, []


def build_recovery_evidence(
    measured: Mapping[str, Any],
    *,
    reclaim_baseline: Mapping[str, Any] | None = None,
) -> tuple[dict[str, Any], bool]:
    """Return (evidence_dict, measured_ok) for DispositionStore.record_recovery_verification.

    Fails closed when any of task, health, filesystem, or resource
    observations is missing, incomplete, unverified, or failed, and when free
    memory is not restored to ``reclaim_baseline`` (``source_run_id``,
    ``baseline_free_bytes``, ``tolerance_bytes``) — including when no baseline
    is supplied.
    """
    if not isinstance(measured, Mapping):
        measured = {}

    tasks_complete, tasks_ok, task_issues = _assess_tasks(measured)
    health_complete, health_ok, soft_fail, health_issues = _assess_health(measured)
    fs_complete, fs_ok, owned_remaining, fs_issues = _assess_filesystem(measured)
    (
        res_complete,
        reserve_ok,
        free_bytes,
        reserve_bytes,
        scratch_used,
        res_issues,
    ) = _assess_resources(measured)
    reclaim_verified, reclaim_detail, reclaim_issues = _assess_reclaim(
        free_bytes, res_complete, reclaim_baseline
    )

    all_issues = task_issues + health_issues + fs_issues + res_issues + reclaim_issues
    verification_complete = bool(
        tasks_complete and health_complete and fs_complete and res_complete
    )
    comms_clear = verification_complete
    operational_ok = bool(
        verification_complete
        and tasks_ok
        and health_ok
        and not soft_fail
        and fs_ok
        and reserve_ok
        and reclaim_verified
        and scratch_used == 0
    )
    infrastructure_restored = bool(
        verification_complete and tasks_ok and comms_clear
    )
    foreign_intact = bool(verification_complete and health_ok and tasks_ok)
    ok = bool(
        verification_complete
        and operational_ok
        and infrastructure_restored
        and comms_clear
        and reserve_ok
        and not all_issues
    )

    evidence = {
        "ok": ok,
        "operational_ok": operational_ok,
        "infrastructure_restored": infrastructure_restored,
        "free_bytes": free_bytes,
        "reserve_bytes": reserve_bytes,
        "owned_remaining": owned_remaining,
        "scratch_used_bytes": scratch_used,
        "foreign_intact": foreign_intact,
        "fictional": False,
        "comms_clear": comms_clear,
        "reserve_ok": reserve_ok,
        "reclaim_verified": reclaim_verified,
        "reclaim": reclaim_detail,
        "verification_complete": verification_complete,
        "domain_status": {
            "tasks": {"complete": tasks_complete, "ok": tasks_ok},
            "health": {
                "complete": health_complete,
                "ok": health_ok,
                "software_failure": soft_fail,
            },
            "filesystem": {"complete": fs_complete, "ok": fs_ok},
            "resources": {
                "complete": res_complete,
                "ok": reserve_ok,
                "reclaim_verified": reclaim_verified,
            },
        },
        "issues": all_issues,
        "measured": dict(measured),
        "historic_tainted_run_id": HISTORIC_DISPOSABLE_TAINTED_RUN,
        "source": "live_disposable_recovery_measurement",
    }
    return evidence, ok
