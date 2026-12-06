"""Offline mapping from measured disposable state to fail-closed recovery evidence."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from atestframework.adapt.amigent.disposable_observations import (
    observe_filesystem_paths_absent,
    observe_resources_state,
    observe_screen_health,
    observe_tasks_state,
)
from atestframework.disposition.disposable_recovery import (
    HISTORIC_DISPOSABLE_TAINTED_RUN,
    build_recovery_evidence,
)
from atestframework.disposition.store import DispositionStore, TargetDisposition

CLEAN_FREE = 9_351_264


def _baseline(free: int = CLEAN_FREE, tolerance: int = 64) -> dict:
    return {
        "source_run_id": "289d6efd-47ce-4180-87c8-0d5f14abb998",
        "baseline_free_bytes": free,
        "tolerance_bytes": tolerance,
    }


def _build(measured, baseline_free: int = CLEAN_FREE):
    return build_recovery_evidence(measured, reclaim_baseline=_baseline(baseline_free))


def _clean_measured() -> dict:
    return {
        "tasks": {
            "observed": True,
            "tasks_observation_ok": True,
            "task_count": 3,
            "tasks_error": "",
            "forbidden_tasks_observed": [],
            "active_shell_commands": [],
            "interactive_shell_tasks": ["T\t078d\tShell Process\t\tprocess\t0\twait"],
            "tasks_snapshot": ["T\t078d\tShell Process\t\tprocess\t0\twait"],
        },
        "health": {
            "observed": True,
            "healthy": True,
            "software_failure_detected": False,
            "quality": "verified_healthy",
        },
        "health_raw": {
            "observer": "disposable.recovery.screen_text",
            "observation_quality": "verified_healthy",
            "screen_text_excerpt": "window 'ATEST' 07839fec (0,11 640x100)\n  (4,30) 3.System:>",
            "software_failure_tokens_present": False,
        },
        "filesystem": {
            "observed": True,
            "presence_status": "confirmed_absent",
            "paths": {
                "RAM:atest-ae": {"presence_status": "confirmed_absent"},
                "RAM:AEFixture": {"presence_status": "confirmed_absent"},
            },
            "still_present": [],
            "residue_present": [],
            "residue_ambiguous": [],
            "errors": {},
        },
        "resources": {
            "observed": True,
            "verified": True,
            "free_bytes": 9_351_264,
            "reserve_bytes": 1_048_576,
            "reserve_ok": True,
            "scratch_used_bytes": 0,
            "error": "",
        },
    }


def test_build_recovery_evidence_passes_complete_verified_clean():
    evidence, ok = _build(_clean_measured())
    assert ok is True
    assert evidence["ok"] is True
    assert evidence["verification_complete"] is True
    assert evidence["comms_clear"] is True
    assert evidence["reserve_ok"] is True
    assert evidence["operational_ok"] is True
    assert evidence["infrastructure_restored"] is True
    assert evidence["foreign_intact"] is True
    assert evidence["fictional"] is False
    assert evidence["issues"] == []


def test_build_recovery_evidence_refuses_failed_or_missing_tasks():
    m = _clean_measured()
    m["tasks"]["tasks_observation_ok"] = False
    m["tasks"]["observed"] = False
    m["tasks"]["tasks_error"] = "channel timeout"
    evidence, ok = _build(m)
    assert ok is False
    assert evidence["verification_complete"] is False
    assert evidence["comms_clear"] is False
    assert evidence["infrastructure_restored"] is False

    m2 = _clean_measured()
    del m2["tasks"]
    ev2, ok2 = _build(m2)
    assert ok2 is False
    assert ev2["verification_complete"] is False

    m3 = _clean_measured()
    m3["tasks"]["task_count"] = 0
    ev3, ok3 = _build(m3)
    assert ok3 is False
    assert ev3["verification_complete"] is False


def test_build_recovery_evidence_refuses_forbidden_or_active_tasks():
    m = _clean_measured()
    m["tasks"]["forbidden_tasks_observed"] = ["T\t078f\tBackground CLI\tRAM:atest-ae/ApolloExplorerSrv"]
    ev, ok = _build(m)
    assert ok is False
    assert ev["infrastructure_restored"] is False

    m2 = _clean_measured()
    m2["tasks"]["active_shell_commands"] = ["C:Wait"]
    ev2, ok2 = _build(m2)
    assert ok2 is False
    assert ev2["operational_ok"] is False


def test_build_recovery_evidence_refuses_incomplete_or_failed_health():
    for quality, observed in (("failed", False), ("empty", False), ("no_recording", False)):
        m = _clean_measured()
        m["health"]["observed"] = observed
        m["health"]["healthy"] = False
        m["health"]["quality"] = quality
        m["health_raw"]["observation_quality"] = quality
        m["health_raw"]["screen_text_excerpt"] = ""
        ev, ok = _build(m)
        assert ok is False
        assert ev["verification_complete"] is False
        assert ev["comms_clear"] is False
        assert ev["operational_ok"] is False

    m_sf = _clean_measured()
    m_sf["health"]["healthy"] = False
    m_sf["health"]["software_failure_detected"] = True
    m_sf["health"]["quality"] = "software_failure"
    m_sf["health_raw"]["observation_quality"] = "software_failure"
    m_sf["health_raw"]["software_failure_tokens_present"] = True
    ev_sf, ok_sf = _build(m_sf)
    assert ok_sf is False
    assert ev_sf["operational_ok"] is False


def test_build_recovery_evidence_refuses_incomplete_or_present_filesystem():
    m_fail = _clean_measured()
    m_fail["filesystem"]["observed"] = False
    m_fail["filesystem"]["presence_status"] = "list_failed"
    m_fail["filesystem"]["errors"] = {"RAM:atest-ae": "timeout"}
    m_fail["filesystem"]["still_present"] = ["RAM:atest-ae"]
    m_fail["filesystem"]["paths"]["RAM:atest-ae"] = {"presence_status": "list_failed"}
    ev, ok = _build(m_fail)
    assert ok is False
    assert ev["verification_complete"] is False
    assert ev["comms_clear"] is False

    m_amb = _clean_measured()
    m_amb["filesystem"]["presence_status"] = "empty_listing_ambiguous"
    m_amb["filesystem"]["residue_ambiguous"] = ["RAM:atest-ae"]
    m_amb["filesystem"]["still_present"] = ["RAM:atest-ae"]
    m_amb["filesystem"]["paths"]["RAM:atest-ae"] = {"presence_status": "empty_listing_ambiguous"}
    ev_amb, ok_amb = _build(m_amb)
    assert ok_amb is False
    assert "RAM:atest-ae" in ev_amb["owned_remaining"]

    m_pres = _clean_measured()
    m_pres["filesystem"]["presence_status"] = "present"
    m_pres["filesystem"]["residue_present"] = ["RAM:atest-ae"]
    m_pres["filesystem"]["still_present"] = ["RAM:atest-ae"]
    m_pres["filesystem"]["paths"]["RAM:atest-ae"] = {"presence_status": "present"}
    ev_pres, ok_pres = _build(m_pres)
    assert ok_pres is False
    assert ev_pres["owned_remaining"] == ["RAM:atest-ae"]


def test_build_recovery_evidence_refuses_incomplete_or_insufficient_resources():
    m_fail = _clean_measured()
    m_fail["resources"]["observed"] = False
    m_fail["resources"]["verified"] = False
    m_fail["resources"]["free_bytes"] = 0
    m_fail["resources"]["reserve_ok"] = False
    m_fail["resources"]["error"] = "sysinfo failed"
    ev, ok = _build(m_fail)
    assert ok is False
    assert ev["verification_complete"] is False
    assert ev["reserve_ok"] is False
    assert ev["comms_clear"] is False

    m_low = _clean_measured()
    m_low["resources"]["free_bytes"] = 512_000
    m_low["resources"]["reserve_bytes"] = 1_048_576
    m_low["resources"]["reserve_ok"] = False
    ev_low, ok_low = _build(m_low)
    assert ok_low is False
    assert ev_low["reserve_ok"] is False
    assert ev_low["operational_ok"] is False


def test_shared_observation_primitives_end_to_end_fail_closed(tmp_path: Path):
    """Shared primitives feed build_recovery_evidence and DispositionStore cleanly."""
    class _FakeChannel:
        def sysinfo(self):
            return {"total_free": "9000000", "chip_free": "2000000", "fast_free": "7000000"}

        def volumes(self):
            return [{"name": "Ram Disk:", "free": 0}]

        def close(self):
            pass

    def _absent(path: str):
        raise RuntimeError(f"{path}: object not found")

    measured = {
        "resources": observe_resources_state(_FakeChannel),
        "filesystem": observe_filesystem_paths_absent(_absent, ("RAM:atest-ae", "RAM:AEFixture")),
        "tasks": observe_tasks_state(lambda: ["T\t078d\tShell Process\t\tprocess\t0\twait"]),
    }
    raw_h, h = observe_screen_health(lambda: "window 'ATEST' 1 (0,11 640x100)\n  (4,30) 3.System:>")
    measured["health_raw"] = raw_h
    measured["health"] = h

    ev, ok = _build(measured, 9_000_000)
    assert ok is True

    store = DispositionStore(tmp_path / "disp")
    store.record_recovery_verification("disposable-amigaos-a4000", ev, verified=ok)
    rec = store.load_target("disposable-amigaos-a4000")
    assert rec.recovery_verified is True

    # Empty existing directory must NOT pass as confirmed_absent.
    measured["filesystem"] = observe_filesystem_paths_absent(lambda p: [], ("RAM:atest-ae",))
    ev_empty, ok_empty = _build(measured, 9_000_000)
    assert ok_empty is False
    assert ev_empty["ok"] is False

    # Failed resource sysinfo must NOT pass.
    class _BadChannel:
        def sysinfo(self):
            return {"uptime": "1"}

        def volumes(self):
            return []

        def close(self):
            pass

    measured["filesystem"] = observe_filesystem_paths_absent(_absent, ("RAM:atest-ae",))
    measured["resources"] = observe_resources_state(_BadChannel)
    ev_badres, ok_badres = _build(measured)
    assert ok_badres is False
    assert ev_badres["verification_complete"] is False
    assert HISTORIC_DISPOSABLE_TAINTED_RUN == ev_badres["historic_tainted_run_id"]


def test_application_exit_and_absent_paths_do_not_clear_reclaim_deficit():
    """Run 289d6efd: AE exited and RAM paths were absent, yet 209,728 bytes were not reclaimed."""
    m = _clean_measured()
    m["resources"]["free_bytes"] = 9_258_360
    ev, ok = _build(m, 9_468_088)
    assert ok is False
    assert ev["reclaim_verified"] is False
    assert ev["operational_ok"] is False
    assert ev["reclaim"]["delta_bytes"] == 209_728
    assert any(i.startswith("reclaim_not_restored") for i in ev["issues"])


def test_missing_or_invalid_reclaim_baseline_fails_closed():
    ev, ok = build_recovery_evidence(_clean_measured())
    assert ok is False
    assert ev["reclaim_verified"] is False
    assert "reclaim_baseline_missing" in ev["issues"]

    ev2, ok2 = build_recovery_evidence(
        _clean_measured(), reclaim_baseline={"baseline_free_bytes": "9468088", "tolerance_bytes": 64}
    )
    assert ok2 is False
    assert "reclaim_baseline_invalid" in ev2["issues"]


def test_reclaim_within_clamp_is_verified_and_beyond_clamp_is_not():
    m = _clean_measured()
    ev, ok = _build(m, CLEAN_FREE + 64)
    assert ok is True and ev["reclaim_verified"] is True
    ev2, ok2 = _build(m, CLEAN_FREE + 65)
    assert ok2 is False and ev2["reclaim_verified"] is False


TAINT_RUN = "289d6efd-47ce-4180-87c8-0d5f14abb998"
OTHER_RUN = "0ac0ffee-0000-4000-8000-000000000001"
TARGET = "disposable-amigaos-a4000"
TAINT_REASON = "application lifecycle evidence failed: free memory not restored to baseline"


def _write_run(store: DispositionStore, run_id: str, *, baseline_free: int,
               tainted: bool = True, reason: str = TAINT_REASON) -> None:
    run = store.runs / run_id
    (run / "evidence").mkdir(parents=True, exist_ok=True)
    (run / "result.json").write_text(json.dumps({
        "run_id": run_id, "target_id": TARGET, "tainted": tainted,
        "taint_reason": reason if tainted else "",
    }), encoding="utf-8")
    (run / "evidence" / "03_baseline.json").write_text(
        json.dumps({"payload": {"free_bytes": baseline_free}}), encoding="utf-8"
    )


def _store_with_tainting_run(tmp_path: Path, baseline_free: int = CLEAN_FREE) -> DispositionStore:
    store = DispositionStore(tmp_path / "disp")
    _write_run(store, TAINT_RUN, baseline_free=baseline_free)
    store.mark_tainted(TARGET, TAINT_REASON, run_id=TAINT_RUN)
    store.require_recovery_evidence(TARGET, ["reclaim_verified"])
    return store


def test_store_requirement_blocks_clear_without_reclaim_evidence(tmp_path: Path):
    store = DispositionStore(tmp_path / "disp")
    target = TARGET
    taint_reason = TAINT_REASON
    _write_run(store, TAINT_RUN, baseline_free=CLEAN_FREE)
    store.mark_tainted(target, taint_reason, run_id=TAINT_RUN)

    legacy = dict(_build(_clean_measured())[0])
    legacy.pop("reclaim_verified")
    store.record_recovery_verification(target, legacy, verified=True, note="legacy mapping")
    assert store.load_target(target).recovery_verified is True

    store.require_recovery_evidence(target, ["reclaim_verified"])
    rec = store.load_target(target)
    assert rec.recovery_verified is False
    assert rec.reason == taint_reason
    store.record_operator_confirmation(target, True)

    with pytest.raises(PermissionError):
        store.clear_taint(target)

    failing = _clean_measured()
    failing["resources"]["free_bytes"] = 9_258_360
    ev_fail, ok_fail = _build(failing, 9_468_088)
    store.record_recovery_verification(target, ev_fail, verified=ok_fail, note="still leaking")
    rec = store.load_target(target)
    assert rec.recovery_verified is False
    assert rec.disposition == TargetDisposition.TAINTED
    assert rec.reason == taint_reason

    ev_ok, ok_ok = _build(_clean_measured())
    store.record_recovery_verification(target, ev_ok, verified=ok_ok, note="restored")
    assert store.load_target(target).recovery_verified is True
    store.clear_taint(target)
    after = store.load_target(target)
    assert after.disposition == TargetDisposition.CLEAN
    assert after.recovery_requirements == []
    assert after.taint_run_id == ""


def test_store_supplies_the_tainting_runs_own_baseline(tmp_path: Path):
    store = _store_with_tainting_run(tmp_path, baseline_free=9_468_088)
    _write_run(store, OTHER_RUN, baseline_free=9_258_360, tainted=False)
    baseline = store.reclaim_baseline(TARGET)
    assert baseline["source_run_id"] == TAINT_RUN
    assert baseline["baseline_free_bytes"] == 9_468_088
    assert baseline["tolerance_bytes"] == 64


def test_unrelated_historical_baseline_cannot_satisfy_recovery(tmp_path: Path):
    """Run 289d6efd leaked 209,728 bytes; an older run's lower baseline must not mask it."""
    store = _store_with_tainting_run(tmp_path, baseline_free=9_468_088)
    _write_run(store, OTHER_RUN, baseline_free=9_258_360, tainted=False)
    leaking = _clean_measured()
    leaking["resources"]["free_bytes"] = 9_258_360
    forged = dict(_baseline(9_258_360), source_run_id=OTHER_RUN)
    ev, ok = build_recovery_evidence(leaking, reclaim_baseline=forged)
    assert ok is True and ev["reclaim_verified"] is True

    path = store.record_recovery_verification(TARGET, ev, verified=ok, note="wrong baseline")
    rec = store.load_target(TARGET)
    assert rec.recovery_verified is False
    assert rec.disposition == TargetDisposition.TAINTED
    assert rec.reason == TAINT_REASON
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    assert "reclaim_verified:tainting_run_binding" in payload["unmet_requirements"]
    store.record_operator_confirmation(TARGET, True)
    with pytest.raises(PermissionError):
        store.clear_taint(TARGET)
    assert store.load_target(TARGET).disposition == TargetDisposition.TAINTED


