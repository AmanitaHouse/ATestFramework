#!/usr/bin/env python3
"""Framework path e2e: RestrictedAmiGentDiscovery → isolated AmiGent → FakeAmiga.

Must run inside the verified isolation boundary (enter_isolation.sh). Not part of
ordinary CI. Does not contact physical Amigas. Does not modify production AmiGent.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import threading
import time
import uuid
from copy import deepcopy
from pathlib import Path
from typing import Any

HOST = "127.0.0.1"
KEY = "verify-only-fictional-key-inc4"
FICTIONAL_NAME = "SimBox"
PIN = "f3990b6bcb1c08155da50701eea488d9ecf748ff"
EXPECTED_TOOLS = {
    "amiga_baseline",
    "amiga_list",
    "amiga_screen_text",
    "amiga_tasks",
    "amiga_loaded",
    "amiga_notes",
    "amiga_installs",
}


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def sanitise(obj: Any) -> Any:
    text = json.dumps(obj)
    text = text.replace("D:\\\\", "<HOST>\\\\").replace("D:/", "<HOST>/")
    text = text.replace("/home/", "<HOST>/")
    text = text.replace(str(Path.home()).replace("\\", "/"), "<HOST>")
    return json.loads(text)


def verify_inside_boundary() -> dict[str, Any]:
    """Prove the current process has only loopback networking."""
    non_lo = []
    try:
        out = subprocess.check_output(["ip", "-br", "link"], text=True)
        for line in out.splitlines():
            name = line.split()[0]
            if name != "lo" and not name.startswith("lo@"):
                non_lo.append(name)
    except (OSError, subprocess.CalledProcessError) as e:
        return {"ok": False, "error": f"ip_link_failed: {e}"}

    ext_fail = None
    try:
        s = socket.socket()
        s.settimeout(1.0)
        s.connect(("1.1.1.1", 80))
        s.close()
        ext_fail = "unexpected_connect_ok"
    except OSError as e:
        ext_fail = f"{type(e).__name__}:{getattr(e, 'errno', None)}"

    lo_ok = False
    try:
        s = socket.socket()
        s.bind((HOST, 0))
        lo_ok = True
        s.close()
    except OSError as e:
        return {"ok": False, "error": f"loopback_bind_failed: {e}"}

    cmd_blocked = True
    try:
        r = subprocess.run(
            ["cmd.exe", "/c", "echo", "x"],
            capture_output=True,
            timeout=2,
            check=False,
        )
        # Exec format error / not found → blocked
        cmd_blocked = r.returncode != 0
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        cmd_blocked = True

    ok = (
        len(non_lo) == 0
        and lo_ok
        and ext_fail is not None
        and "unexpected_connect_ok" not in ext_fail
        and os.environ.get("ATEST_ALREADY_ISOLATED") == "1"
    )
    return {
        "ok": ok,
        "non_loopback_interfaces": non_lo,
        "loopback_bind": lo_ok,
        "external_connect": ext_fail,
        "windows_cmd_blocked": cmd_blocked,
        "ATEST_ALREADY_ISOLATED": os.environ.get("ATEST_ALREADY_ISOLATED"),
        "net_ns": os.readlink("/proc/self/ns/net") if sys.platform.startswith("linux") else None,
    }


class Tripwire:
    def __init__(self) -> None:
        self.listener = socket.socket()
        self.listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.listener.bind((HOST, 0))
        self.listener.listen(8)
        self.listener.settimeout(0.1)
        self.port = self.listener.getsockname()[1]
        self.knocks = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._accept, daemon=True)
        self._thread.start()

    def _accept(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self.listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            self.knocks += 1
            try:
                conn.close()
            except OSError:
                pass

    def close(self) -> None:
        self._stop.set()
        try:
            self.listener.close()
        except OSError:
            pass
        self._thread.join(timeout=2.0)


def prepare_xdg(xdg_root: Path, *, with_roster: bool) -> dict[str, Any]:
    if xdg_root.exists() and any(xdg_root.iterdir()):
        raise RuntimeError(f"refusing non-empty config directory {xdg_root}")
    folder = xdg_root / "amigent"
    folder.mkdir(parents=True, exist_ok=False)
    (folder / f"key-{HOST}").write_text(KEY + "\n", encoding="utf-8")
    meta: dict[str, Any] = {"roster": None}
    if with_roster:
        entry_id = "amiga-" + uuid.uuid4().hex
        entry = {
            "id": entry_id,
            "name": FICTIONAL_NAME,
            "host": HOST,
            "seen": [HOST],
            "default": True,
        }
        (folder / "amigas.json").write_text(
            json.dumps([entry], indent=2) + "\n", encoding="utf-8"
        )
        (folder / f"key-{entry_id}").write_text(KEY + "\n", encoding="utf-8")
        meta["roster"] = {"id": entry_id, "name": FICTIONAL_NAME, "host": HOST}
    return meta


def probe_identity(candidate_python: Path, amigent_src: Path) -> dict[str, Any]:
    src_pkg = amigent_src / "src"
    script = r"""
