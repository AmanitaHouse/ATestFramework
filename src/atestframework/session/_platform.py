"""Host process and endpoint primitives for managed sessions.

Supported hosts: Windows and Linux. Other hosts report process identity and
listener ownership as unverifiable so callers fail closed.
"""

from __future__ import annotations

import os
import signal
import socket
import struct
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

IS_WINDOWS = os.name == "nt"
IS_LINUX = sys.platform.startswith("linux")
SUPPORTED = IS_WINDOWS or IS_LINUX


@dataclass(frozen=True)
class ProcessIdentity:
    """A process instance: PID plus a creation token that is unique for the PID's lifetime."""

    pid: int
    creation_token: str
    image: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {"pid": self.pid, "creation_token": self.creation_token, "image": self.image}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProcessIdentity":
        return cls(
            pid=int(data["pid"]),
            creation_token=str(data["creation_token"]),
            image=str(data.get("image") or ""),
        )


@dataclass(frozen=True)
class ListenerView:
    """Listening sockets on a port. ``complete`` is False when ownership could not be resolved."""

    pids: frozenset[int]
    complete: bool
    listener_count: int


if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _iphlpapi = ctypes.WinDLL("iphlpapi", use_last_error=True)

    _PROCESS_TERMINATE = 0x0001
    _PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    _SYNCHRONIZE = 0x00100000
    _WAIT_TIMEOUT = 0x00000102
    _ERROR_INSUFFICIENT_BUFFER = 122
    _AF_INET = 2
    _AF_INET6 = 23
    _TCP_TABLE_OWNER_PID_LISTENER = 3
    _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
    _JobObjectBasicAccountingInformation = 1
    _JobObjectExtendedLimitInformation = 9

    class _FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

    class _IO_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_uint64),
            ("WriteOperationCount", ctypes.c_uint64),
            ("OtherOperationCount", ctypes.c_uint64),
            ("ReadTransferCount", ctypes.c_uint64),
            ("WriteTransferCount", ctypes.c_uint64),
            ("OtherTransferCount", ctypes.c_uint64),
        ]

    class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoInfo", _IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    class _JOBOBJECT_BASIC_ACCOUNTING_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("TotalUserTime", ctypes.c_int64),
            ("TotalKernelTime", ctypes.c_int64),
            ("ThisPeriodTotalUserTime", ctypes.c_int64),
            ("ThisPeriodTotalKernelTime", ctypes.c_int64),
            ("TotalPageFaultCount", wintypes.DWORD),
            ("TotalProcesses", wintypes.DWORD),
            ("ActiveProcesses", wintypes.DWORD),
            ("TotalTerminatedProcesses", wintypes.DWORD),
        ]

    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.GetProcessTimes.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(_FILETIME),
        ctypes.POINTER(_FILETIME),
        ctypes.POINTER(_FILETIME),
        ctypes.POINTER(_FILETIME),
    ]
    _kernel32.WaitForSingleObject.restype = wintypes.DWORD
    _kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    _kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    ]
    _kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    _kernel32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    _kernel32.SetInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        wintypes.LPVOID,
        wintypes.DWORD,
    ]
    _kernel32.QueryInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        wintypes.LPVOID,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    _kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    _kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _iphlpapi.GetExtendedTcpTable.restype = wintypes.DWORD
    _iphlpapi.GetExtendedTcpTable.argtypes = [
        wintypes.LPVOID,
        ctypes.POINTER(wintypes.DWORD),
        wintypes.BOOL,
        wintypes.ULONG,
        ctypes.c_int,
        wintypes.ULONG,
    ]

    def _open_process(pid: int, access: int) -> int:
        return int(_kernel32.OpenProcess(access, False, pid) or 0)

    def _win_identity(pid: int) -> ProcessIdentity | None:
        handle = _open_process(pid, _PROCESS_QUERY_LIMITED_INFORMATION | _SYNCHRONIZE)
        if not handle:
            return None
        try:
            if _kernel32.WaitForSingleObject(handle, 0) != _WAIT_TIMEOUT:
                return None
            created, exited, kernel, user = _FILETIME(), _FILETIME(), _FILETIME(), _FILETIME()
            if not _kernel32.GetProcessTimes(
                handle, ctypes.byref(created), ctypes.byref(exited),
                ctypes.byref(kernel), ctypes.byref(user),
            ):
                return None
            token = (created.dwHighDateTime << 32) | created.dwLowDateTime
            size = wintypes.DWORD(32768)
            buf = ctypes.create_unicode_buffer(size.value)
            image = ""
            if _kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                image = buf.value
            return ProcessIdentity(pid=pid, creation_token=f"win:{token}", image=image)
        finally:
            _kernel32.CloseHandle(handle)

    def _win_tcp_listeners(family: int, row_size: int, port_offset: int, pid_offset: int,
                           port: int) -> tuple[list[int], bool]:
        size = wintypes.DWORD(0)
        rc = _iphlpapi.GetExtendedTcpTable(
            None, ctypes.byref(size), False, family, _TCP_TABLE_OWNER_PID_LISTENER, 0
        )
        for _ in range(4):
            buf = ctypes.create_string_buffer(size.value or 4)
            rc = _iphlpapi.GetExtendedTcpTable(
                buf, ctypes.byref(size), False, family, _TCP_TABLE_OWNER_PID_LISTENER, 0
            )
            if rc == 0:
                raw = buf.raw
                count = struct.unpack_from("<I", raw, 0)[0]
                pids: list[int] = []
                for i in range(count):
                    base = 4 + i * row_size
                    local_port = struct.unpack_from("<I", raw, base + port_offset)[0]
                    if socket.ntohs(local_port & 0xFFFF) == port:
                        pids.append(struct.unpack_from("<I", raw, base + pid_offset)[0])
                return pids, True
            if rc != _ERROR_INSUFFICIENT_BUFFER:
                break
        return [], False

    def _win_listener_view(port: int) -> ListenerView:
        # MIB_TCPROW_OWNER_PID: state, local addr, local port, remote addr, remote port, pid.
        v4, ok4 = _win_tcp_listeners(_AF_INET, 24, 8, 20, port)
        # MIB_TCP6ROW_OWNER_PID: addr[16], scope, port, raddr[16], rscope, rport, state, pid.
        v6, ok6 = _win_tcp_listeners(_AF_INET6, 56, 20, 52, port)
        rows = v4 + v6
        return ListenerView(pids=frozenset(rows), complete=ok4 and ok6, listener_count=len(rows))

    class WindowsJob:
        """Job object that kills every assigned process when the last handle closes."""

        def __init__(self) -> None:
            handle = _kernel32.CreateJobObjectW(None, None)
            if not handle:
                raise OSError(ctypes.get_last_error(), "CreateJobObjectW failed")
            self.handle = int(handle)
            info = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
            info.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not _kernel32.SetInformationJobObject(
                self.handle, _JobObjectExtendedLimitInformation,
                ctypes.byref(info), ctypes.sizeof(info),
            ):
                err = ctypes.get_last_error()
                self.close()
                raise OSError(err, "SetInformationJobObject failed")

        def release_kill_on_close(self) -> None:
            info = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
            if not _kernel32.SetInformationJobObject(
                self.handle, _JobObjectExtendedLimitInformation,
                ctypes.byref(info), ctypes.sizeof(info),
            ):
                raise OSError(ctypes.get_last_error(), "SetInformationJobObject failed")

        def assign(self, process_handle: int) -> None:
            if not _kernel32.AssignProcessToJobObject(self.handle, process_handle):
                raise OSError(ctypes.get_last_error(), "AssignProcessToJobObject failed")

        def active_processes(self) -> int | None:
            if not self.handle:
                return 0
            info = _JOBOBJECT_BASIC_ACCOUNTING_INFORMATION()
            if not _kernel32.QueryInformationJobObject(
                self.handle, _JobObjectBasicAccountingInformation,
                ctypes.byref(info), ctypes.sizeof(info), None,
            ):
                return None
            return int(info.ActiveProcesses)

        def terminate(self, exit_code: int = 1) -> bool:
            if not self.handle:
                return True
            return bool(_kernel32.TerminateJobObject(self.handle, exit_code))

        def close(self) -> None:
            if self.handle:
                _kernel32.CloseHandle(self.handle)
                self.handle = 0


