"""JSON-RPC 2.0 message validation for restricted MCP exchanges.

No network I/O. Distinguishes malformed JSON, invalid envelopes and id mismatch.
Rejects ambiguous duplicate keys and non-exact identifier correlation.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any


class JsonRpcError(Exception):
    """Invalid JSON-RPC envelope or correlation failure."""

    def __init__(
        self,
        message: str,
        *,
        code: int | None = None,
        data: Any = None,
        raw_fragment: bytes | str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.data = data
        self.raw_fragment = raw_fragment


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


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    seen: set[str] = set()
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in seen:
            raise JsonRpcError(
                f"ambiguous JSON: duplicate key {key!r}",
                code=-32700,
            )
        seen.add(key)
        out[key] = value
    return out


def is_valid_jsonrpc_id(value: Any) -> bool:
    """JSON-RPC ids must be string or integer; bool/float are not integers."""
    if isinstance(value, str):
        return True
    if type(value) is int:  # noqa: E721 — reject bool (bool subclasses int)
        return True
    return False


def ids_exactly_equal(expected: Any, got: Any) -> bool:
    """Exact request/response id correlation (type and value)."""
    if type(expected) is not type(got):
        return False
    return expected == got


def parse_json_line(raw: bytes | str, *, max_bytes: int) -> Any:
    if isinstance(raw, bytes):
        if len(raw) > max_bytes:
            raise JsonRpcError(
                f"message exceeds max_bytes={max_bytes}",
                code=-32700,
                raw_fragment=raw[: max_bytes + 1],
            )
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as e:
            raise JsonRpcError(
                f"invalid utf-8: {e}",
                code=-32700,
                raw_fragment=raw[: min(len(raw), max_bytes)],
            ) from e
    else:
        encoded = raw.encode("utf-8")
        if len(encoded) > max_bytes:
            raise JsonRpcError(
                f"message exceeds max_bytes={max_bytes}",
                code=-32700,
                raw_fragment=raw[:max_bytes],
            )
        text = raw
    text = text.strip()
    if not text:
        raise JsonRpcError("empty JSON-RPC line", code=-32700, raw_fragment=raw)
    try:
        return json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    except JsonRpcError:
        raise
    except json.JSONDecodeError as e:
        raise JsonRpcError(
            f"invalid JSON: {e}",
            code=-32700,
            raw_fragment=text[:max_bytes],
        ) from e


def parse_response(obj: Any, *, expected_id: int | str | None) -> JsonRpcResponse:
    if not isinstance(obj, dict):
        raise JsonRpcError("JSON-RPC response must be an object", code=-32600)
    if obj.get("jsonrpc") != "2.0":
        raise JsonRpcError("jsonrpc must be '2.0'", code=-32600)
    if "id" not in obj:
        raise JsonRpcError("JSON-RPC response missing id", code=-32600)
    got_id = obj["id"]
    if got_id is not None and not is_valid_jsonrpc_id(got_id):
        raise JsonRpcError(
            f"JSON-RPC response id has invalid type {type(got_id).__name__}",
            code=-32600,
            data={"got": got_id},
        )
    if expected_id is not None and not ids_exactly_equal(expected_id, got_id):
        raise JsonRpcError(
            f"response id {got_id!r} ({type(got_id).__name__}) does not match "
            f"request id {expected_id!r} ({type(expected_id).__name__})",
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
    if not notification and not is_valid_jsonrpc_id(request_id):
        raise JsonRpcError(
            f"request id has invalid type {type(request_id).__name__}"
        )
    return JsonRpcRequest(
        method=method,
        id=None if notification else request_id,
        params=dict(params or {}),
        notification=notification,
    )
