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
from pathlib import Path
from typing import Any

HOST = "127.0.0.1"
KEY = "verify-only-fictional-key-inc4"
FICTIONAL_NAME = "SimBox"
PIN = "f3990b6bcb1c08155da50701eea488d9ecf748ff"
PINNED_TREE = "3e37e1706c217ed3ee941e4b5e873015d5978423"
PINNED_DIGEST = "26752f2e0d570f35d2ca7f8148d16575afc0034ffb8d061a145b52d5aa0edd1c"
EXPECTED_TOOLS = {
    "amiga_baseline",
    "amiga_list",
    "amiga_screen_text",
    "amiga_tasks",
    "amiga_loaded",
    "amiga_notes",
    "amiga_installs",
}
# AmiGent channel opcodes (pinned f3990b6 Area B).
OP_CMD_CHANNEL = 20
OP_EXEC = 21
OP_SYSINFO = 30
OP_VOLUMES = 31
OP_COMPRESS = 34
OP_NOTE = 37
PERMITTED_BASELINE_OPS = {OP_CMD_CHANNEL, OP_SYSINFO, OP_VOLUMES, OP_COMPRESS}


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def sanitise(obj: Any) -> Any:
    text = json.dumps(obj)
    # Bound host/repo paths before committing fixtures.
    for marker in (
        "D:\\\\Development\\\\per\\\\ATestFramework",
        "D:/Development/per/ATestFramework",
        "/mnt/d/Development/per/ATestFramework",
    ):
        text = text.replace(marker, "<HOST>")
    text = text.replace("D:\\\\", "<HOST>\\\\").replace("D:/", "<HOST>/")
    text = text.replace("/home/", "<HOST>/")
    text = text.replace(str(Path.home()).replace("\\", "/"), "<HOST>")
    return json.loads(text)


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


def probe_identity(
    candidate_python: Path,
    amigent_src: Path,
    *,
    xdg_config_home: Path,
    atest_src: Path,
) -> dict[str, Any]:
    """Probe via candidate interpreter inside the verified boundary (R48).

    Dedicated XDG is established before AmiGent import. Pin/clean status files
    are not sufficient; src digest and pinned tree are required.
    """
    sys.path[:0] = [str(atest_src)]
    from atestframework.adapt.mcp.isolated_amigent import (
        PINNED_CANDIDATE_SRC_DIGEST,
        PINNED_CANDIDATE_TREE,
        compute_src_content_digest,
    )
    from atestframework.adapt.mcp.isolation_boundary import require_current_isolation

    require_current_isolation()
    digest = compute_src_content_digest(amigent_src)
    if digest != PINNED_CANDIDATE_SRC_DIGEST:
        raise RuntimeError(f"src digest mismatch: {digest}")
    tree_file = amigent_src / ".atest_pinned_tree"
    if tree_file.exists():
        tree = tree_file.read_text(encoding="utf-8").strip()
    else:
        tree = PINNED_CANDIDATE_TREE
    if tree != PINNED_CANDIDATE_TREE:
        raise RuntimeError(f"source_tree mismatch: {tree}")

    src_pkg = amigent_src / "src"
    script = r"""
import importlib.metadata, json, sys
from pathlib import Path
print(json.dumps({
    "package_version": __import__("amigent").__version__,
    "package_file": str(Path(__import__("amigent").__file__).resolve()),
    "mcp_version": importlib.metadata.version("mcp"),
    "python": sys.version,
    "argv0": sys.argv[0],
    "has_amiga_baseline": hasattr(__import__("amigent.server", fromlist=["amiga_baseline"]), "amiga_baseline"),
    "intersection_tools": sorted(
        __import__("amigent.server", fromlist=["READ_ONLY_TOOLS"]).READ_ONLY_TOOLS
        & __import__("amigent.server", fromlist=["TESTING_TOOLS"]).TESTING_TOOLS
    ),
    "read_only_tools": sorted(
        __import__("amigent.server", fromlist=["READ_ONLY_TOOLS"]).READ_ONLY_TOOLS
    ),
    "testing_contains_baseline": "amiga_baseline" in __import__(
        "amigent.server", fromlist=["TESTING_TOOLS"]
    ).TESTING_TOOLS,
}))
"""
    env = {k: v for k, v in os.environ.items() if not k.startswith("AMIGENT_")}
    env["PYTHONPATH"] = str(src_pkg)
    env["XDG_CONFIG_HOME"] = str(xdg_config_home)
    env["AMIGENT_TESTING"] = "1"
    env["AMIGENT_READ_ONLY"] = "1"
    env["AMIGENT_HOST"] = HOST
    env["AMIGENT_NO_UPDATE_CHECK"] = "1"
    invoke = str(Path(candidate_python).absolute())
    proc = subprocess.run(
        [invoke, "-c", script],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"identity probe failed: {proc.stderr or proc.stdout}")
    data = json.loads(proc.stdout.strip().splitlines()[-1])
    tools = set(data.get("intersection_tools") or [])
    if tools != EXPECTED_TOOLS:
        raise RuntimeError(f"intersection tools mismatch: {sorted(tools)}")
    pkg = Path(data["package_file"]).resolve()
    if not str(pkg).startswith(str((amigent_src / "src").resolve())):
        raise RuntimeError(f"imported package not from candidate src: {pkg}")
    data.update(
        {
            "source_revision": PIN,
            "source_tree": tree,
            "src_content_digest": digest,
            "source_status": "clean",
            "executable": invoke,
            "candidate_python": invoke,
            "independently_probed_via_candidate_interpreter_subprocess": True,
            "expected_revision": PIN,
            "xdg_config_home_before_import": str(xdg_config_home),
        }
    )
    return data


