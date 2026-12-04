"""Deterministic local MCP subprocess fixture for Gate 2.

Implements initialise / tools/list / tools/call for the restricted surface.
Does not open network connections or launch AmiGent. Behaviour is selected via
``ATEST_FIXTURE_MODE`` environment variable.
"""

from __future__ import annotations

import json
import os
import sys
import time
from typing import Any

from .protocol import VERIFIED_PROTOCOL_VERSION
from .simulated import COMBINED_RESTRICTED_TESTING_TOOLS, default_baseline_payload


def _baseline_envelope(payload: dict[str, Any], *, sparse: bool = False) -> dict[str, Any]:
    if sparse:
        payload = {
            "target": {
                "id": "amiga-sparse000000000000000000000001",
                "name": "SimBox",
                "address": "127.0.0.1",
                "runtime": {},
                "note": "Roster id/name/address are host-side; they are not OS or daemon identity.",
            },
            "os": {"kickstart": "40.60"},
            "daemon": {
                "protocol": 4,
                "sysinfo": {},
                "revision": {"status": "unavailable", "note": "n/a"},
            },
            "memory": {"unit": "bytes"},
            "volumes": [
                {
                    "name": "RAM Disk:",
                    "used_bytes": 0,
                    "free_bytes": 1,
                    "capacity_bytes": 1,
                    "blocksize_bytes": 512,
                }
            ],
            "unavailable": ["os.exec_version", "memory.chip_free", "daemon.revision"],
            "side_effects": ["SYSINFO", "VOLUMES"],
            "assignments": {"status": "not_provided", "note": "n/a"},
        }
    text = json.dumps(payload, indent=1)
    return {
        "content": [{"type": "text", "text": text}],
        "isError": False,
        "structuredContent": {"result": text},
    }


