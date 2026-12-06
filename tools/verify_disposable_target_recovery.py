#!/usr/bin/env python3
"""Verify disposable-target recovery against the authoritative disposition store.

Reuses the established fail-closed observation mechanisms (``measure_via_channel``,
``observe_screen_health``, ``observe_filesystem_paths_absent``, and
``observe_tasks_state``) on a session-owned disposable WinUAE endpoint.
Does **not** manufacture recovery fields. Does **not** contact physical ApolloOS.
Does **not** use a sibling disposition store. Must run inside a managed session
(``tools/disposable_winuae_session.py run -- python tools/verify_disposable_target_recovery.py``).

Application exit and absent RAM paths are not recovery: free memory must return
to the tainting run's pre-run baseline within the 64-byte clamp
(``reclaim_verified``), recorded as a store requirement before taint may clear.

Clearing taint requires both successful measured recovery verification and
explicit operator confirmation under an authorised objective (ADR-0005 / 0012).
Historic incomplete run ids are retained by DispositionStore.clear_taint.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from atestframework.adapt.amigent.disposable_endpoint import (  # noqa: E402
    DISPOSABLE_MACHINE_ID,
)
from atestframework.adapt.amigent.disposable_observations import (  # noqa: E402
    DEFAULT_RESERVE_BYTES,
    observe_filesystem_paths_absent,
    observe_resources_state,
    observe_screen_health,
    observe_tasks_state,
    utc_now_iso,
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
    "RAM:atest/ae-lifecycle",
    "RAM:atest-ae",
    "RAM:AEFixture",
    "RAM:atest-apollo-behav",
)


RECLAIM_TOLERANCE_BYTES = 64
RECLAIM_REQUIREMENT = "reclaim_verified"


def _verify_session_ownership() -> dict[str, Any]:
    path = ROOT / "tools" / "disposable_winuae_session.py"
    spec = importlib.util.spec_from_file_location("disposable_winuae_session", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod.managed_session_gate()


def _latest_tainted_run(store: DispositionStore) -> str | None:
    latest: tuple[str, str] | None = None
    for run_dir in store.runs.iterdir():
        result_path = run_dir / "result.json"
        marker_path = run_dir / "marker.json"
        if not result_path.is_file() or not marker_path.is_file():
            continue
        try:
            result = json.loads(result_path.read_text(encoding="utf-8"))
            marker = json.loads(marker_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if result.get("tainted") is not True:
            continue
        stamp = str(marker.get("completed_at") or marker.get("started_at") or "")
        if latest is None or stamp > latest[0]:
            latest = (stamp, run_dir.name)
    return latest[1] if latest else None


def _reclaim_baseline(store: DispositionStore, run_id: str) -> dict[str, Any]:
    """Pre-run free memory recorded by the tainting run (stage 3 baseline evidence)."""
    path = store.runs / run_id / "evidence" / "03_baseline.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return {
        "source_run_id": run_id,
        "source_path": str(path),
        "baseline_free_bytes": (data.get("payload") or {}).get("free_bytes"),
        "tolerance_bytes": RECLAIM_TOLERANCE_BYTES,
    }


def _load_key(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


def _measure(host: str, port: int, roster: str, key: str) -> dict[str, Any]:
    amigent_src = Path(os.environ.get("AMIGENT_SRC", r"D:\Development\per\amigent\src"))
    if amigent_src.is_dir() and str(amigent_src) not in sys.path:
        sys.path.insert(0, str(amigent_src))
    os.environ["AMIGENT_TESTING"] = "1"
    os.environ["AMIGENT_TLS"] = "off"
    os.environ["AMIGENT_HOST"] = roster
    os.environ["AMIGENT_KEY"] = key

    from amigent import safety, screentext
    from amigent.channel import AmigaChannel

    safety.resume(host)
    time.sleep(0.3)

    def open_channel() -> AmigaChannel:
        safety.resume(host)
        ch = AmigaChannel(roster, port, timeout=30.0, key=key, address=host)
        ch.connect()
        return ch

    def list_dir(path: str) -> Any:
        ch = open_channel()
        try:
            return ch.list_dir(path, recursive=False)
        finally:
            ch.close()

    def read_tasks() -> list[str]:
        ch = open_channel()
        try:
            rows = ch.tasks()
            if not isinstance(rows, list):
                raise RuntimeError("tasks() did not return a list")
            return [str(r) for r in rows]
        finally:
            ch.close()

    def read_screen_text() -> str:
        ch = open_channel()
        try:
            return screentext.render(
                screentext.parse(ch.screen_text()), "", "", None, False
            )
        finally:
            ch.close()

    resources = observe_resources_state(
        open_channel,
        reserve_bytes=DEFAULT_RESERVE_BYTES,
        scratch_used_bytes=0,
        observer="disposable.recovery.sysinfo",
    )
    filesystem = observe_filesystem_paths_absent(
        list_dir,
        RESIDUE_PATHS,
        observer="disposable.recovery.amiga_list",
    )
    tasks = observe_tasks_state(
        read_tasks,
        observer="disposable.recovery.tasks",
    )
    health_raw, health = observe_screen_health(
        read_screen_text,
        observer="disposable.recovery.screen_text",
    )
    return {
        "observed_at": utc_now_iso(),
        "resources": resources,
        "filesystem": filesystem,
        "tasks": tasks,
        "health": health,
        "health_raw": health_raw,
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
    parser.add_argument(
        "--taint-run-id",
        default=None,
        help="Run whose pre-run baseline free memory recovery must restore "
        "(default: most recent tainted run in the store).",
    )
    args = parser.parse_args()

    report: dict[str, Any] = {
        "objective_id": args.objective_id,
        "target_id": DISPOSABLE_MACHINE_ID,
        "disposition_store": str(DISPOSITION_ROOT),
        "sibling_store_used": False,
    }

    gate = _verify_session_ownership()
    report["session_ownership"] = gate
    if gate.get("status") != "ready":
        report["status"] = "refused_session_ownership"
        print(json.dumps(report, indent=2))
        return 2

    store = DispositionStore(DISPOSITION_ROOT)
    before = store.load_target(DISPOSABLE_MACHINE_ID)
    report["before"] = before.to_dict()
    if HISTORIC_DISPOSABLE_TAINTED_RUN not in before.incomplete_run_ids:
        before.incomplete_run_ids.append(HISTORIC_DISPOSABLE_TAINTED_RUN)
        store.save_target(before)
    store.require_recovery_evidence(DISPOSABLE_MACHINE_ID, [RECLAIM_REQUIREMENT])

    taint_run = args.taint_run_id or _latest_tainted_run(store)
    try:
        reclaim_baseline = _reclaim_baseline(store, taint_run) if taint_run else None
    except (OSError, json.JSONDecodeError) as exc:
        reclaim_baseline = None
        report["reclaim_baseline_error"] = str(exc)
    report["reclaim_baseline"] = reclaim_baseline
    if reclaim_baseline is None:
        report["status"] = "refused_reclaim_baseline_unavailable"
        print(json.dumps(report, indent=2))
        return 2

    if not args.key_path.is_file():
        report["status"] = "missing_key"
        print(json.dumps(report, indent=2))
        return 2

    measured = _measure(args.host, args.port, args.roster, _load_key(args.key_path))
    evidence, ok = build_recovery_evidence(measured, reclaim_baseline=reclaim_baseline)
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
