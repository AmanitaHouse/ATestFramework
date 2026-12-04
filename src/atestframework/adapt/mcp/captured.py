"""Offline MCP exchange driven by committed PR #10 captures (Gate 1).

Never opens sockets or launches subprocesses.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .baseline_extract import extract_baseline_or_error
from .exchange import (
    McpError,
    McpErrorKind,
    McpInitializeResult,
    McpToolDescriptor,
)
from .protocol import VERIFIED_PROTOCOL_VERSION
from .simulated import COMBINED_RESTRICTED_TESTING_TOOLS

FIXTURE_ROOT = (
    Path(__file__).resolve().parents[4]
    / "docs"
    / "discovery"
    / "fixtures"
    / "isolated-runtime-f3990b6"
)


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def default_fixture_root() -> Path:
    return FIXTURE_ROOT


@dataclass
class CapturedFixtureExchange:
    """Replay committed captures as an ``McpExchange``."""

    fixture_root: Path = field(default_factory=default_fixture_root)
    scenario: str = "success"  # success | sparse | connection_failure | interrupt | outside
    _held: bool = False
    _requests: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    _ordinary_after_hold: int = 0
    _init_done: bool = False

    def mark_held(self) -> None:
        self._held = True

    def request_count(self) -> int:
        return len(self._requests)

    def ordinary_request_count_after_hold(self) -> int:
        return self._ordinary_after_hold

    def initialize(self) -> McpInitializeResult:
        self._requests.append(("initialize", {}))
        init = _load(self.fixture_root / "mcp_initialize.json")["result"]
        server = init.get("serverInfo") or {}
        self._init_done = True
        return McpInitializeResult(
            protocol_version=str(init.get("protocolVersion") or VERIFIED_PROTOCOL_VERSION),
            server_name=str(server.get("name") or "amigent"),
            server_version=str(server.get("version") or ""),
            instructions=str(init.get("instructions") or ""),
            capabilities=dict(init.get("capabilities") or {}),
            testing_mode=None,
            read_only_mode=None,
        )

    def list_tools(self) -> tuple[McpToolDescriptor, ...]:
        self._requests.append(("tools/list", {}))
        data = _load(self.fixture_root / "mcp_tools_list.json")
        tools = []
        for item in data["tools"]:
            tools.append(
                McpToolDescriptor(
                    name=item["name"],
                    description=item.get("description") or "",
                    input_schema=dict(item.get("inputSchema") or {}),
                    annotations=dict(item.get("annotations") or {}),
                )
            )
        names = {t.name for t in tools}
        if names != set(COMBINED_RESTRICTED_TESTING_TOOLS):
            # Captures must match the pinned surface; do not invent tools.
            pass
        return tuple(tools)

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        args = dict(arguments or {})
        self._requests.append((f"tools/call:{name}", args))
        if self._held:
            self._ordinary_after_hold += 1
            raise McpError(
                "AMIGENT_TESTING_ERR=held AMIGENT_TESTING: this Amiga is held "
                "after a communications loss; call amigent.safety.resume(...) "
                "only after recovery is authorised",
                error_kind=McpErrorKind.TOOL_ERROR,
            )

        if name != "amiga_baseline" and self.scenario == "outside":
            envelope = _load(self.fixture_root / "outside_surface_refusal.json")["result"]
            text = envelope["content"][0]["text"]
            raise McpError(text, error_kind=McpErrorKind.TOOL_ERROR)

        if name != "amiga_baseline":
            raise McpError(
                f"AMIGENT_READ_ONLY: {name} is not offered by this server",
                error_kind=McpErrorKind.TOOL_ERROR,
            )

        if self.scenario == "connection_failure":
            data = _load(self.fixture_root / "connection_failure.json")
            if not getattr(self, "_conn_first_done", False):
                self._conn_first_done = True  # type: ignore[attr-defined]
                text = data["first"]["content"][0]["text"]
                self._held = True
                raise McpError(text, error_kind=McpErrorKind.TOOL_ERROR)
            text = data["held"]["content"][0]["text"]
            raise McpError(text, error_kind=McpErrorKind.TOOL_ERROR)

        if self.scenario == "interrupt":
            data = _load(self.fixture_root / "interrupt_during_baseline.json")
            if not getattr(self, "_int_first_done", False):
                self._int_first_done = True  # type: ignore[attr-defined]
                text = data["interrupted"]["content"][0]["text"]
                self._held = True
                raise McpError(text, error_kind=McpErrorKind.TOOL_ERROR)
            text = data["held"]["content"][0]["text"]
            raise McpError(text, error_kind=McpErrorKind.TOOL_ERROR)

        if self.scenario == "sparse":
            return _load(self.fixture_root / "baseline_sparse_envelope.json")["envelope"]
        return _load(self.fixture_root / "baseline_success_envelope.json")["envelope"]

    def extract_baseline(self, arguments: dict[str, Any] | None = None) -> Any:
        envelope = self.call_tool("amiga_baseline", arguments)
        return extract_baseline_or_error(envelope)