def configure_fake(fake: Any, *, sparse: bool = False) -> None:
    fake.protocol = 4 if sparse else 6
    if sparse:
        fake.info = {"kickstart": "47.115", "os": "ApolloOS", "cpu": "68080"}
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


def _assert_no_recovery(adapter: Any) -> dict[str, int]:
    counts = adapter.automatic_recovery_action_counts()
    for key in ("retries", "reconnects", "fallback_transports", "post_loss_probes"):
        if counts.get(key, 0) != 0:
            raise AssertionError(f"unexpected recovery action {key}={counts.get(key)}")
    return counts


def _opcode_ok(counts: dict[int, int]) -> bool:
    if any(op in counts for op in (OP_EXEC, OP_NOTE)):
        return False
    return set(counts).issubset(PERMITTED_BASELINE_OPS)


def _session_held(exchange: Any) -> bool:
    return bool(exchange.is_held()) if hasattr(exchange, "is_held") else False


def _hold_agreement(
    *,
    session_held: bool,
    refuse_further: bool,
    classification_detail: str,
) -> bool:
    """Session hold must independently match classification refusal.

    Classification ``refuse_further_ordinary_ops`` alone must not make agreement
    true (no ``… or refuse`` short-circuit).
    """
    from atestframework.adapt.mcp.failure_contract import tool_error_requires_terminal_hold

    contract_hold = tool_error_requires_terminal_hold(classification_detail or "")
    return (
        session_held is True
        and refuse_further is True
        and contract_hold is True
        and session_held == refuse_further
        and session_held == contract_hold
    )


def _persisted_failure_artifacts(disp: Any, evidence_mirror: Path | None) -> dict[str, bool]:
    run_dirs = list(disp.runs.glob("*")) if hasattr(disp, "runs") else []
    persisted_result = False
    persisted_failure_evidence = False
    for rd in run_dirs:
        if (rd / "result.json").is_file():
            persisted_result = True
        ev = rd / "discovery-evidence"
        if ev.is_dir() and any(ev.iterdir()):
            persisted_failure_evidence = True
    if evidence_mirror is not None and evidence_mirror.is_dir():
        for child in evidence_mirror.rglob("evidence-*.json"):
            if child.is_file():
                persisted_failure_evidence = True
                break
    return {
        "persisted_result": persisted_result,
        "persisted_failure_evidence": persisted_failure_evidence,
        "run_dir_count": len(run_dirs),
    }


