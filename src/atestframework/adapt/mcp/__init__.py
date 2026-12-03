"""Injectable MCP request/response interface (no network SDK required)."""

from .exchange import (
    McpError,
    McpExchange,
    McpInitializeResult,
    McpRequest,
    McpResponse,
    McpToolDescriptor,
)
from .simulated import SimulatedMcpExchange, SimulatedScenario

__all__ = [
    "McpError",
    "McpExchange",
    "McpInitializeResult",
    "McpRequest",
    "McpResponse",
    "McpToolDescriptor",
    "SimulatedMcpExchange",
    "SimulatedScenario",
]
