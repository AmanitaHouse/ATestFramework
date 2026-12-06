"""Authoritative disposition recovery preserves historic TAINTED run ids."""

from __future__ import annotations

from pathlib import Path

from atestframework.disposition.store import DispositionStore, TargetDisposition


HISTORIC = "e0186352-c5d0-41d6-8fac-dd9729bf9ca2"
ACCEPTED = "ba06198e-7acc-4757-a566-409f243ba4e1"


def test_clear_taint_retains_historic_tainted_run_id(tmp_path: Path):
    store = DispositionStore(tmp_path / "disp")
    store.mark_tainted(
        "disposable-amigaos-a4000",
        "application lifecycle evidence failed: free memory not restored "
        "(baseline=9467992, final=9467632)",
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
        "accepted_mechanism_run_id": ACCEPTED,
        "historic_tainted_run_id": HISTORIC,
    }
    store.record_recovery_verification(
        "disposable-amigaos-a4000",
        evidence,
        verified=True,
        note=f"verified recovery from {ACCEPTED}; historic TAINTED {HISTORIC}",
    )
    store.record_operator_confirmation("disposable-amigaos-a4000", True)
    store.clear_taint("disposable-amigaos-a4000")
    after = store.load_target("disposable-amigaos-a4000")
    assert after.disposition == TargetDisposition.CLEAN
    assert HISTORIC in after.incomplete_run_ids
    assert HISTORIC in after.reason or ACCEPTED in (
        Path(after.recovery_evidence_path).read_text(encoding="utf-8")
        if after.recovery_evidence_path
        else ""
    )


def test_recovery_evidence_documents_historic_taint(tmp_path: Path):
    store = DispositionStore(tmp_path / "disp")
    store.mark_tainted("disposable-amigaos-a4000", "prior reclaim delta 360")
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
        "lifecycle_reclaim_delta_bytes": 0,
    }
    path = store.record_recovery_verification(
        "disposable-amigaos-a4000", evidence, verified=True, note="documented"
    )
    payload = Path(path).read_text(encoding="utf-8")
    assert HISTORIC in payload
    assert "lifecycle_reclaim_delta_bytes" in payload
    assert "0" in payload