def process_identity(pid: int) -> ProcessIdentity | None:
    """Return the identity of a *running* process, or None if absent or exited."""
    if pid <= 0:
        return None
    if IS_WINDOWS:
        return _win_identity(pid)
    if IS_LINUX:
        try:
            stat = Path(f"/proc/{pid}/stat").read_text(encoding="ascii", errors="replace")
        except OSError:
            return None
        rest = stat[stat.rfind(")") + 2:].split()
        if len(rest) < 20 or rest[0] in {"Z", "X"}:
            return None
        try:
            image = os.readlink(f"/proc/{pid}/exe")
        except OSError:
            image = ""
        return ProcessIdentity(pid=pid, creation_token=f"linux:{rest[19]}", image=image)
    return None


def identity_alive(identity: ProcessIdentity) -> bool:
    current = process_identity(identity.pid)
    return current is not None and current.creation_token == identity.creation_token


def _linux_listener_view(port: int) -> ListenerView:
    inodes: set[str] = set()
    complete = True
    for table in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            lines = Path(table).read_text(encoding="ascii").splitlines()[1:]
        except OSError:
            if table.endswith("tcp"):
                complete = False
            continue
        for line in lines:
            parts = line.split()
            if len(parts) < 10 or parts[3] != "0A":
                continue
            if int(parts[1].rsplit(":", 1)[1], 16) == port:
                inodes.add(parts[9])
    if not inodes:
        return ListenerView(pids=frozenset(), complete=complete, listener_count=0)
    wanted = {f"socket:[{inode}]" for inode in inodes}
    found: dict[str, int] = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            fds = list((entry / "fd").iterdir())
        except OSError:
            continue
        for fd in fds:
            try:
                target = os.readlink(fd)
            except OSError:
                continue
            if target in wanted:
                found[target] = int(entry.name)
    resolved = len(found) == len(wanted)
    return ListenerView(
        pids=frozenset(found.values()),
        complete=complete and resolved,
        listener_count=len(inodes),
    )


