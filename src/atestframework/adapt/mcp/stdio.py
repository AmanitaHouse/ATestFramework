"""Minimal newline-delimited JSON-RPC stdio transport for restricted discovery.

Optional runtime dependency path — not imported by the framework core runner.
No automatic retries, reconnects, subprocess restarts, fallbacks or post-loss probes.
Timeouts are interruptions, not proof of non-execution. Process exit is not recovery.

The supported Increment 3 execution path is ``open_fixture_stdio_exchange`` only.
``StdioProcessTransport`` remains a reusable low-level primitive and is not an
authorised AmiGent/physical discovery path. Fixture admission requires the
factory seal and validated launch configuration — a forged flag is insufficient.
"""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .evidence_limits import (
    DEFAULT_MAX_TRANSPORT_BYTES,
    BoundedPayload,
    bound_raw_text,
)
from .exchange import (
    McpError,
    McpErrorKind,
    McpInitializeResult,
    McpToolDescriptor,
)
from .protocol import RestrictedMcpSession, TransportBroken, VERIFIED_PROTOCOL_VERSION

# Private seal: only open_fixture_stdio_exchange may construct authorised exchanges.
_FIXTURE_SEAL = object()

# Environment keys that callers must not override via env_extra.
_PROTECTED_FIXTURE_ENV = frozenset({
    "PYTHONPATH",
    "PYTHONHOME",
    "PYTHONEXECUTABLE",
    "PYTHONSAFEPATH",
    "PYTHONNOUSERSITE",
})


def fixture_package_src() -> str:
    """Absolute src root used for the controlled fixture PYTHONPATH."""
    # stdio.py → mcp → adapt → atestframework → src
    return str(Path(__file__).resolve().parents[3])


def fixture_server_command() -> list[str]:
    """Command that launches the deterministic local MCP fixture only."""
    return [
        sys.executable,
        "-c",
        (
            "from atestframework.adapt.mcp.fixture_server import main; "
            "raise SystemExit(main())"
        ),
    ]


