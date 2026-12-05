#!/usr/bin/env python3
"""Demonstrate portable defs against real-target adapter profiles via CLI.

Uses the standard ``atest`` CLI and separate target-config JSON. Preserves
physical safety (confined Echo Shell-route only; no unrestricted EXEC).

Targets exercised when capabilities permit:

* ``simulated`` — host fixture
* ``disposable_amigaos_observation`` — verified AmigaOS-shaped FakeAmiga observation
* ``confined_echo_shell`` — physical ApolloOS Echo (requires AmiGent session env)

Does not modify the 138-case ApolloOS catalogue.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / ".atestframework" / "host-state" / "portable-real-targets"
PORTABLE_OBSERVE = ROOT / "examples" / "tests" / "portable_observe_ram.json"
ECHO_FORMAL = ROOT / "examples" / "tests" / "amiga_dos_echo_oracle_formal.json"
APP_SUITE = ROOT / "examples" / "suites" / "app_oriented" / "suite.manifest.json"


def _atest() -> list[str]:
    return [sys.executable, "-m", "atestframework.cli"]


def _run(cmd: list[str], *, cwd: Path, env: dict[str, str] | None = None) -> dict:
    print("+", " ".join(cmd), flush=True)
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=env or os.environ.copy(),
        capture_output=True,
        text=True,
    )
    print(proc.stderr, end="", flush=True)
    if proc.stdout.strip():
        # Keep stdout for parsing; echo a short trailer.
        print(proc.stdout[-800:] if len(proc.stdout) > 800 else proc.stdout, flush=True)
    return {
        "cmd": cmd,
        "returncode": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
    }


def _write_target(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    report: dict = {"steps": [], "adr_0012": True, "general_exec": False}

    # 1) Application-oriented suite on simulated.
    app = _run(
        [
            *_atest(),
            "suite",
            str(APP_SUITE),
            "--adapter",
            "simulated",
            "--state-dir",
            str(OUT / "app-suite"),
        ],
        cwd=ROOT,
    )
    report["steps"].append({"name": "app_oriented_suite", **{k: app[k] for k in ("returncode", "stderr")}})
    if app["returncode"] != 0:
        report["outcome"] = "APP_SUITE_FAIL"
        (OUT / "REPORT.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print("PORTABLE_REAL_TARGETS_FAIL", flush=True)
        return 1

    # 2) Same portable observe def on simulated + disposable AmigaOS observation.
    for adapter in ("simulated", "disposable_amigaos_observation"):
        cfg = OUT / f"target-{adapter}.json"
        _write_target(
            cfg,
            {
                "adapter": adapter,
                "target_id": f"portable-{adapter}",
            },
        )
        step = _run(
            [
                *_atest(),
                "run",
                str(PORTABLE_OBSERVE),
                "--target-config",
                str(cfg),
                "--state-dir",
                str(OUT / f"observe-{adapter}"),
            ],
            cwd=ROOT,
        )
        report["steps"].append(
            {
                "name": f"portable_observe:{adapter}",
                "returncode": step["returncode"],
                "stderr": step["stderr"][-400:],
            }
        )
        if step["returncode"] != 0:
            report["outcome"] = f"OBSERVE_FAIL:{adapter}"
            (OUT / "REPORT.json").write_text(
                json.dumps(report, indent=2) + "\n", encoding="utf-8"
            )
            print("PORTABLE_REAL_TARGETS_FAIL", flush=True)
            return 1

    # 3) Same formal Echo JSON on simulated (workbench environment via target-config).
    echo_sim_cfg = OUT / "target-echo-simulated.json"
    _write_target(
        echo_sim_cfg,
        {
            "adapter": "simulated",
            "target_id": "sim-echo",
            "adapter_options": {"environment": "workbench"},
        },
    )
    echo_sim = _run(
        [
            *_atest(),
            "run",
            str(ECHO_FORMAL),
            "--target-config",
            str(echo_sim_cfg),
            "--state-dir",
            str(OUT / "echo-simulated"),
        ],
        cwd=ROOT,
    )
    report["steps"].append(
        {"name": "echo_simulated", "returncode": echo_sim["returncode"]}
    )
    if echo_sim["returncode"] != 0:
        report["outcome"] = "ECHO_SIM_FAIL"
        (OUT / "REPORT.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print("PORTABLE_REAL_TARGETS_FAIL", flush=True)
        return 1

    # 4) Physical ApolloOS confined Echo (same formal Echo JSON; no EXEC).
    physical = _try_physical_echo(report)
    report["physical_apolloos_echo"] = physical
    if physical.get("attempted") and not physical.get("passed"):
        report["outcome"] = "PHYSICAL_ECHO_FAIL"
        (OUT / "REPORT.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print("PORTABLE_REAL_TARGETS_FAIL", flush=True)
        return 1

    # 5) Disposable live Echo when env provides disposable MCP materials.
    disposable_live = _try_disposable_echo(report)
    report["disposable_amigaos_echo"] = disposable_live

    report["outcome"] = "PASS"
    report["demonstrated"] = [
        "app_oriented_suite:simulated",
        "portable_observe:simulated",
        "portable_observe:disposable_amigaos_observation",
        "echo:simulated",
    ]
    if physical.get("passed"):
        report["demonstrated"].append("echo:physical_apolloos_confined_shell")
    if disposable_live.get("passed"):
        report["demonstrated"].append("echo:disposable_amigaos_confined_shell")
    (OUT / "REPORT.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("PORTABLE_REAL_TARGETS_PASS", flush=True)
    print(f"report={OUT / 'REPORT.json'}", flush=True)
    return 0


def _try_physical_echo(report: dict) -> dict:
    """Run the same formal Echo JSON against physical ApolloOS if configured."""
    # On Windows, physical AmiGent session materials live under WSL.
    if os.name == "nt" and not os.environ.get("ATEST_PHYSICAL_KEY"):
        import time

        cmd = [
            "wsl.exe",
            "-e",
            "bash",
            "-lc",
            "cd /mnt/d/Development/per/ATestFramework && "
            "export XDG_CONFIG_HOME=/home/ami/.config/atestframework-physical-session && "
            "python3 tools/_run_physical_echo_cli_demo.py",
        ]
        last: dict = {}
        for attempt in range(1, 3):
            print("+", " ".join(cmd), f"(attempt {attempt})", flush=True)
            proc = subprocess.run(cmd, capture_output=True, text=True)
            print(proc.stdout, end="", flush=True)
            print(proc.stderr, end="", flush=True)
            last = {
                "attempted": True,
                "via": "wsl",
                "attempt": attempt,
                "returncode": proc.returncode,
                "passed": proc.returncode == 0 and "PHYSICAL_ECHO_PASS" in proc.stdout,
                "stdout_tail": proc.stdout[-500:],
            }
            report["steps"].append(
                {
                    "name": f"echo_physical_apolloos_wsl_{attempt}",
                    "returncode": proc.returncode,
                    "stdout_tail": proc.stdout[-500:],
                }
            )
            if last["passed"]:
                return last
            time.sleep(3)
        return last

    key_path = os.environ.get("ATEST_PHYSICAL_KEY")
    amigent_src = os.environ.get("ATEST_PHYSICAL_AMIGENT_SRC")
    host = os.environ.get("ATEST_PHYSICAL_HOST", "10.20.20.199")
    port = os.environ.get("ATEST_PHYSICAL_PORT", "6801")
    roster = os.environ.get("ATEST_PHYSICAL_ROSTER")
    xdg = os.environ.get("ATEST_PHYSICAL_XDG_CONFIG_HOME")
    if not key_path or not amigent_src or not roster:
        # WSL defaults used by prior ADR-0012 Echo close-out.
        wsl_key = Path("/home/ami/.config/atestframework-physical-session/amigent/key")
        wsl_ami = Path("/tmp/amigent-areac-c-req3/src")
        wsl_xdg = Path("/home/ami/.config/atestframework-physical-session")
        if sys.platform.startswith("linux") and wsl_key.is_file() and wsl_ami.is_dir():
            key_path = str(wsl_key)
            amigent_src = str(wsl_ami)
            roster = os.environ.get(
                "ATEST_PHYSICAL_ROSTER",
                "amiga-38581fb312185f6b85f1ab249458af36",
            )
            if xdg is None and wsl_xdg.is_dir():
                xdg = str(wsl_xdg)
        else:
            return {
                "attempted": False,
                "reason": "physical Echo materials not configured "
                "(set ATEST_PHYSICAL_KEY/AMIGENT_SRC/ROSTER); "
                "on WSL run tools/_run_physical_echo_cli_demo.py",
            }

    key = Path(key_path).read_text(encoding="utf-8").strip()
    cfg = OUT / "target-physical-apolloos-echo.json"
    _write_target(
        cfg,
        {
            "adapter": "confined_echo_shell",
            "target_id": "apollo-v4-sa-phys-1",
            "adapter_options": {
                "host": host,
                "port": int(port),
                "roster": roster,
                "key": key,
                "amigent_src": amigent_src,
                "environment": "workbench",
                "objective_authorised": True,
            },
        },
    )
    env = os.environ.copy()
    env["AMIGENT_TESTING"] = "1"
    env["AMIGENT_REQUIRE_TLS"] = "1"
    env["AMIGENT_TLS"] = "on"
    env.pop("AMIGENT_READ_ONLY", None)
    env["AMIGENT_HOST"] = roster
    env["AMIGENT_KEY"] = key
    if xdg:
        env["XDG_CONFIG_HOME"] = xdg
    step = _run(
        [
            *_atest(),
            "run",
            str(ECHO_FORMAL),
            "--target-config",
            str(cfg),
            "--state-dir",
            str(OUT / "echo-physical-apolloos"),
        ],
        cwd=ROOT,
        env=env,
    )
    report["steps"].append(
        {
            "name": "echo_physical_apolloos",
            "returncode": step["returncode"],
            "stderr": step["stderr"][-500:],
        }
    )
    return {
        "attempted": True,
        "returncode": step["returncode"],
        "passed": step["returncode"] == 0,
    }


def _try_disposable_echo(report: dict) -> dict:
    key_path = os.environ.get("ATEST_DISPOSABLE_KEY")
    amigent_src = os.environ.get("ATEST_DISPOSABLE_AMIGENT_SRC")
    host = os.environ.get("ATEST_DISPOSABLE_HOST", "127.0.0.1")
    port = os.environ.get("ATEST_DISPOSABLE_PORT", "16801")
    roster = os.environ.get("ATEST_DISPOSABLE_ROSTER")
    if not key_path or not amigent_src or not roster:
        return {
            "attempted": False,
            "reason": "disposable Echo materials not configured / WinUAE MCP not up",
            "observation_adapter_demonstrated": True,
        }
    key = Path(key_path).read_text(encoding="utf-8").strip()
    cfg = OUT / "target-disposable-amigaos-echo.json"
    _write_target(
        cfg,
        {
            "adapter": "confined_echo_shell",
            "target_id": "disposable-amigaos-echo",
            "adapter_options": {
                "host": host,
                "port": int(port),
                "roster": roster,
                "key": key,
                "amigent_src": amigent_src,
                "environment": "workbench",
                "objective_authorised": True,
            },
        },
    )
    env = os.environ.copy()
    env["AMIGENT_TESTING"] = "1"
    env["AMIGENT_HOST"] = roster
    env["AMIGENT_KEY"] = key
    step = _run(
        [
            *_atest(),
            "run",
            str(ECHO_FORMAL),
            "--target-config",
            str(cfg),
            "--state-dir",
            str(OUT / "echo-disposable-amigaos"),
        ],
        cwd=ROOT,
        env=env,
    )
    report["steps"].append(
        {
            "name": "echo_disposable_amigaos",
            "returncode": step["returncode"],
            "stderr": step["stderr"][-500:],
        }
    )
    return {
        "attempted": True,
        "returncode": step["returncode"],
        "passed": step["returncode"] == 0,
    }


if __name__ == "__main__":
    raise SystemExit(main())
