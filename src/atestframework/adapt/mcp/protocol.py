"""Restricted MCP client protocol handling (no transport I/O).

Uses newline-delimited JSON-RPC messages. Supports initialise, initialized
notification, tools/list and restricted tools/call (``amiga_baseline`` and
argument-gated ``amiga_list`` on ``RAM:`` and defaults-only
``amiga_screen_text``). Distinguishes JSON-RPC errors, MCP tool-result errors
(isError) and transport interruption. Terminal session failure auto-holds the
session.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

from .baseline_extract import (
    BaselineExtraction,
    BaselineExtractionError,
    extract_baseline_or_error,
)
from .evidence_limits import bound_jsonable, bound_raw_text
from .exchange import (
    McpError,
    McpErrorKind,
    McpInitializeResult,
    McpToolDescriptor,
)
from .jsonrpc import (
    JsonRpcError,
    JsonRpcRequest,
    build_request,
    parse_json_line,
    parse_response,
)
from .list_extract import ListExtraction, ListExtractionError, extract_list_or_error
from .screen_text_extract import (
    ScreenTextExtraction,
    ScreenTextExtractionError,
    extract_screen_text_or_error,
)
from .tool_hold import tool_error_requires_terminal_hold

# Captured AmiGent negotiation reference (PR #10).
VERIFIED_PROTOCOL_VERSION = "2025-06-18"
CLIENT_INFO = {"name": "atestframework-restricted", "version": "0.1.0a4"}
ADMITTED_TOOL = "amiga_baseline"  # legacy alias for baseline-only callers
ADMITTED_TOOLS = frozenset(
    {"amiga_baseline", "amiga_list", "amiga_screen_text"}
)


class TransportBroken(Exception):
    """Underlying byte stream failed (EOF, process exit, timeout, malformed)."""

    def __init__(
        self,
        message: str,
        *,
        interrupted: bool = True,
        raw_fragment: bytes | str | None = None,
    ) -> None:
        super().__init__(message)
        self.interrupted = interrupted
        self.raw_fragment = raw_fragment


class ByteTransport(Protocol):
    def send_line(self, data: bytes) -> None: ...

    def recv_line(self, *, timeout: float | None) -> bytes: ...

    def close(self) -> None: ...


@dataclass
class RestrictedMcpSession:
    """Stateful restricted MCP client over a ByteTransport.

    After transport interruption, protocol corruption or uncertain response
    handling, the session enters a terminal unusable state. ``close()`` is a
    safe process shutdown, not target recovery. No automatic restart/reconnect.
    """

    transport: ByteTransport
    max_message_bytes: int = 256_000
    default_timeout: float = 30.0
    _next_id: int = 1
    _initialized: bool = False
    _held: bool = False
    _terminal: bool = False
    _request_count: int = 0
    _ordinary_after_hold: int = 0
    stderr_capture: list[str] = field(default_factory=list)
    _last_raw_fragment: bytes | str | None = field(default=None, repr=False)

    def mark_held(self) -> None:
        self._held = True

    def is_terminal(self) -> bool:
        return self._terminal

    def is_held(self) -> bool:
        return self._held or self._terminal

    def request_count(self) -> int:
        return self._request_count

    def ordinary_request_count_after_hold(self) -> int:
        return self._ordinary_after_hold

    def _enter_terminal(self, *, reason: str = "") -> None:
        del reason
        self._terminal = True
        self._held = True

    def _next(self) -> int:
        rid = self._next_id
        self._next_id += 1
        return rid

    def _stderr_bound(self) -> Any:
        getter = getattr(self.transport, "stderr_diagnostics", None)
        if callable(getter):
            return getter()
        text_fn = getattr(self.transport, "stderr_text", None)
        if callable(text_fn):
            return bound_raw_text(text_fn())
        return None

    def _raw_from_fragment(self, fragment: bytes | str | None) -> Any:
        if fragment is None:
            return None
        if isinstance(fragment, bytes):
            try:
                text = fragment.decode("utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                text = repr(fragment)
            return bound_raw_text(text)
        return bound_raw_text(fragment)

    def _guard_session(self, *, method: str) -> None:
        # Terminal / auto-hold refuses metadata reassessment as well as tools/call.
        if self._terminal or self._held:
            self._ordinary_after_hold += 1
            raise McpError(
                "AMIGENT_TESTING_ERR=held session terminal/unusable after "
                f"uncertainty; {method} refused (safe shutdown is not recovery)",
                error_kind=McpErrorKind.TOOL_ERROR,
            )

    def _transact(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        timeout: float | None = None,
        notification: bool = False,
    ) -> Any:
        self._guard_session(method=method)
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
        except TransportBroken as e:
            self._enter_terminal(reason=str(e))
            raise
        except Exception as e:  # noqa: BLE001
            self._enter_terminal(reason=str(e))
            raise TransportBroken(f"send failed: {e}") from e
        if notification:
            return None
        try:
            line = self.transport.recv_line(timeout=timeout or self.default_timeout)
        except TimeoutError as e:
            # Timeout is not proof the operation was not executed.
            self._enter_terminal(reason="timeout")
            raise TransportBroken(
                f"response timeout for {method} id={request_id}: {e}",
                interrupted=True,
            ) from e
        except TransportBroken as e:
            self._enter_terminal(reason=str(e))
            raise
        except Exception as e:  # noqa: BLE001
            self._enter_terminal(reason=str(e))
            raise TransportBroken(f"recv failed for {method}: {e}") from e
        try:
            obj = parse_json_line(line, max_bytes=self.max_message_bytes)
        except JsonRpcError as e:
            self._enter_terminal(reason=str(e))
            self._last_raw_fragment = e.raw_fragment or line
            raise McpError(
                str(e),
                code=e.code,
                data=e.data,
                error_kind=McpErrorKind.PROTOCOL_ERROR,
                raw_evidence=self._raw_from_fragment(e.raw_fragment or line),
                stderr_diagnostics=self._stderr_bound(),
                unavailable_material=(
                    ("complete_response",)
                    if e.raw_fragment is None and not line
                    else ("complete_valid_response",)
                ),
            ) from e
        try:
            response = parse_response(obj, expected_id=request_id)
        except JsonRpcError as e:
            # Correlation / validation failure — preserve the parsed object.
            self._enter_terminal(reason=str(e))
            raise McpError(
                str(e),
                code=e.code,
                data=e.data,
                error_kind=McpErrorKind.PROTOCOL_ERROR,
                raw_evidence=bound_jsonable(obj),
                stderr_diagnostics=self._stderr_bound(),
                unavailable_material=("correlated_response",),
            ) from e
        if response.error is not None:
            # JSON-RPC error — not a tool_error envelope; treat as terminal.
            self._enter_terminal(reason="jsonrpc error")
            msg = str(response.error.get("message") or response.error)
            raise McpError(
                msg,
                code=response.error.get("code"),
                data=response.error.get("data"),
                error_kind=McpErrorKind.PROTOCOL_ERROR,
                raw_evidence=bound_jsonable(
                    {"jsonrpc_error": response.error, "id": response.id}
                ),
                stderr_diagnostics=self._stderr_bound(),
            )
        return response.result

    def _as_mcp(self, fn: Any) -> Any:
        try:
            return fn()
        except TransportBroken as e:
            self._enter_terminal(reason=str(e))
            unavailable: list[str] = []
            if e.raw_fragment is None:
                unavailable.append("complete_response")
            raise McpError(
                str(e),
                interrupted=True,
                error_kind=McpErrorKind.INTERRUPTED,
                raw_evidence=self._raw_from_fragment(e.raw_fragment),
                stderr_diagnostics=self._stderr_bound(),
                unavailable_material=tuple(unavailable),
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
                self._enter_terminal(reason="initialize type")
                raise McpError(
                    "initialize result must be an object",
                    error_kind=McpErrorKind.PROTOCOL_ERROR,
                    raw_evidence=bound_jsonable(result),
                )
            if "protocolVersion" not in result:
                self._enter_terminal(reason="missing protocol")
                raise McpError(
                    "initialize result missing required protocolVersion",
                    error_kind=McpErrorKind.PROTOCOL_ERROR,
                    raw_evidence=bound_jsonable(result),
                )
            protocol = result.get("protocolVersion")
            if type(protocol) is not str or not protocol.strip():  # noqa: E721
                self._enter_terminal(reason="bad protocol type")
                raise McpError(
                    "initialize protocolVersion must be a non-empty string",
                    error_kind=McpErrorKind.PROTOCOL_ERROR,
                    raw_evidence=bound_jsonable(result),
                )
            if protocol != VERIFIED_PROTOCOL_VERSION:
                self._enter_terminal(reason="unsupported protocol")
                raise McpError(
                    f"unsupported protocolVersion {protocol!r}; verified "
                    f"reference is {VERIFIED_PROTOCOL_VERSION!r}",
                    error_kind=McpErrorKind.PROTOCOL_ERROR,
                    raw_evidence=bound_jsonable(result),
                )
            server = result.get("serverInfo")
            if not isinstance(server, dict):
                self._enter_terminal(reason="serverInfo")
                raise McpError(
                    "initialize result missing required serverInfo object",
                    error_kind=McpErrorKind.PROTOCOL_ERROR,
                    raw_evidence=bound_jsonable(result),
                )
            name = server.get("name")
            if type(name) is not str or not name.strip():  # noqa: E721
                self._enter_terminal(reason="server name")
                raise McpError(
                    "initialize serverInfo.name must be a non-empty string",
                    error_kind=McpErrorKind.PROTOCOL_ERROR,
                    raw_evidence=bound_jsonable(result),
                )
            # Negotiate only after required fields and protocol are validated.
            self._transact("notifications/initialized", notification=True)
            self._initialized = True
            version = server.get("version")
            return McpInitializeResult(
                protocol_version=protocol,
                server_name=name,
                # MCP SDK / FastMCP version — not AmiGent package identity.
                server_version=str(version) if version is not None else "",
                instructions=str(result.get("instructions") or ""),
                capabilities=(
                    dict(result.get("capabilities") or {})
                    if isinstance(result.get("capabilities"), dict)
                    else {}
                ),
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
            if not isinstance(result, dict):
                self._enter_terminal(reason="tools/list type")
                raise McpError(
                    "tools/list result must be an object",
                    error_kind=McpErrorKind.PROTOCOL_ERROR,
                    raw_evidence=bound_jsonable(result),
                )
            tools_raw = result.get("tools")
            if not isinstance(tools_raw, list):
                self._enter_terminal(reason="tools type")
                raise McpError(
                    "tools/list result.tools must be a list",
                    error_kind=McpErrorKind.PROTOCOL_ERROR,
                    raw_evidence=bound_jsonable(result),
                )
            out: list[McpToolDescriptor] = []
            seen: set[str] = set()
            for item in tools_raw:
                if not isinstance(item, dict):
                    self._enter_terminal(reason="tool descriptor")
                    raise McpError(
                        "invalid tool descriptor: not an object",
                        error_kind=McpErrorKind.PROTOCOL_ERROR,
                        raw_evidence=bound_jsonable(result),
                    )
                if "name" not in item or type(item["name"]) is not str or not item["name"]:
                    self._enter_terminal(reason="tool name")
                    raise McpError(
                        "invalid tool descriptor: name must be a non-empty string",
                        error_kind=McpErrorKind.PROTOCOL_ERROR,
                        raw_evidence=bound_jsonable(result),
                    )
                name = item["name"]
                if name in seen:
                    self._enter_terminal(reason="duplicate tool")
                    raise McpError(
                        f"ambiguous tools/list: duplicate tool name {name!r}",
                        error_kind=McpErrorKind.PROTOCOL_ERROR,
                        raw_evidence=bound_jsonable(result),
                    )
                seen.add(name)
                schema = item.get("inputSchema")
                if schema is None:
                    schema = {}
                if not isinstance(schema, dict):
                    self._enter_terminal(reason="schema")
                    raise McpError(
                        f"invalid tool descriptor {name!r}: inputSchema must be object",
                        error_kind=McpErrorKind.PROTOCOL_ERROR,
                        raw_evidence=bound_jsonable(result),
                    )
                annotations = item.get("annotations")
                if annotations is None:
                    annotations = {}
                if not isinstance(annotations, dict):
                    self._enter_terminal(reason="annotations")
                    raise McpError(
                        f"invalid tool descriptor {name!r}: annotations must be object",
                        error_kind=McpErrorKind.PROTOCOL_ERROR,
                        raw_evidence=bound_jsonable(result),
                    )
                out.append(
                    McpToolDescriptor(
                        name=name,
                        description=str(item.get("description") or ""),
                        input_schema=dict(schema),
                        annotations=dict(annotations),
                    )
                )
            return tuple(out)

        return self._as_mcp(_do)

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        """Transmit only an admitted restricted tool after argument gating."""
        if not self._initialized:
            raise McpError(
                "call_tool before initialize",
                error_kind=McpErrorKind.PROTOCOL_ERROR,
            )
        args = dict(arguments or {})
        machine = args.get("machine")
        if type(machine) is not str or not machine.strip():  # noqa: E721
            raise McpError(
                "restricted session requires explicit non-empty machine selector "
                "before transmission",
                error_kind=McpErrorKind.PROTOCOL_ERROR,
            )
        # Admission boundary: no unrestricted provider tool forwarding.
        # Lazy import avoids mcp ↔ amigent package circular initialisation.
        from atestframework.adapt.amigent.admission import assess_operation_admission

        decision = assess_operation_admission(
            name, args, require_machine=str(machine)
        )
        if not decision.admitted:
            raise McpError(
                f"restricted session refuses non-allowlisted tool {name!r} "
                f"before transmission; {decision.reason}",
                error_kind=McpErrorKind.PROTOCOL_ERROR,
            )
        if decision.normalised_arguments is not None:
            args = dict(decision.normalised_arguments)

        def _do() -> Any:
            result = self._transact(
                "tools/call",
                {"name": name, "arguments": args},
            )
            if not isinstance(result, dict):
                self._enter_terminal(reason="call result type")
                raise McpError(
                    "tools/call result must be an object envelope",
                    error_kind=McpErrorKind.PROTOCOL_ERROR,
                    raw_evidence=bound_jsonable(result),
                )
            try:
                if "isError" in result and type(result["isError"]) is not bool:
                    self._enter_terminal(reason="isError type")
                    raise McpError(
                        "tools/call isError must be a Boolean when supplied",
                        error_kind=McpErrorKind.PROTOCOL_ERROR,
                        raw_evidence=bound_jsonable(result),
                    )
                if result.get("isError") is True:
                    if name == "amiga_list":
                        extraction_err = extract_list_or_error(result)
                        err_text = extraction_err.error_text or "tool error without text"
                        raw_ev = extraction_err.raw_preserved
                    elif name == "amiga_screen_text":
                        extraction_err = extract_screen_text_or_error(result)
                        err_text = extraction_err.error_text or "tool error without text"
                        raw_ev = extraction_err.raw_preserved
                    else:
                        extraction = extract_baseline_or_error(result)
                        err_text = extraction.error_text or "tool error without text"
                        raw_ev = extraction.raw_preserved
                    if tool_error_requires_terminal_hold(err_text):
                        self._enter_terminal(reason="tool_error_hold")
                    raise McpError(
                        err_text,
                        error_kind=McpErrorKind.TOOL_ERROR,
                        raw_evidence=raw_ev,
                        stderr_diagnostics=self._stderr_bound(),
                    )
                # Successful envelope — validate extractability for ambiguity.
                if name == "amiga_list":
                    extract_list_or_error(result)
                elif name == "amiga_screen_text":
                    extract_screen_text_or_error(result)
                else:
                    extract_baseline_or_error(result)
            except (
                BaselineExtractionError,
                ListExtractionError,
                ScreenTextExtractionError,
            ) as e:
                self._enter_terminal(reason=str(e))
                raise McpError(
                    f"ambiguous or malformed tool envelope: {e}",
                    error_kind=McpErrorKind.PROTOCOL_ERROR,
                    raw_evidence=bound_jsonable(result),
                    stderr_diagnostics=self._stderr_bound(),
                ) from e
            return result

        return self._as_mcp(_do)

    def call_baseline(
        self, arguments: dict[str, Any] | None = None
    ) -> BaselineExtraction:
        envelope = self.call_tool(ADMITTED_TOOL, arguments)
        return extract_baseline_or_error(envelope)

    def call_ram_list(
        self, arguments: dict[str, Any] | None = None
    ) -> ListExtraction:
        envelope = self.call_tool("amiga_list", arguments)
        return extract_list_or_error(envelope)

    def call_screen_text(
        self, arguments: dict[str, Any] | None = None
    ) -> ScreenTextExtraction:
        envelope = self.call_tool("amiga_screen_text", arguments)
        return extract_screen_text_or_error(envelope)

    def close(self) -> None:
        """Safe process/stream shutdown. Not a target recovery action."""
        try:
            self.transport.close()
        except Exception:  # noqa: BLE001
            pass


def encode_request_line(req: JsonRpcRequest) -> bytes:
    return req.encode_line()
