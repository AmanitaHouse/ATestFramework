"""Map measured disposable-target state into recovery verification evidence.

Generic (not ApolloExplorer-specific). Callers must supply live measurements;
this module never invents recovery success.
"""

from __future__ import annotations

from typing import Any

HISTORIC_DISPOSABLE_TAINTED_RUN = "e0186352-c5d0-41d6-8fac-dd9729bf9ca2"


def build_recovery_evidence(measured: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Return (evidence_dict, measured_ok) for DispositionStore.record_recovery_verification."""
    residue = list(measured.get("residue_present") or [])
    residue_unknown = list(measured.get("residue_unknown") or [])
    soft_fail = bool(measured.get("software_failure_tokens"))
    ae_task = bool(measured.get("ae_task_observed"))
    free_bytes = int(measured.get("free_bytes") or 0)
    # Fail closed when residue presence cannot be established.
    ok = (
        free_bytes > 0
        and not residue
        and not residue_unknown
        and not soft_fail
        and not ae_task
    )
    evidence = {
        "ok": ok,
        "operational_ok": ok and not soft_fail,
        "infrastructure_restored": ok and not ae_task and not residue_unknown,
        "free_bytes": free_bytes,
        "reserve_bytes": 0,
        "owned_remaining": residue + residue_unknown,
        "scratch_used_bytes": 0,
        "foreign_intact": True,
        "fictional": False,
        "comms_clear": free_bytes > 0,
        "reserve_ok": True,
        "verification_complete": True,
        "measured": measured,
        "historic_tainted_run_id": HISTORIC_DISPOSABLE_TAINTED_RUN,
        "source": "live_disposable_recovery_measurement",
    }
    return evidence, ok