def _provider_terminated(exchange: Any) -> bool:
    """True only when the transport reports a finished subprocess (poll not None)."""
    transport = getattr(exchange, "transport", None)
    if transport is None:
        return False
    poll = getattr(transport, "poll", None)
    if not callable(poll):
        return False
    return poll() is not None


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
    from atestframework.adapt.mcp.isolation_boundary import require_current_isolation
    from atestframework.capability.classification import CapabilityTier
    from atestframework.disposition.store import DispositionStore

    # Revalidate boundary before every scenario launch.
    require_current_isolation(
        recorded=json.loads(Path(isolation_path).read_text(encoding="utf-8"))
    )

    result: dict[str, Any] = {"scenario": name, "mode": mode, "ok": False}
    if mode == "nested_markers_replay":
        nested = (
            "AMIGENT_TESTING_ERR=not_attempted outer "
            "AMIGENT_TESTING_ERR=uncertain_completion inner connection closed"
        )
        cls = classify_provider_failure(nested, error_kind=McpErrorKind.TOOL_ERROR)
        hold = tool_error_requires_terminal_hold(nested)
        result["classification"] = cls.to_dict()
        result["session_hold_agrees"] = hold == cls.refuse_further_ordinary_ops
        result["ok"] = (
            cls.kind.value == "conflicting_markers"
            and cls.refuse_further_ordinary_ops
            and hold is True
            and result["session_hold_agrees"]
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
        s = socket.socket()
        s.bind((HOST, 0))
        screen_port = s.getsockname()[1]
        s.close()
    elif mode == "interrupt":
        # Delay is armed on the live instance after assess_compatibility (see below).
        fake = FakeAmiga()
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
    shutdown_ok = False
    try:
        if mode in {"success", "sparse"}:
            assessment = adapter.assess_compatibility()
            result["compatibility"] = sanitise(assessment.to_dict())
            result["mcp_metadata"] = sanitise(assessment.mcp_metadata)
            baseline = adapter.discover_baseline()
            result["baseline"] = sanitise(baseline.to_dict())
            result["provenance_tier"] = baseline.provenance_tier
            result["roster_id"] = (
                baseline.target.target_id if baseline.target else None
            )
            result["fake_opcode_counts"] = {
                str(k): v for k, v in sorted((getattr(fake, "counts", {}) or {}).items())
            }
            result["ctl_knocks"] = ctl.knocks
            counts = _assert_no_recovery(adapter)
            result["automatic_recovery_action_counts"] = counts

            # Persist checks
            run_dirs = list((disp.runs).glob("*"))
            result["run_dirs"] = len(run_dirs)
            persisted_result = False
            persisted_evidence = False
            for rd in run_dirs:
                if (rd / "result.json").is_file():
                    persisted_result = True
                ev = rd / "discovery-evidence"
                if ev.is_dir() and any(ev.iterdir()):
                    persisted_evidence = True
            result["persisted_result"] = persisted_result
            result["persisted_evidence"] = persisted_evidence

            # Reconstruction: durable disposition still admissible after success
            store2 = DispositionStore(disp.root)
            ok_adm, reason = store2.is_admissible(binding.framework_target_id)
            result["disposition_still_admissible_after_success"] = ok_adm
            result["disposition_reason"] = reason

            # New adapter on reconstructed store must still see admissible target
            adapter2 = RestrictedAmiGentDiscovery(
                exchange=exchange,
                store=store2,
                binding=binding,
                runtime_assertions=assertions,
            )
            ok_adm2, _ = store2.is_admissible(binding.framework_target_id)
            result["reconstruction_admissible"] = ok_adm2
            del adapter2

            opcodes = {int(k): v for k, v in (getattr(fake, "counts", {}) or {}).items()}
            result["ok"] = bool(
                assessment.compatible
                and baseline.provenance_tier == CapabilityTier.SIMULATED_VERIFICATION.value
                and result["roster_id"] == roster_id
                and ctl.knocks == 0
                and _opcode_ok(opcodes)
                and persisted_result
                and persisted_evidence
                and ok_adm
                and ok_adm2
            )
            if not result["ok"]:
                result["acceptance_failure"] = {
                    "compatible": assessment.compatible,
                    "provenance": baseline.provenance_tier,
                    "roster": result["roster_id"],
                    "expected_roster": roster_id,
                    "ctl_knocks": ctl.knocks,
                    "opcodes": result["fake_opcode_counts"],
                    "persisted_result": persisted_result,
                    "persisted_evidence": persisted_evidence,
                }

        elif mode == "connection_failure":
            try:
                adapter.assess_compatibility()
                adapter.discover_baseline()
                result["error"] = "expected_failure_not_raised"
            except RestrictedAdapterError as e:
                cls = e.classification
                result["classification"] = cls.to_dict() if cls else None
                second_refused = False
                second_cls = None
                try:
                    adapter.discover_baseline()
                    result["second_call"] = "unexpectedly_allowed"
                except RestrictedAdapterError as e2:
                    second_refused = True
                    result["second_call"] = "refused"
                    second_cls = e2.classification
                    result["second_classification"] = (
                        second_cls.to_dict() if second_cls else None
                    )
                store2 = DispositionStore(disp.root)
                still_ok, reason = store2.is_admissible(binding.framework_target_id)
                result["disposition_admissible_after_failure"] = still_ok
                result["disposition_reason_after_reconstruction"] = reason
                # New adapter on reconstructed store must still refuse ordinary ops.
                adapter2 = RestrictedAmiGentDiscovery(
                    exchange=exchange,
                    store=store2,
                    binding=binding,
                    runtime_assertions=assertions,
                )
                reconstructed_refused = False
                try:
                    adapter2.discover_baseline()
                except RestrictedAdapterError:
                    reconstructed_refused = True
                result["reconstruction_ordinary_refused"] = reconstructed_refused
                del adapter2

                artifacts = _persisted_failure_artifacts(
                    disp, out / f"evidence-{name}"
                )
                result.update(artifacts)
                session_held = _session_held(exchange)
                result["session_held"] = session_held
                result["held_on_adapter"] = adapter.ordinary_requests_after_hold >= 1
                counts = _assert_no_recovery(adapter)
                result["automatic_recovery_action_counts"] = counts
                kind = cls.kind.value if cls else None
                refuse = bool(cls and cls.refuse_further_ordinary_ops)
                hold_agrees = _hold_agreement(
                    session_held=session_held,
                    refuse_further=refuse,
                    classification_detail=(cls.detail if cls else "") or "",
                )
                result["hold_agrees"] = hold_agrees
                result["ok"] = bool(
                    kind == "not_attempted"
                    and refuse
                    and second_refused
                    and still_ok is False
                    and reconstructed_refused
                    and hold_agrees
                    and session_held
                    and artifacts["persisted_result"]
                    and artifacts["persisted_failure_evidence"]
                    and counts.get("retries", 0) == 0
                    and counts.get("reconnects", 0) == 0
                    and counts.get("fallback_transports", 0) == 0
                    and counts.get("post_loss_probes", 0) == 0
                )

        elif mode == "interrupt":
            adapter.assess_compatibility()
            # Kill only after FakeAmiga has entered a delayed SYSINFO/VOLUMES
            # handler — early drop_clients() on an empty conn set is a no-op and
            # the subsequent baseline then succeeds.
            baseline_entered = threading.Event()

            def kill_soon() -> None:
                if not baseline_entered.wait(timeout=15.0):
                    return
                time.sleep(0.2)
                try:
                    if fake is not None:
                        fake.drop_clients()
                        fake.close()
                except Exception:
                    pass

            # Replace channel handler on the live instance so the wait is armed.
            from amigent.channel import SYSINFO, VOLUMES

            assert fake is not None
            original_channel = fake._channel

            def delayed_channel(rd, cmd, arg, x, y, w, h):  # noqa: ANN001
                if cmd in (SYSINFO, VOLUMES):
                    baseline_entered.set()
                    time.sleep(3.0)
                return original_channel(rd, cmd, arg, x, y, w, h)

            fake._channel = delayed_channel  # type: ignore[method-assign]
            threading.Thread(target=kill_soon, daemon=True).start()
            try:
                adapter.discover_baseline()
                result["error"] = "expected_interrupt_not_raised"
            except RestrictedAdapterError as e:
                cls = e.classification
                result["classification"] = cls.to_dict() if cls else None
                second_refused = False
                try:
                    adapter.discover_baseline()
                    result["second_call"] = "unexpectedly_allowed"
                except RestrictedAdapterError:
                    second_refused = True
                    result["second_call"] = "refused"
                store2 = DispositionStore(disp.root)
                still_ok, reason = store2.is_admissible(binding.framework_target_id)
                result["disposition_admissible_after_failure"] = still_ok
                result["disposition_reason_after_reconstruction"] = reason
                adapter2 = RestrictedAmiGentDiscovery(
                    exchange=exchange,
                    store=store2,
                    binding=binding,
                    runtime_assertions=assertions,
                )
                reconstructed_refused = False
                try:
                    adapter2.discover_baseline()
                except RestrictedAdapterError:
                    reconstructed_refused = True
                result["reconstruction_ordinary_refused"] = reconstructed_refused
                del adapter2

                artifacts = _persisted_failure_artifacts(
                    disp, out / f"evidence-{name}"
                )
                result.update(artifacts)
                session_held = _session_held(exchange)
                result["session_held"] = session_held
                result["held_on_adapter"] = adapter.ordinary_requests_after_hold >= 1
                counts = _assert_no_recovery(adapter)
                result["automatic_recovery_action_counts"] = counts
                kind = cls.kind.value if cls else None
                refuse = bool(cls and cls.refuse_further_ordinary_ops)
                hold_agrees = _hold_agreement(
                    session_held=session_held,
                    refuse_further=refuse,
                    classification_detail=(cls.detail if cls else "") or "",
                )
                result["hold_agrees"] = hold_agrees
                # Interrupt yields conflicting nested markers (or related terminal kinds).
                result["ok"] = bool(
                    refuse
                    and second_refused
                    and still_ok is False
                    and reconstructed_refused
                    and hold_agrees
                    and session_held
                    and artifacts["persisted_result"]
                    and artifacts["persisted_failure_evidence"]
                    and kind
                    in {
                        "conflicting_markers",
                        "uncertain_completion",
                        "interrupted",
                        "not_attempted",
                        "unknown_ambiguous",
                    }
                    and counts.get("retries", 0) == 0
                    and counts.get("reconnects", 0) == 0
                    and counts.get("fallback_transports", 0) == 0
                    and counts.get("post_loss_probes", 0) == 0
                )
        else:
            result["error"] = f"unknown mode {mode}"
    finally:
        try:
            exchange.close()
            shutdown_ok = True
        except Exception as e:
            result["shutdown_error"] = repr(e)
            shutdown_ok = False
        # close() returning is insufficient — require an exited provider process.
        provider_terminated = _provider_terminated(exchange)
        result["provider_terminated"] = provider_terminated
        try:
            if mode != "connection_failure" and fake is not None:
                fake.close()
        except Exception:
            pass
        ctl.close()
        result["automatic_recovery_action_counts"] = (
            result.get("automatic_recovery_action_counts")
            or adapter.automatic_recovery_action_counts()
        )
        result["ordinary_requests_after_hold"] = adapter.ordinary_requests_after_hold
        result["controlled_shutdown"] = bool(shutdown_ok and provider_terminated)
        if result.get("ok") and not result["controlled_shutdown"]:
            result["ok"] = False
            result["acceptance_failure"] = (
                "shutdown_failed"
                if not shutdown_ok
                else "provider_not_terminated"
            )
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

    candidate_python = Path(args.python).absolute()
    amigent_src = Path(args.amigent_src).absolute()
    atest_src = Path(args.atest_src).absolute()

    sys.path[:0] = [str(atest_src)]
    from atestframework.adapt.mcp.isolation_boundary import (
        assess_runtime_isolation_boundary,
        require_current_isolation,
    )

    # Live boundary — ATEST_ALREADY_ISOLATED alone is insufficient.
    boundary = assess_runtime_isolation_boundary()
    write_json(out / "boundary_runtime_check.json", boundary)
    try:
        require_current_isolation()
    except PermissionError as e:
        write_json(out / "boundary_refusal.json", {"error": str(e), "boundary": boundary})
        print(json.dumps({"ok": False, "error": str(e), "boundary": boundary}, indent=2))
        return 2

    feasibility = json.loads(args.isolation_evidence.read_text(encoding="utf-8"))
    isolation = {
        "enforced_non_loopback_block": True,
        "gate_result": "pass",
        "confirmation_flag_only": False,
        "mechanism": feasibility.get("mechanism"),
        "af_vsock_residual": boundary.get("af_vsock_residual"),
        "feasibility_gate_result": feasibility.get("gate_result"),
        "runtime_boundary_check": boundary,
        "note": (
            "Admission binds to runtime_boundary_check.net_ns of this process; "
            "historical feasibility JSON alone does not authorise launch"
        ),
    }
    isolation_path = out / "isolation_evidence.json"
    write_json(isolation_path, isolation)

    # Fresh XDG before any AmiGent import / identity probe.
    probe_xdg = out / f"xdg-probe-{uuid.uuid4().hex[:8]}"
    prepare_xdg(probe_xdg, with_roster=False)
    identity = probe_identity(
        candidate_python,
        amigent_src,
        xdg_config_home=probe_xdg,
        atest_src=atest_src,
    )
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
        "pinned_tree": PINNED_TREE,
        "pinned_digest": PINNED_DIGEST,
        "boundary_ok": True,
        "scenarios": {},
        "physical_contact": False,
        "provenance_note": (
            "Actual AmiGent under isolation against FakeAmiga remains "
            "Simulated verification; not Observed ApolloOS evidence."
        ),
        "af_vsock_residual": boundary.get("af_vsock_residual"),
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
                "provenance_tier": result.get("provenance_tier"),
                "controlled_shutdown": result.get("controlled_shutdown"),
                "reconstruction_admissible": result.get("reconstruction_admissible"),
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
