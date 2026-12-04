"""Injectable MCP request/response interface (no network SDK required)."""

from .baseline_extract import BaselineExtraction, BaselineExtractionError, extract_baseline_or_error
from .captured import CapturedFixtureExchange
from .evidence_limits import DEFAULT_MAX_RAW_CHARS, bound_jsonable, bound_raw_text
from .exchange import (
    McpError,
    McpErrorKind,
    McpExchange,
    McpInitializeResult,
    McpRequest,
    McpResponse,
    McpToolDescriptor,
)
from .jsonrpc import JsonRpcError, JsonRpcRequest, JsonRpcResponse
from .protocol import VERIFIED_PROTOCOL_VERSION, RestrictedMcpSession
from .simulated import (
    COMBINED_RESTRICTED_TESTING_TOOLS,
    SimulatedMcpExchange,
    SimulatedScenario,
)
from .stdio import (
    AuthorisedFixtureStdioExchange,
    StdioMcpExchange,
    StdioProcessTransport,
    is_authorised_fixture_exchange,
    open_fixture_stdio_exchange,
    validate_fixture_launch,
)

__all__ = [
    "COMBINED_RESTRICTED_TESTING_TOOLS",
    "DEFAULT_MAX_RAW_CHARS",
    "BaselineExtraction",
    "BaselineExtractionError",
    "CapturedFixtureExchange",
    "JsonRpcError",
    "JsonRpcRequest",
    "JsonRpcResponse",
    "McpError",
    "McpErrorKind",
    "McpExchange",
    "McpInitializeResult",
    "McpRequest",
    "McpResponse",
    "McpToolDescriptor",
    "RestrictedMcpSession",
    "SimulatedMcpExchange",
    "SimulatedScenario",
    "AuthorisedFixtureStdioExchange",
    "StdioMcpExchange",
    "StdioProcessTransport",
    "VERIFIED_PROTOCOL_VERSION",
    "bound_jsonable",
    "bound_raw_text",
    "extract_baseline_or_error",
    "is_authorised_fixture_exchange",
    "open_fixture_stdio_exchange",
    "validate_fixture_launch",
]
