"""Extract ``amiga_screen_text`` formatted text from MCP tool-result envelopes.

A successful capture is plain text (possibly empty). Empty text after a
non-error envelope is a successful empty capture at the MCP layer; host mapping
separately classifies unsupported / NOTEXT messaging. Malformed / ambiguous
envelopes raise.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .baseline_extract import BaselineExtractionError, _content_text, _require_is_error_bool
from .evidence_limits import BoundedPayload, bound_jsonable


class ScreenTextExtractionError(ValueError):
    """Envelope cannot be safely reduced to screen text."""


@dataclass(frozen=True)
class ScreenTextExtraction:
    formatted_text: str
    raw_preserved: BoundedPayload
    sources_used: tuple[str, ...]
    is_error: bool
    error_text: str | None = None
    empty_text: bool = False

    def to_dict(self) -> dict:
        return {
            "formatted_text": self.formatted_text,
            "raw_preserved": self.raw_preserved.to_dict(),
            "sources_used": list(self.sources_used),
            "is_error": self.is_error,
            "error_text": self.error_text,
            "empty_text": self.empty_text,
        }


def _structured_text(envelope: dict[str, Any]) -> str | None:
    if "structuredContent" not in envelope:
        return None
    structured = envelope.get("structuredContent")
    if structured is None:
        raise ScreenTextExtractionError("structuredContent present but null")
    if not isinstance(structured, dict):
        raise ScreenTextExtractionError("structuredContent must be an object")
    if "result" not in structured:
        raise ScreenTextExtractionError("structuredContent.result missing")
    result = structured["result"]
    if not isinstance(result, str):
        raise ScreenTextExtractionError(
            "amiga_screen_text structuredContent.result must be a string, "
            f"got {type(result).__name__}"
        )
    return result


def extract_screen_text_or_error(raw: Any) -> ScreenTextExtraction:
    """Extract screen-text body or a tool error from a tools/call result."""
    if isinstance(raw, str):
        empty = raw == ""
        return ScreenTextExtraction(
            formatted_text=raw,
            raw_preserved=bound_jsonable(raw),
            sources_used=("direct_text",),
            is_error=False,
            empty_text=empty,
        )

    if not isinstance(raw, dict):
        raise ScreenTextExtractionError(
            f"screen_text result must be an object or string, got {type(raw).__name__}"
        )

    if (
        "formatted_text" in raw
        and "content" not in raw
        and "structuredContent" not in raw
        and "isError" not in raw
    ):
        text = raw.get("formatted_text")
        if not isinstance(text, str):
            raise ScreenTextExtractionError("formatted_text must be a string")
        return ScreenTextExtraction(
            formatted_text=text,
            raw_preserved=bound_jsonable(raw),
            sources_used=("direct_object",),
            is_error=False,
            empty_text=text == "",
        )

    if not (
        "content" in raw or "structuredContent" in raw or "isError" in raw
    ):
        raise ScreenTextExtractionError(
            "unsupported screen_text representation: expected MCP envelope or text"
        )

    try:
        is_error = _require_is_error_bool(raw)
        text = _content_text(raw)
    except BaselineExtractionError as e:
        raise ScreenTextExtractionError(str(e)) from e

    raw_preserved = bound_jsonable(raw)
    structured = _structured_text(raw)

    if is_error:
        if text is None:
            raise ScreenTextExtractionError("error envelope missing content[0].text")
        if structured is not None and structured != text:
            raise ScreenTextExtractionError(
                "error envelope content[0].text and structuredContent.result contradict"
            )
        return ScreenTextExtraction(
            formatted_text="",
            raw_preserved=raw_preserved,
            sources_used=("content[0].text",),
            is_error=True,
            error_text=text,
            empty_text=False,
        )

    if text is None and structured is None:
        raise ScreenTextExtractionError(
            "successful screen_text envelope has neither content[0].text nor "
            "structuredContent.result"
        )

    sources: list[str] = []
    candidates: list[str] = []
    if text is not None:
        sources.append("content[0].text")
        candidates.append(text)
    if structured is not None:
        sources.append("structuredContent.result")
        candidates.append(structured)
    if len(candidates) == 2 and candidates[0] != candidates[1]:
        raise ScreenTextExtractionError(
            "content[0].text and structuredContent.result contradict each other"
        )

    body = candidates[0]
    if body != "" and not body.strip():
        raise ScreenTextExtractionError(
            "screen_text response is whitespace-only; ambiguous empty vs malformed"
        )

    return ScreenTextExtraction(
        formatted_text=body,
        raw_preserved=raw_preserved,
        sources_used=tuple(sources),
        is_error=False,
        empty_text=body == "",
    )