def listener_view(port: int) -> ListenerView:
    """Return listening-socket owners for ``port`` (any local address)."""
    if IS_WINDOWS:
        return _win_listener_view(port)
    if IS_LINUX:
        return _linux_listener_view(port)
    return ListenerView(pids=frozenset(), complete=False, listener_count=0)


def endpoint_accepting(host: str, port: int, timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def popen_platform_kwargs() -> dict[str, Any]:
    """Popen options that keep the child separable from the harness console/group."""
    if IS_WINDOWS:
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    kwargs: dict[str, Any] = {"start_new_session": True}
    if IS_LINUX:
        kwargs["preexec_fn"] = _linux_set_parent_death_signal(os.getpid())
    return kwargs


def _linux_set_parent_death_signal(parent_pid: int):
    def _preexec() -> None:
        import ctypes

        libc = ctypes.CDLL(None, use_errno=True)
        pr_set_pdeathsig = 1
        libc.prctl(pr_set_pdeathsig, signal.SIGKILL, 0, 0, 0)
        if os.getppid() != parent_pid:
            os._exit(1)

    return _preexec


def request_graceful_stop(
    pid: int, method: str, *, new_process_group: bool, process_group: bool = False
) -> str:
    """Ask a process (or, on POSIX, its own process group) to stop without forcing."""
    if method == "none":
        return "skipped"
    if IS_WINDOWS:
        if method == "window_close":
            proc = subprocess.run(
                ["taskkill", "/PID", str(pid)], capture_output=True, text=True
            )
            return "wm_close_posted" if proc.returncode == 0 else (
                f"taskkill_rc_{proc.returncode}"
            )
        if method == "terminate":
            if not new_process_group:
                return "ctrl_break_unavailable"
            try:
                os.kill(pid, signal.CTRL_BREAK_EVENT)
            except OSError as exc:
                return f"ctrl_break_failed:{exc.__class__.__name__}"
            return "ctrl_break_sent"
        return f"unknown_method:{method}"
    try:
        if process_group:
            os.killpg(pid, signal.SIGTERM)
        else:
            os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return "already_gone"
    except OSError as exc:
        return f"sigterm_failed:{exc.__class__.__name__}"
    return "sigterm_sent"


def force_terminate(identity: ProcessIdentity, *, process_group: bool) -> str:
    """Forcibly terminate exactly ``identity`` (re-verified immediately before acting)."""
    if not identity_alive(identity):
        return "already_gone"
    if IS_WINDOWS:
        handle = _open_process(identity.pid, _PROCESS_TERMINATE | _PROCESS_QUERY_LIMITED_INFORMATION)
        if not handle:
            return "open_failed"
        try:
            return "terminated" if _kernel32.TerminateProcess(handle, 1) else "terminate_failed"
        finally:
            _kernel32.CloseHandle(handle)
    try:
        if process_group:
            os.killpg(identity.pid, signal.SIGKILL)
        else:
            os.kill(identity.pid, signal.SIGKILL)
    except ProcessLookupError:
        return "already_gone"
    except OSError as exc:
        return f"kill_failed:{exc.__class__.__name__}"
    return "killed"


def is_group_leader(pid: int) -> bool:
    """POSIX only: True when ``pid`` leads its own process group."""
    if IS_WINDOWS:
        return False
    try:
        return os.getpgid(pid) == pid
    except OSError:
        return False


def kill_process_group(pgid: int) -> str:
    """POSIX only: SIGKILL every member of a session-owned process group."""
    if IS_WINDOWS:
        return "unsupported"
    try:
        os.killpg(pgid, signal.SIGKILL)
    except ProcessLookupError:
        return "already_gone"
    except OSError as exc:
        return f"killpg_failed:{exc.__class__.__name__}"
    return "group_killed"


def process_group_empty(pgid: int) -> bool | None:
    """POSIX only: True when no process remains in ``pgid``."""
    if IS_WINDOWS:
        return None
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    return False
