"""Minimal newline-delimited JSON-RPC stdio transport for restricted discovery.

Optional runtime dependency path — not imported by the framework core runner.
No automatic retries, reconnects, subprocess restarts, fallbacks or post-loss probes.
Timeouts are interruptions, not proof of non-execution. Process exit is not recovery.

The supported Increment 3 execution path is ``open_fixture_stdio_exchange`` only.
``StdioProcessTransport`` remains a reusable internal primitive; arbitrary commands
are not an authorised AmiGent/physical admission path.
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

# Sentinel: env=None means inherit; env={} means controlled empty environment.
_ENV_INHERIT = object()


@dataclass
class StdioProcessTransport:
    """ByteTransport over a child process stdin/stdout with bounded drains."""

    command: Sequence[str]
    env: Mapping[str, str] | None = None
    cwd: str | Path | None = None
    max_message_bytes: int = DEFAULT_MAX_TRANSPORT_BYTES
    max_pending_stdout: int = 32
    max_stderr_bytes: int = 64_000
    # Wall-clock bound from start() until the child is confirmed alive and
    # ready for the first send. Not an AmiGent readiness probe.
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

    def start(self) -> None:
        if self._proc is not None:
            raise RuntimeError("process already started")
        # None → inherit production env; explicit mapping (including {}) → use as-is.
        if self.env is None:
            env: dict[str, str] | None = None  # inherit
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
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()
        # startup_timeout: child must still be alive after spawn before first I/O.
        if self._proc.poll() is not None:
            raise TransportBroken(
                f"process exited during startup with code {self._proc.returncode}",
                interrupted=True,
            )

    def _read_bounded_line(self, stream: Any) -> tuple[bytes | None, str | None]:
        """Read one NDJSON line, enforcing max_message_bytes during accumulation.

        Returns (line_including_newline, fault). fault is set for oversized or
        unterminated messages; line may be a truncated fragment for evidence.
        """
        buf = bytearray()
        while True:
            chunk = stream.read(1)
            if not chunk:
                if buf:
                    return bytes(buf), "unterminated"
                return None, None
            buf.extend(chunk)
            if len(buf) > self.max_message_bytes:
                # Drain to newline/EOF without retaining the oversize body.
                while True:
                    more = stream.read(1)
                    if not more or more == b"\n":
                        break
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
                    # Queue a sentinel fault marker then stop.
                    self._lines.put(b"\x00FAULT:" + fault.encode("ascii") + b":" + (line or b""))
                    break
                # Bound pending stdout buffering.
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
                assert self._proc is not None and self._proc.stdin is not None
                self._proc.stdin.write(data)
                self._proc.stdin.flush()
            except BaseException as e:  # noqa: BLE001
                err.append(e)
            finally:
                done.set()

        thread = threading.Thread(target=_write, daemon=True)
        thread.start()
        if not done.wait(timeout=self.send_timeout):
            raise TransportBroken(
                f"outbound send exceeded send_timeout={self.send_timeout}s",
                interrupted=True,
            )
        self._first_send_done = True
        if err:
            exc = err[0]
            if isinstance(exc, BrokenPipeError):
                raise TransportBroken(f"broken pipe on send: {exc}") from exc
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
            # fault:kind:fragment
            parts = item.split(b":", 2)
            kind = parts[1].decode("ascii", errors="replace") if len(parts) > 1 else "fault"
            fragment = parts[2] if len(parts) > 2 else b""
            raise TransportBroken(
                f"stdout {kind} (max_message_bytes={self.max_message_bytes})",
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
        if self._proc is None:
            return
        self._proc.terminate()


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
    """Minimal controlled environment for the fixture server (not production inherit)."""
    # stdio.py → mcp → adapt → atestframework → src
    src = str(Path(__file__).resolve().parents[3])
    env: dict[str, str] = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONUNBUFFERED": "1",
        "PYTHONPATH": src,
        "ATEST_FIXTURE_MODE": mode,
        "ATEST_FIXTURE_DELAY": delay,
    }
    if os.name == "nt":
        for key in ("SYSTEMROOT", "PATHEXT"):
            if key in os.environ:
                env[key] = os.environ[key]
    if stderr:
        env["ATEST_FIXTURE_STDERR"] = stderr
    if extra:
        env.update(dict(extra))
    return env


@dataclass
class StdioMcpExchange:
    """``McpExchange`` backed by RestrictedMcpSession over stdio.

    Only exchanges constructed via ``open_fixture_stdio_exchange`` set
    ``authorised_fixture=True`` and are admitted by the Increment 3 adapter path.
    """

    transport: StdioProcessTransport
    session: RestrictedMcpSession | None = None
    authorised_fixture: bool = False
    _started: bool = False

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
            raise McpError(
                str(e),
                interrupted=True,
                error_kind=McpErrorKind.INTERRUPTED,
                raw_evidence=(
                    bound_raw_text(
                        e.raw_fragment.decode("utf-8", errors="replace")
                        if isinstance(e.raw_fragment, bytes)
                        else str(e.raw_fragment)
                    )
                    if e.raw_fragment is not None
                    else None
                ),
                stderr_diagnostics=self.transport.stderr_diagnostics(),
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

    def close(self) -> None:
        """Safe shutdown of the child process. Not target recovery."""
        if self.session is not None:
            self.session.close()
        else:
            self.transport.close()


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
) -> StdioMcpExchange:
    """Authorised Increment 3 path: deterministic host-local fixture only.

    Does not launch AmiGent. Does not admit physical targets.
    """
    transport = StdioProcessTransport(
        command=fixture_server_command(),
        env=fixture_server_env(mode=mode, delay=delay, stderr=stderr, extra=env_extra),
        max_message_bytes=max_message_bytes,
        max_stderr_bytes=max_stderr_bytes,
        startup_timeout=startup_timeout,
        send_timeout=send_timeout,
        shutdown_timeout=shutdown_timeout,
    )
    exchange = StdioMcpExchange(transport=transport, authorised_fixture=True)
    exchange.start()
    return exchange


# Re-export for documentation clarity.
__all__ = [
    "StdioProcessTransport",
    "StdioMcpExchange",
    "fixture_server_command",
    "fixture_server_env",
    "open_fixture_stdio_exchange",
    "VERIFIED_PROTOCOL_VERSION",
]
