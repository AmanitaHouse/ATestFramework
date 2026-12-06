#!/usr/bin/env python3
"""Disposable WinUAE lifecycle observation harness (mechanism demonstration).

Restores a *session-owned* disposable AmigaOS WinUAE instance, runs the Echo
observation-mechanism workload, verifies durable artefacts after runner exit,
then shuts down only the session-owned emulator PID.

Preserves disposition / run history (never deletes the disposition store).
Bounds: no ApolloExplorer, no physical ApolloOS, no unrestricted EXEC.
"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from disposable_winuae_session import (  # noqa: E402
    verify_session_ownership,
    wait_for_owned_session,
)

PHYS_EN = ROOT / ".atestframework" / "host-state" / "physical-enablement"
WINUAE_SCRIPT = PHYS_EN / "_relaunch_winuae_shellroute.ps1"
HARNESS = PHYS_EN / "disposable-r92-a4000" / "DH1" / "Harness"
DISPOSABLE_KEY = (
    PHYS_EN
    / "disposable-r92-a4000"
    / "evidence"
    / "shell-route-rehearsal"
    / "disposable-shell-route.key"
)
AMIGENT_SRC = Path(os.environ.get("AMIGENT_SRC", str(ROOT.parent / "amigent" / "src")))
EVIDENCE_ROOT = (
    ROOT
    / ".atestframework"
    / "host-state"
    / "disposable-lifecycle-acceptance"
)
REPORT_PATH = EVIDENCE_ROOT / "GENUINE_DISPOSABLE_LIFECYCLE_REPORT.json"
SESSION_PID_PATH = EVIDENCE_ROOT / "session_winuae.pid"
DISPOSITION_ROOT = EVIDENCE_ROOT / "disposition"


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(cmd, cwd=str(ROOT), text=True, capture_output=True)


def _wait_port(host: str, port: int, timeout: float = 180.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((host, port), timeout=2.0):
                return True
        except OSError:
            time.sleep(2.0)
    return False


def _read_session_pid() -> int | None:
    if not SESSION_PID_PATH.is_file():
        return None
    try:
        return int(SESSION_PID_PATH.read_text(encoding="ascii").strip())
    except ValueError:
        return None


def _stop_owned_winuae(pid: int | None) -> dict:
    """Stop only the session-owned WinUAE PID (never mass-kill)."""
    quitf = HARNESS / "quit.txt"
    try:
        quitf.write_text("1", encoding="ascii")
    except OSError as exc:
        quit_status = f"quit_write_failed:{exc}"
    else:
        quit_status = "quit_signalled"
    if pid is None:
        return {"status": "no_session_pid", "quit": quit_status}
    # Wait briefly for cooperative quit, then force only the owned PID.
    deadline = time.monotonic() + 15.0
    while time.monotonic() < deadline:
        check = _run(
            [
                "powershell.exe",
                "-NoProfile",
                "-Command",
                f"if (Get-Process -Id {pid} -ErrorAction SilentlyContinue) "
                f"{{ 'RUNNING' }} else {{ 'GONE' }}",
            ]
        )
        if "GONE" in (check.stdout or ""):
            try:
                SESSION_PID_PATH.unlink()
            except OSError:
                pass
            return {"status": "stopped_cooperative", "pid": pid, "quit": quit_status}
        time.sleep(1.0)
    stop = _run(
        [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            f"Stop-Process -Id {pid} -Force -ErrorAction SilentlyContinue; "
            f"Start-Sleep -Seconds 1; "
            f"if (Get-Process -Id {pid} -ErrorAction SilentlyContinue) "
            f"{{ 'STILL_RUNNING' }} else {{ 'STOPPED' }}",
        ]
    )
    out = (stop.stdout or "").strip()
    if "STOPPED" in out:
        try:
            SESSION_PID_PATH.unlink()
        except OSError:
            pass
    return {"status": out or "force_attempted", "pid": pid, "quit": quit_status}


def _restore_winuae() -> dict:
    """Launch disposable WinUAE, replacing only a prior session-owned PID."""
    ready = HARNESS / "daemon-ready.txt"
    quitf = HARNESS / "quit.txt"
    for p in (ready, quitf):
        try:
            p.unlink()
        except OSError:
            pass
    if not WINUAE_SCRIPT.is_file():
        return {"status": "missing_script", "path": str(WINUAE_SCRIPT)}
    owned = _read_session_pid()
    if owned is not None:
        _stop_owned_winuae(owned)
    args = [
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(WINUAE_SCRIPT),
    ]
    if owned is not None:
        args.extend(["-OwnedPid", str(owned)])
    else:
        # First launch in this evidence tree: do not mass-kill foreign WinUAE.
        args.extend(["-OwnedPid", "0", "-NoMassKill"])
    launched = _run(args)
    if launched.returncode != 0:
        return {
            "status": "launch_failed",
            "returncode": launched.returncode,
            "stdout": launched.stdout,
            "stderr": launched.stderr,
        }
    m = re.search(r"started pid=(\d+)", launched.stdout or "")
    if not m:
        return {
            "status": "launch_pid_missing",
            "stdout": launched.stdout,
            "stderr": launched.stderr,
        }
    pid = int(m.group(1))
    EVIDENCE_ROOT.mkdir(parents=True, exist_ok=True)
    SESSION_PID_PATH.write_text(str(pid), encoding="ascii")
    # Ownership requires identity + creation time + UAE config + endpoint —
    # not the saved PID alone.
    owned = wait_for_owned_session(claimed_pid=pid, timeout=180.0)
    if owned.get("status") != "owned":
        owned = wait_for_owned_session(claimed_pid=None, timeout=30.0)
    if owned.get("status") == "owned":
        SESSION_PID_PATH.write_text(str(owned["verified_pid"]), encoding="ascii")
        return {
            "status": "ready",
            "ready_marker": str(ready) if ready.is_file() else "",
            "session_pid": owned["verified_pid"],
            "session_ownership": {
                "status": owned.get("status"),
                "verified_pid": owned.get("verified_pid"),
                "verified_start_time": owned.get("verified_start_time"),
                "verified_path": owned.get("verified_path"),
            },
        }
    return {
        "status": "ownership_not_verified",
        "launch_pid": pid,
        "session_ownership": owned,
    }


def main() -> int:
    from atestframework.adapt.amigent.disposable_endpoint import DISPOSABLE_MACHINE_ID
    from atestframework.adapt.amigent.disposable_lifecycle_adapter import (
        DISPOSABLE_LIFECYCLE_SESSION_PATH,
        DisposableLifecycleAdapter,
    )
    from atestframework.disposition.store import DispositionStore, TargetDisposition
    from atestframework.lifecycle.application_lifecycle import (
        seal_lifecycle_objective_authorisation,
    )
    from atestframework.lifecycle.durable_artefacts import DurableRetainedArtefactStore
    from atestframework.lifecycle.runner import LifecycleRunner
    from atestframework.model.load import load_test_definition
    from atestframework.results.types import (
        CleanupDisposition,
        FunctionalVerdict,
        InfrastructureOutcome,
    )

    EVIDENCE_ROOT.mkdir(parents=True, exist_ok=True)
    artefact_root = EVIDENCE_ROOT / "artefacts"
    # Preserve disposition and run history — never delete to enable another run.
    DISPOSITION_ROOT.mkdir(parents=True, exist_ok=True)

    report: dict = {
        "objective_id": "GENUINE_DISPOSABLE_LIFECYCLE_OBSERVATION",
        "target": "disposable_winuae_amigaos31",
        "amigent_src": str(AMIGENT_SRC),
        "workload_note": (
            "Echo Shell-route is an observation-mechanism demonstration, "
            "not long-running application lifecycle proof"
        ),
        "provisional_prior_run": "d21072d1-9b6c-4df1-963a-ba6a452b2efb",
        "provisional_note": (
            "Prior run retained as provisional observation evidence only; "
            "not accepted lifecycle PASS"
        ),
    }

    if not DISPOSABLE_KEY.is_file():
        report["status"] = "BLOCKED"
        report["reason"] = f"missing disposable key: {DISPOSABLE_KEY}"
        REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 2
    if not AMIGENT_SRC.is_dir():
        report["status"] = "BLOCKED"
        report["reason"] = f"missing AMIGENT_SRC: {AMIGENT_SRC}"
        REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 2

    restore = _restore_winuae()
    report["winuae_restore"] = restore
    session_pid = restore.get("session_pid") or _read_session_pid()
    if restore.get("status") != "ready":
        report["status"] = "BLOCKED"
        report["reason"] = "disposable WinUAE not ready / ownership not verified"
        REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 2
    pre = verify_session_ownership(claimed_pid=session_pid)
    report["pre_contact_ownership"] = {
        "status": pre.get("status"),
        "verified_pid": pre.get("verified_pid"),
        "verified_start_time": pre.get("verified_start_time"),
        "reason": pre.get("reason"),
    }
    if pre.get("status") != "owned":
        report["status"] = "BLOCKED"
        report["reason"] = "pre-contact session ownership verification failed"
        REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 2
    session_pid = pre["verified_pid"]

    key = DISPOSABLE_KEY.read_text(encoding="ascii").strip()
    adapter = DisposableLifecycleAdapter(
        host="127.0.0.1",
        port=16801,
        roster="127.0.0.1",
        key=key,
        amigent_src=AMIGENT_SRC,
        objective_authorised=True,
        require_tls=False,
        durable_artefact_root=artefact_root,
        expected_machine_id=DISPOSABLE_MACHINE_ID,
    )

    defn = load_test_definition(
        {
            "id": "lifecycle.disposable.minimal",
            "description": (
                "disposable WinUAE Echo observation-mechanism demonstration "
                "(not long-running application lifecycle proof)"
            ),
            "environment": "workbench",
            "required_capabilities": [
                "lifecycle.application",
                "obs.amiga_dos_command",
                "sim.baseline",
                "sim.cleanup",
                "sim.filesystem",
            ],
            "safety": {"write_scope": "ram_volatile"},
            "resources": {"min_free_bytes": 100, "max_scratch_bytes": 65536},
            "prepare": [{"op": "mkdir", "path": DISPOSABLE_LIFECYCLE_SESSION_PATH}],
            "execute": [{"op": "observe_application_lifecycle"}],
            "assertions": [
                {"kind": "output_equals", "value": "ATEST_ORACLE_OK"},
            ],
            "evidence": [
                {"kind": "stdout"},
                {"kind": "application_lifecycle"},
                {"kind": "baseline"},
            ],
            "cleanup": [{"op": "rmdir", "path": DISPOSABLE_LIFECYCLE_SESSION_PATH}],
            "cleanup_verify": [
                {"kind": "path_absent", "path": DISPOSABLE_LIFECYCLE_SESSION_PATH},
            ],
        }
    )
    auth = seal_lifecycle_objective_authorisation(
        objective_id="objective.lifecycle.disposable",
        target_id=DISPOSABLE_MACHINE_ID,
        session_id="session.lifecycle.disposable",
        test_id=defn.id,
        permitted_prepare=[
            {"op": op.op, "args": dict(op.args)} for op in defn.prepare
        ],
        permitted_execute=[
            {"op": op.op, "args": dict(op.args)} for op in defn.execute
        ],
        permitted_cleanup=[
            {"op": op.op, "args": dict(op.args)} for op in defn.cleanup
        ],
        fictional=False,
        # Do not conceal unexplained free_bytes variation.
        max_reclaim_tolerance_bytes=64,
    )

    store = DispositionStore(DISPOSITION_ROOT)
    runner = LifecycleRunner(
        store, adapter, target_id=DISPOSABLE_MACHINE_ID, machine_id=DISPOSABLE_MACHINE_ID
    )
    result = runner.run(defn, lifecycle_authorisation=auth)
    report["run_id"] = result.run_id
    report["functional"] = result.functional.value
    report["infrastructure"] = result.infrastructure.value
    report["cleanup"] = result.cleanup.value
    report["tainted"] = result.tainted
    report["taint_reason"] = result.taint_reason
    report["messages"] = list(result.messages)
    report["disposition"] = store.load_target(DISPOSABLE_MACHINE_ID).disposition.value
    report["reclaim_delta_bytes"] = getattr(adapter, "last_reclaim_delta_bytes", None)

    durable_dir = artefact_root / result.run_id
    report["durable_artefact_dir"] = str(durable_dir)
    post_exit: dict = {}
    try:
        reloaded = DurableRetainedArtefactStore.load(durable_dir)
        verified = []
        for aid, record in reloaded._records.items():
            issues = reloaded.verify(
                artefact_id=aid,
                expected_digest=record.content_digest,
                domain=record.domain,
            )
            verified.append(
                {
                    "artefact_id": aid,
                    "domain": record.domain,
                    "digest": record.content_digest,
                    "issues": issues,
                }
            )
        post_exit = {
            "status": "ok" if all(not v["issues"] for v in verified) else "failed",
            "artefact_count": len(verified),
            "artefacts": verified,
        }
    except Exception as exc:  # noqa: BLE001
        post_exit = {"status": "failed", "error": str(exc)}
    report["post_runner_artefact_retrieval"] = post_exit

    success = (
        result.functional == FunctionalVerdict.PASS
        and result.infrastructure == InfrastructureOutcome.COMPLETED
        and result.cleanup == CleanupDisposition.CLEAN
        and not result.tainted
        and store.load_target(DISPOSABLE_MACHINE_ID).disposition
        == TargetDisposition.CLEAN
        and post_exit.get("status") == "ok"
        and int(post_exit.get("artefact_count") or 0) >= 4
    )
    # Mechanism demonstration may still fail reclaim honestly — record status.
    report["status"] = "PASS" if success else "FAIL_OR_PROVISIONAL"
    report["accepted_lifecycle_pass"] = False
    report["winuae_shutdown"] = _stop_owned_winuae(
        int(session_pid) if session_pid else _read_session_pid()
    )
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