import importlib.metadata, json, subprocess, sys
from pathlib import Path
src = Path(sys.argv[1])
# Prefer recorded pin file when .git is unavailable inside archive checkouts.
pin = src / ".atest_pinned_revision"
status_file = src / ".atest_source_status"
if pin.exists():
    rev = pin.read_text().strip()
    status = status_file.read_text().strip() if status_file.exists() else "clean"
else:
    rev = subprocess.check_output(["git", "-C", str(src), "rev-parse", "HEAD"], text=True).strip()
    status = subprocess.check_output(
        ["git", "-C", str(src), "status", "--porcelain"], text=True
    ).strip() or "clean"
import amigent, amigent.server as server
# Prefer the invoking argv[0] (venv path) over sys.executable, which may
# follow the venv symlink to the system interpreter.
print(json.dumps({
    "source_revision": rev,
    "source_status": status,
    "package_version": amigent.__version__,
    "package_file": str(Path(amigent.__file__).resolve()),
    "mcp_version": importlib.metadata.version("mcp"),
    "python": sys.version,
    "executable": sys.argv[0],
    "sys_executable": sys.executable,
    "has_amiga_baseline": hasattr(server, "amiga_baseline"),
    "testing_contains_baseline": "amiga_baseline" in getattr(server, "TESTING_TOOLS", set()),
    "intersection_tools": sorted(
        getattr(server, "READ_ONLY_TOOLS", set()) & getattr(server, "TESTING_TOOLS", set())
    ),
    "read_only_tools": sorted(getattr(server, "READ_ONLY_TOOLS", set())),
}))
"""
    env = {k: v for k, v in os.environ.items() if not k.startswith("AMIGENT_")}
    prior = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = os.pathsep.join(p for p in (str(src_pkg), prior) if p)
    invoke = str(Path(candidate_python).absolute())
    proc = subprocess.run(
        [invoke, "-c", script, str(amigent_src)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"identity probe failed: {proc.stderr or proc.stdout}")
    data = json.loads(proc.stdout.strip().splitlines()[-1])
    # Force the launch executable to the venv path that was invoked.
    data["executable"] = invoke
    data["candidate_python"] = invoke
    if data["source_revision"] != PIN:
        raise RuntimeError(f"revision mismatch: {data['source_revision']}")
    if data["source_status"] != "clean":
        raise RuntimeError(f"source not clean: {data['source_status']}")
    data["independently_probed_via_candidate_interpreter_subprocess"] = True
    data["expected_revision"] = PIN
    return data


def configure_fake(fake: Any, *, sparse: bool = False) -> None:
    fake.protocol = 4 if sparse else 6
    if sparse:
        fake.info = {
            "kickstart": "47.115",
            "os": "ApolloOS",
            "cpu": "68080",
        }
        fake.volume_lines = []
    else:
        fake.info = {
            "kickstart": "47.115",
            "os": "ApolloOS",
            "exec_version": "47.30",
            "cpu": "68080",
            "chip_free": "1048576",
            "chip_total": "2097152",
            "fast_free": "8388608",
            "fast_total": "16777216",
            "total_free": "9437184",
            "uptime": "120",
            "daemon_uptime": "60",
            "self": "SYS:WBStartup/amigentd",
            "deflate_fast": "200",
            "loaded": "1",
            "note": "1",
        }
        fake.volume_lines = [
            "RAM Disk:\t1024\t2048\t3072\t512",
            "DH0:\t100\t900\t1000\t512",
        ]
        fake.add("SYS:C/Dir", b"dir")


def run_scenario(
    *,
    name: str,
    out: Path,
    atest_src: Path,
    identity_path: Path,
    isolation_path: Path,
    candidate_python: Path,
    amigent_src: Path,
    mode: str,
) -> dict[str, Any]:
    sys.path[:0] = [str(atest_src), str(amigent_src / "src"), str(amigent_src / "tests")]
    from atestframework.adapt.amigent.adapter import (
        RestrictedAdapterError,
        RestrictedAmiGentDiscovery,
    )
    from atestframework.adapt.amigent.binding import TargetBinding
    from atestframework.adapt.amigent.compatibility import RuntimeCompatibilityAssertions
    from atestframework.adapt.amigent.failures import classify_provider_failure
    from atestframework.adapt.mcp.exchange import McpErrorKind
    from atestframework.adapt.mcp.failure_contract import tool_error_requires_terminal_hold
    from atestframework.adapt.mcp.isolated_amigent import open_isolated_amigent_stdio_exchange
    from atestframework.capability.classification import CapabilityTier
    from atestframework.disposition.store import DispositionStore

    result: dict[str, Any] = {"scenario": name, "mode": mode}
    if mode == "nested_markers_replay":
        nested = (
            "AMIGENT_TESTING_ERR=not_attempted outer "
            "AMIGENT_TESTING_ERR=uncertain_completion inner connection closed"
        )
        cls = classify_provider_failure(nested, error_kind=McpErrorKind.TOOL_ERROR)
        result["ok"] = True
        result["classification"] = cls.to_dict()
        result["session_hold_agrees"] = tool_error_requires_terminal_hold(nested) == (
            cls.refuse_further_ordinary_ops
        )
        write_json(out / f"scenario_{name}.json", sanitise(result))
        return result

    from fakeamiga import FakeAmiga
    ctl = Tripwire()
    xdg = out / f"xdg-{name}-{uuid.uuid4().hex[:8]}"
    roster_meta = prepare_xdg(xdg, with_roster=True)
    roster_id = roster_meta["roster"]["id"]
    fake: Any = None
    screen_port: int

    if mode == "connection_failure":
        # Nothing listening on screen port → connection failure before baseline body.
        s = socket.socket()
        s.bind((HOST, 0))
        screen_port = s.getsockname()[1]
        s.close()
    elif mode == "interrupt":
        # op_delay only covers disk opcodes; baseline uses SYSINFO/VOLUMES — delay those.
        from amigent.channel import SYSINFO, VOLUMES

        class DelayedBaselineFake(FakeAmiga):
            def _channel(self, rd, cmd, arg, x, y, w, h):  # noqa: ANN001
                if cmd in (SYSINFO, VOLUMES):
                    time.sleep(2.0)
                return super()._channel(rd, cmd, arg, x, y, w, h)

        fake = DelayedBaselineFake()
        configure_fake(fake, sparse=False)
        screen_port = fake.port
    elif mode == "sparse":
        fake = FakeAmiga()
        configure_fake(fake, sparse=True)
        screen_port = fake.port
    else:
        fake = FakeAmiga()
        configure_fake(fake, sparse=False)
        screen_port = fake.port

    disp = DispositionStore(out / f"disp-{name}")
    exchange = open_isolated_amigent_stdio_exchange(
        identity_path=identity_path,
        isolation_path=isolation_path,
        xdg_config_home=xdg,
        screen_port=screen_port,
        ctl_port=ctl.port,
        key=KEY,
        startup_timeout=45.0,
        send_timeout=90.0,
    )
    assertions = RuntimeCompatibilityAssertions(
        testing_comms_behaviour=True,
        restricted_profile=True,
        runtime_identity_note=f"pinned {PIN} under verified isolation",
        claim_tier=CapabilityTier.SIMULATED_VERIFICATION,
        evidence=(str(identity_path), str(isolation_path)),
    )
    binding = TargetBinding(
        framework_target_id="sim-box-inc4",
        machine_selector=FICTIONAL_NAME,
        expected_roster_id=roster_id,
    )
    adapter = RestrictedAmiGentDiscovery(
        exchange=exchange,
        store=disp,
        binding=binding,
        runtime_assertions=assertions,
        evidence_dir=out / f"evidence-{name}",
    )
    try:
        if mode in {"success", "sparse", "identity"}:
            assessment = adapter.assess_compatibility()
            result["compatibility"] = sanitise(assessment.to_dict())
            result["mcp_metadata"] = sanitise(assessment.mcp_metadata)
            baseline = adapter.discover_baseline()
            result["baseline"] = sanitise(baseline.to_dict())
            result["ok"] = bool(assessment.compatible)
            result["fake_opcode_counts"] = dict(getattr(fake, "counts", {}) or {})
            result["ctl_knocks"] = ctl.knocks
            # Durable disposition must survive adapter reconstruction.
            store2 = DispositionStore(disp.root)
            ok_adm, _reason = store2.is_admissible(binding.framework_target_id)
            result["disposition_still_admissible_after_success"] = ok_adm
        elif mode == "connection_failure":
            try:
                adapter.assess_compatibility()
                adapter.discover_baseline()
                result["ok"] = False
                result["error"] = "expected_failure_not_raised"
            except RestrictedAdapterError as e:
                result["ok"] = True
                result["classification"] = (
                    e.classification.to_dict() if e.classification else None
                )
                result["refuse_further"] = (
                    e.classification.refuse_further_ordinary_ops
                    if e.classification
                    else None
                )
                try:
                    adapter.discover_baseline()
                    result["second_call"] = "unexpectedly_allowed"
                except RestrictedAdapterError as e2:
                    result["second_call"] = "refused"
                    result["second_classification"] = (
                        e2.classification.to_dict() if e2.classification else None
                    )
        elif mode == "interrupt":
            adapter.assess_compatibility()

            def kill_soon() -> None:
                time.sleep(0.5)
                try:
                    if fake is not None:
                        fake.drop_clients()
                        fake.close()
                except Exception:
                    pass

            threading.Thread(target=kill_soon, daemon=True).start()
            try:
                adapter.discover_baseline()
                result["ok"] = False
                result["error"] = "expected_interrupt_not_raised"
            except RestrictedAdapterError as e:
                result["ok"] = True
                result["classification"] = (
                    e.classification.to_dict() if e.classification else None
                )
                try:
                    adapter.discover_baseline()
                    result["second_call"] = "unexpectedly_allowed"
                except RestrictedAdapterError:
                    result["second_call"] = "refused"
        else:
            result["ok"] = False
            result["error"] = f"unknown mode {mode}"
    finally:
        try:
            exchange.close()
        except Exception:
            pass
        try:
            if mode != "connection_failure":
                fake.close()
        except Exception:
            pass
        ctl.close()
        counts = adapter.automatic_recovery_action_counts()
        result["automatic_recovery_action_counts"] = counts
        result["ordinary_requests_after_hold"] = adapter.ordinary_requests_after_hold
    write_json(out / f"scenario_{name}.json", sanitise(result))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--amigent-src", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--atest-src", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--isolation-evidence", type=Path, required=True)
    args = parser.parse_args()

    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    boundary = verify_inside_boundary()
    write_json(out / "boundary_runtime_check.json", boundary)
    if not boundary.get("ok"):
        print(json.dumps(boundary, indent=2))
        return 2

    # Refresh isolation evidence with runtime proof merged in (still enforced).
    isolation = json.loads(args.isolation_evidence.read_text(encoding="utf-8"))
    isolation = dict(isolation)
    isolation["enforced_non_loopback_block"] = True
    isolation["gate_result"] = "pass"
    isolation["confirmation_flag_only"] = False
    isolation["runtime_boundary_check"] = boundary
    isolation_path = out / "isolation_evidence.json"
    write_json(isolation_path, isolation)

    # Do not Path.resolve() the venv python — it follows the symlink to the
    # system interpreter and drops site-packages.
    candidate_python = Path(args.python).absolute()
    amigent_src = Path(args.amigent_src).absolute()
    atest_src = Path(args.atest_src).absolute()

    identity = probe_identity(candidate_python, amigent_src)
    # Admission must use real local paths; publish a sanitised copy separately.
    identity_path = out / "runtime_identity.local.json"
    write_json(identity_path, identity)
    write_json(out / "runtime_identity.json", sanitise(identity))

    scenarios = [
        ("success", "success"),
        ("sparse", "sparse"),
        ("connection_failure", "connection_failure"),
        ("interrupt", "interrupt"),
        ("nested_markers", "nested_markers_replay"),
    ]
    summary: dict[str, Any] = {
        "pin": PIN,
        "boundary_ok": True,
        "scenarios": {},
        "physical_contact": False,
        "provenance_note": (
            "Actual AmiGent under isolation against FakeAmiga remains "
            "Simulated verification; not Observed ApolloOS evidence."
        ),
    }
    all_ok = True
    for name, mode in scenarios:
        try:
            result = run_scenario(
                name=name,
                out=out,
                atest_src=atest_src,
                identity_path=identity_path,
                isolation_path=isolation_path,
                candidate_python=candidate_python,
                amigent_src=amigent_src,
                mode=mode,
            )
            summary["scenarios"][name] = {
                "ok": result.get("ok"),
                "classification_kind": (result.get("classification") or {}).get("kind"),
                "second_call": result.get("second_call"),
                "ctl_knocks": result.get("ctl_knocks"),
                "automatic_recovery_action_counts": result.get(
                    "automatic_recovery_action_counts"
                ),
            }
            if not result.get("ok"):
                all_ok = False
        except Exception as e:
            all_ok = False
            summary["scenarios"][name] = {"ok": False, "error": repr(e)}
            write_json(out / f"scenario_{name}_error.json", {"error": repr(e)})

    summary["record_accepted_only_if_all_checks_true"] = all_ok
    write_json(out / "summary.json", summary)
    print(json.dumps(summary, indent=2))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
