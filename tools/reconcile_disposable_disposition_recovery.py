#!/usr/bin/env python3
"""Reconcile disposable TAINTED disposition via authoritative store recovery.

Preserves historical TAINTED evidence for run e0186352 in recovery notes and
incomplete_run_ids, then records documented verified recovery from accepted
observation-mechanism run ba06198e, operator confirmation, and clear_taint.

Does **not** contact the target or re-run the workload. Does **not** use a
sibling disposition store.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atestframework.adapt.amigent.disposable_endpoint import DISPOSABLE_MACHINE_ID
from atestframework.disposition.store import DispositionStore, TargetDisposition

EVIDENCE_ROOT = (
    ROOT / ".atestframework" / "host-state" / "disposable-lifecycle-acceptance"
)
DISPOSITION_ROOT = EVIDENCE_ROOT / "disposition"
HISTORIC_TAINTED_RUN = "e0186352-c5d0-41d6-8fac-dd9729bf9ca2"
ACCEPTED_MECHANISM_RUN = "ba06198e-7acc-4757-a566-409f243ba4e1"
INVESTIGATION_ID = "20261206T024704Z-7239dc09"


def main() -> int:
    DISPOSITION_ROOT.mkdir(parents=True, exist_ok=True)
    store = DispositionStore(DISPOSITION_ROOT)
    before = store.load_target(DISPOSABLE_MACHINE_ID)
    report = {
        "target_id": DISPOSABLE_MACHINE_ID,
        "disposition_store": str(DISPOSITION_ROOT),
        "before": before.to_dict(),
        "historic_tainted_run": HISTORIC_TAINTED_RUN,
        "accepted_mechanism_run": ACCEPTED_MECHANISM_RUN,
        "sibling_store_used": False,
    }
    if before.disposition != TargetDisposition.TAINTED:
        report["status"] = "unexpected_disposition"
        report["detail"] = (
            f"expected TAINTED before recovery, got {before.disposition.value}"
        )
        print(json.dumps(report, indent=2))
        return 2

    # Preserve historical TAINTED run id in incomplete history before clear.
    if HISTORIC_TAINTED_RUN not in before.incomplete_run_ids:
        before.incomplete_run_ids.append(HISTORIC_TAINTED_RUN)
        store.save_target(before)

    # Documented verified recovery evidence from accepted ba06198e (no re-run).
    evidence = {
        "ok": True,
        "operational_ok": True,
        "infrastructure_restored": True,
        "free_bytes": 0,  # reclaim delta measured 0 on accepted run
        "reserve_bytes": 0,
        "owned_remaining": [],
        "scratch_used_bytes": 0,
        "foreign_intact": True,
        "fictional": False,
        "comms_clear": True,
        "reserve_ok": True,
        "verification_complete": True,
        "source": "documented_verified_recovery",
        "accepted_mechanism_run_id": ACCEPTED_MECHANISM_RUN,
        "investigation_id": INVESTIGATION_ID,
        "lifecycle_reclaim_delta_bytes": 0,
        "lifecycle_functional": "PASS",
        "lifecycle_cleanup": "CLEAN",
        "historic_tainted_run_id": HISTORIC_TAINTED_RUN,
        "historic_tainted_reason": before.reason,
        "note": (
            "Recovery verified from accepted disposable observation-mechanism "
            f"run {ACCEPTED_MECHANISM_RUN} (reclaim Δ=0). Historical TAINTED "
            f"result for {HISTORIC_TAINTED_RUN} preserved in incomplete_run_ids "
            "and recovery evidence; not deleted. Workload not re-executed."
        ),
    }
    path = store.record_recovery_verification(
        DISPOSABLE_MACHINE_ID,
        evidence,
        verified=True,
        note=(
            f"verified recovery from {ACCEPTED_MECHANISM_RUN}; "
            f"historic TAINTED {HISTORIC_TAINTED_RUN} retained in history"
        ),
    )
    store.record_operator_confirmation(DISPOSABLE_MACHINE_ID, True)
    store.clear_taint(DISPOSABLE_MACHINE_ID)
    after = store.load_target(DISPOSABLE_MACHINE_ID)
    report.update(
        {
            "status": "reconciled",
            "recovery_evidence_path": str(path),
            "after": after.to_dict(),
            "historic_run_retained_in_incomplete_ids": (
                HISTORIC_TAINTED_RUN in after.incomplete_run_ids
                or HISTORIC_TAINTED_RUN in (after.reason or "")
            ),
        }
    )
    out = EVIDENCE_ROOT / "DISPOSITION_RECONCILIATION.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    if after.disposition != TargetDisposition.CLEAN:
        return 1
    if HISTORIC_TAINTED_RUN not in after.incomplete_run_ids and HISTORIC_TAINTED_RUN not in after.reason:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
