"""Injectable MCP request/response types.

Implementations may be offline simulators or (later, separately authorised)
live transports. This module never opens sockets or launches subprocesses.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


class McpError(Exception):
    """Exchange-level failure (transport, protocol, or tool error text)."""

    def __init__(
        self,
        message: str,
        *,
        code: int | None = None,
        data: Any = None,
        interrupted: bool = False,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.data = data
        self.interrupted = interrupted


@dataclass(frozen=True)
class McpToolDescriptor:
    name: str
    description: str = ""
    input_schema: dict[str, Any] = field(default_factory=dict)
    annotations: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": dict(self.input_schema),
            "annotations": dict(self.annotations),
        }


@dataclass(frozen=True)
class McpInitializeResult:
    protocol_version: str
    server_name: str
    server_version: str
    instructions: str = ""
    capabilities: dict[str, Any] = field(default_factory=dict)
    # Explicit runtime profile flags when the simulator/provider surfaces them.
    # Absence must be recorded as a prerequisite, not assumed True.
    testing_mode: bool | None = None
    read_only_mode: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol_version": self.protocol_version,
            "server_name": self.server_name,
            "server_version": self.server_version,
            "instructions": self.instructions,
            "capabilities": dict(self.capabilities),
            "testing_mode": self.testing_mode,
            "read_only_mode": self.read_only_mode,
        }


@dataclass(frozen=True)
class McpRequest:
    method: str
    params: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class McpResponse:
    ok: bool
    result: Any = None
    error: str | None = None
    error_code: int | None = None


@runtime_checkable
class McpExchange(Protocol):
    """Minimal injectable MCP client surface used by restricted adapters."""

    def initialize(self) -> McpInitializeResult: ...

    def list_tools(self) -> tuple[McpToolDescriptor, ...]: ...

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any: ...

    def request_count(self) -> int: ...

    def ordinary_request_count_after_hold(self) -> int: ...
