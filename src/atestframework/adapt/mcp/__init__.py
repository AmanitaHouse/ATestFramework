"""Injectable MCP request/response interface (no network SDK required)."""

from .exchange import (
    McpError,
    McpErrorKind,
    McpExchange,
    McpInitializeResult,
    McpRequest,
    McpResponse,
    McpToolDescriptor,
)
from .simulated import (
    COMBINED_RESTRICTED_TESTING_TOOLS,
    SimulatedMcpExchange,
    SimulatedScenario,
)

__all__ = [
    "COMBINED_RESTRICTED_TESTING_TOOLS",
    "McpError",
    "McpErrorKind",
    "McpExchange",
    "McpInitializeResult",
    "McpRequest",
    "McpResponse",
    "McpToolDescriptor",
    "SimulatedMcpExchange",
    "SimulatedScenario",
]
