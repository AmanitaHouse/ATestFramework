"""Restricted MCP client protocol handling (no transport I/O).

Uses newline-delimited JSON-RPC messages. Supports initialise, initialized
notification, tools/list and tools/call only. Distinguishes JSON-RPC errors,
MCP tool-result errors (isError) and transport interruption.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from .baseline_extract import BaselineExtraction, extract_baseline_or_error
from .exchange import (
    McpError,
    McpErrorKind,
    McpInitializeResult,
    McpToolDescriptor,
)
from .jsonrpc import JsonRpcError, JsonRpcRequest, build_request, parse_json_line, parse_response

# Captured AmiGent negotiation reference (PR #10).
VERIFIED_PROTOCOL_VERSION = "2025-06-18"
CLIENT_INFO = {"name": "atestframework-restricted", "version": "0.1.0a3"}


class TransportBroken(Exception):
    """Underlying byte stream failed (EOF, process exit, timeout, malformed)."""

    def __init__(self, message: str, *, interrupted: bool = True) -> None:
        super().__init__(message)
        self.interrupted = interrupted


class ByteTransport(Protocol):
    def send_line(self, data: bytes) -> None: ...

    def recv_line(self, *, timeout: float | None) -> bytes: ...

    def close(self) -> None: ...


@dataclass
class RestrictedMcpSession:
    """Stateful restricted MCP client over a ByteTransport."""

    transport: ByteTransport
    max_message_bytes: int = 256_000
    default_timeout: float = 30.0
    _next_id: int = 1
    _initialized: bool = False
    _held: bool = False
    _request_count: int = 0
    _ordinary_after_hold: int = 0
    stderr_capture: list[str] = field(default_factory=list)

    def mark_held(self) -> None:
        self._held = True

    def request_count(self) -> int:
        return self._request_count

    def ordinary_request_count_after_hold(self) -> int:
        return self._ordinary_after_hold

    def _next(self) -> int:
        rid = self._next_id
        self._next_id += 1
        return rid

    def _transact(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
        notification: bool = False,
    ) -> Any:
        if self._held and method == "tools/call":
            self._ordinary_after_hold += 1
            raise McpError(
                "AMIGENT_TESTING_ERR=held session held after uncertainty; "
                "ordinary tools/call refused",
                error_kind=McpErrorKind.TOOL_ERROR,
            )
        self._request_count += 1
        request_id = None if notification else self._next()
        req = build_request(
            method,
            request_id=request_id,
            params=params,
            notification=notification,
        )
        try:
            self.transport.send_line(req.encode_line())
        except Exception as e:  # noqa: BLE001
            raise TransportBroken(f"send failed: {e}") from e
        if notification:
            return None
        try:
            line = self.transport.recv_line(timeout=timeout or self.default_timeout)
        except TimeoutError as e:
            # Timeout is not proof the operation was not executed.
            raise TransportBroken(
                f"response timeout for {method} id={request_id}: {e}",
                interrupted=True,
            ) from e
        except Exception as e:  # noqa: BLE001
            raise TransportBroken(f"recv failed for {method}: {e}") from e
        try:
            obj = parse_json_line(line, max_bytes=self.max_message_bytes)
            response = parse_response(obj, expected_id=request_id)
        except JsonRpcError as e:
            raise McpError(
                str(e),
                code=e.code,
                data=e.data,
                error_kind=McpErrorKind.PROTOCOL_ERROR,
            ) from e
        if response.error is not None:
            # JSON-RPC error — not a tool_error envelope.
            msg = str(response.error.get("message") or response.error)
            raise McpError(
                msg,
                code=response.error.get("code"),
                data=response.error.get("data"),
                error_kind=McpErrorKind.PROTOCOL_ERROR,
            )
        return response.result

    def _as_mcp(self, fn: Any) -> Any:
        try:
            return fn()
        except TransportBroken as e:
            raise McpError(
                str(e),
                interrupted=True,
                error_kind=McpErrorKind.INTERRUPTED,
            ) from e

    def initialize(self) -> McpInitializeResult:
        def _do() -> McpInitializeResult:
            result = self._transact(
                "initialize",
                {
                    "protocolVersion": VERIFIED_PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": CLIENT_INFO,
                },
            )
            if not isinstance(result, dict):
                raise McpError(
                    "initialize result must be an object",
                    error_kind=McpErrorKind.PROTOCOL_ERROR,
                )
            self._transact("notifications/initialized", notification=True)
            self._initialized = True
            server = result.get("serverInfo") or {}
            if not isinstance(server, dict):
                server = {}
            return McpInitializeResult(
                protocol_version=str(result.get("protocolVersion") or ""),
                server_name=str(server.get("name") or ""),
                # MCP SDK / FastMCP version — not AmiGent package identity.
                server_version=str(server.get("version") or ""),
                instructions=str(result.get("instructions") or ""),
                capabilities=dict(result.get("capabilities") or {}),
                testing_mode=None,
                read_only_mode=None,
            )

        return self._as_mcp(_do)

    def list_tools(self) -> tuple[McpToolDescriptor, ...]:
        if not self._initialized:
            raise McpError(
                "list_tools before initialize",
                error_kind=McpErrorKind.PROTOCOL_ERROR,
            )

        def _do() -> tuple[McpToolDescriptor, ...]:
            result = self._transact("tools/list")
            tools_raw = (result or {}).get("tools") if isinstance(result, dict) else None
            if not isinstance(tools_raw, list):
                raise McpError(
                    "tools/list result.tools must be a list",
                    error_kind=McpErrorKind.PROTOCOL_ERROR,
                )
            out: list[McpToolDescriptor] = []
            for item in tools_raw:
                if not isinstance(item, dict) or "name" not in item:
                    raise McpError(
                        "invalid tool descriptor",
                        error_kind=McpErrorKind.PROTOCOL_ERROR,
                    )
                out.append(
                    McpToolDescriptor(
                        name=str(item["name"]),
                        description=str(item.get("description") or ""),
                        input_schema=dict(item.get("inputSchema") or {}),
                        annotations=dict(item.get("annotations") or {}),
                    )
                )
            return tuple(out)

        return self._as_mcp(_do)

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        if not self._initialized:
            raise McpError(
                "call_tool before initialize",
                error_kind=McpErrorKind.PROTOCOL_ERROR,
            )

        def _do() -> Any:
            result = self._transact(
                "tools/call",
                {"name": name, "arguments": dict(arguments or {})},
            )
            if not isinstance(result, dict):
                raise McpError(
                    "tools/call result must be an object envelope",
                    error_kind=McpErrorKind.PROTOCOL_ERROR,
                )
            # MCP tool errors are isError envelopes, not JSON-RPC errors.
            if result.get("isError"):
                extraction = extract_baseline_or_error(result)
                raise McpError(
                    extraction.error_text or "tool error without text",
                    error_kind=McpErrorKind.TOOL_ERROR,
                )
            return result

        return self._as_mcp(_do)

    def call_baseline(
        self, arguments: dict[str, Any] | None = None
    ) -> BaselineExtraction:
        envelope = self.call_tool("amiga_baseline", arguments)
        return extract_baseline_or_error(envelope)

    def close(self) -> None:
        try:
            self.transport.close()
        except Exception:  # noqa: BLE001
            pass


def encode_request_line(req: JsonRpcRequest) -> bytes:
    return req.encode_line()
