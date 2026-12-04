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
    McpErrorKind,
    McpInitializeResult,
    McpToolDescriptor,
)

# Pinned AmiGent revisions informing simulated payloads (documentation only).
AMIGENT_AREA_A_SHA = "df51a3167c099ed63eb00e669c626e7b7d70fd5d"
AMIGENT_AREA_B_SHA = "f3990b6bcb1c08155da50701eea488d9ecf748ff"

ERR_UNCERTAIN = "AMIGENT_TESTING_ERR=uncertain_completion"
ERR_NOT_ATTEMPTED = "AMIGENT_TESTING_ERR=not_attempted"
ERR_HELD = "AMIGENT_TESTING_ERR=held"
ERR_UNSUPPORTED = "AMIGENT_TESTING_ERR=unsupported"

# Pinned combined restricted/testing tool surface (READ_ONLY ∩ testing allowlist).
# Exactly seven tools. ``amiga_status`` is NOT part of this surface.
COMBINED_RESTRICTED_TESTING_TOOLS = (
    "amiga_list",
    "amiga_screen_text",
    "amiga_tasks",
    "amiga_loaded",
    "amiga_notes",
    "amiga_installs",
    "amiga_baseline",
)

# Future candidates among that surface (not admitted in Increment 2).
FUTURE_CANDIDATE_TOOLS = tuple(
    t for t in COMBINED_RESTRICTED_TESTING_TOOLS if t != "amiga_baseline"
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
        "machine_label": "Box (192.0.2.10)",
        "client_warning": None,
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
    """Positive fixture: pinned seven-tool combined restricted/testing surface."""
    tools: list[McpToolDescriptor] = []
    for name in COMBINED_RESTRICTED_TESTING_TOOLS:
        if name == "amiga_baseline":
            tools.append(
                _tool(
                    name,
                    description=(
                        "Restricted baseline telemetry: identity, memory and "
                        "volumes without EXEC."
                    ),
                    read_only_hint=True,
                    schema={
                        "type": "object",
                        "properties": {"machine": {"type": "string"}},
                    },
                )
            )
        else:
            tools.append(
                _tool(
                    name,
                    description=f"Restricted surface tool (not admitted): {name}",
                    read_only_hint=True,
                )
            )
    return tuple(tools)


@dataclass
class SimulatedScenario:
    """Configurable offline MCP behaviour.

    ``testing_mode`` / ``read_only_mode`` are fictional compatibility inputs for
    the offline simulator — not verified AmiGent initialize fields.
    """

    server_name: str = "amigent"
    server_version: str = "sim-area-b"
    protocol_version: str = "2025-06-18"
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
    # Formatted amiga_list text (possibly empty) for simulated RAM: listing.
    list_payload: str | None = None
    # Formatted amiga_screen_text body for simulated TEXT capture.
    screen_text_payload: str | None = None
    baseline_error: str | None = None
    baseline_error_kind: McpErrorKind = McpErrorKind.TOOL_ERROR
    baseline_interrupted: bool = False
    # When interrupted, optionally embed refusal-like text that must NOT win.
    interrupted_message: str | None = None
    call_handlers: dict[str, Callable[[dict[str, Any]], Any]] = field(
        default_factory=dict
    )
    omit_profile_flags: bool = False
    baseline_raw_text: str | None = None
    refuse_initialize: str | None = None
    # If set, tools/call amiga_baseline requires this machine selector.
    require_machine_selector: str | None = None


class SimulatedMcpExchange:
    """In-process MCP stand-in with effective offline I/O guards."""

    def __init__(self, scenario: SimulatedScenario | None = None) -> None:
        self.scenario = scenario or SimulatedScenario()
        self._requests: list[tuple[str, dict[str, Any]]] = []
        self._held = False
        self._ordinary_after_hold = 0
        self._network_attempts = 0
        self._subprocess_attempts = 0

    def open_socket(self, *args: Any, **kwargs: Any) -> None:
        """Effective guard: any socket attempt is counted and refused."""
        del args, kwargs
        self._network_attempts += 1
        raise RuntimeError("SimulatedMcpExchange forbids network sockets")

    def start_subprocess(self, *args: Any, **kwargs: Any) -> None:
        """Effective guard: any subprocess attempt is counted and refused."""
        del args, kwargs
        self._subprocess_attempts += 1
        raise RuntimeError("SimulatedMcpExchange forbids subprocess launches")

    def network_connection_attempts(self) -> int:
        return self._network_attempts

    def subprocess_launch_attempts(self) -> int:
        return self._subprocess_attempts

    def request_count(self) -> int:
        return len(self._requests)

    def ordinary_request_count_after_hold(self) -> int:
        return self._ordinary_after_hold

    def mark_held(self) -> None:
        self._held = True

    def is_held(self) -> bool:
        return self._held

    def _assert_offline(self) -> None:
        # Touch guards so accidental live I/O helpers cannot be silent no-ops.
        if self._network_attempts or self._subprocess_attempts:
            raise RuntimeError(
                "offline simulated exchange already recorded forbidden I/O"
            )

    def _record(self, method: str, params: dict[str, Any]) -> None:
        self._assert_offline()
        if self._held:
            self._ordinary_after_hold += 1
        self._requests.append((method, dict(params)))

    def initialize(self) -> McpInitializeResult:
        self._record("initialize", {})
        if self.scenario.refuse_initialize:
            raise McpError(
                self.scenario.refuse_initialize,
                error_kind=McpErrorKind.PROTOCOL_ERROR,
            )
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
        if name == "amiga_list":
            if self.scenario.require_machine_selector is not None:
                machine = args.get("machine")
                if not isinstance(machine, str) or not machine.strip():
                    raise McpError(
                        "amiga_list requires explicit machine selector",
                        error_kind=McpErrorKind.TOOL_ERROR,
                    )
                if machine != self.scenario.require_machine_selector:
                    raise McpError(
                        f"machine selector {machine!r} does not match bound "
                        f"{self.scenario.require_machine_selector!r}",
                        error_kind=McpErrorKind.TOOL_ERROR,
                    )
            listing = getattr(self.scenario, "list_payload", None)
            if listing is None:
                listing = ""
            if not isinstance(listing, str):
                raise McpError(
                    "simulated list_payload must be a string",
                    error_kind=McpErrorKind.PROTOCOL_ERROR,
                )
            return {
                "content": [{"type": "text", "text": listing}],
                "isError": False,
            }
        if name == "amiga_screen_text":
            if self.scenario.require_machine_selector is not None:
                machine = args.get("machine")
                if not isinstance(machine, str) or not machine.strip():
                    raise McpError(
                        "amiga_screen_text requires explicit machine selector",
                        error_kind=McpErrorKind.TOOL_ERROR,
                    )
                if machine != self.scenario.require_machine_selector:
                    raise McpError(
                        f"machine selector {machine!r} does not match bound "
                        f"{self.scenario.require_machine_selector!r}",
                        error_kind=McpErrorKind.TOOL_ERROR,
                    )
            body = getattr(self.scenario, "screen_text_payload", None)
            if body is None:
                body = ""
            if not isinstance(body, str):
                raise McpError(
                    "simulated screen_text_payload must be a string",
                    error_kind=McpErrorKind.PROTOCOL_ERROR,
                )
            return {
                "content": [{"type": "text", "text": body}],
                "isError": False,
            }
        if name != "amiga_baseline":
            if self.scenario.testing_mode:
                raise McpError(
                    f"{ERR_UNSUPPORTED} AMIGENT_TESTING: {name} is outside the "
                    "testing-compatible server scope",
                    error_kind=McpErrorKind.TOOL_ERROR,
                )
            raise McpError(
                f"AMIGENT_READ_ONLY: {name} is not offered by this server",
                error_kind=McpErrorKind.TOOL_ERROR,
            )
        if self.scenario.require_machine_selector is not None:
            machine = args.get("machine")
            if not isinstance(machine, str) or not machine.strip():
                raise McpError(
                    "amiga_baseline requires explicit machine selector",
                    error_kind=McpErrorKind.TOOL_ERROR,
                )
            if machine != self.scenario.require_machine_selector:
                raise McpError(
                    f"machine selector {machine!r} does not match bound "
                    f"{self.scenario.require_machine_selector!r}",
                    error_kind=McpErrorKind.TOOL_ERROR,
                )
        if self.scenario.baseline_interrupted:
            msg = self.scenario.interrupted_message or (
                f"{ERR_UNCERTAIN} AMIGENT_TESTING: uncertain completion "
                "(during tool call): exchange interrupted. No reconnect, "
                "repeat, fallback, rediscovery or follow-up was attempted."
            )
            raise McpError(
                msg,
                interrupted=True,
                error_kind=McpErrorKind.INTERRUPTED,
            )
        if self.scenario.baseline_error is not None:
            raise McpError(
                self.scenario.baseline_error,
                error_kind=self.scenario.baseline_error_kind,
                interrupted=self.scenario.baseline_error_kind
                is McpErrorKind.INTERRUPTED,
            )
        if self.scenario.baseline_raw_text is not None:
            return self.scenario.baseline_raw_text
        payload = self.scenario.baseline_payload
        if payload is None:
            payload = default_baseline_payload()
        return json.dumps(copy.deepcopy(payload), indent=1)
