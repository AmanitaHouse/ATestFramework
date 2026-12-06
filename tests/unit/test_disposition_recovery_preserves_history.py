"""DispositionStore clear_taint retains historic incomplete run ids."""

from __future__ import annotations

from pathlib import Path

from atestframework.disposition.store import DispositionStore, TargetDisposition


HISTORIC = "e0186352-c5d0-41d6-8fac-dd9729bf9ca2"


def test_clear_taint_retains_historic_incomplete_run_id(tmp_path: Path):
    """Store invariant: clearing taint must not drop incomplete_run_ids history.

    This does **not** claim any disposable observation run constitutes recovery.
    """
    store = DispositionStore(tmp_path / "disp")
    store.mark_tainted(
        "disposable-amigaos-a4000",
        "application lifecycle evidence failed: free memory not restored",
    )
    rec = store.load_target("disposable-amigaos-a4000")
    assert rec.disposition == TargetDisposition.TAINTED
    if HISTORIC not in rec.incomplete_run_ids:
        rec.incomplete_run_ids.append(HISTORIC)
        store.save_target(rec)

    evidence = {
        "ok": True,
        "operational_ok": True,
        "infrastructure_restored": True,
        "free_bytes": 0,
        "reserve_bytes": 0,
        "owned_remaining": [],
        "scratch_used_bytes": 0,
        "foreign_intact": True,
        "fictional": False,
        "comms_clear": True,
        "reserve_ok": True,
        "verification_complete": True,
        "historic_tainted_run_id": HISTORIC,
    }
    store.record_recovery_verification(
        "disposable-amigaos-a4000",
        evidence,
        verified=True,
        note=f"unit-test recovery path; historic {HISTORIC}",
    )
    store.record_operator_confirmation("disposable-amigaos-a4000", True)
    store.clear_taint("disposable-amigaos-a4000")
    after = store.load_target("disposable-amigaos-a4000")
    assert after.disposition == TargetDisposition.CLEAN
    assert HISTORIC in after.incomplete_run_ids
