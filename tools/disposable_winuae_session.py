#!/usr/bin/env python3
"""Disposable WinUAE session lifecycle and ownership verification.

Subcommands:

``run [--max-duration S] -- <command...>``
    Launch WinUAE as a managed, session-owned process, run ``command`` inside
    the session, then always tear WinUAE down and verify process termination
    and release of the loopback endpoint. Teardown is mandatory on success,
    failure, timeout, exception and cancellation; the exit status is non-zero
    whenever teardown is not verified.
``close --pid N``
    Close an already-running instance after verifying it is the session-owned
    disposable WinUAE (identity, creation time, configuration, endpoint).
``reap``
    Close recorded sessions whose harness process is gone.
``status`` / ``verify`` (default)
    Report session records and ownership.

Ownership is established from process identity, creation time, configuration
path association, and loopback endpoint binding — not from a saved PID or
configured machine identifier alone. Unrelated WinUAE instances are never
terminated.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
PHYS_EN = ROOT / ".atestframework" / "host-state" / "physical-enablement"
SESSION_RECORD_DIR = ROOT / ".atestframework" / "host-state" / "sessions"
EXPECTED_UAE = PHYS_EN / "A4000Test-shell-route-disposable.uae"
EXPECTED_EXE_NEEDLES = ("winuae.exe", "winuae")
EXPECTED_DH1 = PHYS_EN / "disposable-r92-a4000" / "DH1"
ENDPOINT_HOST = "127.0.0.1"
ENDPOINT_PORT = 16801


@dataclass
class WinUAEProcessView:
    pid: int
    process_name: str
    path: str
    start_time: str
    command_line: str
    uae_config_in_cmdline: bool
    listening_16801: bool
    issues: list[str] = field(default_factory=list)

    @property
    def owned_candidate(self) -> bool:
        return not self.issues and self.uae_config_in_cmdline and self.listening_16801


def _ps(command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", command],
        text=True,
        capture_output=True,
        cwd=str(ROOT),
    )


def _port_owner_pids(port: int = ENDPOINT_PORT) -> set[int]:
    # Prefer Get-NetTCPConnection; fall back to netstat parse.
    cmd = (
        f"$c = Get-NetTCPConnection -LocalPort {port} -State Listen "
        "-ErrorAction SilentlyContinue; "
        "if ($c) { $c | ForEach-Object { $_.OwningProcess } | Sort-Object -Unique }"
    )
    proc = _ps(cmd)
    pids: set[int] = set()
    for line in (proc.stdout or "").splitlines():
        line = line.strip()
        if line.isdigit():
            pids.add(int(line))
    if pids:
        return pids
    net = subprocess.run(
        ["netstat", "-ano"],
        text=True,
        capture_output=True,
    )
    for line in (net.stdout or "").splitlines():
        if f":{port}" not in line or "LISTENING" not in line.upper():
            continue
        parts = line.split()
        if not parts:
            continue
        try:
            pids.add(int(parts[-1]))
        except ValueError:
            continue
    return pids


def enumerate_winuae_processes() -> list[WinUAEProcessView]:
    uae_norm = str(EXPECTED_UAE).lower().replace("/", "\\")
    script = r"""
