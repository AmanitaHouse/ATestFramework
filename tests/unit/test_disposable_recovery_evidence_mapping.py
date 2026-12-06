"""Offline mapping from measured disposable state to recovery evidence."""

from __future__ import annotations

from atestframework.disposition.disposable_recovery import build_recovery_evidence


def test_build_recovery_evidence_fails_closed_on_residue():
    evidence, ok = build_recovery_evidence(
        {
            "free_bytes": 9_000_000,
            "residue_present": ["RAM:atest-ae"],
            "software_failure_tokens": False,
            "ae_task_observed": False,
        }
    )
    assert ok is False
    assert evidence["ok"] is False
    assert evidence["owned_remaining"] == ["RAM:atest-ae"]
    assert evidence["source"] == "live_disposable_recovery_measurement"


def test_build_recovery_evidence_fails_on_soft_failure_tokens():
    evidence, ok = build_recovery_evidence(
        {
            "free_bytes": 9_000_000,
            "residue_present": [],
            "software_failure_tokens": True,
            "ae_task_observed": False,
        }
    )
    assert ok is False
    assert evidence["operational_ok"] is False


def test_build_recovery_evidence_fails_closed_on_unknown_residue():
    evidence, ok = build_recovery_evidence(
        {
            "free_bytes": 9_000_000,
            "residue_present": [],
            "residue_unknown": ["RAM:atest-ae"],
            "software_failure_tokens": False,
            "ae_task_observed": False,
        }
    )
    assert ok is False
    assert "RAM:atest-ae" in evidence["owned_remaining"]


def test_build_recovery_evidence_passes_clean_measurement():
    evidence, ok = build_recovery_evidence(
        {
            "free_bytes": 9_467_992,
            "residue_present": [],
            "residue_unknown": [],
            "software_failure_tokens": False,
            "ae_task_observed": False,
        }
    )
    assert ok is True
    assert evidence["ok"] is True
    assert evidence["comms_clear"] is True
    assert evidence["fictional"] is False
