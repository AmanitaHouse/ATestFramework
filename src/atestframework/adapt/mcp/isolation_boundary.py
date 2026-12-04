"""Live isolation-boundary assessment for restricted AmiGent admission (R47).

Historical isolation JSON and environment flags alone never authorise a launch.
Admission must revalidate the current process namespace immediately before
provider imports and launch. This is not a general isolation system.
"""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

# Test hook — ordinary production code leaves this None.
_boundary_hook: Callable[[], dict[str, Any]] | None = None


def set_boundary_assessment_hook(hook: Callable[[], dict[str, Any]] | None) -> None:
    """Unit-test override only; never used as an admission shortcut in production."""
    global _boundary_hook
    _boundary_hook = hook


def current_net_ns() -> str | None:
    if not sys.platform.startswith("linux"):
        return None
    try:
        return os.readlink("/proc/self/ns/net")
    except OSError:
        return None


def process_net_ns(pid: int) -> str | None:
    if not sys.platform.startswith("linux"):
        return None
    try:
        return os.readlink(f"/proc/{pid}/ns/net")
    except OSError:
        return None


def _windows_interop_blocked() -> tuple[bool, str]:
    """Return (blocked, evidence).

    A subprocess timeout is **not** evidence that Windows interop is disabled.
    Prefer Exec format error / missing PE after binfmt remount or /mnt/c mask.
    """
    # Fresh binfmt mount without WSLInterop is strong evidence.
    wsl_interop = Path("/proc/sys/fs/binfmt_misc/WSLInterop")
    binfmt_cleared = not wsl_interop.exists()

    pe_paths: list[str] = []
    which = shutil.which("cmd.exe")
    if which:
        pe_paths.append(which)
    abs_cmd = "/mnt/c/Windows/System32/cmd.exe"
    if os.path.exists(abs_cmd) and abs_cmd not in pe_paths:
        pe_paths.append(abs_cmd)

    if not pe_paths:
        if binfmt_cleared or not Path("/mnt/c/Windows").exists():
            return True, "windows_pe_unavailable_binfmt_or_mnt_c_masked"
        return False, "no_pe_path_but_windows_mount_present"

    for pe in pe_paths:
        try:
            proc = subprocess.run(
                [pe, "/c", "echo", "interop_probe"],
                capture_output=True,
                timeout=2,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return False, "timeout_is_not_proof_of_blocked_interop"
        except FileNotFoundError:
            continue
        except OSError as e:
            # Exec format error often surfaces as OSError on some kernels.
            msg = str(e).lower()
            if "exec format" in msg or "exec format error" in msg:
                return True, "oserror_exec_format"
            return False, f"oserror_{type(e).__name__}"

        if proc.returncode == 0:
            return False, "windows_cmd_executed_successfully"
        combined = b"".join([proc.stderr or b"", proc.stdout or b""]).decode(
            "utf-8", "replace"
        ).lower()
        if "exec format" in combined or "cannot execute binary file" in combined:
            return True, "exec_format_error"
        return False, f"ambiguous_windows_cmd_exit_{proc.returncode}"

    if binfmt_cleared:
        return True, "binfmt_cleared_pe_unrunnable"
    return False, "windows_pe_paths_unresolved"


def assess_runtime_isolation_boundary() -> dict[str, Any]:
    """Assess the *current* process isolation boundary.

    ``ATEST_ALREADY_ISOLATED`` alone is never sufficient for ``ok=True``.
    """
    if _boundary_hook is not None:
        return dict(_boundary_hook())

    result: dict[str, Any] = {
        "ok": False,
        "confirmation_flag_only": False,
        "af_vsock_residual": (
            "AF_VSOCK sockets may remain creatable inside a netns; scanning common "
            "host ports does not establish that every possible communication path "
            "is blocked"
        ),
        "env_flag_ATEST_ALREADY_ISOLATED": os.environ.get("ATEST_ALREADY_ISOLATED"),
    }

    if not sys.platform.startswith("linux"):
        result["error"] = "isolation_boundary_requires_linux"
        return result

    net_ns = current_net_ns()
    result["net_ns"] = net_ns
    if not net_ns:
        result["error"] = "net_ns_unreadable"
        return result

    non_lo: list[str] = []
    try:
        out = subprocess.check_output(["ip", "-br", "link"], text=True)
        for line in out.splitlines():
            name = line.split()[0]
            if name != "lo" and not name.startswith("lo@"):
                non_lo.append(name)
    except (OSError, subprocess.CalledProcessError) as e:
        result["error"] = f"ip_link_failed:{e}"
        return result
    result["non_loopback_interfaces"] = non_lo

    # IPv4 external must fail.
    ipv4_ext = "unexpected_ok"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(1.0)
        s.connect(("1.1.1.1", 80))
        s.close()
    except OSError as e:
        ipv4_ext = f"{type(e).__name__}:{getattr(e, 'errno', None)}"
    result["ipv4_external_connect"] = ipv4_ext

    # IPv6 external must fail or be unsupported.
    ipv6_ext = "unexpected_ok"
    try:
        s6 = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
        s6.settimeout(1.0)
        try:
            s6.connect(("2606:4700:4700::1111", 80))
            ipv6_ext = "unexpected_ok"
        except OSError as e:
            ipv6_ext = f"{type(e).__name__}:{getattr(e, 'errno', None)}"
        finally:
            s6.close()
    except OSError as e:
        ipv6_ext = f"socket_{type(e).__name__}:{getattr(e, 'errno', None)}"
    result["ipv6_external_connect"] = ipv6_ext

    lo_ok = False
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(("127.0.0.1", 0))
        lo_ok = True
        s.close()
    except OSError as e:
        result["error"] = f"loopback_bind_failed:{e}"
        return result
    result["loopback_bind"] = lo_ok

    win_blocked, win_evidence = _windows_interop_blocked()
    result["windows_cmd_blocked"] = win_blocked
    result["windows_interop_evidence"] = win_evidence

    ipv4_blocked = ipv4_ext != "unexpected_ok"
    ipv6_blocked = ipv6_ext != "unexpected_ok"
    ok = (
        len(non_lo) == 0
        and lo_ok
        and ipv4_blocked
        and ipv6_blocked
        and win_blocked
    )
    # Environment flag may be recorded but must not decide ok alone.
    result["ok"] = ok
    if not ok and not result.get("error"):
        result["error"] = "boundary_checks_failed"
    return result


def require_current_isolation(
    *,
    recorded: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Revalidate live boundary; refuse absent/stale/mismatched namespace evidence."""
    live = assess_runtime_isolation_boundary()
    if live.get("confirmation_flag_only") is True:
        raise PermissionError(
            "isolated AmiGent admission refused: confirmation_flag_only is not "
            "enforced isolation"
        )
    if not live.get("ok"):
        raise PermissionError(
            "isolated AmiGent admission refused: current isolation boundary not "
            f"established ({live.get('error') or live})"
        )
    if not live.get("windows_cmd_blocked"):
        raise PermissionError(
            "isolated AmiGent admission refused: windows_cmd_blocked required "
            f"({live.get('windows_interop_evidence')})"
        )
    live_ns = live.get("net_ns")
    if not live_ns:
        raise PermissionError(
            "isolated AmiGent admission refused: net_ns missing from live assessment"
        )

    if recorded is not None:
        if recorded.get("enforced_non_loopback_block") is not True:
            raise PermissionError(
                "isolated AmiGent admission refused: recorded evidence lacks "
                "enforced_non_loopback_block=true"
            )
        if recorded.get("confirmation_flag_only") is True:
            raise PermissionError(
                "isolated AmiGent admission refused: recorded confirmation_flag_only"
            )
        if recorded.get("gate_result") not in (None, "pass"):
            raise PermissionError(
                f"isolated AmiGent admission refused: gate_result="
                f"{recorded.get('gate_result')!r}"
            )
        recorded_check = recorded.get("runtime_boundary_check")
        if not isinstance(recorded_check, dict):
            raise PermissionError(
                "isolated AmiGent admission refused: recorded isolation lacks "
                "runtime_boundary_check from the current session"
            )
        if recorded_check.get("ok") is not True:
            raise PermissionError(
                "isolated AmiGent admission refused: recorded runtime_boundary_check "
                "ok is not true"
            )
        recorded_ns = recorded_check.get("net_ns")
        if not recorded_ns:
            raise PermissionError(
                "isolated AmiGent admission refused: recorded net_ns absent"
            )
        if recorded_ns != live_ns:
            raise PermissionError(
                "isolated AmiGent admission refused: recorded net_ns does not match "
                "current process namespace (stale or mismatched isolation evidence)"
            )
        if recorded_check.get("windows_cmd_blocked") is not True:
            raise PermissionError(
                "isolated AmiGent admission refused: recorded windows_cmd_blocked "
                "is not true"
            )
    return live


def require_subprocess_in_net_ns(pid: int, expected_ns: str) -> None:
    """Refuse unless the provider child shares the established net namespace."""
    child_ns = process_net_ns(pid)
    if not child_ns:
        raise PermissionError(
            f"isolated AmiGent admission refused: cannot read net_ns for pid {pid}"
        )
    if child_ns != expected_ns:
        raise PermissionError(
            "isolated AmiGent admission refused: provider subprocess is not in the "
            f"established net namespace (child={child_ns!r} expected={expected_ns!r})"
        )


__all__ = [
    "assess_runtime_isolation_boundary",
    "current_net_ns",
    "process_net_ns",
    "require_current_isolation",
    "require_subprocess_in_net_ns",
    "set_boundary_assessment_hook",
]