$procs = Get-CimInstance Win32_Process -Filter "Name = 'winuae.exe' OR Name = 'winuae64.exe'" -ErrorAction SilentlyContinue
$result = @()
foreach ($p in $procs) {
  $gp = Get-Process -Id $p.ProcessId -ErrorAction SilentlyContinue
  $start = if ($gp) { $gp.StartTime.ToString('o') } else { '' }
  $path = if ($gp -and $gp.Path) { $gp.Path } else { ($p.ExecutablePath | Out-String).Trim() }
  $result += [pscustomobject]@{
    pid = $p.ProcessId
    process_name = $p.Name
    path = $path
    start_time = $start
    command_line = $p.CommandLine
  }
}
$result | ConvertTo-Json -Depth 4 -Compress
"""
    proc = _ps(script)
    raw = (proc.stdout or "").strip()
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return []
    if isinstance(data, dict):
        data = [data]
    listeners = _port_owner_pids()
    cleaned: list[WinUAEProcessView] = []
    for row in data:
        pid = int(row.get("pid") or 0)
        cmdline = str(row.get("command_line") or "")
        path = str(row.get("path") or "")
        uae_in_cmd = uae_norm in cmdline.lower().replace("/", "\\")
        listening = pid in listeners
        issues: list[str] = []
        path_l = path.lower()
        if path and not any(n in path_l for n in EXPECTED_EXE_NEEDLES):
            issues.append("executable_path_not_winuae")
        if not uae_in_cmd:
            issues.append("command_line_missing_disposable_uae_config")
        if not listening:
            issues.append("not_owner_of_loopback_16801")
        start_time = str(row.get("start_time") or "")
        if not start_time:
            issues.append("missing_process_creation_time")
        cleaned.append(
            WinUAEProcessView(
                pid=pid,
                process_name=str(row.get("process_name") or ""),
                path=path,
                start_time=start_time,
                command_line=cmdline,
                uae_config_in_cmdline=uae_in_cmd,
                listening_16801=listening,
                issues=issues,
            )
        )
    return cleaned


def verify_uae_config() -> dict[str, Any]:
    issues: list[str] = []
    if not EXPECTED_UAE.is_file():
        return {"status": "missing", "path": str(EXPECTED_UAE), "issues": ["uae_missing"]}
    text = EXPECTED_UAE.read_text(encoding="utf-8", errors="replace")
    if "bsdsocket_emu=true" not in text:
        issues.append("bsdsocket_emu_not_true")
    dh1 = str(EXPECTED_DH1).replace("/", "\\")
    if dh1.lower() not in text.lower().replace("/", "\\"):
        issues.append("dh1_path_not_in_uae")
    if "disposable-r92-a4000" not in text.lower():
        issues.append("disposable_tree_not_in_uae")
    return {
        "status": "ok" if not issues else "mismatch",
        "path": str(EXPECTED_UAE),
        "issues": issues,
        "bsdsocket_emu": "bsdsocket_emu=true" in text,
    }


def endpoint_accepts() -> dict[str, Any]:
    try:
        with socket.create_connection((ENDPOINT_HOST, ENDPOINT_PORT), timeout=2.0):
            return {"status": "accepting", "host": ENDPOINT_HOST, "port": ENDPOINT_PORT}
    except OSError as exc:
        return {
            "status": "not_accepting",
            "host": ENDPOINT_HOST,
            "port": ENDPOINT_PORT,
            "error": str(exc),
        }


def verify_session_ownership(*, claimed_pid: int | None = None) -> dict[str, Any]:
    """Return ownership verdict. Does not trust claimed_pid alone."""
    config = verify_uae_config()
    endpoint = endpoint_accepts()
    procs = enumerate_winuae_processes()
    owned = [p for p in procs if not p.issues]
    report: dict[str, Any] = {
        "claimed_pid": claimed_pid,
        "uae_config": config,
        "endpoint": endpoint,
        "winuae_processes": [asdict(p) for p in procs],
        "owned_candidates": [p.pid for p in owned],
    }
    if config.get("status") != "ok":
        report["status"] = "refused"
        report["reason"] = "uae_config_not_verified"
        return report
    if endpoint.get("status") != "accepting":
        report["status"] = "refused"
        report["reason"] = "endpoint_not_accepting"
        return report
    if not owned:
        report["status"] = "refused"
        report["reason"] = "no_process_satisfies_identity_ctime_config_endpoint"
        return report
    if len(owned) > 1:
        report["status"] = "refused"
        report["reason"] = "ambiguous_multiple_owned_candidates"
        return report
    chosen = owned[0]
    if claimed_pid is not None and int(claimed_pid) != chosen.pid:
        report["status"] = "refused"
        report["reason"] = (
            f"saved_pid_{claimed_pid}_does_not_match_verified_owner_{chosen.pid}"
        )
        report["verified_pid"] = chosen.pid
        return report
    report["status"] = "owned"
    report["verified_pid"] = chosen.pid
    report["verified_start_time"] = chosen.start_time
    report["verified_path"] = chosen.path
    return report


def wait_for_owned_session(
    *,
    claimed_pid: int | None = None,
    timeout: float = 180.0,
) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last: dict[str, Any] = {}
    while time.monotonic() < deadline:
        last = verify_session_ownership(claimed_pid=claimed_pid)
        if last.get("status") == "owned":
            return last
        # If claimed PID is wrong but another owned candidate exists, re-check
        # without claimed_pid once endpoint is up (caller may update saved PID).
        if (
            claimed_pid is not None
            and last.get("reason", "").startswith("saved_pid_")
        ):
            alt = verify_session_ownership(claimed_pid=None)
            if alt.get("status") == "owned":
                alt["claimed_pid_mismatch"] = claimed_pid
                return alt
        time.sleep(2.0)
    last["status"] = "timeout"
    return last


def managed_session_gate() -> dict[str, Any]:
    """Return a ready session report, or refusal, for tools that contact the disposable target.

    Such tools never launch or stop WinUAE themselves; they must run inside
    ``disposable_winuae_session.py run -- ...``, which owns teardown.
    """
    from atestframework.session import SessionRefused, require_managed_session
    from atestframework.session.winuae import DISPOSABLE_ENDPOINT

    try:
        record = require_managed_session(DISPOSABLE_ENDPOINT)
    except SessionRefused as exc:
        return {"status": "refused_unmanaged_session", "reason": str(exc)}
    pid = int(record["process"]["pid"])
    ownership = verify_session_ownership(claimed_pid=pid)
    if ownership.get("status") != "owned":
        return {
            "status": "ownership_not_verified",
            "session_id": record.get("session_id"),
            "session_ownership": ownership,
        }
    return {
        "status": "ready",
        "session_id": record.get("session_id"),
        "session_pid": pid,
        "session_ownership": ownership,
    }


def _emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2, default=str), flush=True)


def _cmd_run(args: argparse.Namespace) -> int:
    from atestframework.admit.disposable_registry import (
        LEGACY_DISPOSABLE_MACHINE_ID,
        DisposableTargetRegistry,
        TargetAdmissionError,
        inspect_disposition_readonly,
    )
    from atestframework.session import (
        SESSION_RECORD_ENV,
        BoundProcess,
        ManagedSession,
        SessionError,
        SessionTeardownError,
    )
    from atestframework.session.cli import main as session_cli_main
    from atestframework.session.winuae import disposable_winuae_spec, resolve_winuae_paths

    if getattr(args, "target", None):
        forwarded = ["run", "--target", str(args.target)]
        if getattr(args, "objective", None):
            forwarded.extend(["--objective", str(args.objective)])
        if getattr(args, "registry_dir", None):
            forwarded.extend(["--registry-dir", str(args.registry_dir)])
        if getattr(args, "record_dir", None):
            forwarded.extend(["--record-dir", str(args.record_dir)])
        if getattr(args, "max_duration", None) is not None:
            forwarded.extend(["--max-duration", str(args.max_duration)])
        cmd_rem = list(args.command)
        if cmd_rem and cmd_rem[0] != "--":
            cmd_rem = ["--", *cmd_rem]
        forwarded.extend(cmd_rem)
        return int(session_cli_main(forwarded))

    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        _emit({"status": "refused", "reason": "no command given after --"})
        return 2

    # Legacy path (disposable-amigaos-a4000) MUST still obey authoritative disposition!
    try:
        registry = DisposableTargetRegistry(getattr(args, "registry_dir", None))
    except TargetAdmissionError as exc:
        _emit(
            {
                "status": "refused_before_launch",
                "target": LEGACY_DISPOSABLE_MACHINE_ID,
                "reason": str(exc),
            }
        )
        return 2
    sentinel = registry.get_sentinel(LEGACY_DISPOSABLE_MACHINE_ID)
    if sentinel is not None and sentinel.authoritative_disposition_dir:
        ok, reason, _disp = inspect_disposition_readonly(
            Path(sentinel.authoritative_disposition_dir),
            LEGACY_DISPOSABLE_MACHINE_ID,
        )
        if not ok:
            _emit(
                {
                    "status": "refused_before_launch",
                    "target": LEGACY_DISPOSABLE_MACHINE_ID,
                    "reason": reason,
                }
            )
            return 2
    try:
        registry.load(LEGACY_DISPOSABLE_MACHINE_ID)
    except TargetAdmissionError as exc:
        _emit(
            {
                "status": "refused_before_launch",
                "target": LEGACY_DISPOSABLE_MACHINE_ID,
                "reason": str(exc),
            }
        )
        return 2

    try:
        exe, config = resolve_winuae_paths(args.winuae_exe, args.winuae_config or EXPECTED_UAE)
        spec = disposable_winuae_spec(
            exe=exe,
            config=config,
            record_dir=Path(args.record_dir),
            max_duration=args.max_duration,
        )
    except SessionError as exc:
        _emit({"status": "refused", "reason": str(exc)})
        return 2

    summary: dict[str, Any] = {"command": command}
    child: BoundProcess | None = None
    rc: int | None = None
    session = ManagedSession(spec)
    summary["session_id"] = session.session_id
    try:
        with session:
            summary["session_record"] = str(session.record_path)
            summary["reaped_orphans"] = session.reaped
            ownership = verify_session_ownership(claimed_pid=session.identity.pid)
            summary["session_ownership"] = {
                k: ownership.get(k) for k in ("status", "reason", "verified_pid", "verified_start_time")
            }
            if ownership.get("status") != "owned":
                session.mark_outcome("ownership_not_verified")
                rc = 2
            else:
                env = dict(os.environ)
                env[SESSION_RECORD_ENV] = str(session.record_path)
                try:
                    child = BoundProcess(command, env=env)
                    rc = child.wait()
                finally:
                    if child is not None:
                        child.stop()
                if rc != 0:
                    session.mark_outcome(f"command_rc_{rc}")
    except SessionTeardownError as exc:
        summary["status"] = "TEARDOWN_NOT_VERIFIED"
        summary["teardown"] = exc.report.to_dict()
        _emit(summary)
        return 3
    except SessionError as exc:
        summary["status"] = "SESSION_FAILED"
        summary["reason"] = str(exc)
        teardown = session.teardown_report
        if teardown is not None:
            summary["teardown"] = teardown.to_dict()
            if not teardown.verified:
                _emit(summary)
                return 3
        _emit(summary)
        return 2
    except BaseException as exc:  # noqa: BLE001 - cancellation already tore the session down
        summary["status"] = "CANCELLED"
        summary["reason"] = f"{type(exc).__name__}: {exc}"
        teardown = session.teardown_report or session.teardown(f"cancelled:{type(exc).__name__}")
        summary["teardown"] = teardown.to_dict()
        _emit(summary)
        return 130 if teardown.verified else 3
    summary["teardown"] = session.teardown_report.to_dict()
    summary["command_rc"] = rc
    summary["status"] = "COMPLETED_TEARDOWN_VERIFIED"
    _emit(summary)
    return int(rc or 0)


def _cmd_close(args: argparse.Namespace) -> int:
    from atestframework.session import SessionRefused, close_verified_process, process_identity
    from atestframework.session.winuae import DISPOSABLE_ENDPOINT, WINUAE_IMAGE_NEEDLE

    ownership = verify_session_ownership(claimed_pid=args.pid)
    if ownership.get("status") != "owned":
        _emit({"status": "refused", "reason": ownership.get("reason"), "ownership": ownership})
        return 2
    identity = process_identity(args.pid)
    if identity is None:
        _emit({"status": "already_exited", "pid": args.pid})
        return 0
    try:
        report = close_verified_process(
            identity,
            endpoint=DISPOSABLE_ENDPOINT,
            image_needle=WINUAE_IMAGE_NEEDLE,
            reason="verified_close_cli",
        )
    except SessionRefused as exc:
        _emit({"status": "refused", "reason": str(exc)})
        return 2
    _emit({"status": "closed" if report.verified else "close_not_verified",
           "teardown": report.to_dict()})
    return 0 if report.verified else 3


def _cmd_reap(args: argparse.Namespace) -> int:
    from atestframework.session import reap_orphaned_sessions

    results = reap_orphaned_sessions(Path(args.record_dir))
    _emit({"reaped": results})
    failed = [r for r in results if not (r.get("teardown") or {}).get("verified", True)]
    return 3 if failed else 0


def _cmd_status(args: argparse.Namespace) -> int:
    from atestframework.session import load_session_records

    records = load_session_records(Path(args.record_dir))
    _emit(
        {
            "records": [
                {k: r.get(k) for k in ("session_id", "state", "process", "started_at", "ended_at")}
                for r in records
            ],
            "ownership": verify_session_ownership(),
        }
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--record-dir", default=str(SESSION_RECORD_DIR))
    parser.add_argument("--registry-dir", default=None)
    sub = parser.add_subparsers(dest="cmd")
    run = sub.add_parser("run")
    run.add_argument("--target", default=None, help="Registered disposable target machine_id (ADR-0014)")
    run.add_argument("--objective", default=None, help="Authorised objective identifier")
    run.add_argument("--registry-dir", default=None, help="Disposable target registry directory")
    run.add_argument("--winuae-exe", default=None)
    run.add_argument("--winuae-config", default=None)
    run.add_argument("--max-duration", type=float, default=None)
    run.add_argument("command", nargs=argparse.REMAINDER)
    close = sub.add_parser("close")
    close.add_argument("--pid", type=int, required=True)
    sub.add_parser("reap")
    sub.add_parser("status")
    sub.add_parser("verify")
    args = parser.parse_args(argv)
    if args.cmd == "run":
        return _cmd_run(args)
    if args.cmd == "close":
        return _cmd_close(args)
    if args.cmd == "reap":
        return _cmd_reap(args)
    if args.cmd == "status":
        return _cmd_status(args)
    _emit(verify_session_ownership())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
