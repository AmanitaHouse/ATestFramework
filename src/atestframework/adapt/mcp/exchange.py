"""Injectable MCP request/response types.

Implementations may be offline simulators or (later, separately authorised)
live transports. This module never opens sockets or launches subprocesses.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol, runtime_checkable

from .evidence_limits import BoundedPayload


class McpErrorKind(str, Enum):
    """Source-grounded exchange failure envelope."""

    TOOL_ERROR = "tool_error"
    PROTOCOL_ERROR = "protocol_error"
    INTERRUPTED = "interrupted"


class McpError(Exception):
    """Exchange-level failure with an explicit extraction contract."""

    def __init__(
        self,
        message: str,
        *,
        code: int | None = None,
        data: Any = None,
        interrupted: bool = False,
        error_kind: McpErrorKind | str | None = None,
        raw_evidence: BoundedPayload | dict[str, Any] | None = None,
        stderr_diagnostics: BoundedPayload | None = None,
        unavailable_material: tuple[str, ...] = (),
    ) -> None:
        super().__init__(message)
        self.code = code
        self.data = data
        self.interrupted = bool(interrupted)
        if self.interrupted:
            kind = McpErrorKind.INTERRUPTED
        elif error_kind is None:
            kind = McpErrorKind.TOOL_ERROR
        else:
            kind = McpErrorKind(error_kind)
        self.error_kind = kind
        self.raw_evidence = raw_evidence
        self.stderr_diagnostics = stderr_diagnostics
        self.unavailable_material = tuple(unavailable_material)

    def to_dict(self) -> dict[str, Any]:
        raw: Any = None
        if isinstance(self.raw_evidence, BoundedPayload):
            raw = self.raw_evidence.to_dict()
        elif self.raw_evidence is not None:
            raw = self.raw_evidence
        stderr: Any = None
        if self.stderr_diagnostics is not None:
            stderr = self.stderr_diagnostics.to_dict()
        return {
            "message": str(self),
            "code": self.code,
            "data": self.data,
            "interrupted": self.interrupted,
            "error_kind": self.error_kind.value,
            "raw_evidence": raw,
            "stderr_diagnostics": stderr,
            "unavailable_material": list(self.unavailable_material),
        }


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
    """Actual MCP initialize metadata fields.

    ``testing_mode`` / ``read_only_mode`` are **not** verified fields of the
    pinned AmiGent initialise response. When populated by
    ``SimulatedMcpExchange`` they are fictional compatibility inputs and must
    be recorded separately from actual MCP metadata.
    """

    protocol_version: str
    server_name: str
    server_version: str
    instructions: str = ""
    capabilities: dict[str, Any] = field(default_factory=dict)
    testing_mode: bool | None = None
    read_only_mode: bool | None = None

    def actual_mcp_metadata(self) -> dict[str, Any]:
        """Fields that correspond to ordinary MCP initialize content."""
        return {
            "protocol_version": self.protocol_version,
            "server_name": self.server_name,
            "server_version": self.server_version,
            "instructions": self.instructions,
            "capabilities": dict(self.capabilities),
        }

    def to_dict(self) -> dict[str, Any]:
        data = self.actual_mcp_metadata()
        data["testing_mode"] = self.testing_mode
        data["read_only_mode"] = self.read_only_mode
        return data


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
