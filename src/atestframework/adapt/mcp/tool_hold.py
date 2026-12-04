"""Decide whether an MCP tool-error text requires a terminal session hold.

Kept inside ``adapt.mcp`` so the protocol layer does not import the AmiGent
adapter package. Delegates to the shared failure-marker contract.
"""

from __future__ import annotations

from .failure_contract import tool_error_requires_terminal_hold

__all__ = ["tool_error_requires_terminal_hold"]
