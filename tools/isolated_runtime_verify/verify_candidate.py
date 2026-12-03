#!/usr/bin/env python3
"""Isolated AmiGent candidate runtime verification (host-local FakeAmiga only).

Not a general MCP client. Not a live ATestFramework transport. Does not contact
physical Amigas. Private config and credentials stay under the --out tree.
"""

from __future__ import annotations

import argparse
import json
import os
import queue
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
KEY = "verify-only-fictional-key-9c2e"
EXPECTED_TOOLS = {
    "amiga_baseline",
    "amiga_list",
    "amiga_screen_text",
    "amiga_tasks",
    "amiga_loaded",
    "amiga_notes",
    "amiga_installs",
}
FICTIONAL_NAME = "SimBox"


class Stdio:
    """Minimal JSON-RPC-over-stdio driver (AmiGent test pattern)."""

    def __init__(self, python: str, env: dict[str, str]):
        self.proc = subprocess.Popen(
            [python, "-m", "amigent.server"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=env,
        )
        self.lines: queue.Queue[bytes] = queue.Queue()
        self.out: list[bytes] = []
        self.err = b""
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._read_err, daemon=True).start()
        self.next = 0

    def _read(self) -> None:
        assert self.proc.stdout is not None
        for line in self.proc.stdout:
            self.out.append(line)
            self.lines.put(line)

    def _read_err(self) -> None:
        assert self.proc.stderr is not None
        self.err = self.proc.stderr.read()

    def send(self, message: dict[str, Any]) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(message).encode() + b"\n")
        self.proc.stdin.flush()

    def request(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self.next += 1
        self.send({"jsonrpc": "2.0", "id": self.next, "method": method, "params": params or {}})
        while True:
            message = json.loads(self.lines.get(timeout=60))
            if message.get("id") == self.next:
                return message

    def start(self) -> dict[str, Any]:
        reply = self.request(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "atest-isolated-verify", "version": "0"},
            },
        )
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return reply

    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return self.request("tools/call", {"name": name, "arguments": arguments})["result"]

    def stop(self) -> bytes:
        assert self.proc.stdin is not None
        self.proc.stdin.close()
        try:
            code = self.proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
            self.proc.wait(timeout=20)
            code = self.proc.returncode
        return b"".join(self.out) + self.err + f"\n#exit={code}\n".encode()


class Tripwire:
    """Plain listener that records unintended knocks (amigactld-style)."""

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


def _opcode_names(counts: dict[int, int]) -> dict[str, int]:
    # Names from AmiGent channel constants used in Area B docs.
    names = {
        1: "CMD_CHANNEL",
        2: "SYSINFO",
        3: "VOLUMES",
        4: "DIR",
        5: "EXEC",
        6: "NOTE",
        7: "COMPRESS",
    }
    # Actual opcodes from the pin (imported later when available).
    return {names.get(k, str(k)): v for k, v in sorted(counts.items())}


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def sanitise_envelope(result: dict[str, Any]) -> dict[str, Any]:
    """Drop host-private paths; keep structure and markers."""
    out = deepcopy(result)
    # No private paths expected in MCP tool results; still strip absolute Windows/Unix paths in text.
    text_items = out.get("content") or []
    for item in text_items:
        if isinstance(item, dict) and isinstance(item.get("text"), str):
            text = item["text"]
            # Keep markers and JSON; redact only absolute path-looking segments if any.
            item["text"] = text.replace("D:\\", "<HOST>\\").replace("/home/", "<HOST>/")
    return out


def build_env(
    *,
    pythonpath_src: Path,
    xdg: Path,
    screen_port: int,
    ctl_port: int,
    switches: dict[str, str],
) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("AMIGENT_")}
    env.update(
        {
            "XDG_CONFIG_HOME": str(xdg),
            "AMIGENT_HOST": HOST,
            "AMIGENT_SCREEN_PORT": str(screen_port),
            "AMIGENT_CTL_PORT": str(ctl_port),
            "AMIGENT_KEY": KEY,
            "PYTHONPATH": os.pathsep.join(
                [str(pythonpath_src), env.get("PYTHONPATH", "")]
            ),
            **switches,
        }
    )
    return env


