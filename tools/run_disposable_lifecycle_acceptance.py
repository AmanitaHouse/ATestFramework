#!/usr/bin/env python3
"""Genuine disposable WinUAE lifecycle acceptance harness.

Restores disposable AmigaOS (shell-route UAE), runs a minimal
application-independent lifecycle workload, verifies durable artefacts remain
retrievable after runner exit, then shuts down WinUAE.

Bounds: no ApolloExplorer, no physical ApolloOS, no unrestricted EXEC.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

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


def _quit_winuae() -> dict:
    quitf = HARNESS / "quit.txt"
    try:
        quitf.write_text("1", encoding="ascii")
    except OSError as exc:
        return {"status": "quit_write_failed", "reason": str(exc)}
    deadline = time.monotonic() + 20.0
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", 16801), timeout=1.0):
                time.sleep(1.0)
                continue
        except OSError:
            break
    stop = _run(
        [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            "$p = Get-Process winuae -ErrorAction SilentlyContinue; "
            "if ($p) { $p | Stop-Process -Force; Start-Sleep -Seconds 2 }; "
            "if (Get-Process winuae -ErrorAction SilentlyContinue) { 'STILL_RUNNING' } "
            "else { 'STOPPED' }",
        ]
    )
    return {
        "status": "stopped" if "STOPPED" in (stop.stdout or "") else "force_attempted",
        "stdout": (stop.stdout or "").strip(),
    }


def _restore_winuae() -> dict:
    ready = HARNESS / "daemon-ready.txt"
    quitf = HARNESS / "quit.txt"
    for p in (ready, quitf):
        try:
            p.unlink()
        except OSError:
            pass
    if not WINUAE_SCRIPT.is_file():
        return {"status": "missing_script", "path": str(WINUAE_SCRIPT)}
    launched = _run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(WINUAE_SCRIPT),
        ]
    )
    if launched.returncode != 0:
        return {
            "status": "launch_failed",
            "returncode": launched.returncode,
            "stdout": launched.stdout,
            "stderr": launched.stderr,
        }
    deadline = time.monotonic() + 180.0
    while time.monotonic() < deadline:
        if ready.is_file() and _wait_port("127.0.0.1", 16801, timeout=2.0):
            return {"status": "ready", "ready_marker": str(ready)}
        time.sleep(2.0)
    return {"status": "timeout_waiting_ready"}


def main() -> int:
    from atestframework.disposition.store import DispositionStore, TargetDisposition
    from atestframework.adapt.amigent.disposable_lifecycle_adapter import (
        DISPOSABLE_LIFECYCLE_SESSION_PATH,
        DisposableLifecycleAdapter,
    )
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
    store_root = EVIDENCE_ROOT / "disposition"
    if store_root.exists():
        import shutil

        shutil.rmtree(store_root)
    store_root.mkdir(parents=True, exist_ok=True)

    report: dict = {
        "objective_id": "GENUINE_DISPOSABLE_LIFECYCLE_OBSERVATION",
        "target": "disposable_winuae_amigaos31",
        "amigent_src": str(AMIGENT_SRC),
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
    if restore.get("status") != "ready":
        report["status"] = "BLOCKED"
        report["reason"] = "disposable WinUAE not ready"
        REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 2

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
    )

    defn = load_test_definition(
        {
            "id": "lifecycle.disposable.minimal",
            "description": "minimal disposable WinUAE lifecycle observation",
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
        target_id="disposable-amigaos-a4000",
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
        # Echo Shell-route NewShell/staging jitter on disposable WinUAE.
        max_reclaim_tolerance_bytes=65536,
    )

    store = DispositionStore(store_root)
    runner = LifecycleRunner(store, adapter, target_id="disposable-amigaos-a4000")
    result = runner.run(defn, lifecycle_authorisation=auth)
    report["run_id"] = result.run_id
    report["functional"] = result.functional.value
    report["infrastructure"] = result.infrastructure.value
    report["cleanup"] = result.cleanup.value
    report["tainted"] = result.tainted
    report["taint_reason"] = result.taint_reason
    report["messages"] = list(result.messages)
    report["disposition"] = store.load_target(
        "disposable-amigaos-a4000"
    ).disposition.value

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
        and store.load_target("disposable-amigaos-a4000").disposition
        == TargetDisposition.CLEAN
        and post_exit.get("status") == "ok"
        and int(post_exit.get("artefact_count") or 0) >= 4
    )
    report["status"] = "PASS" if success else "FAIL"
    report["winuae_shutdown"] = _quit_winuae()
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
