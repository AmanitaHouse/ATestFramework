"""JSON-RPC 2.0 message validation for restricted MCP exchanges.

No network I/O. Distinguishes malformed JSON, invalid envelopes and id mismatch.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any


class JsonRpcError(Exception):
    """Invalid JSON-RPC envelope or correlation failure."""

    def __init__(self, message: str, *, code: int | None = None, data: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.data = data


@dataclass(frozen=True)
class JsonRpcRequest:
    method: str
    id: int | str | None
    params: dict[str, Any]
    notification: bool

    def to_dict(self) -> dict[str, Any]:
        msg: dict[str, Any] = {"jsonrpc": "2.0", "method": self.method}
        if self.params:
            msg["params"] = self.params
        if not self.notification:
            msg["id"] = self.id
        return msg

    def encode_line(self) -> bytes:
        return json.dumps(self.to_dict(), separators=(",", ":")).encode("utf-8") + b"\n"


@dataclass(frozen=True)
class JsonRpcResponse:
    id: int | str | None
    result: Any = None
    error: dict[str, Any] | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


def parse_json_line(raw: bytes | str, *, max_bytes: int) -> Any:
    if isinstance(raw, bytes):
        if len(raw) > max_bytes:
            raise JsonRpcError(
                f"message exceeds max_bytes={max_bytes}",
                code=-32700,
            )
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as e:
            raise JsonRpcError(f"invalid utf-8: {e}", code=-32700) from e
    else:
        if len(raw.encode("utf-8")) > max_bytes:
            raise JsonRpcError(
                f"message exceeds max_bytes={max_bytes}",
                code=-32700,
            )
        text = raw
    text = text.strip()
    if not text:
        raise JsonRpcError("empty JSON-RPC line", code=-32700)
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise JsonRpcError(f"invalid JSON: {e}", code=-32700) from e


def parse_response(obj: Any, *, expected_id: int | str | None) -> JsonRpcResponse:
    if not isinstance(obj, dict):
        raise JsonRpcError("JSON-RPC response must be an object", code=-32600)
    if obj.get("jsonrpc") != "2.0":
        raise JsonRpcError("jsonrpc must be '2.0'", code=-32600)
    if "id" not in obj:
        raise JsonRpcError("JSON-RPC response missing id", code=-32600)
    got_id = obj["id"]
    if expected_id is not None and got_id != expected_id:
        raise JsonRpcError(
            f"response id {got_id!r} does not match request id {expected_id!r}",
            code=-32600,
            data={"expected": expected_id, "got": got_id},
        )
    has_result = "result" in obj
    has_error = "error" in obj
    if has_result == has_error:
        raise JsonRpcError(
            "JSON-RPC response must contain exactly one of result or error",
            code=-32600,
        )
    if has_error:
        err = obj["error"]
        if not isinstance(err, dict) or "message" not in err:
            raise JsonRpcError("JSON-RPC error must be object with message", code=-32600)
        return JsonRpcResponse(id=got_id, error=err)
    return JsonRpcResponse(id=got_id, result=obj["result"])


def build_request(
    method: str,
    *,
    request_id: int | str | None,
    params: dict[str, Any] | None = None,
    notification: bool = False,
) -> JsonRpcRequest:
    if not method or not isinstance(method, str):
        raise JsonRpcError("method must be a non-empty string")
    if notification and request_id is not None:
        raise JsonRpcError("notifications must not carry an id")
    if not notification and request_id is None:
        raise JsonRpcError("requests require an id")
    return JsonRpcRequest(
        method=method,
        id=None if notification else request_id,
        params=dict(params or {}),
        notification=notification,
    )
