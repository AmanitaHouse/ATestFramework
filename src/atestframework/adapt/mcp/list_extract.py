"""Extract ``amiga_list`` formatted text from MCP tool-result envelopes.

Unlike baseline JSON extraction, a successful listing is plain text (possibly
empty). Empty text after a non-error envelope is a successful empty directory.
Malformed / ambiguous envelopes raise.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .baseline_extract import BaselineExtractionError, _content_text, _require_is_error_bool
from .evidence_limits import BoundedPayload, bound_jsonable


class ListExtractionError(ValueError):
    """Envelope cannot be safely reduced to a directory listing."""


@dataclass(frozen=True)
class ListExtraction:
    formatted_listing: str
    raw_preserved: BoundedPayload
    sources_used: tuple[str, ...]
    is_error: bool
    error_text: str | None = None
    empty_directory: bool = False

    def to_dict(self) -> dict:
        return {
            "formatted_listing": self.formatted_listing,
            "raw_preserved": self.raw_preserved.to_dict(),
            "sources_used": list(self.sources_used),
            "is_error": self.is_error,
            "error_text": self.error_text,
            "empty_directory": self.empty_directory,
        }


def _structured_text(envelope: dict[str, Any]) -> str | None:
    if "structuredContent" not in envelope:
        return None
    structured = envelope.get("structuredContent")
    if structured is None:
        raise ListExtractionError("structuredContent present but null")
    if not isinstance(structured, dict):
        raise ListExtractionError("structuredContent must be an object")
    if "result" not in structured:
        raise ListExtractionError("structuredContent.result missing")
    result = structured["result"]
    if not isinstance(result, str):
        raise ListExtractionError(
            "amiga_list structuredContent.result must be a string "
            f"(formatted listing), got {type(result).__name__}"
        )
    return result


def extract_list_or_error(raw: Any) -> ListExtraction:
    """Extract formatted listing text or a tool error from a tools/call result."""
    if isinstance(raw, str):
        # Direct text (offline simulator / unit fixtures).
        empty = raw == ""
        return ListExtraction(
            formatted_listing=raw,
            raw_preserved=bound_jsonable(raw),
            sources_used=("direct_text",),
            is_error=False,
            empty_directory=empty,
        )

    if not isinstance(raw, dict):
        raise ListExtractionError(
            f"list result must be an object or string, got {type(raw).__name__}"
        )

    # Plain success object used only in unit fixtures — not an MCP envelope.
    if (
        "formatted_listing" in raw
        and "content" not in raw
        and "structuredContent" not in raw
        and "isError" not in raw
    ):
        text = raw.get("formatted_listing")
        if not isinstance(text, str):
            raise ListExtractionError("formatted_listing must be a string")
        return ListExtraction(
            formatted_listing=text,
            raw_preserved=bound_jsonable(raw),
            sources_used=("direct_object",),
            is_error=False,
            empty_directory=text == "",
        )

    if not (
        "content" in raw or "structuredContent" in raw or "isError" in raw
    ):
        raise ListExtractionError(
            "unsupported list representation: expected MCP envelope or text"
        )

    try:
        is_error = _require_is_error_bool(raw)
        text = _content_text(raw)
    except BaselineExtractionError as e:
        raise ListExtractionError(str(e)) from e

    raw_preserved = bound_jsonable(raw)
    structured: str | None
    try:
        structured = _structured_text(raw)
    except ListExtractionError:
        raise

    if is_error:
        if text is None:
            raise ListExtractionError("error envelope missing content[0].text")
        if structured is not None and structured != text:
            raise ListExtractionError(
                "error envelope content[0].text and structuredContent.result contradict"
            )
        return ListExtraction(
            formatted_listing="",
            raw_preserved=raw_preserved,
            sources_used=("content[0].text",),
            is_error=True,
            error_text=text,
            empty_directory=False,
        )

    if text is None and structured is None:
        raise ListExtractionError(
            "successful list envelope has neither content[0].text nor "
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
        raise ListExtractionError(
            "content[0].text and structuredContent.result contradict each other"
        )

    listing = candidates[0]
    # Successful empty directory: exact empty string. Whitespace-only is ambiguous.
    if listing != "" and not listing.strip():
        raise ListExtractionError(
            "list response is whitespace-only; ambiguous empty vs malformed"
        )

    return ListExtraction(
        formatted_listing=listing,
        raw_preserved=raw_preserved,
        sources_used=tuple(sources),
        is_error=False,
        empty_directory=listing == "",
    )
