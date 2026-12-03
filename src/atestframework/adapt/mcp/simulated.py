"""Offline simulated MCP exchange.

Deterministic responses grounded in pinned AmiGent Area A/B behaviour.
Never opens network connections or launches AmiGent subprocesses.
"""

from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field
from typing import Any, Callable

from .exchange import (
    McpError,
    McpInitializeResult,
    McpToolDescriptor,
)

# Pinned AmiGent revisions informing simulated payloads (documentation only).
AMIGENT_AREA_A_SHA = "df51a3167c099ed63eb00e669c626e7b7d70fd5d"
AMIGENT_AREA_B_SHA = "f3990b6bcb1c08155da50701eea488d9ecf748ff"

# Stable markers from AmiGent safety.py at Area A pin.
ERR_UNCERTAIN = "AMIGENT_TESTING_ERR=uncertain_completion"
ERR_NOT_ATTEMPTED = "AMIGENT_TESTING_ERR=not_attempted"
ERR_HELD = "AMIGENT_TESTING_ERR=held"
ERR_UNSUPPORTED = "AMIGENT_TESTING_ERR=unsupported"

# Future-candidate tools may appear in enumeration but are not admitted by the
# restricted adapter allowlist (Increment 2 admits amiga_baseline only).
FUTURE_CANDIDATE_TOOLS = (
    "amiga_list",
    "amiga_loaded",
    "amiga_tasks",
    "amiga_screen_text",
    "amiga_notes",
    "amiga_installs",
    "amiga_status",
)


def default_baseline_payload() -> dict[str, Any]:
    """Valid amiga_baseline-shaped JSON grounded in Area B / FakeAmiga fixtures."""
    return {
        "target": {
            "id": "id-box",
            "name": "Box",
            "address": "192.0.2.10",
            "runtime": {"uptime_seconds": 120},
            "note": (
                "Roster id/name/address are host-side; they are not OS or "
                "daemon identity."
            ),
        },
        "os": {
            "os": "ApolloOS",
            "exec_version": "47.30",
            "kickstart": "47.115",
            "cpu": "68080",
        },
        "daemon": {
            "protocol": 6,
            "sysinfo": {
                "self": "SYS:WBStartup/amigentd",
                "deflate_fast": "200",
                "loaded": "1",
                "daemon_uptime_seconds": 60,
            },
            "revision": {
                "status": "unavailable",
                "note": (
                    "Neither SYSINFO self= (install path) nor the handshake "
                    "protocol number identifies the daemon binary revision."
                ),
            },
        },
        "memory": {
            "unit": "bytes",
            "chip_free": 1048576,
            "chip_total": 2097152,
            "fast_free": 8388608,
            "fast_total": 16777216,
            "total_free": 9437184,
        },
        "volumes": [
            {
                "name": "RAM Disk:",
                "used_bytes": 1024,
                "free_bytes": 2048,
                "capacity_bytes": 3072,
                "blocksize_bytes": 512,
            },
            {
                "name": "DH0:",
                "used_bytes": 100,
                "free_bytes": 900,
                "capacity_bytes": 1000,
                "blocksize_bytes": 512,
            },
        ],
        "unavailable": [
            "os.bsdsocket",
            "os.graphics",
            "os.attn_flags",
            "memory.chip_largest",
            "memory.fast_largest",
            "daemon.sysinfo.note",
            "daemon.revision",
        ],
        "side_effects": [
            (
                "Wire scope for this tool: command-channel open (hello/auth/"
                "CMD_CHANNEL), optional connect-time SYSINFO for packing-rate "
                "learning (policy.learn), SYSINFO and VOLUMES for the report, "
                "and COMPRESS when the host packing level changes (_sync_packing). "
                "No EXEC, NOTE, DIR, screen client, agent scans or update checks."
            ),
            (
                "On protocol 5+ the daemon may measure deflate/inflate rates once "
                "per boot on the first SYSINFO (documented residual effect)."
            ),
            (
                "SYSINFO included packing rate fields (deflate_fast); units are "
                "KB/s as reported by amigentd."
            ),
        ],
        "assignments": {
            "status": "not_provided",
            "note": (
                "Live assignment resolution (including T:) is not part of this "
                "increment; use operator-assisted Assign inspection."
            ),
        },
    }


def _tool(
    name: str,
    *,
    description: str = "",
    read_only_hint: bool | None = None,
    schema: dict[str, Any] | None = None,
) -> McpToolDescriptor:
    annotations: dict[str, Any] = {}
    if read_only_hint is not None:
        annotations["readOnlyHint"] = read_only_hint
    return McpToolDescriptor(
        name=name,
        description=description,
        input_schema=schema or {"type": "object", "properties": {}},
        annotations=annotations,
    )