def test_altered_baseline_value_for_tainting_run_is_refused(tmp_path: Path):
    store = _store_with_tainting_run(tmp_path, baseline_free=9_468_088)
    leaking = _clean_measured()
    leaking["resources"]["free_bytes"] = 9_258_360
    ev, ok = build_recovery_evidence(
        leaking, reclaim_baseline=dict(_baseline(9_258_360), source_run_id=TAINT_RUN)
    )
    assert ok is True
    store.record_recovery_verification(TARGET, ev, verified=ok)
    assert store.load_target(TARGET).recovery_verified is False


def test_reclaim_tolerance_above_clamp_is_invalid():
    ev, ok = build_recovery_evidence(_clean_measured(), reclaim_baseline=_baseline(tolerance=65))
    assert ok is False
    assert "reclaim_baseline_invalid" in ev["issues"]
    ev2, ok2 = build_recovery_evidence(
        _clean_measured(), reclaim_baseline=dict(_baseline(), source_run_id="")
    )
    assert ok2 is False
    assert "reclaim_baseline_invalid" in ev2["issues"]


def test_legacy_taint_binds_only_to_unique_matching_run(tmp_path: Path):
    store = DispositionStore(tmp_path / "disp")
    _write_run(store, TAINT_RUN, baseline_free=9_468_088)
    _write_run(store, OTHER_RUN, baseline_free=9_258_360, reason="some earlier failure")
    store.mark_tainted(TARGET, f"{TAINT_REASON} [run {TAINT_RUN}]")
    assert store.load_target(TARGET).taint_run_id == ""
    assert store.resolve_taint_run(TARGET) == TAINT_RUN
    assert store.load_target(TARGET).taint_run_id == TAINT_RUN
    assert store.load_target(TARGET).disposition == TargetDisposition.TAINTED


def test_legacy_taint_with_ambiguous_or_missing_run_is_refused(tmp_path: Path):
    store = DispositionStore(tmp_path / "disp")
    store.mark_tainted(TARGET, TAINT_REASON)
    with pytest.raises(PermissionError, match="0 matching"):
        store.reclaim_baseline(TARGET)
    _write_run(store, TAINT_RUN, baseline_free=9_468_088)
    _write_run(store, OTHER_RUN, baseline_free=9_258_360)
    with pytest.raises(PermissionError, match="2 matching"):
        store.reclaim_baseline(TARGET)
    assert store.load_target(TARGET).taint_run_id == ""


def test_bound_run_without_durable_tainted_result_is_refused(tmp_path: Path):
    store = DispositionStore(tmp_path / "disp")
    _write_run(store, OTHER_RUN, baseline_free=9_258_360, tainted=False)
    store.mark_tainted(TARGET, TAINT_REASON, run_id=OTHER_RUN)
    with pytest.raises(PermissionError, match="no matching durable tainted result"):
        store.reclaim_baseline(TARGET)