def _error_envelope(text: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": True}


def _tools() -> list[dict[str, Any]]:
    tools = []
    for name in COMBINED_RESTRICTED_TESTING_TOOLS:
        schema: dict[str, Any] = {"type": "object", "properties": {}}
        if name == "amiga_baseline":
            schema = {
                "type": "object",
                "properties": {"machine": {"type": "string", "default": ""}},
            }
        tools.append(
            {
                "name": name,
                "description": f"fixture {name}",
                "inputSchema": schema,
                "annotations": {"readOnlyHint": True},
            }
        )
    return tools


def _read_message() -> dict[str, Any] | None:
    line = sys.stdin.buffer.readline()
    if not line:
        return None
    return json.loads(line.decode("utf-8"))


def _write(msg: dict[str, Any]) -> None:
    sys.stdout.buffer.write(json.dumps(msg).encode("utf-8") + b"\n")
    sys.stdout.buffer.flush()


def main() -> int:
    mode = os.environ.get("ATEST_FIXTURE_MODE", "success")
    delay = float(os.environ.get("ATEST_FIXTURE_DELAY", "0"))
    stderr_note = os.environ.get("ATEST_FIXTURE_STDERR", "")
    if stderr_note:
        # Prefer low-level write so the parent stderr drain observes output promptly.
        try:
            os.write(sys.stderr.fileno(), (stderr_note + "\n").encode("utf-8"))
        except OSError:
            sys.stderr.write(stderr_note + "\n")
            sys.stderr.flush()

    held = False
    first_fail_done = False

    while True:
        raw = _read_message()
        if raw is None:
            return 0
        method = raw.get("method")
        msg_id = raw.get("id")
        params = raw.get("params") or {}

        if method == "notifications/initialized":
            continue

        if delay and method == "tools/call":
            time.sleep(delay)

        if mode == "invalid_json_once" and method == "tools/list":
            sys.stdout.buffer.write(b"{not-json\n")
            sys.stdout.buffer.flush()
            mode = "success"
            continue

        if mode == "wrong_id" and method == "tools/list":
            _write({"jsonrpc": "2.0", "id": "wrong", "result": {"tools": _tools()}})
            continue

        if mode == "exit_on_call" and method == "tools/call":
            return 7

        if mode == "oversized" and method == "tools/call":
            huge = "x" * (300_000)
            _write(
                {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": _error_envelope(huge),
                }
            )
            continue

        if mode == "oversized_unterminated" and method == "tools/call":
            # Emit an oversize stream with no terminating newline. Keep the
            # process alive without a long sleep so clients that wait for the
            # newline would stall; exit promptly when stdin closes.
            sys.stdout.buffer.write(b'{"jsonrpc":"2.0","id":')
            sys.stdout.buffer.write(json.dumps(msg_id).encode("utf-8"))
            sys.stdout.buffer.write(b',"result":{"content":[{"type":"text","text":"')
            sys.stdout.buffer.write(b"x" * 300_000)
            sys.stdout.buffer.flush()
            while True:
                if not sys.stdin.buffer.readline():
                    return 0
                time.sleep(0.05)

        if method == "initialize":
            if mode == "bad_protocol":
                _write(
                    {
                        "jsonrpc": "2.0",
                        "id": msg_id,
                        "result": {
                            "protocolVersion": "not-a-verified-protocol",
                            "capabilities": {"tools": {}},
                            "serverInfo": {"name": "fixture-amigent", "version": "fixture"},
                        },
                    }
                )
                continue
            _write(
                {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": {
                        "protocolVersion": VERIFIED_PROTOCOL_VERSION,
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "fixture-amigent", "version": "fixture"},
                        "instructions": "deterministic fixture; not AmiGent",
                    },
                }
            )
            continue

        if method == "tools/list":
            _write({"jsonrpc": "2.0", "id": msg_id, "result": {"tools": _tools()}})
            continue

        if method == "tools/call":
            name = params.get("name")
            if held:
                _write(
                    {
                        "jsonrpc": "2.0",
                        "id": msg_id,
                        "result": _error_envelope(
                            "AMIGENT_TESTING_ERR=held AMIGENT_TESTING: this Amiga is held "
                            "after a communications loss"
                        ),
                    }
                )
                continue
            if name != "amiga_baseline":
                _write(
                    {
                        "jsonrpc": "2.0",
                        "id": msg_id,
                        "result": _error_envelope(
                            f"AMIGENT_READ_ONLY: {name} is not offered by this server"
                        ),
                    }
                )
                continue

            if mode == "connection_failure":
                if not first_fail_done:
                    first_fail_done = True
                    held = True
                    _write(
                        {
                            "jsonrpc": "2.0",
                            "id": msg_id,
                            "result": _error_envelope(
                                "AMIGENT_TESTING_ERR=not_attempted AMIGENT_TESTING: "
                                "not attempted (before transmission)"
                            ),
                        }
                    )
                else:
                    _write(
                        {
                            "jsonrpc": "2.0",
                            "id": msg_id,
                            "result": _error_envelope(
                                "AMIGENT_TESTING_ERR=held AMIGENT_TESTING: this Amiga is held"
                            ),
                        }
                    )
                continue

            if mode == "interrupt_nested":
                if not first_fail_done:
                    first_fail_done = True
                    held = True
                    _write(
                        {
                            "jsonrpc": "2.0",
                            "id": msg_id,
                            "result": _error_envelope(
                                "AMIGENT_TESTING_ERR=not_attempted ... "
                                "AMIGENT_TESTING_ERR=uncertain_completion connection closed"
                            ),
                        }
                    )
                else:
                    _write(
                        {
                            "jsonrpc": "2.0",
                            "id": msg_id,
                            "result": _error_envelope(
                                "AMIGENT_TESTING_ERR=held AMIGENT_TESTING: this Amiga is held"
                            ),
                        }
                    )
                continue

            if mode == "contradictory":
                good = default_baseline_payload()
                bad = dict(good)
                bad["target"] = dict(good["target"])
                bad["target"]["id"] = "amiga-contradictory000000000000000001"
                _write(
                    {
                        "jsonrpc": "2.0",
                        "id": msg_id,
                        "result": {
                            "content": [
                                {
                                    "type": "text",
                                    "text": json.dumps(good),
                                }
                            ],
                            "isError": False,
                            "structuredContent": {"result": json.dumps(bad)},
                        },
                    }
                )
                continue

            if mode == "jsonrpc_error_with_marker":
                # Must not become a harmless tool refusal.
                _write(
                    {
                        "jsonrpc": "2.0",
                        "id": msg_id,
                        "error": {
                            "code": -32000,
                            "message": (
                                "transport failed AMIGENT_TESTING_ERR=unsupported "
                                "should not win"
                            ),
                        },
                    }
                )
                continue

            sparse = mode == "sparse"
            _write(
                {
                    "jsonrpc": "2.0",
                    "id": msg_id,
                    "result": _baseline_envelope(
                        default_baseline_payload(), sparse=sparse
                    ),
                }
            )
            continue

        _write(
            {
                "jsonrpc": "2.0",
                "id": msg_id,
                "error": {"code": -32601, "message": f"method not found: {method}"},
            }
        )


if __name__ == "__main__":
    raise SystemExit(main())