def prepare_config(xdg_root: Path, *, with_roster: bool) -> dict[str, Any]:
    """Create a fresh dedicated XDG tree. Refuse to reuse non-empty config roots."""
    if xdg_root.exists() and any(xdg_root.iterdir()):
        raise RuntimeError(
            f"refusing non-empty config directory {xdg_root}; use a fresh dedicated path"
        )
    folder = xdg_root / "amigent"
    folder.mkdir(parents=True, exist_ok=False)
    (folder / f"key-{HOST}").write_text(KEY + "\n", encoding="utf-8")
    meta: dict[str, Any] = {"roster": None, "folder": str(folder)}
    if with_roster:
        entry_id = "amiga-" + uuid.uuid4().hex
        entry = {
            "id": entry_id,
            "name": FICTIONAL_NAME,
            "host": HOST,
            "seen": [HOST],
            "default": True,
        }
        (folder / "amigas.json").write_text(json.dumps([entry], indent=2) + "\n", encoding="utf-8")
        (folder / f"key-{entry_id}").write_text(KEY + "\n", encoding="utf-8")
        meta["roster"] = {"id": entry_id, "name": FICTIONAL_NAME, "host": HOST}
    return meta


def assess_loopback_configuration(config_meta: dict[str, Any], fake_port: int) -> dict[str, Any]:
    """Check configured addresses/ports only — not enforced network isolation."""
    roster = config_meta.get("roster") or {}
    host = roster.get("host", HOST)
    config_ok = host == HOST and fake_port > 0
    return {
        "method": (
            "loopback-only FakeAmiga configuration + dedicated XDG config "
            "(not enforced network isolation)"
        ),
        "configured_loopback_only": host == HOST,
        "fakeamiga_bind": f"{HOST}:{fake_port}",
        "fakeamiga_bind_was_loopback": True,
        "dedicated_xdg_config": True,
        "shared_networking_changed": False,
        "production_roster_reused": False,
        "production_tls_keys_reused": False,
        "configuration_checks_passed": config_ok,
        "enforced_non_loopback_block": False,
        "enforced_non_loopback_block_established": False,
        "checks_performed": [
            "configured roster host == 127.0.0.1",
            "FakeAmiga listener port > 0",
            "fresh dedicated XDG tree",
        ],
        "does_not_establish": [
            "process-level or host-level restriction preventing non-loopback "
            "target communication",
            "effective network namespace / firewall / WSL networkingMode isolation",
        ],
        "notes": (
            "Loopback-only configuration is necessary but not sufficient. "
            "An independently established non-loopback block must be confirmed "
            "before launch (--confirm-non-loopback-blocked)."
        ),
    }


