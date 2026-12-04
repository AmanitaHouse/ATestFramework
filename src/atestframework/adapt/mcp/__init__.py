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
from .failure_contract import (
    extract_marker_tokens,
    tool_error_requires_terminal_hold,
)
from .isolated_amigent import (
    AuthorisedIsolatedAmiGentExchange,
    PINNED_CANDIDATE_REVISION,
    is_authorised_isolated_amigent_exchange,
    open_isolated_amigent_stdio_exchange,
    validate_candidate_identity,
    validate_isolation_evidence,
    validate_isolated_amigent_launch,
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
    "AuthorisedIsolatedAmiGentExchange",
    "PINNED_CANDIDATE_REVISION",
    "StdioMcpExchange",
    "StdioProcessTransport",
    "VERIFIED_PROTOCOL_VERSION",
    "bound_jsonable",
    "bound_raw_text",
    "extract_baseline_or_error",
    "extract_marker_tokens",
    "is_authorised_fixture_exchange",
    "is_authorised_isolated_amigent_exchange",
    "open_fixture_stdio_exchange",
    "open_isolated_amigent_stdio_exchange",
    "tool_error_requires_terminal_hold",
    "validate_candidate_identity",
    "validate_fixture_launch",
    "validate_isolation_evidence",
    "validate_isolated_amigent_launch",
]
