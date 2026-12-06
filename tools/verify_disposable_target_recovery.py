#!/usr/bin/env python3
"""Verify disposable-target recovery against the authoritative disposition store.

Performs live measurements on a session-owned disposable WinUAE endpoint.
Does **not** manufacture recovery fields. Does **not** contact physical ApolloOS.
Does **not** use a sibling disposition store.

Clearing taint requires both successful measured recovery verification and
explicit operator confirmation under an authorised objective (ADR-0005 / 0012).
Historic incomplete run ids are retained by DispositionStore.clear_taint.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atestframework.adapt.amigent.disposable_endpoint import (  # noqa: E402
    DISPOSABLE_MACHINE_ID,
)
from atestframework.disposition.disposable_recovery import (  # noqa: E402
    HISTORIC_DISPOSABLE_TAINTED_RUN,
    build_recovery_evidence,
)
from atestframework.disposition.store import DispositionStore, TargetDisposition  # noqa: E402

EVIDENCE_ROOT = (
    ROOT / ".atestframework" / "host-state" / "disposable-lifecycle-acceptance"
)
DISPOSITION_ROOT = EVIDENCE_ROOT / "disposition"
PHYS_EN = ROOT / ".atestframework" / "host-state" / "physical-enablement"
DEFAULT_KEY = (
    PHYS_EN
    / "disposable-r92-a4000"
    / "evidence"
    / "shell-route-rehearsal"
    / "disposable-shell-route.key"
)
RESIDUE_PATHS = (
    "RAM:atest/lifecycle-disposable",
    "RAM:atest-ae",
    "RAM:AEFixture",
    "RAM:atest-apollo-behav",
)


def _verify_session_ownership() -> dict[str, Any]:
    path = ROOT / "tools" / "disposable_winuae_session.py"
    spec = importlib.util.spec_from_file_location("disposable_winuae_session", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod.verify_session_ownership()


def _load_key(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


def _measure(host: str, port: int, roster: str, key: str) -> dict[str, Any]:
    import os

    amigent_src = Path(os.environ.get("AMIGENT_SRC", r"D:\Development\per\amigent"))
    sys.path.insert(0, str(amigent_src))
    os.environ["AMIGENT_TESTING"] = "1"
    os.environ["AMIGENT_TLS"] = "off"
    os.environ["AMIGENT_HOST"] = roster
    os.environ["AMIGENT_KEY"] = key

    from amigent import safety, screentext
    from amigent.channel import AmigaChannel

    safety.resume(host)
    time.sleep(0.3)
    chn = AmigaChannel(roster, port, timeout=30.0, key=key, address=host)
    chn.connect()
    try:
        info = chn.sysinfo() or {}
        free_bytes = int(info.get("free_bytes") or info.get("chip_free") or 0)
        path_status: dict[str, Any] = {}
        list_errors: list[str] = []
        for path in RESIDUE_PATHS:
            try:
                entries = chn.list_dir(path, recursive=False)
                present = bool(entries)
                path_status[path] = {
                    "present": present,
                    "entries": len(entries or []),
                }
            except Exception as exc:  # noqa: BLE001
                msg = str(exc).lower()
                # AmigaDOS "object not found" means the residue path is absent.
                if "object not found" in msg or "not found" in msg:
                    path_status[path] = {
                        "present": False,
                        "entries": 0,
                        "absent_reason": str(exc),
                    }
                else:
                    # Fail closed: unreadable residue path is not "absent".
                    list_errors.append(f"{path}:{exc}")
                    path_status[path] = {
                        "present": None,
                        "error": str(exc),
                        "fail_closed": True,
                    }
        tasks = []
        try:
            tasks = [str(t) for t in (chn.tasks() or [])]
        except Exception as exc:  # noqa: BLE001
            tasks = [f"tasks_error:{exc}"]
        try:
            text = screentext.render(
                screentext.parse(chn.screen_text()), "", "", None, False
            )
        except Exception as exc:  # noqa: BLE001
            text = f"screen_text_error:{exc}"
    finally:
        try:
            chn.close()
        except Exception:  # noqa: BLE001
            pass

    soft_fail = any(
        token in text.upper()
        for token in ("SOFTWARE FAILURE", "ALERT", "#80000008", "GURU")
    )
    residue_present = [
        p for p, st in path_status.items() if st.get("present") is True
    ]
    residue_unknown = [
        p for p, st in path_status.items() if st.get("present") is None
    ]
    ae_task = any("apolloexplorer" in t.lower() for t in tasks)
    return {
        "free_bytes": free_bytes,
        "path_status": path_status,
        "residue_present": residue_present,
        "residue_unknown": residue_unknown,
        "list_errors": list_errors,
        "tasks": tasks,
        "ae_task_observed": ae_task,
        "screen_text_len": len(text),
        "software_failure_tokens": soft_fail,
        "screen_excerpt": text[:400],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=16801)
    parser.add_argument("--roster", default="127.0.0.1")
    parser.add_argument("--key-path", type=Path, default=DEFAULT_KEY)
    parser.add_argument(
        "--confirm",
        action="store_true",
        help=(
            "Record operator confirmation and clear_taint after successful "
            "measured recovery (authorised objective only)."
        ),
    )
    parser.add_argument(
        "--objective-id",
        default="APOLLOEXPLORER_DISPOSABLE_LIFECYCLE_ADOPTION",
    )
    args = parser.parse_args()

    report: dict[str, Any] = {
        "objective_id": args.objective_id,
        "target_id": DISPOSABLE_MACHINE_ID,
        "disposition_store": str(DISPOSITION_ROOT),
        "sibling_store_used": False,
    }

    ownership = _verify_session_ownership()
    report["session_ownership"] = ownership
    if ownership.get("status") != "owned":
        report["status"] = "refused_session_ownership"
        print(json.dumps(report, indent=2))
        return 2

    store = DispositionStore(DISPOSITION_ROOT)
    before = store.load_target(DISPOSABLE_MACHINE_ID)
    report["before"] = before.to_dict()
    if HISTORIC_DISPOSABLE_TAINTED_RUN not in before.incomplete_run_ids:
        before.incomplete_run_ids.append(HISTORIC_DISPOSABLE_TAINTED_RUN)
        store.save_target(before)

    if not args.key_path.is_file():
        report["status"] = "missing_key"
        print(json.dumps(report, indent=2))
        return 2

    measured = _measure(args.host, args.port, args.roster, _load_key(args.key_path))
    evidence, ok = build_recovery_evidence(measured)
    report["measured_ok"] = ok
    path = store.record_recovery_verification(
        DISPOSABLE_MACHINE_ID,
        evidence,
        verified=ok,
        note=(
            "live disposable recovery measurement under "
            f"{args.objective_id}; historic {HISTORIC_DISPOSABLE_TAINTED_RUN} retained"
        ),
    )
    report["recovery_evidence_path"] = str(path)
    report["evidence"] = evidence

    if not ok:
        report["status"] = "recovery_failed"
        report["after"] = store.load_target(DISPOSABLE_MACHINE_ID).to_dict()
        out = EVIDENCE_ROOT / "DISPOSABLE_RECOVERY_VERIFICATION.json"
        out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 1

    if not args.confirm:
        report["status"] = "recovery_verified_awaiting_confirmation"
        report["after"] = store.load_target(DISPOSABLE_MACHINE_ID).to_dict()
        out = EVIDENCE_ROOT / "DISPOSABLE_RECOVERY_VERIFICATION.json"
        out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 0

    store.record_operator_confirmation(DISPOSABLE_MACHINE_ID, True)
    store.clear_taint(DISPOSABLE_MACHINE_ID)
    after = store.load_target(DISPOSABLE_MACHINE_ID)
    report["after"] = after.to_dict()
    report["status"] = "recovered_and_cleared"
    report["historic_retained"] = (
        HISTORIC_DISPOSABLE_TAINTED_RUN in after.incomplete_run_ids
    )
    out = EVIDENCE_ROOT / "DISPOSABLE_RECOVERY_VERIFICATION.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    if after.disposition != TargetDisposition.CLEAN:
        return 1
    if HISTORIC_DISPOSABLE_TAINTED_RUN not in after.incomplete_run_ids:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
