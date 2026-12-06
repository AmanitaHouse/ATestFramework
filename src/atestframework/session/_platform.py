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
from typing import Any, Mapping, Sequence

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
    _kernel32.IsProcessInJob.argtypes = [
        wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL),
    ]

    _WAIT_OBJECT_0 = 0x00000000
    _WAIT_FAILED = 0xFFFFFFFF
    _INFINITE = 0xFFFFFFFF
    _INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
    _STD_OUTPUT_HANDLE = 0xFFFFFFF5
    _STD_ERROR_HANDLE = 0xFFFFFFF4
    _DUPLICATE_SAME_ACCESS = 0x00000002
    _STARTF_USESTDHANDLES = 0x00000100
    _CREATE_NEW_PROCESS_GROUP = 0x00000200
    _CREATE_UNICODE_ENVIRONMENT = 0x00000400
    _EXTENDED_STARTUPINFO_PRESENT = 0x00080000
    _PROC_THREAD_ATTRIBUTE_HANDLE_LIST = 0x00020002
    _PROC_THREAD_ATTRIBUTE_JOB_LIST = 0x0002000D
    _TH32CS_SNAPPROCESS = 0x00000002

    class _STARTUPINFOW(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("lpReserved", wintypes.LPWSTR),
            ("lpDesktop", wintypes.LPWSTR),
            ("lpTitle", wintypes.LPWSTR),
            ("dwX", wintypes.DWORD),
            ("dwY", wintypes.DWORD),
            ("dwXSize", wintypes.DWORD),
            ("dwYSize", wintypes.DWORD),
            ("dwXCountChars", wintypes.DWORD),
            ("dwYCountChars", wintypes.DWORD),
            ("dwFillAttribute", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("wShowWindow", wintypes.WORD),
            ("cbReserved2", wintypes.WORD),
            ("lpReserved2", ctypes.c_void_p),
            ("hStdInput", wintypes.HANDLE),
            ("hStdOutput", wintypes.HANDLE),
            ("hStdError", wintypes.HANDLE),
        ]

    class _STARTUPINFOEXW(ctypes.Structure):
        _fields_ = [("StartupInfo", _STARTUPINFOW), ("lpAttributeList", ctypes.c_void_p)]

    class _PROCESS_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("hProcess", wintypes.HANDLE),
            ("hThread", wintypes.HANDLE),
            ("dwProcessId", wintypes.DWORD),
            ("dwThreadId", wintypes.DWORD),
        ]

    class _PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", ctypes.c_wchar * 260),
        ]

    _kernel32.InitializeProcThreadAttributeList.argtypes = [
        ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.c_size_t),
    ]
    _kernel32.UpdateProcThreadAttribute.argtypes = [
        ctypes.c_void_p, wintypes.DWORD, ctypes.c_size_t, ctypes.c_void_p,
        ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p,
    ]
    _kernel32.DeleteProcThreadAttributeList.argtypes = [ctypes.c_void_p]
    _kernel32.CreateProcessW.argtypes = [
        wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.LPVOID, wintypes.LPVOID, wintypes.BOOL,
        wintypes.DWORD, wintypes.LPVOID, wintypes.LPCWSTR,
        ctypes.POINTER(_STARTUPINFOEXW), ctypes.POINTER(_PROCESS_INFORMATION),
    ]
    _kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    _kernel32.GetStdHandle.restype = wintypes.HANDLE
    _kernel32.GetStdHandle.argtypes = [wintypes.DWORD]
    _kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    _kernel32.DuplicateHandle.argtypes = [
        wintypes.HANDLE, wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.HANDLE),
        wintypes.DWORD, wintypes.BOOL, wintypes.DWORD,
    ]
    _kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    _kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    _kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
    _kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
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

        def contains(self, process_handle: int) -> bool:
            result = wintypes.BOOL(False)
            if not self.handle or not _kernel32.IsProcessInJob(
                process_handle, self.handle, ctypes.byref(result)
            ):
                return False
            return bool(result.value)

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
            if getattr(self, "handle", 0):
                _kernel32.CloseHandle(self.handle)
                self.handle = 0

        def __del__(self) -> None:
            # An unreferenced job closes its handle, so kill-on-close still applies.
            self.close()

    class WindowsProcess:
        """Minimal ``Popen``-compatible handle for a process created inside a job."""

        def __init__(self, handle: int, pid: int, args: Sequence[str]) -> None:
            self._handle = handle
            self.pid = pid
            self.args = list(args)
            self.returncode: int | None = None

        def poll(self) -> int | None:
            if self.returncode is None and self._handle:
                if _kernel32.WaitForSingleObject(self._handle, 0) == _WAIT_OBJECT_0:
                    code = wintypes.DWORD()
                    if _kernel32.GetExitCodeProcess(self._handle, ctypes.byref(code)):
                        self.returncode = int(code.value)
            return self.returncode

        def wait(self, timeout: float | None = None) -> int:
            if self.poll() is not None:
                return self.returncode  # type: ignore[return-value]
            ms = _INFINITE if timeout is None else max(0, int(timeout * 1000))
            rc = _kernel32.WaitForSingleObject(self._handle, ms)
            if rc == _WAIT_FAILED:
                raise ctypes.WinError(ctypes.get_last_error())
            if self.poll() is None:
                raise subprocess.TimeoutExpired(self.args, timeout)
            return self.returncode  # type: ignore[return-value]

        def kill(self) -> None:
            if self.poll() is None:
                _kernel32.TerminateProcess(self._handle, 1)

        terminate = kill

        def close(self) -> None:
            if self._handle:
                _kernel32.CloseHandle(self._handle)
                self._handle = 0

        def __del__(self) -> None:
            self.close()

    def _inheritable_duplicate(handle: int) -> int:
        current = _kernel32.GetCurrentProcess()
        out = wintypes.HANDLE()
        if not _kernel32.DuplicateHandle(
            current, handle, current, ctypes.byref(out), 0, True, _DUPLICATE_SAME_ACCESS
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        return int(out.value)

    def _null_handle() -> int:
        import msvcrt

        fd = os.open(os.devnull, os.O_RDWR)
        try:
            return _inheritable_duplicate(msvcrt.get_osfhandle(fd))
        finally:
            os.close(fd)

    def _std_handle_or_null(which: int) -> int:
        handle = _kernel32.GetStdHandle(which)
        if handle and handle != _INVALID_HANDLE_VALUE:
            try:
                return _inheritable_duplicate(handle)
            except OSError:
                pass
        return _null_handle()

    def _environment_block(env: Mapping[str, str]) -> Any:
        items = sorted(env.items(), key=lambda kv: kv[0].upper())
        block = "".join(f"{k}={v}\0" for k, v in items) + "\0"
        return (ctypes.c_wchar * len(block))(*block)

    def _win_spawn_in_job(
        argv: Sequence[str], cwd: str | None, env: Mapping[str, str] | None, job: "WindowsJob"
    ) -> "WindowsProcess":
        """CreateProcessW with PROC_THREAD_ATTRIBUTE_JOB_LIST: job member from creation."""
        if not job.handle:
            raise OSError("job object is closed")
        inherited = [_null_handle()]
        try:
            inherited.append(_std_handle_or_null(_STD_OUTPUT_HANDLE))
            inherited.append(_std_handle_or_null(_STD_ERROR_HANDLE))
            size = ctypes.c_size_t(0)
            _kernel32.InitializeProcThreadAttributeList(None, 2, 0, ctypes.byref(size))
            attr_buf = ctypes.create_string_buffer(size.value)
            if not _kernel32.InitializeProcThreadAttributeList(attr_buf, 2, 0, ctypes.byref(size)):
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                job_list = (wintypes.HANDLE * 1)(job.handle)
                handle_list = (wintypes.HANDLE * len(inherited))(*inherited)
                for attribute, value in (
                    (_PROC_THREAD_ATTRIBUTE_JOB_LIST, job_list),
                    (_PROC_THREAD_ATTRIBUTE_HANDLE_LIST, handle_list),
                ):
                    if not _kernel32.UpdateProcThreadAttribute(
                        attr_buf, 0, attribute, ctypes.byref(value), ctypes.sizeof(value),
                        None, None,
                    ):
                        raise ctypes.WinError(ctypes.get_last_error())
                info = _STARTUPINFOEXW()
                info.StartupInfo.cb = ctypes.sizeof(info)
                info.StartupInfo.dwFlags = _STARTF_USESTDHANDLES
                info.StartupInfo.hStdInput = inherited[0]
                info.StartupInfo.hStdOutput = inherited[1]
                info.StartupInfo.hStdError = inherited[2]
                info.lpAttributeList = ctypes.cast(attr_buf, ctypes.c_void_p)
                proc_info = _PROCESS_INFORMATION()
                command_line = ctypes.create_unicode_buffer(
                    subprocess.list2cmdline([str(a) for a in argv])
                )
                env_block = _environment_block(env) if env is not None else None
                flags = (
                    _CREATE_NEW_PROCESS_GROUP
                    | _CREATE_UNICODE_ENVIRONMENT
                    | _EXTENDED_STARTUPINFO_PRESENT
                )
                if not _kernel32.CreateProcessW(
                    None, command_line, None, None, True, flags, env_block, cwd,
                    ctypes.byref(info), ctypes.byref(proc_info),
                ):
                    raise ctypes.WinError(ctypes.get_last_error())
            finally:
                _kernel32.DeleteProcThreadAttributeList(attr_buf)
        finally:
            for handle in inherited:
                _kernel32.CloseHandle(handle)
        _kernel32.CloseHandle(proc_info.hThread)
        return WindowsProcess(int(proc_info.hProcess), int(proc_info.dwProcessId), argv)

    def _win_parent_pids() -> dict[int, int] | None:
        snapshot = _kernel32.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
        if not snapshot or snapshot == _INVALID_HANDLE_VALUE:
            return None
        try:
            entry = _PROCESSENTRY32W()
            entry.dwSize = ctypes.sizeof(entry)
            parents: dict[int, int] = {}
            ok = _kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
            while ok:
                parents[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
                ok = _kernel32.Process32NextW(snapshot, ctypes.byref(entry))
            return parents
        finally:
            _kernel32.CloseHandle(snapshot)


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


def spawn(
    argv: Sequence[str],
    *,
    cwd: Path | str | None = None,
    env: Mapping[str, str] | None = None,
    job: Any = None,
) -> Any:
    """Start ``argv`` already bound to the harness lifetime, with stdin from the null device.

    Windows: the process is created as a member of ``job`` (required), so there
    is no window between creation and job assignment. Linux: the parent-death
    signal is armed in the child before ``exec``.
    """
    cwd_str = str(cwd) if cwd else None
    if IS_WINDOWS:
        if job is None:
            raise ValueError("Windows spawn requires a kill-on-close job object")
        return _win_spawn_in_job(argv, cwd_str, env, job)
    return subprocess.Popen(
        [str(a) for a in argv],
        cwd=cwd_str,
        env=dict(env) if env is not None else None,
        stdin=subprocess.DEVNULL,
        **popen_platform_kwargs(),
    )


def _linux_parent_pids() -> dict[int, int] | None:
    parents: dict[int, int] = {}
    try:
        entries = list(Path("/proc").iterdir())
    except OSError:
        return None
    for entry in entries:
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry / "stat").read_text(encoding="ascii", errors="replace")
        except OSError:
            continue
        rest = stat[stat.rfind(")") + 2:].split()
        if len(rest) > 1 and rest[1].isdigit():
            parents[int(entry.name)] = int(rest[1])
    return parents


def _token_value(identity: ProcessIdentity) -> int | None:
    try:
        return int(identity.creation_token.split(":", 1)[1])
    except (IndexError, ValueError):
        return None


def descendants(identity: ProcessIdentity) -> list[ProcessIdentity] | None:
    """Live processes descended from ``identity``; None when the process table is unreadable.

    A child counts only if it was created no earlier than its parent, so
    processes left over from an earlier holder of a reused PID are excluded.
    Linux reparents orphans, so descendants of an exited process are only
    found while they were tracked beforehand.
    """
    if IS_WINDOWS:
        parents = _win_parent_pids()
    elif IS_LINUX:
        parents = _linux_parent_pids()
    else:
        parents = None
    root_token = _token_value(identity)
    if parents is None or root_token is None:
        return None
    children: dict[int, list[int]] = {}
    for pid, ppid in parents.items():
        if pid != ppid:
            children.setdefault(ppid, []).append(pid)
    found: list[ProcessIdentity] = []
    seen = {identity.pid}
    queue = [(identity.pid, root_token)]
    while queue:
        pid, token = queue.pop()
        for child in children.get(pid, ()):
            if child in seen:
                continue
            current = process_identity(child)
            child_token = _token_value(current) if current else None
            if current is None or child_token is None or child_token < token:
                continue
            seen.add(child)
            found.append(current)
            queue.append((child, child_token))
    return found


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