def fixture_server_env(
    *,
    mode: str = "success",
    delay: str = "0",
    stderr: str = "",
    extra: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Minimal controlled environment for the fixture server.

    ``extra`` may add non-protected keys only. It cannot replace PYTHONPATH or
    other interpreter import-path controls.
    """
    if extra:
        blocked = sorted(set(extra) & _PROTECTED_FIXTURE_ENV)
        if blocked:
            raise ValueError(
                "fixture env_extra must not override controlled import/executable "
                f"configuration keys: {blocked}"
            )
    src = fixture_package_src()
    env: dict[str, str] = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONUNBUFFERED": "1",
        "PYTHONPATH": src,
        "ATEST_FIXTURE_MODE": str(mode),
        "ATEST_FIXTURE_DELAY": str(delay),
    }
    if os.name == "nt":
        for key in ("SYSTEMROOT", "PATHEXT"):
            if key in os.environ:
                env[key] = os.environ[key]
    if stderr:
        env["ATEST_FIXTURE_STDERR"] = stderr
    if extra:
        env.update(dict(extra))
    # Re-assert protected values after extra merge (defence in depth).
    env["PYTHONPATH"] = src
    return env


def validate_fixture_launch(
    command: Sequence[str],
    env: Mapping[str, str] | None,
) -> None:
    """Refuse launch unless command and PYTHONPATH match the fixture factory."""
    expected_cmd = fixture_server_command()
    if list(command) != expected_cmd:
        raise PermissionError(
            "fixture admission refused: command does not match "
            "fixture_server_command(); forged authorised_fixture is insufficient"
        )
    if env is None:
        raise PermissionError(
            "fixture admission refused: controlled environment required "
            "(cannot inherit production env for authorised fixture)"
        )
    expected_src = fixture_package_src()
    if env.get("PYTHONPATH") != expected_src:
        raise PermissionError(
            "fixture admission refused: PYTHONPATH does not match controlled "
            "fixture import path"
        )
    if env.get("ATEST_FIXTURE_MODE") is None:
        raise PermissionError(
            "fixture admission refused: ATEST_FIXTURE_MODE missing"
        )


@dataclass
class StdioProcessTransport:
    """Low-level ByteTransport over a child process — not an admission path."""

    command: Sequence[str]
    env: Mapping[str, str] | None = None
    cwd: str | Path | None = None
    max_message_bytes: int = DEFAULT_MAX_TRANSPORT_BYTES
    max_pending_stdout: int = 32
    max_stderr_bytes: int = 64_000
    startup_timeout: float = 10.0
    send_timeout: float = 10.0
    shutdown_timeout: float = 5.0
    _proc: subprocess.Popen[bytes] | None = field(default=None, init=False, repr=False)
    _lines: queue.Queue[bytes | None] = field(default_factory=queue.Queue, init=False)
    _stderr_buf: bytearray = field(default_factory=bytearray, init=False)
    _stderr_truncated: bool = field(default=False, init=False)
    _stderr_original: int = field(default=0, init=False)
    _reader_done: threading.Event = field(default_factory=threading.Event, init=False)
    _stdout_fault: str | None = field(default=None, init=False)
    _closed: bool = field(default=False, init=False)
    _started_at: float | None = field(default=None, init=False)
    _first_send_done: bool = field(default=False, init=False)
    _send_cancel: threading.Event = field(default_factory=threading.Event, init=False)

    def start(self) -> None:
        if self._proc is not None:
            raise RuntimeError("process already started")
        if self.env is None:
            env: dict[str, str] | None = None
        else:
            env = dict(self.env)
        self._proc = subprocess.Popen(
            list(self.command),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(self.cwd) if self.cwd else None,
            env=env,
            bufsize=0,
        )
        self._started_at = time.monotonic()
        self._send_cancel.clear()
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()
        if self._proc.poll() is not None:
            raise TransportBroken(
                f"process exited during startup with code {self._proc.returncode}",
                interrupted=True,
            )

    def _read_bounded_line(self, stream: Any) -> tuple[bytes | None, str | None]:
        """Read one NDJSON line; report oversize as soon as the limit is exceeded."""
        buf = bytearray()
        while True:
            chunk = stream.read(1)
            if not chunk:
                if buf:
                    return bytes(buf), "unterminated"
                return None, None
            buf.extend(chunk)
            if len(buf) > self.max_message_bytes:
                # Report immediately with the retained fragment; do not wait for
                # the remainder of an unterminated/oversized line.
                return bytes(buf[: self.max_message_bytes]), "oversized"
            if chunk == b"\n":
                return bytes(buf), None

    def _read_stdout(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        try:
            while True:
                line, fault = self._read_bounded_line(self._proc.stdout)
                if line is None and fault is None:
                    break
                if fault is not None:
                    self._stdout_fault = fault
                    self._lines.put(
                        b"\x00FAULT:"
                        + fault.encode("ascii")
                        + b":"
                        + (line or b"")
                    )
                    # Abandon further reads promptly; close stdout to unblock peers.
                    try:
                        self._proc.stdout.close()
                    except OSError:
                        pass
                    break
                if self._lines.qsize() >= self.max_pending_stdout:
                    self._stdout_fault = "pending_overflow"
                    self._lines.put(b"\x00FAULT:pending_overflow:")
                    break
                self._lines.put(line)
        finally:
            self._lines.put(None)
            self._reader_done.set()

    def _read_stderr(self) -> None:
        assert self._proc is not None and self._proc.stderr is not None
        try:
            while True:
                chunk = self._proc.stderr.read(1024)
                if not chunk:
                    break
                self._stderr_original += len(chunk)
                remaining = self.max_stderr_bytes - len(self._stderr_buf)
                if remaining > 0:
                    self._stderr_buf.extend(chunk[:remaining])
                if len(self._stderr_buf) >= self.max_stderr_bytes or remaining <= 0:
                    if self._stderr_original > self.max_stderr_bytes:
                        self._stderr_truncated = True
        except OSError:
            pass

    def _ensure_started_alive(self) -> None:
        if self._proc is None:
            raise TransportBroken("process not started")
        if not self._first_send_done and self._started_at is not None:
            if time.monotonic() - self._started_at > self.startup_timeout:
                raise TransportBroken(
                    f"startup_timeout={self.startup_timeout}s exceeded before first send",
                    interrupted=True,
                )
        if self._proc.poll() is not None:
            raise TransportBroken(
                f"process exited before send with code {self._proc.returncode}"
            )

    def _write_all(self, data: bytes) -> None:
        """Write the full outbound message; handle short writes."""
        assert self._proc is not None and self._proc.stdin is not None
        view = memoryview(data)
        while len(view):
            if self._send_cancel.is_set():
                raise TransportBroken(
                    "outbound send cancelled after transport failure",
                    interrupted=True,
                )
            written = self._proc.stdin.write(view)
            if written is None:
                # Non-blocking mode unexpectedly — treat as incomplete.
                raise TransportBroken(
                    "short write: stdin write returned None",
                    interrupted=True,
                )
            if written == 0:
                raise BrokenPipeError("short write: zero bytes written to stdin")
            view = view[written:]
        self._proc.stdin.flush()

    def send_line(self, data: bytes) -> None:
        self._ensure_started_alive()
        assert self._proc is not None and self._proc.stdin is not None
        if len(data) > self.max_message_bytes:
            raise TransportBroken(
                f"outbound message exceeds max_message_bytes={self.max_message_bytes}"
            )
        err: list[BaseException] = []
        done = threading.Event()

        def _write() -> None:
            try:
                self._write_all(data)
            except BaseException as e:  # noqa: BLE001
                err.append(e)
            finally:
                done.set()

        thread = threading.Thread(target=_write, daemon=True)
        thread.start()
        if not done.wait(timeout=self.send_timeout):
            # Stop further transmission and shut down the child — do not leave a
            # writer continuing after the transport has reported failure.
            self._send_cancel.set()
            try:
                if self._proc.stdin:
                    self._proc.stdin.close()
            except OSError:
                pass
            self.force_terminate()
            raise TransportBroken(
                f"outbound send exceeded send_timeout={self.send_timeout}s; "
                "writer cancelled and child shutdown requested "
                "(shutdown is not target recovery)",
                interrupted=True,
            )
        self._first_send_done = True
        if err:
            exc = err[0]
            if isinstance(exc, BrokenPipeError):
                raise TransportBroken(f"broken pipe on send: {exc}") from exc
            if isinstance(exc, TransportBroken):
                raise exc
            raise TransportBroken(f"send failed: {exc}") from exc

    def recv_line(self, *, timeout: float | None) -> bytes:
        if self._proc is None:
            raise TransportBroken("process not started")
        try:
            item = self._lines.get(timeout=timeout)
        except queue.Empty as e:
            raise TimeoutError("stdio response timeout") from e
        if item is None:
            code = self._proc.poll()
            raise TransportBroken(
                f"EOF on stdout (process exit code={code})",
                interrupted=True,
            )
        if item.startswith(b"\x00FAULT:"):
            parts = item.split(b":", 2)
            kind = parts[1].decode("ascii", errors="replace") if len(parts) > 1 else "fault"
            fragment = parts[2] if len(parts) > 2 else b""
            raise TransportBroken(
                f"stdout {kind} (max_message_bytes={self.max_message_bytes}; "
                "fragment incomplete/truncated)",
                interrupted=True,
                raw_fragment=fragment,
            )
        return item

    def stderr_text(self) -> str:
        text = bytes(self._stderr_buf).decode("utf-8", errors="replace")
        if self._stderr_truncated:
            return text + "\n…[STDERR_TRUNCATED]"
        return text

    def stderr_diagnostics(self) -> BoundedPayload:
        text = bytes(self._stderr_buf).decode("utf-8", errors="replace")
        if self._stderr_truncated:
            return BoundedPayload(
                value=text + "\n…[STDERR_TRUNCATED]",
                truncated=True,
                original_size=self._stderr_original,
                retained_size=len(self._stderr_buf),
                note=(
                    f"stderr truncated from {self._stderr_original} to "
                    f"{self.max_stderr_bytes} bytes"
                ),
            )
        return bound_raw_text(text, max_chars=self.max_stderr_bytes)

    def pid(self) -> int | None:
        return None if self._proc is None else self._proc.pid

    def poll(self) -> int | None:
        return None if self._proc is None else self._proc.poll()

    def close(self) -> None:
        """Controlled process shutdown. Not target recovery."""
        if self._closed:
            return
        self._closed = True
        self._send_cancel.set()
        if self._proc is None:
            return
        try:
            if self._proc.stdin:
                self._proc.stdin.close()
        except OSError:
            pass
        try:
            self._proc.wait(timeout=self.shutdown_timeout)
        except subprocess.TimeoutExpired:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=self.shutdown_timeout)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                self._proc.wait(timeout=self.shutdown_timeout)

    def force_terminate(self) -> None:
        """Terminate the child; not a target recovery action."""
        self._send_cancel.set()
        if self._proc is None:
            return
        try:
            self._proc.terminate()
        except OSError:
            pass

    def verify_terminated(self, *, wait_s: float | None = None) -> dict[str, Any]:
        """Establish provider process exit by polling returncode (not merely close())."""
        timeout = self.shutdown_timeout if wait_s is None else wait_s
        if self._proc is None:
            return {
                "verified_exited": True,
                "returncode": None,
                "note": "no process object (never started or already cleared)",
            }
        try:
            self._proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                self._proc.kill()
                self._proc.wait(timeout=timeout)
            except (OSError, subprocess.TimeoutExpired):
                pass
        code = self._proc.poll()
        return {
            "verified_exited": code is not None,
            "returncode": code,
            "pid": self._proc.pid,
            "note": "process-exit verified via wait/poll; not target recovery",
        }


@dataclass
class StdioMcpExchange:
    """Low-level ``McpExchange`` over stdio — not authorised by default.

    Use ``open_fixture_stdio_exchange`` / ``AuthorisedFixtureStdioExchange`` for
    Increment 3 discovery admission.
    """

    transport: StdioProcessTransport
    session: RestrictedMcpSession | None = None
    _started: bool = False

    @property
    def authorised_fixture(self) -> bool:
        return False

    def start(self) -> None:
        if self._started:
            return
        self.transport.start()
        self.session = RestrictedMcpSession(
            transport=self.transport,
            max_message_bytes=self.transport.max_message_bytes,
            default_timeout=max(1.0, self.transport.startup_timeout),
        )
        self._started = True

    def _require(self) -> RestrictedMcpSession:
        if self.session is None:
            self.start()
        assert self.session is not None
        return self.session

    def _wrap_transport(self, fn: Any) -> Any:
        try:
            return fn()
        except TransportBroken as e:
            unavailable = ()
            raw = None
            if e.raw_fragment is not None:
                text = (
                    e.raw_fragment.decode("utf-8", errors="replace")
                    if isinstance(e.raw_fragment, bytes)
                    else str(e.raw_fragment)
                )
                raw = bound_raw_text(text)
                if raw.truncated or "incomplete" in str(e).lower() or "truncated" in str(e).lower():
                    unavailable = ("complete_response",)
            else:
                unavailable = ("complete_response",)
            raise McpError(
                str(e),
                interrupted=True,
                error_kind=McpErrorKind.INTERRUPTED,
                raw_evidence=raw,
                stderr_diagnostics=self.transport.stderr_diagnostics(),
                unavailable_material=unavailable,
            ) from e

    def initialize(self) -> McpInitializeResult:
        return self._wrap_transport(lambda: self._require().initialize())

    def list_tools(self) -> tuple[McpToolDescriptor, ...]:
        return self._wrap_transport(lambda: self._require().list_tools())

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        return self._wrap_transport(lambda: self._require().call_tool(name, arguments))

    def request_count(self) -> int:
        return 0 if self.session is None else self.session.request_count()

    def ordinary_request_count_after_hold(self) -> int:
        return (
            0
            if self.session is None
            else self.session.ordinary_request_count_after_hold()
        )

    def mark_held(self) -> None:
        self._require().mark_held()

    def is_terminal(self) -> bool:
        return bool(self.session and self.session.is_terminal())

    def is_held(self) -> bool:
        return bool(self.session and self.session.is_held())

    def close(self) -> None:
        """Safe shutdown of the child process. Not target recovery."""
        if self.session is not None:
            self.session.close()
        else:
            self.transport.close()


@dataclass
class AuthorisedFixtureStdioExchange(StdioMcpExchange):
    """Authorised Increment 3 fixture exchange — factory construction only."""

    _seal: object = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self._seal is not _FIXTURE_SEAL:
            raise PermissionError(
                "AuthorisedFixtureStdioExchange requires open_fixture_stdio_exchange; "
                "forged construction is refused"
            )
        validate_fixture_launch(self.transport.command, self.transport.env)

    @property
    def authorised_fixture(self) -> bool:
        try:
            validate_fixture_launch(self.transport.command, self.transport.env)
        except PermissionError:
            return False
        return self._seal is _FIXTURE_SEAL

    def start(self) -> None:
        # Re-validate immediately before process start.
        validate_fixture_launch(self.transport.command, self.transport.env)
        super().start()


def is_authorised_fixture_exchange(exchange: Any) -> bool:
    """True only for factory-built fixture exchanges with valid launch config."""
    return isinstance(exchange, AuthorisedFixtureStdioExchange) and bool(
        getattr(exchange, "authorised_fixture", False)
    )


def open_fixture_stdio_exchange(
    *,
    mode: str = "success",
    delay: str = "0",
    stderr: str = "",
    max_message_bytes: int = DEFAULT_MAX_TRANSPORT_BYTES,
    max_stderr_bytes: int = 64_000,
    startup_timeout: float = 10.0,
    send_timeout: float = 10.0,
    shutdown_timeout: float = 5.0,
    env_extra: Mapping[str, str] | None = None,
) -> AuthorisedFixtureStdioExchange:
    """Authorised Increment 3 path: deterministic host-local fixture only.

    Validates launch configuration before starting the process. Does not launch
    AmiGent. Does not admit physical targets.
    """
    command = fixture_server_command()
    env = fixture_server_env(mode=mode, delay=delay, stderr=stderr, extra=env_extra)
    validate_fixture_launch(command, env)
    transport = StdioProcessTransport(
        command=command,
        env=env,
        max_message_bytes=max_message_bytes,
        max_stderr_bytes=max_stderr_bytes,
        startup_timeout=startup_timeout,
        send_timeout=send_timeout,
        shutdown_timeout=shutdown_timeout,
    )
    exchange = AuthorisedFixtureStdioExchange(
        transport=transport,
        _seal=_FIXTURE_SEAL,
    )
    exchange.start()
    return exchange


__all__ = [
    "AuthorisedFixtureStdioExchange",
    "StdioMcpExchange",
    "StdioProcessTransport",
    "fixture_package_src",
    "fixture_server_command",
    "fixture_server_env",
    "is_authorised_fixture_exchange",
    "open_fixture_stdio_exchange",
    "validate_fixture_launch",
    "VERIFIED_PROTOCOL_VERSION",
]
