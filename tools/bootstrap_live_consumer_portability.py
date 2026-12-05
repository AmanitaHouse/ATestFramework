#!/usr/bin/env python3
"""Independent consumer live portability demonstration.

Creates/updates a sibling consumer project, installs atestframework from this
repo (no PYTHONPATH=src), restores disposable WinUAE, and runs the standard
``atest`` CLI against simulated / live disposable AmigaOS / physical ApolloOS
using separate target-config JSON with credential *references* (key_path).

No demonstration-specific runner bypasses for test execution. No automatic
retries after uncertain physical outcomes. No unrestricted EXEC.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONSUMER = Path(os.environ.get("ATEST_CONSUMER_DIR", str(ROOT.parent / "atest-consumer-demo")))
PHYS_EN = ROOT / ".atestframework" / "host-state" / "physical-enablement"
WINUAE_SCRIPT = PHYS_EN / "_relaunch_winuae_shellroute.ps1"
DISPOSABLE_KEY = (
    PHYS_EN
    / "disposable-r92-a4000"
    / "evidence"
    / "shell-route-rehearsal"
    / "disposable-shell-route.key"
)
HARNESS = PHYS_EN / "disposable-r92-a4000" / "DH1" / "Harness"
REPORT_NAME = "LIVE_CONSUMER_PORTABILITY_REPORT.json"


def _run(cmd: list[str], *, cwd: Path, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    print("+", " ".join(cmd), flush=True)
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        env=env or os.environ.copy(),
        text=True,
        capture_output=True,
    )


def _wait_port(host: str, port: int, timeout: float = 120.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((host, port), timeout=2.0):
                return True
        except OSError:
            time.sleep(2.0)
    return False


def _quit_winuae() -> dict:
    """Ask disposable UAE to exit; force-stop if still running (saves host CPU)."""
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
    # Force-stop leftover WinUAE processes on Windows (CPU hog if left running).
    stop = _run(
        [
            "powershell.exe",
            "-NoProfile",
            "-Command",
            "$p = Get-Process winuae -ErrorAction SilentlyContinue; "
            "if ($p) { $p | Stop-Process -Force; Start-Sleep -Seconds 2 }; "
            "$p2 = Get-Process winuae -ErrorAction SilentlyContinue; "
            "if ($p2) { $p2 | Stop-Process -Force; Start-Sleep -Seconds 1 }; "
            "if (Get-Process winuae -ErrorAction SilentlyContinue) { 'STILL_RUNNING' } "
            "else { 'STOPPED' }",
        ],
        cwd=ROOT,
    )
    return {
        "status": "stopped" if "STOPPED" in (stop.stdout or "") else "force_attempted",
        "stdout": (stop.stdout or "").strip(),
    }


def _restore_winuae() -> dict:
    ready = HARNESS / "daemon-ready.txt"
    quitf = HARNESS / "quit.txt"
    ready.unlink(missing_ok=True)
    quitf.unlink(missing_ok=True)
    if not WINUAE_SCRIPT.is_file():
        return {"status": "failed", "reason": "missing relaunch script"}
    ps = _run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(WINUAE_SCRIPT),
        ],
        cwd=ROOT,
    )
    if ps.returncode != 0:
        return {
            "status": "failed",
            "reason": "winuae relaunch failed",
            "stdout": ps.stdout[-400:],
            "stderr": ps.stderr[-400:],
        }
    # Wait for daemon-ready marker then TCP.
    deadline = time.monotonic() + 120.0
    while time.monotonic() < deadline and not ready.is_file():
        time.sleep(2.0)
    if not ready.is_file():
        return {"status": "failed", "reason": "daemon-ready.txt not created"}
    if not _wait_port("127.0.0.1", 16801, timeout=60.0):
        return {"status": "failed", "reason": "port 16801 not accepting"}
    return {"status": "live", "ready": True, "port": 16801}


def _write_consumer(dest: Path, demo_app: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "tests").mkdir(exist_ok=True)
    (dest / "targets").mkdir(exist_ok=True)
    (dest / "native").mkdir(exist_ok=True)
    # Portable defs (same JSON for multi-target).
    for name in (
        "portable_observe_ram.json",
        "amiga_dos_echo_oracle_formal.json",
        "confined_shell_app.json",
    ):
        src = ROOT / "examples" / "tests" / name
        shutil.copy2(src, dest / "tests" / name)
    if demo_app.is_file():
        shutil.copy2(demo_app, dest / "native" / "demo_app")
    # Target configs — credential references only (no inline keys).
    amigent_src = os.environ.get(
        "ATEST_AMIGENT_SRC", "/tmp/amigent-areac-c-req3/src"
    )
    phys_key = os.environ.get(
        "ATEST_PHYSICAL_KEY_PATH",
        "/home/ami/.config/atestframework-physical-session/amigent/key",
    )
    phys_roster = os.environ.get(
        "ATEST_PHYSICAL_ROSTER", "amiga-38581fb312185f6b85f1ab249458af36"
    )
    phys_host = os.environ.get("ATEST_PHYSICAL_HOST", "10.20.20.199")
    targets = {
        "simulated_echo.json": {
            "adapter": "simulated",
            "target_id": "sim-echo",
            "adapter_options": {"environment": "workbench"},
            "state_dir": ".atestframework/host-state/simulated-echo",
        },
        "simulated_app.json": {
            "adapter": "simulated",
            "target_id": "sim-app",
            "adapter_options": {"environment": "workbench"},
            "state_dir": ".atestframework/host-state/simulated-app",
        },
        "disposable_echo.json": {
            "adapter": "confined_echo_shell",
            "target_id": "disposable-amigaos-echo",
            "machine_id": "disposable-amigaos-a4000",
            "state_dir": ".atestframework/host-state/disposable-amigaos",
            "adapter_options": {
                "host": "127.0.0.1",
                "port": 16801,
                "roster": "127.0.0.1",
                "key_path": str(DISPOSABLE_KEY),
                "amigent_src": amigent_src,
                "environment": "workbench",
                "objective_authorised": True,
                "require_tls": False,
            },
        },
        "disposable_app.json": {
            "adapter": "confined_echo_shell",
            "target_id": "disposable-amigaos-app",
            "machine_id": "disposable-amigaos-a4000",
            "state_dir": ".atestframework/host-state/disposable-amigaos",
            "adapter_options": {
                "host": "127.0.0.1",
                "port": 16801,
                "roster": "127.0.0.1",
                "key_path": str(DISPOSABLE_KEY),
                "amigent_src": amigent_src,
                "environment": "workbench",
                "objective_authorised": True,
                "require_tls": False,
                "app_binary_path": str(dest / "native" / "demo_app"),
                "workload_id": "consumer.demo_app",
                "expected_binary_sha256": hashlib.sha256(
                    (dest / "native" / "demo_app").read_bytes()
                ).hexdigest()
                if (dest / "native" / "demo_app").is_file()
                else "",
                "max_binary_bytes": 65536,
            },
        },
        "physical_echo.json": {
            "adapter": "confined_echo_shell",
            "target_id": "apollo-v4-sa-phys-1",
            "machine_id": "apollo-v4-sa-phys-1",
            "state_dir": ".atestframework/host-state/apollo-v4-sa-phys-1",
            "adapter_options": {
                "host": phys_host,
                "port": 6801,
                "roster": phys_roster,
                "key_path": phys_key,
                "amigent_src": amigent_src,
                "environment": "workbench",
                "objective_authorised": True,
                "require_tls": True,
            },
        },
    }
    for name, payload in targets.items():
        (dest / "targets" / name).write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8"
        )
    (dest / "README.md").write_text(
        "# atest-consumer-demo — live portability consumer\n\n"
        "Installed-package consumer. Target configs reference key_path only.\n",
        encoding="utf-8",
    )


def _classify(rc: int, *, live: bool) -> str:
    if rc == 0:
        return "live" if live else "simulated"
    return "failed"


def main() -> int:
    report: dict = {
        "adr_0012": True,
        "general_exec": False,
        "consumer_dir": str(CONSUMER),
        "executions": [],
        "inline_keys": False,
    }
    started = {"winuae": False}
    try:
        return _main_impl(report, started)
    finally:
        # Always stop disposable UAE if it is (or was) running — saves host CPU.
        if started["winuae"] or _wait_port("127.0.0.1", 16801, timeout=1.0):
            report["winuae_shutdown"] = _quit_winuae()
            _write_report(report)
            print("winuae_shutdown", report["winuae_shutdown"], flush=True)


def _main_impl(report: dict, started: dict) -> int:
    # Build native micro-app (68020 for disposable AmigaOS).
    demo_out = ROOT / "native" / "demo-app" / "out" / "demo_app"
    build = _run(
        ["wsl.exe", "-e", "bash", "-lc",
         "cd /mnt/d/Development/per/ATestFramework/native/demo-app && make compile"],
        cwd=ROOT,
    )
    report["demo_app_build"] = {
        "returncode": build.returncode,
        "stderr_tail": (build.stderr or build.stdout)[-500:],
        "binary": str(demo_out),
        "exists": demo_out.is_file(),
    }

    _write_consumer(CONSUMER, demo_out)

    # venv + installed package (no source-tree PYTHONPATH).
    # WSL venv so AmiGent/physical and disposable reachability share one CLI.
    _run(
        [
            "wsl.exe",
            "-e",
            "bash",
            "-lc",
            "cd /mnt/d/Development/per/atest-consumer-demo && "
            "test -d .venv-live || python3 -m venv .venv-live",
        ],
        cwd=ROOT,
    )
    # WSL pip needs a Linux path, not file:///D:/...
    wsl_root = "/mnt/d/Development/per/ATestFramework"
    install = _run(
        [
            "wsl.exe",
            "-e",
            "bash",
            "-lc",
            "cd /mnt/d/Development/per/atest-consumer-demo && "
            ".venv-live/bin/python -m pip install -U pip && "
            f".venv-live/bin/python -m pip install 'atestframework @ file://{wsl_root}' && "
            ".venv-live/bin/python -m pip install pillow",
        ],
        cwd=ROOT,
    )
    report["install"] = {"returncode": install.returncode}
    if install.returncode != 0:
        report["outcome"] = "INSTALL_FAIL"
        report["install"]["stderr"] = install.stderr[-800:]
        _write_report(report)
        return 1

    # Prove import is not from framework src/.
    prove = _run(
        [
            "wsl.exe",
            "-e",
            "bash",
            "-lc",
            "cd /mnt/d/Development/per/atest-consumer-demo && "
            ".venv-live/bin/python -c \"import atestframework,pathlib; p=pathlib.Path(atestframework.__file__).resolve(); "
            "print(p); assert '/ATestFramework/src' not in p.as_posix()\"",
        ],
        cwd=ROOT,
    )
    report["installed_import_ok"] = prove.returncode == 0
    if prove.returncode != 0:
        report["outcome"] = "IMPORT_PATH_FAIL"
        _write_report(report)
        return 1

    atest = "/mnt/d/Development/per/atest-consumer-demo/.venv-live/bin/atest"
    consumer_wsl = "/mnt/d/Development/per/atest-consumer-demo"
    # Preserve prior evidence and persistent target disposition across invocations.

    def atest_run(test_rel: str, target_rel: str, *, xdg: str | None = None) -> subprocess.CompletedProcess:
        env_prefix = "export PYTHONPATH=; unset PYTHONPATH; "
        if xdg:
            env_prefix += f"export XDG_CONFIG_HOME={xdg}; "
        env_prefix += "export AMIGENT_TESTING=1; "
        cmd = (
            f"cd {consumer_wsl} && {env_prefix}"
            f"{atest} run {test_rel} --target-config {target_rel}"
        )
        return _run(["wsl.exe", "-e", "bash", "-lc", cmd], cwd=ROOT)

    # 1) Simulated Echo + app (always).
    for label, test, target, live in (
        ("echo_simulated", "tests/amiga_dos_echo_oracle_formal.json", "targets/simulated_echo.json", False),
        ("app_simulated", "tests/confined_shell_app.json", "targets/simulated_app.json", False),
    ):
        proc = atest_run(test, target)
        status = _classify(proc.returncode, live=live)
        report["executions"].append(
            {
                "id": label,
                "status": status,
                "returncode": proc.returncode,
                "stderr_tail": proc.stderr[-300:],
            }
        )
        if proc.returncode != 0:
            report["outcome"] = f"{label.upper()}_FAIL"
            _write_report(report)
            return 1

    # 2) Physical ApolloOS Echo first (before disposable UAE load); single attempt.
    xdg = "/home/ami/.config/atestframework-physical-session"
    phys_path = CONSUMER / "targets" / "physical_echo.json"
    phys = json.loads(phys_path.read_text(encoding="utf-8"))
    phys["adapter_options"]["key_path"] = f"{xdg}/amigent/key"
    phys["adapter_options"]["amigent_src"] = "/tmp/amigent-areac-c-req3/src"
    phys_path.write_text(json.dumps(phys, indent=2) + "\n", encoding="utf-8")

    proc = atest_run(
        "tests/amiga_dos_echo_oracle_formal.json",
        "targets/physical_echo.json",
        xdg=xdg,
    )
    status = _classify(proc.returncode, live=True)
    report["executions"].append(
        {
            "id": "echo_physical_apolloos_live",
            "status": status,
            "returncode": proc.returncode,
            "stderr_tail": proc.stderr[-400:],
            "stdout_tail": proc.stdout[-400:],
        }
    )

    # 3) Restore disposable WinUAE (autonomous), run live defs, then quit UAE.
    winuae = _restore_winuae()
    report["disposable_winuae"] = winuae
    if winuae.get("status") == "live":
        started["winuae"] = True

    if winuae.get("status") == "live":
        win_host_probe = _run(
            [
                "wsl.exe",
                "-e",
                "bash",
                "-lc",
                "python3 - <<'PY'\n"
                "import socket\n"
                "candidates=['127.0.0.1']\n"
                "try:\n"
                "  import subprocess\n"
                "  ns=subprocess.check_output("
                "['bash','-lc',\"grep -m1 nameserver /etc/resolv.conf | awk '{print \\$2}'\"],"
                " text=True).strip()\n"
                "  if ns: candidates.append(ns)\n"
                "except Exception:\n"
                "  pass\n"
                "chosen=None\n"
                "for h in candidates:\n"
                "  try:\n"
                "    s=socket.create_connection((h,16801),2); s.close(); chosen=h; break\n"
                "  except OSError:\n"
                "    continue\n"
                "print(chosen or '')\n"
                "PY",
            ],
            cwd=ROOT,
        ).stdout.strip()
        win_host = win_host_probe or "127.0.0.1"
        report["disposable_winuae"]["wsl_host"] = win_host
        report["disposable_winuae"]["wsl_port_open"] = bool(win_host_probe)

        for name in ("disposable_echo.json", "disposable_app.json"):
            path = CONSUMER / "targets" / name
            raw = json.loads(path.read_text(encoding="utf-8"))
            raw["adapter_options"]["host"] = win_host
            raw["adapter_options"]["roster"] = win_host
            raw["adapter_options"]["key_path"] = (
                "/mnt/d/Development/per/ATestFramework/.atestframework/host-state/"
                "physical-enablement/disposable-r92-a4000/evidence/shell-route-rehearsal/"
                "disposable-shell-route.key"
            )
            if "app_binary_path" in raw["adapter_options"]:
                app_path = CONSUMER / "native" / "demo_app"
                raw["adapter_options"]["app_binary_path"] = (
                    "/mnt/d/Development/per/atest-consumer-demo/native/demo_app"
                )
                raw["adapter_options"]["workload_id"] = "consumer.demo_app"
                raw["adapter_options"]["max_binary_bytes"] = 65536
                if app_path.is_file():
                    raw["adapter_options"]["expected_binary_sha256"] = (
                        hashlib.sha256(app_path.read_bytes()).hexdigest()
                    )
            path.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")

        for label, test, target in (
            ("echo_disposable_live", "tests/amiga_dos_echo_oracle_formal.json", "targets/disposable_echo.json"),
            ("app_disposable_live", "tests/confined_shell_app.json", "targets/disposable_app.json"),
        ):
            if label.startswith("app_") and not demo_out.is_file():
                report["executions"].append(
                    {
                        "id": label,
                        "status": "failed",
                        "reason": "demo_app binary missing (mandatory live)",
                    }
                )
                continue
            if not win_host_probe:
                report["executions"].append(
                    {
                        "id": label,
                        "status": "failed",
                        "reason": "disposable MCP port not reachable from WSL",
                    }
                )
                continue
            proc = atest_run(test, target)
            # Single attempt — do not retry uncertain/failed outcomes.
            status = _classify(proc.returncode, live=True)
            report["executions"].append(
                {
                    "id": label,
                    "status": status,
                    "returncode": proc.returncode,
                    "stderr_tail": proc.stderr[-400:],
                    "stdout_tail": proc.stdout[-400:],
                }
            )
    else:
        report["executions"].append(
            {
                "id": "echo_disposable_live",
                "status": "failed",
                "reason": winuae.get("reason", "winuae not live (mandatory)"),
            }
        )
        report["executions"].append(
            {
                "id": "app_disposable_live",
                "status": "failed",
                "reason": winuae.get("reason", "winuae not live (mandatory)"),
            }
        )

    # Summarise — all mandatory live executions must be live (no skip).
    statuses = {e["id"]: e["status"] for e in report["executions"]}
    report["status_summary"] = statuses
    mandatory = {
        "echo_simulated": "simulated",
        "app_simulated": "simulated",
        "echo_physical_apolloos_live": "live",
        "echo_disposable_live": "live",
        "app_disposable_live": "live",
    }
    report["mandatory"] = mandatory
    if all(statuses.get(k) == v for k, v in mandatory.items()):
        report["outcome"] = "PASS"
        _write_report(report)
        print("LIVE_CONSUMER_PORTABILITY_PASS", flush=True)
        return 0
    report["outcome"] = "FAIL"
    report["mandatory_failures"] = [
        k for k, v in mandatory.items() if statuses.get(k) != v
    ]
    _write_report(report)
    print("LIVE_CONSUMER_PORTABILITY_FAIL", flush=True)
    return 1


def _write_report(report: dict) -> None:
    out_dir = CONSUMER / ".atestframework" / "host-state"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / REPORT_NAME
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    # Also copy sanitised report into framework discovery fixtures area? Keep local only.
    framework_out = ROOT / ".atestframework" / "host-state" / "live-consumer-portability"
    framework_out.mkdir(parents=True, exist_ok=True)
    (framework_out / REPORT_NAME).write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(f"report={path}", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
