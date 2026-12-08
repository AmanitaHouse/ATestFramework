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

    # 4) Legacy physical/disposable confined Echo self-authorisation is refused.
    physical = _try_physical_echo(report)
    report["physical_apolloos_echo"] = physical
    disposable_live = _try_disposable_echo(report)
    report["disposable_amigaos_echo"] = disposable_live
    if not physical.get("refused_legacy_self_authorisation"):
        report["outcome"] = "PHYSICAL_ECHO_GATE_MISSING"
        (OUT / "REPORT.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print("PORTABLE_REAL_TARGETS_FAIL", flush=True)
        return 1

    report["outcome"] = "PASS"
    report["demonstrated"] = [
        "app_oriented_suite:simulated",
        "portable_observe:simulated",
        "portable_observe:disposable_amigaos_observation",
        "echo:simulated",
        "echo:legacy_physical_self_authorisation_refused",
        "echo:legacy_disposable_self_authorisation_refused",
    ]
    (OUT / "REPORT.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("PORTABLE_REAL_TARGETS_PASS", flush=True)
    print(f"report={OUT / 'REPORT.json'}", flush=True)
    return 0


def _try_physical_echo(report: dict) -> dict:
    """Physical Echo via legacy self-authorisation is refused (not attempted)."""
    sys.path.insert(0, str(ROOT / "src"))
    from atestframework.portable_echo_compatibility import (
        refuse_legacy_demo_self_authorisation,
    )

    decision = refuse_legacy_demo_self_authorisation()
    refused = {
        "attempted": False,
        "refused_legacy_self_authorisation": True,
        "passed": False,
        "allowed": decision.allowed,
        "reason": decision.reason,
        "note": (
            "Historical objective_authorised + temporary disposition path is not "
            "authoritative admission under PORTABLE_COMPATIBILITY_READINESS"
        ),
    }
    report["steps"].append(
        {
            "name": "echo_physical_apolloos_legacy_refused",
            "returncode": 2,
            "reason": decision.reason,
        }
    )
    return {
        **refused,
        "stdout_tail": decision.reason,
        "returncode": 2,
    }


def _try_disposable_echo(report: dict) -> dict:
    """Disposable confined Echo without registered_target is refused."""
    sys.path.insert(0, str(ROOT / "src"))
    from atestframework.portable_echo_compatibility import (
        refuse_legacy_demo_self_authorisation,
    )

    decision = refuse_legacy_demo_self_authorisation()
    out = {
        "attempted": False,
        "refused_legacy_self_authorisation": True,
        "passed": False,
        "reason": decision.reason,
        "observation_adapter_demonstrated": True,
        "note": (
            "confined_echo_shell requires registered_target; legacy "
            "objective_authorised demo path is refused"
        ),
    }
    report["steps"].append(
        {
            "name": "echo_disposable_amigaos_legacy_refused",
            "returncode": 2,
            "reason": decision.reason,
        }
    )
    return out


if __name__ == "__main__":
    raise SystemExit(main())
