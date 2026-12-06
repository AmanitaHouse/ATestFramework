#!/usr/bin/env python3
"""Verify disposable WinUAE session ownership before target contact.

Ownership is established from process identity, creation time, configuration
path association, and loopback endpoint binding — not from a saved PID or
configured machine identifier alone.
"""

from __future__ import annotations

import json
import socket
import subprocess
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PHYS_EN = ROOT / ".atestframework" / "host-state" / "physical-enablement"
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
$procs = Get-CimInstance Win32_Process -Filter "Name = 'winuae.exe'" -ErrorAction SilentlyContinue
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


if __name__ == "__main__":
    print(json.dumps(verify_session_ownership(), indent=2))
