"""ATestFramework host-side foundation.

Increment 1: simulated mutation lifecycle (ADR-0010).
Increment 2: optional restricted AmiGent discovery adapter via injectable
offline MCP simulation. The core still has no mandatory AmiGent, MCP SDK, or
AI provider dependency; import ``atestframework.adapt.amigent`` only when needed.
"""

from __future__ import annotations

__version__ = "0.1.0rc3.dev0"