def probe_candidate_identity(
    *,
    candidate_python: Path,
    amigent_src: Path,
    expected_revision: str,
) -> dict[str, Any]:
    """Query revision/package/deps via the actual candidate interpreter."""
    src_pkg = amigent_src / "src"
    script = r"""
import importlib.metadata
import json
import subprocess
import sys
from pathlib import Path
src = Path(sys.argv[1])
rev = subprocess.check_output(["git", "-C", str(src), "rev-parse", "HEAD"], text=True).strip()
status = subprocess.check_output(
    ["git", "-C", str(src), "status", "--porcelain"], text=True
).strip() or "clean"
import amigent
import amigent.server as server
print(json.dumps({
    "source_revision": rev,
    "source_status": status,
    "package_version": amigent.__version__,
    "package_file": str(Path(amigent.__file__).resolve()),
    "mcp_version": importlib.metadata.version("mcp"),
    "python": sys.version,
    "executable": sys.executable,
    "has_amiga_baseline": hasattr(server, "amiga_baseline"),
    "intersection_tools": sorted(server.READ_ONLY_TOOLS & server.TESTING_TOOLS),
}))
"""
    env = {k: v for k, v in os.environ.items() if not k.startswith("AMIGENT_")}
    env["PYTHONPATH"] = os.pathsep.join(
        [str(src_pkg), env.get("PYTHONPATH", "")]
    )
    proc = subprocess.run(
        [str(candidate_python), "-c", script, str(amigent_src)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"candidate identity probe failed: {proc.stderr or proc.stdout}"
        )
    probed = json.loads(proc.stdout.strip().splitlines()[-1])
    if probed["source_revision"] != expected_revision:
        raise RuntimeError(
            f"candidate revision {probed['source_revision']} != expected {expected_revision}"
        )
    if probed["source_status"] != "clean":
        raise RuntimeError(f"candidate source not clean: {probed['source_status']}")
    probed["independently_probed_via_candidate_interpreter_subprocess"] = True
    probed["expected_revision"] = expected_revision
    return probed


def compare_to_increment2(tool_names: set[str], baseline_payload: dict[str, Any] | None,
                          machine_schema: dict[str, Any] | None) -> dict[str, Any]:
    """Lightweight comparison notes for docs / fixtures (offline)."""
    differences: list[str] = []
    accurate: list[str] = []
    if tool_names == EXPECTED_TOOLS:
        accurate.append("seven-tool READ_ONLY ∩ TESTING surface matches Increment 2 fixture")
    else:
        differences.append(
            f"tool surface actual={sorted(tool_names)} expected={sorted(EXPECTED_TOOLS)}"
        )
    props = (machine_schema or {}).get("properties") or {}
    machine = props.get("machine")
    if isinstance(machine, dict) and machine.get("type") == "string":
        accurate.append("amiga_baseline machine selector is string-typed")
    else:
        differences.append(f"machine selector schema unexpected: {machine!r}")
    if baseline_payload:
        for key in ("target", "os", "memory", "volumes", "daemon", "unavailable", "side_effects"):
            if key in baseline_payload:
                accurate.append(f"baseline payload contains {key}")
            else:
                differences.append(f"baseline payload missing {key}")
        if baseline_payload.get("assignments", {}).get("status") == "not_provided":
            accurate.append("assignments.status == not_provided")
        if baseline_payload.get("daemon", {}).get("revision", {}).get("status") == "unavailable":
            accurate.append("daemon.revision.status == unavailable")
    return {"accurate_assumptions": accurate, "differences": differences}


def _classify_dict(cls: Any) -> dict[str, Any]:
    return {
        "kind": cls.kind.value,
        "provider_marker": cls.provider_marker,
        "is_communications_loss": cls.is_communications_loss,
        "is_uncertain_target_state": cls.is_uncertain_target_state,
        "refuse_further_ordinary_ops": cls.refuse_further_ordinary_ops,
        "infrastructure": cls.infrastructure.value
        if hasattr(cls.infrastructure, "value")
        else str(cls.infrastructure),
    }


def run_mapping_and_failure_replay(
    atest_src: Path,
    payload: dict[str, Any],
    failure_texts: dict[str, str],
) -> dict[str, Any]:
    """Replay baseline mapping and actual captured error texts offline."""
    sys.path[:0] = [str(atest_src)]
    try:
        from atestframework.adapt.amigent.baseline_map import map_amiga_baseline
        from atestframework.adapt.amigent.failures import classify_provider_failure
        from atestframework.adapt.mcp.exchange import McpErrorKind
        from atestframework.capability.classification import CapabilityTier
    except Exception as exc:  # pragma: no cover - environment dependent
        return {"ok": False, "error": f"import_failed: {exc}"}
    try:
        mapped = map_amiga_baseline(
            payload,
            provenance_tier=CapabilityTier.SIMULATED_VERIFICATION,
            provenance_source="isolated_runtime_sanitised_capture",
        )
        chip = next(
            (m for m in mapped.memory_classes if m.class_name == "chip"),
            None,
        )
        classifications = {}
        for name, text in failure_texts.items():
            cls = classify_provider_failure(text, error_kind=McpErrorKind.TOOL_ERROR)
            classifications[name] = {
                "error_kind_envelope": McpErrorKind.TOOL_ERROR.value,
                "text_excerpt": text[:240],
                "classification": _classify_dict(cls),
            }
        return {
            "ok": True,
            "target_id": mapped.target.target_id if mapped.target else None,
            "target_name": mapped.target.name if mapped.target else None,
            "unavailable_count": len(mapped.unavailable or []),
            "memory_chip_free": chip.free if chip else None,
            "volume_count": len(mapped.volumes or []),
            "provenance_tier": str(mapped.provenance_tier),
            "failure_classifications_from_captured_envelopes": classifications,
        }
    except Exception as exc:
        return {"ok": False, "error": repr(exc)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--amigent-src", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True, help="Candidate venv python")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--atest-src", type=Path, default=Path("src"))
    parser.add_argument("--publish-fixtures", type=Path, default=None)
    parser.add_argument(
        "--expected-revision",
        default="f3990b6bcb1c08155da50701eea488d9ecf748ff",
        help="Pinned AmiGent revision the candidate interpreter must report",
    )
    parser.add_argument(
        "--confirm-non-loopback-blocked",
        action="store_true",
        help=(
            "Operator confirmation that an independently established boundary "
            "prevents non-loopback target communication. Loopback configuration "
            "alone is not enough."
        ),
    )
    args = parser.parse_args()

    amigent_src = args.amigent_src.resolve()
    src_pkg = amigent_src / "src"
    tests_dir = amigent_src / "tests"
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    # R37: require independently established non-loopback block before provider launch.
    if not args.confirm_non_loopback_blocked:
        prerequisite = {
            "stopped_before_provider_launch": True,
            "reason": (
                "No independently established boundary preventing non-loopback "
                "target communication was confirmed."
            ),
            "loopback_configuration_alone_insufficient": True,
            "harness_does_not_implement_general_networking_isolation": True,
            "required_flag": "--confirm-non-loopback-blocked",
            "operator_action": (
                "Establish a narrow host/process boundary that blocks "
                "non-loopback Amiga contact, confirm it independently, then "
                "re-run with --confirm-non-loopback-blocked. Do not modify "
                "shared networking merely to satisfy this harness."
            ),
        }
        write_json(out / "isolation_prerequisite.json", prerequisite)
        write_json(
            out / "summary.json",
            {
                "record_accepted_only_if_all_checks_true": False,
                "stopped_before_provider_launch": True,
                "checks": {"non_loopback_boundary_confirmed": False},
            },
        )
        print(json.dumps(prerequisite, indent=2))
        return 3

    # R38: probe candidate identity via the actual candidate interpreter first.
    probed = probe_candidate_identity(
        candidate_python=args.python.resolve(),
        amigent_src=amigent_src,
        expected_revision=args.expected_revision,
    )
    identity = {
        "harness_process": {
            "python": sys.version,
            "executable": sys.executable,
            "role": "verification driver",
            "provenance": "Interpreter running this harness",
        },
        "candidate_server": {
            **probed,
            "configured_interpreter": str(args.python.resolve()),
            "launch_command": f"{args.python.resolve()} -m amigent.server",
            "installation_method": "pip install -e <detached-worktree>",
            "version_vs_areas": (
                "Package version alone does not prove Areas A/B; revision and "
                "amiga_baseline / AMIGENT_TESTING markers do."
            ),
        },
        "working_amigent_untouched_note": (
            "Operator working AmiGent checkout must remain on its own branch; "
            "this harness uses only --amigent-src."
        ),
    }
    write_json(out / "runtime_identity.json", identity)

    # Controlled imports only after isolation confirmation + identity probe.
    sys.path[:0] = [str(src_pkg), str(tests_dir)]
    from amigent import safety
    from amigent.channel import CMD_CHANNEL, COMPRESS, EXEC, NOTE, SYSINFO, VOLUMES
    from fakeamiga import FakeAmiga

    # ---- Session 1: metadata + successful baseline ----
    fake = FakeAmiga()
    fake.protocol = 6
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
    fake.volume_lines = ["RAM Disk:\t1024\t2048\t3072\t512", "DH0:\t100\t900\t1000\t512"]
    fake.add("SYS:C/Dir", b"dir")
    ctl = Tripwire()
    xdg1 = out / f"xdg-success-{uuid.uuid4().hex[:8]}"
    config_meta = prepare_config(xdg1, with_roster=True)
    isolation = assess_loopback_configuration(config_meta, fake.port)
    isolation["enforced_non_loopback_block_established"] = True
    isolation["enforced_non_loopback_block"] = True
    isolation["enforcement_provenance"] = (
        "Operator confirmed via --confirm-non-loopback-blocked; harness did "
        "not itself implement network isolation."
    )
    write_json(out / "isolation.json", isolation)
    if not isolation["configuration_checks_passed"]:
        print("loopback configuration checks failed", file=sys.stderr)
        return 2

    env = build_env(
        pythonpath_src=src_pkg,
        xdg=xdg1,
        screen_port=fake.port,
        ctl_port=ctl.port,
        switches={
            "AMIGENT_READ_ONLY": "1",
            "AMIGENT_TESTING": "1",
            "AMIGENT_NO_UPDATE_CHECK": "1",
            # REQUIRE_TLS intentionally unset for plain FakeAmiga loopback.
            # Physical Stage 2 admission still requires TLS verification separately.
        },
    )
    config_intent = {
        "AMIGENT_TESTING": {"configured": "1", "effective_verified_by": "behavioural exchanges"},
        "AMIGENT_READ_ONLY": {"configured": "1", "effective_verified_by": "tools/list seven-tool surface"},
        "AMIGENT_REQUIRE_TLS": {
            "configured": "unset",
            "intent_for_physical_stage2": "must be established separately",
            "effective_in_this_run": "not verified (plain FakeAmiga)",
        },
        "AMIGENT_NO_UPDATE_CHECK": {
            "configured": "1",
            "supported_by_pin": True,
            "effective_verified_by": "configuration only (no outbound check asserted)",
        },
    }
    write_json(out / "config_intent_vs_effective.json", config_intent)

    mcp = Stdio(str(args.python), env)
    evidence: dict[str, Any] = {"exchanges": {}}
    try:
        init = mcp.start()
        write_json(out / "mcp_initialize.json", init)
        tools_msg = mcp.request("tools/list")
        tools = tools_msg["result"]["tools"]
        tool_names = {t["name"] for t in tools}
        write_json(
            out / "mcp_tools_list.json",
            {
                "names": sorted(tool_names),
                "tools": [
                    {
                        "name": t["name"],
                        "description": (t.get("description") or "")[:240],
                        "inputSchema": t.get("inputSchema"),
                        "annotations": t.get("annotations"),
                    }
                    for t in tools
                ],
            },
        )
        resources = mcp.request("resources/list")
        prompts = mcp.request("prompts/list")
        write_json(out / "mcp_resources.json", resources)
        write_json(out / "mcp_prompts.json", prompts)
        write_json(
            out / "mcp_resource_templates.json",
            {
                "collected": False,
                "note": "resources/templates not requested in this harness run",
            },
        )

        # Successful baseline with explicit machine selection
        ok = mcp.call("amiga_baseline", {"machine": FICTIONAL_NAME})
        evidence["exchanges"]["baseline_success"] = sanitise_envelope(ok)
        report = json.loads(ok["content"][0]["text"])
        write_json(out / "baseline_success.json", report)
        write_json(
            out / "baseline_success_envelope.json",
            {
                "envelope": sanitise_envelope(ok),
                "structured_content_present": "structuredContent" in ok,
            },
        )

        sparse_fake_counts_before = dict(fake.counts)

        # Outside restricted surface
        refused = mcp.call("amiga_exec", {"command": "Version", "machine": FICTIONAL_NAME})
        evidence["exchanges"]["outside_surface_refusal"] = sanitise_envelope(refused)
        write_json(
            out / "outside_surface_refusal.json",
            {
                "result": sanitise_envelope(refused),
                "has_read_only_marker": "AMIGENT_READ_ONLY"
                in ((refused.get("content") or [{}])[0].get("text") or ""),
                "has_unsupported_marker": safety.ERR_UNSUPPORTED
                in ((refused.get("content") or [{}])[0].get("text") or ""),
            },
        )

        baseline_tool = next(t for t in tools if t["name"] == "amiga_baseline")
        comparison = compare_to_increment2(
            tool_names, report, baseline_tool.get("inputSchema")
        )
        comparison["opcode_counts"] = {
            "named": {
                "CMD_CHANNEL": fake.counts.get(CMD_CHANNEL, 0),
                "SYSINFO": fake.counts.get(SYSINFO, 0),
                "VOLUMES": fake.counts.get(VOLUMES, 0),
                "COMPRESS": fake.counts.get(COMPRESS, 0),
                "EXEC": fake.counts.get(EXEC, 0),
                "NOTE": fake.counts.get(NOTE, 0),
            },
            "raw": {str(k): v for k, v in sorted(fake.counts.items())},
            "allowed_only": set(fake.counts) <= {CMD_CHANNEL, SYSINFO, VOLUMES, COMPRESS},
            "no_exec": EXEC not in fake.counts,
            "no_note": NOTE not in fake.counts,
            "counts_before_second_phase": {str(k): v for k, v in sparse_fake_counts_before.items()},
            "ctl_tripwire_knocks": ctl.knocks,
        }
        write_json(out / "comparison_increment2.json", comparison)
    finally:
        mcp.stop()
        ctl.close()
        fake.close()

    # ---- Sparse info session ----
    fake_s = FakeAmiga()
    fake_s.protocol = 4
    fake_s.info = {"kickstart": "40.60"}  # sparse
    fake_s.volume_lines = ["RAM Disk:\t0\t1\t1\t512"]
    fake_s.add("SYS:C/Dir", b"dir")
    ctl_s = Tripwire()
    xdg_s = out / f"xdg-sparse-{uuid.uuid4().hex[:8]}"
    prepare_config(xdg_s, with_roster=True)
    mcp_s = Stdio(
        str(args.python),
        build_env(
            pythonpath_src=src_pkg,
            xdg=xdg_s,
            screen_port=fake_s.port,
            ctl_port=ctl_s.port,
            switches={
                "AMIGENT_READ_ONLY": "1",
                "AMIGENT_TESTING": "1",
                "AMIGENT_NO_UPDATE_CHECK": "1",
            },
        ),
    )
    try:
        mcp_s.start()
        sparse = mcp_s.call("amiga_baseline", {"machine": FICTIONAL_NAME})
        evidence["exchanges"]["baseline_sparse"] = sanitise_envelope(sparse)
        write_json(out / "baseline_sparse.json", json.loads(sparse["content"][0]["text"]))
        write_json(
            out / "baseline_sparse_envelope.json",
            {
                "envelope": sanitise_envelope(sparse),
                "structured_content_present": "structuredContent" in sparse,
            },
        )
    finally:
        mcp_s.stop()
        ctl_s.close()
        fake_s.close()

    # ---- Connection failure before operation ----
    dead = socket.socket()
    dead.bind((HOST, 0))
    dead_port = dead.getsockname()[1]
    dead.close()
    ctl_d = Tripwire()
    xdg_d = out / f"xdg-dead-{uuid.uuid4().hex[:8]}"
    prepare_config(xdg_d, with_roster=True)
    mcp_d = Stdio(
        str(args.python),
        build_env(
            pythonpath_src=src_pkg,
            xdg=xdg_d,
            screen_port=dead_port,
            ctl_port=ctl_d.port,
            switches={
                "AMIGENT_READ_ONLY": "1",
                "AMIGENT_TESTING": "1",
                "AMIGENT_NO_UPDATE_CHECK": "1",
            },
        ),
    )
    try:
        mcp_d.start()
        failed = mcp_d.call("amiga_baseline", {"machine": FICTIONAL_NAME})
        evidence["exchanges"]["connection_failure"] = sanitise_envelope(failed)
        held = mcp_d.call("amiga_baseline", {"machine": FICTIONAL_NAME})
        evidence["exchanges"]["held_after_failure"] = sanitise_envelope(held)
        write_json(
            out / "connection_failure.json",
            {
                "first": sanitise_envelope(failed),
                "held": sanitise_envelope(held),
                "markers": {
                    "first_has_not_attempted": safety.ERR_NOT_ATTEMPTED
                    in failed["content"][0]["text"],
                    "first_has_uncertain": safety.ERR_UNCERTAIN in failed["content"][0]["text"],
                    "held_has_held": safety.ERR_HELD in held["content"][0]["text"],
                },
            },
        )
    finally:
        mcp_d.stop()
        ctl_d.close()

    # ---- Mid-collection interruption: delay SYSINFO/VOLUMES then drop_clients ----
    # FakeAmiga.op_delay only covers disk opcodes; baseline uses SYSINFO(30)/VOLUMES(31).
    class DelayedBaselineFake(FakeAmiga):
        def _channel(self, rd, cmd, arg, x, y, w, h):  # noqa: ANN001
            if cmd in (SYSINFO, VOLUMES):
                time.sleep(2.0)
            return super()._channel(rd, cmd, arg, x, y, w, h)

    fake_i = DelayedBaselineFake()
    fake_i.protocol = 6
    fake_i.info = {
        "kickstart": "47.115",
        "os": "ApolloOS",
        "chip_free": "100",
        "self": "SYS:WBStartup/amigentd",
    }
    fake_i.volume_lines = ["RAM Disk:\t1\t2\t3\t512"]
    fake_i.add("SYS:C/Dir", b"dir")
    ctl_i = Tripwire()
    xdg_i = out / f"xdg-interrupt-{uuid.uuid4().hex[:8]}"
    prepare_config(xdg_i, with_roster=True)
    mcp_i = Stdio(
        str(args.python),
        build_env(
            pythonpath_src=src_pkg,
            xdg=xdg_i,
            screen_port=fake_i.port,
            ctl_port=ctl_i.port,
            switches={
                "AMIGENT_READ_ONLY": "1",
                "AMIGENT_TESTING": "1",
                "AMIGENT_NO_UPDATE_CHECK": "1",
            },
        ),
    )
    try:
        mcp_i.start()
        box: dict[str, Any] = {}

        def _call() -> None:
            box["r"] = mcp_i.call("amiga_baseline", {"machine": FICTIONAL_NAME})

        worker = threading.Thread(target=_call)
        worker.start()
        # Wait until SYSINFO is observed, then drop during the delayed reply path.
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline and SYSINFO not in fake_i.counts:
            time.sleep(0.05)
        time.sleep(0.2)
        fake_i.drop_clients()
        worker.join(timeout=45)
        interrupted = box.get("r")
        evidence["exchanges"]["interrupt_during_baseline"] = (
            sanitise_envelope(interrupted) if interrupted else {"error": "no_result"}
        )
        held_i = mcp_i.call("amiga_baseline", {"machine": FICTIONAL_NAME})
        evidence["exchanges"]["held_after_interrupt"] = sanitise_envelope(held_i)
        write_json(
            out / "interrupt_during_baseline.json",
            {
                "interrupted": evidence["exchanges"]["interrupt_during_baseline"],
                "held": sanitise_envelope(held_i),
                "worker_finished": not worker.is_alive(),
                "opcode_counts_at_end": {
                    str(k): v for k, v in sorted(fake_i.counts.items())
                },
                "first_is_error": bool(
                    interrupted.get("isError") if isinstance(interrupted, dict) else True
                ),
                "first_has_uncertain": bool(
                    interrupted
                    and safety.ERR_UNCERTAIN
                    in ((interrupted.get("content") or [{}])[0].get("text") or "")
                ),
                "second_has_held": safety.ERR_HELD
                in ((held_i.get("content") or [{}])[0].get("text") or ""),
            },
        )
    finally:
        mcp_i.stop()
        ctl_i.close()
        fake_i.close()

    write_json(out / "evidence_exchanges.json", evidence)

    failure_texts = {
        "connection_failure_first": (
            (evidence["exchanges"]["connection_failure"].get("content") or [{}])[0].get(
                "text"
            )
            or ""
        ),
        "connection_failure_held": (
            (evidence["exchanges"]["held_after_failure"].get("content") or [{}])[0].get(
                "text"
            )
            or ""
        ),
        "interrupt_nested_first": (
            (evidence["exchanges"]["interrupt_during_baseline"].get("content") or [{}])[0].get(
                "text"
            )
            or ""
        ),
        "interrupt_held": (
            (evidence["exchanges"]["held_after_interrupt"].get("content") or [{}])[0].get(
                "text"
            )
            or ""
        ),
        "outside_surface_refusal": (
            (evidence["exchanges"]["outside_surface_refusal"].get("content") or [{}])[0].get(
                "text"
            )
            or ""
        ),
    }
    report = json.loads(
        (evidence["exchanges"]["baseline_success"].get("content") or [{}])[0].get("text")
        or "{}"
    )
    mapping = run_mapping_and_failure_replay(
        args.atest_src.resolve(), report, failure_texts
    )
    write_json(out / "mapping_replay.json", mapping)

    tools_names = set(probed.get("intersection_tools") or [])
    # Prefer enumerated tools from the live session if present on disk.
    tools_list_path = out / "mcp_tools_list.json"
    if tools_list_path.exists():
        tools_names = set(json.loads(tools_list_path.read_text(encoding="utf-8"))["names"])

    checks = {
        "non_loopback_boundary_confirmed": True,
        "loopback_configuration_checks_passed": isolation["configuration_checks_passed"],
        "candidate_identity_probed": bool(
            probed.get("independently_probed_via_candidate_interpreter_subprocess")
        ),
        "tool_surface_matches_seven": tools_names == EXPECTED_TOOLS,
        "baseline_mapping_replay_ok": bool(mapping.get("ok")),
        "failure_classifier_replay_recorded": bool(
            mapping.get("failure_classifications_from_captured_envelopes")
        ),
        "resources_list_captured": (out / "mcp_resources.json").exists(),
        "prompts_list_captured": (out / "mcp_prompts.json").exists(),
    }
    summary = {
        "candidate_revision": probed["source_revision"],
        "package_version": probed["package_version"],
        "tool_surface_matches_seven": checks["tool_surface_matches_seven"],
        "isolation_method": isolation["method"],
        "enforced_non_loopback_block_established": True,
        "require_tls_in_this_run": "unset/not verified",
        "fixture_publish_dir": (
            "docs/discovery/fixtures/isolated-runtime-f3990b6"
            if args.publish_fixtures
            else None
        ),
        "physical_stage2_still_requires": [
            "AMIGENT_REQUIRE_TLS verified effective",
            "deferred host hardening",
            "operator authorisation",
            "no live ATestFramework transport yet",
        ],
        "checks": checks,
        "record_accepted_only_if_all_checks_true": all(checks.values()),
    }
    write_json(out / "summary.json", summary)

    if args.publish_fixtures:
        pub = args.publish_fixtures.resolve()
        pub.mkdir(parents=True, exist_ok=True)
        for name in (
            "runtime_identity.json",
            "isolation.json",
            "config_intent_vs_effective.json",
            "mcp_initialize.json",
            "mcp_tools_list.json",
            "mcp_resources.json",
            "mcp_prompts.json",
            "mcp_resource_templates.json",
            "baseline_success.json",
            "baseline_sparse.json",
            "baseline_success_envelope.json",
            "baseline_sparse_envelope.json",
            "connection_failure.json",
            "interrupt_during_baseline.json",
            "outside_surface_refusal.json",
            "comparison_increment2.json",
            "mapping_replay.json",
            "summary.json",
        ):
            src = out / name
            if src.exists():
                (pub / name).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")

    print(json.dumps(summary, indent=2))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
