"""Extract baseline JSON from captured AmiGent MCP tool-result envelopes.

Supports the captured representation where identical baseline JSON appears in
``content[0].text`` and ``structuredContent.result``. Refuses contradictory,
malformed, ambiguous or unexpected representations.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from .evidence_limits import BoundedPayload, bound_jsonable
from .jsonrpc import JsonRpcError, _reject_duplicate_keys


class BaselineExtractionError(ValueError):
    """Envelope cannot be safely reduced to a baseline payload."""


@dataclass(frozen=True)
class BaselineExtraction:
    payload: dict[str, Any]
    raw_preserved: BoundedPayload
    sources_used: tuple[str, ...]
    is_error: bool
    error_text: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "payload": self.payload,
            "raw_preserved": self.raw_preserved.to_dict(),
            "sources_used": list(self.sources_used),
            "is_error": self.is_error,
            "error_text": self.error_text,
        }


def _loads_object(raw: str, *, field: str) -> dict[str, Any]:
    try:
        parsed = json.loads(raw, object_pairs_hook=_reject_duplicate_keys)
    except JsonRpcError as e:
        raise BaselineExtractionError(f"{field}: {e}") from e
    except json.JSONDecodeError as e:
        raise BaselineExtractionError(f"{field} is not valid JSON: {e}") from e
    if not isinstance(parsed, dict):
        raise BaselineExtractionError(
            f"{field} JSON root must be an object, got {type(parsed).__name__}"
        )
    return parsed


def _content_text(envelope: dict[str, Any]) -> str | None:
    content = envelope.get("content")
    if content is None:
        return None
    if not isinstance(content, list) or not content:
        raise BaselineExtractionError("content must be a non-empty list when present")
    first = content[0]
    if not isinstance(first, dict):
        raise BaselineExtractionError("content[0] must be an object")
    if first.get("type") not in (None, "text"):
        raise BaselineExtractionError(
            f"unexpected content[0].type={first.get('type')!r}"
        )
    text = first.get("text")
    if text is None:
        raise BaselineExtractionError("content[0].text missing")
    if not isinstance(text, str):
        raise BaselineExtractionError("content[0].text must be a string")
    # Additional content items must not be silently ignored when present.
    if len(content) > 1:
        raise BaselineExtractionError(
            f"ambiguous content: expected a single text item, got {len(content)} items"
        )
    return text


def _structured_result(envelope: dict[str, Any]) -> str | dict[str, Any] | None:
    if "structuredContent" not in envelope:
        return None
    structured = envelope.get("structuredContent")
    if structured is None:
        raise BaselineExtractionError("structuredContent present but null")
    if not isinstance(structured, dict):
        raise BaselineExtractionError("structuredContent must be an object")
    if "result" not in structured:
        raise BaselineExtractionError("structuredContent.result missing")
    result = structured["result"]
    if not isinstance(result, (str, dict)):
        raise BaselineExtractionError(
            f"structuredContent.result must be string or object, got {type(result).__name__}"
        )
    return result


def _parse_json_object(raw: str, *, field: str) -> dict[str, Any]:
    return _loads_object(raw, field=field)


def _normalise_candidate(value: str | dict[str, Any], *, field: str) -> dict[str, Any]:
    if isinstance(value, dict):
        return dict(value)
    return _parse_json_object(value, field=field)


def _canonical(obj: dict[str, Any]) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _require_is_error_bool(envelope: dict[str, Any]) -> bool:
    if "isError" not in envelope:
        return False
    value = envelope["isError"]
    if type(value) is not bool:  # noqa: E721
        raise BaselineExtractionError(
            f"isError must be a Boolean when supplied, got {type(value).__name__}"
        )
    return value


def extract_tool_result_envelope(envelope: Any) -> BaselineExtraction:
    """Extract baseline from a tools/call result envelope or raise."""
    if not isinstance(envelope, dict):
        raise BaselineExtractionError(
            f"tool result envelope must be an object, got {type(envelope).__name__}"
        )

    raw_preserved = bound_jsonable(envelope)
    is_error = _require_is_error_bool(envelope)
    text = _content_text(envelope)
    structured = _structured_result(envelope)

    if is_error:
        if text is None:
            raise BaselineExtractionError("error envelope missing content[0].text")
        # Structured content on an error envelope must not silently contradict text
        # or invent an alternate payload that looks like a harmless refusal.
        if structured is not None:
            if isinstance(structured, dict):
                raise BaselineExtractionError(
                    "error envelope structuredContent.result object makes the "
                    "refusal ambiguous; refusing conservative interpretation"
                )
            if structured != text:
                raise BaselineExtractionError(
                    "error envelope content[0].text and structuredContent.result "
                    "contradict each other"
                )
        return BaselineExtraction(
            payload={},
            raw_preserved=raw_preserved,
            sources_used=("content[0].text",),
            is_error=True,
            error_text=text,
        )

    if text is None and structured is None:
        raise BaselineExtractionError(
            "successful envelope has neither content[0].text nor structuredContent.result"
        )

    sources: list[str] = []
    candidates: list[dict[str, Any]] = []

    if text is not None:
        sources.append("content[0].text")
        candidates.append(_normalise_candidate(text, field="content[0].text"))
    if structured is not None:
        sources.append("structuredContent.result")
        candidates.append(
            _normalise_candidate(structured, field="structuredContent.result")
        )

    if len(candidates) == 2:
        if _canonical(candidates[0]) != _canonical(candidates[1]):
            raise BaselineExtractionError(
                "content[0].text and structuredContent.result contradict each other"
            )

    return BaselineExtraction(
        payload=candidates[0],
        raw_preserved=raw_preserved,
        sources_used=tuple(sources),
        is_error=False,
        error_text=None,
    )


def extract_baseline_or_error(raw: Any) -> BaselineExtraction:
    """Accept either a captured envelope or a plain baseline object/JSON string."""
    if isinstance(raw, dict) and (
        "content" in raw or "structuredContent" in raw or "isError" in raw
    ):
        return extract_tool_result_envelope(raw)
    if isinstance(raw, dict):
        # Assessed alternative: direct baseline object (offline simulator).
        return BaselineExtraction(
            payload=dict(raw),
            raw_preserved=bound_jsonable(raw),
            sources_used=("direct_object",),
            is_error=False,
        )
    if isinstance(raw, str):
        payload = _parse_json_object(raw, field="raw_text")
        return BaselineExtraction(
            payload=payload,
            raw_preserved=bound_jsonable(raw),
            sources_used=("direct_json_text",),
            is_error=False,
        )
    raise BaselineExtractionError(
        f"unsupported baseline representation: {type(raw).__name__}"
    )
