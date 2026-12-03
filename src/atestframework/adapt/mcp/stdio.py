"""Minimal newline-delimited JSON-RPC stdio transport for restricted discovery.

Optional runtime dependency path — not imported by the framework core runner.
No automatic retries, reconnects, subprocess restarts, fallbacks or post-loss probes.
Timeouts are interruptions, not proof of non-execution. Process exit is not recovery.
"""

from __future__ import annotations

import os
import queue
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

from .exchange import (
    McpError,
    McpErrorKind,
    McpInitializeResult,
    McpToolDescriptor,
)
from .protocol import RestrictedMcpSession, TransportBroken


@dataclass
class StdioProcessTransport:
    """ByteTransport over a child process stdin/stdout with stderr drain."""

    command: Sequence[str]
    env: dict[str, str] | None = None
    cwd: str | Path | None = None
    max_message_bytes: int = 256_000
    startup_timeout: float = 10.0
    _proc: subprocess.Popen[bytes] | None = field(default=None, init=False, repr=False)
    _lines: queue.Queue[bytes | None] = field(default_factory=queue.Queue, init=False)
    _stderr_chunks: list[bytes] = field(default_factory=list, init=False)
    _reader_done: threading.Event = field(default_factory=threading.Event, init=False)
    _closed: bool = field(default=False, init=False)

    def start(self) -> None:
        if self._proc is not None:
            raise RuntimeError("process already started")
        env = os.environ.copy()
        if self.env:
            # Replace entirely for controlled runs when provided as full env.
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
        threading.Thread(target=self._read_stdout, daemon=True).start()
        threading.Thread(target=self._read_stderr, daemon=True).start()

    def _read_stdout(self) -> None:
        assert self._proc is not None and self._proc.stdout is not None
        try:
            while True:
                line = self._proc.stdout.readline()
                if not line:
                    break
                self._lines.put(line)
        finally:
            self._lines.put(None)
            self._reader_done.set()

    def _read_stderr(self) -> None:
        assert self._proc is not None and self._proc.stderr is not None
        try:
            while True:
                # readline returns available data without waiting for a full block.
                chunk = self._proc.stderr.readline()
                if not chunk:
                    break
                self._stderr_chunks.append(chunk)
        except OSError:
            pass

    def send_line(self, data: bytes) -> None:
        if self._proc is None or self._proc.stdin is None:
            raise TransportBroken("process not started")
        if self._proc.poll() is not None:
            raise TransportBroken(
                f"process exited before send with code {self._proc.returncode}"
            )
        if len(data) > self.max_message_bytes:
            raise TransportBroken(
                f"outbound message exceeds max_message_bytes={self.max_message_bytes}"
            )
        try:
            self._proc.stdin.write(data)
            self._proc.stdin.flush()
        except BrokenPipeError as e:
            raise TransportBroken(f"broken pipe on send: {e}") from e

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
        if len(item) > self.max_message_bytes:
            raise TransportBroken(
                f"inbound message exceeds max_message_bytes={self.max_message_bytes}"
            )
        return item

    def stderr_text(self) -> str:
        return b"".join(self._stderr_chunks).decode("utf-8", errors="replace")

    def pid(self) -> int | None:
        return None if self._proc is None else self._proc.pid

    def poll(self) -> int | None:
        return None if self._proc is None else self._proc.poll()

    def close(self) -> None:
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
            self._proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                self._proc.wait(timeout=5)

    def force_terminate(self) -> None:
        """Terminate the child; not a target recovery action."""
        if self._proc is None:
            return
        self._proc.terminate()


@dataclass
class StdioMcpExchange:
    """``McpExchange`` backed by RestrictedMcpSession over stdio."""

    transport: StdioProcessTransport
    session: RestrictedMcpSession | None = None
    _started: bool = False

    def start(self) -> None:
        if self._started:
            return
        self.transport.start()
        self.session = RestrictedMcpSession(transport=self.transport)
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

    def close(self) -> None:
        if self.session is not None:
            self.session.close()
        else:
            self.transport.close()
