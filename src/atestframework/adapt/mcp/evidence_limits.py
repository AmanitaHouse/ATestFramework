"""Bounded retention policy for raw provider MCP evidence.

Truncation or omission must be explicitly recorded. Completeness must not be
claimed when mandatory material was truncated or could not be persisted.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


# Soft cap for a single raw provider text/JSON blob persisted as evidence.
DEFAULT_MAX_RAW_CHARS = 64_000
# Absolute hard cap for a stdio transport message line.
DEFAULT_MAX_TRANSPORT_BYTES = 256_000


@dataclass(frozen=True)
class BoundedPayload:
    value: Any
    truncated: bool
    original_size: int | None
    retained_size: int | None
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "value": self.value,
            "truncated": self.truncated,
            "original_size": self.original_size,
            "retained_size": self.retained_size,
            "note": self.note,
        }


def bound_raw_text(
    text: str,
    *,
    max_chars: int = DEFAULT_MAX_RAW_CHARS,
) -> BoundedPayload:
    if not isinstance(text, str):
        text = str(text)
    original = len(text)
    if original <= max_chars:
        return BoundedPayload(
            value=text,
            truncated=False,
            original_size=original,
            retained_size=original,
        )
    retained = text[:max_chars]
    return BoundedPayload(
        value=retained + "\n…[TRUNCATED]",
        truncated=True,
        original_size=original,
        retained_size=max_chars,
        note=(
            f"raw provider text truncated from {original} to {max_chars} characters; "
            "evidence is incomplete for the omitted suffix"
        ),
    )


def bound_jsonable(
    value: Any,
    *,
    max_chars: int = DEFAULT_MAX_RAW_CHARS,
) -> BoundedPayload:
    """Bound nested JSON-like values by serialising large strings."""
    import json

    if isinstance(value, str):
        return bound_raw_text(value, max_chars=max_chars)
    try:
        encoded = json.dumps(value, default=str)
    except (TypeError, ValueError):
        return bound_raw_text(repr(value), max_chars=max_chars)
    if len(encoded) <= max_chars:
        return BoundedPayload(
            value=value,
            truncated=False,
            original_size=len(encoded),
            retained_size=len(encoded),
        )
    # Persist a truncated encoding rather than silently dropping fields.
    truncated = bound_raw_text(encoded, max_chars=max_chars)
    return BoundedPayload(
        value={"_truncated_json": truncated.value},
        truncated=True,
        original_size=truncated.original_size,
        retained_size=truncated.retained_size,
        note=truncated.note,
    )