def compatible_restricted_tools() -> tuple[McpToolDescriptor, ...]:
    """Tools exposed by a compatible restricted/testing profile (simulated)."""
    tools = [
        _tool(
            "amiga_baseline",
            description=(
                "Restricted baseline telemetry: identity, memory and volumes "
                "without EXEC."
            ),
            read_only_hint=True,
            schema={"type": "object", "properties": {"machine": {"type": "string"}}},
        ),
    ]
    for name in FUTURE_CANDIDATE_TOOLS:
        tools.append(
            _tool(
                name,
                description=f"Future candidate (not admitted): {name}",
                read_only_hint=True,
            )
        )
    return tuple(tools)


@dataclass
class SimulatedScenario:
    """Configurable offline MCP behaviour."""

    server_name: str = "amigent"
    server_version: str = "sim-area-b"
    protocol_version: str = "2024-11-05"
    testing_mode: bool | None = True
    read_only_mode: bool | None = True
    instructions: str = (
        "Simulated AmiGent restricted/testing profile. Offline only. "
        f"Grounded in Area A {AMIGENT_AREA_A_SHA[:7]} / "
        f"Area B {AMIGENT_AREA_B_SHA[:7]}."
    )
    tools: tuple[McpToolDescriptor, ...] = field(
        default_factory=compatible_restricted_tools
    )
    baseline_payload: dict[str, Any] | None = None
    # When set, tools/call for amiga_baseline raises McpError with this text.
    baseline_error: str | None = None
    baseline_interrupted: bool = False
    # Custom call handlers: name -> callable returning result or raising.
    call_handlers: dict[str, Callable[[dict[str, Any]], Any]] = field(
        default_factory=dict
    )
    # If True, initialize reports neither testing nor read_only (older runtime).
    omit_profile_flags: bool = False
    # Malformed baseline: return non-JSON / wrong shape.
    baseline_raw_text: str | None = None
    refuse_initialize: str | None = None


class SimulatedMcpExchange:
    """In-process MCP stand-in. Guarantees no sockets and no subprocesses."""

    def __init__(self, scenario: SimulatedScenario | None = None) -> None:
        self.scenario = scenario or SimulatedScenario()
        self._requests: list[tuple[str, dict[str, Any]]] = []
        self._held = False
        self._ordinary_after_hold = 0
        self._network_attempts = 0
        self._subprocess_attempts = 0

    # --- audit hooks used by tests ---
    def network_connection_attempts(self) -> int:
        return self._network_attempts

    def subprocess_launch_attempts(self) -> int:
        return self._subprocess_attempts

    def request_count(self) -> int:
        return len(self._requests)

    def ordinary_request_count_after_hold(self) -> int:
        return self._ordinary_after_hold

    def mark_held(self) -> None:
        """Adapter signals that a communications-loss hold is in effect."""
        self._held = True

    def is_held(self) -> bool:
        return self._held

    def _record(self, method: str, params: dict[str, Any]) -> None:
        if self._held:
            # Adapter must refuse before calling; if a call still arrives, count it.
            self._ordinary_after_hold += 1
        self._requests.append((method, dict(params)))

    def initialize(self) -> McpInitializeResult:
        self._record("initialize", {})
        if self.scenario.refuse_initialize:
            raise McpError(self.scenario.refuse_initialize)
        testing = None if self.scenario.omit_profile_flags else self.scenario.testing_mode
        read_only = (
            None if self.scenario.omit_profile_flags else self.scenario.read_only_mode
        )
        return McpInitializeResult(
            protocol_version=self.scenario.protocol_version,
            server_name=self.scenario.server_name,
            server_version=self.scenario.server_version,
            instructions=self.scenario.instructions,
            capabilities={"tools": {}},
            testing_mode=testing,
            read_only_mode=read_only,
        )

    def list_tools(self) -> tuple[McpToolDescriptor, ...]:
        self._record("tools/list", {})
        return tuple(self.scenario.tools)

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any:
        args = dict(arguments or {})
        self._record("tools/call", {"name": name, "arguments": args})
        if name in self.scenario.call_handlers:
            return self.scenario.call_handlers[name](args)
        if name != "amiga_baseline":
            # Mimic Area A unsupported marker for tools outside testing scope when
            # testing mode is on; otherwise a generic refusal.
            if self.scenario.testing_mode:
                raise McpError(
                    f"{ERR_UNSUPPORTED} AMIGENT_TESTING: {name} is outside the "
                    "testing-compatible server scope"
                )
            raise McpError(f"tool not offered: {name}")
        if self.scenario.baseline_interrupted:
            raise McpError(
                f"{ERR_UNCERTAIN} AMIGENT_TESTING: uncertain completion "
                "(during tool call): exchange interrupted. No reconnect, "
                "repeat, fallback, rediscovery or follow-up was attempted.",
                interrupted=True,
            )
        if self.scenario.baseline_error is not None:
            raise McpError(self.scenario.baseline_error)
        if self.scenario.baseline_raw_text is not None:
            return self.scenario.baseline_raw_text
        payload = self.scenario.baseline_payload
        if payload is None:
            payload = default_baseline_payload()
        # MCP tools return JSON text for amiga_baseline (Area B).
        return json.dumps(copy.deepcopy(payload), indent=1)
