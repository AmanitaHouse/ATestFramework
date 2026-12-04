"""Screen-text privacy helpers for public vs local diagnostics.

Full screen content and provider diagnostics may be retained in the local
authoritative evidence store. Ordinary result messages, exception strings used
in public summaries, CI fixtures and disposition reasons must expose only safe
structured failure categories — never raw screen bodies or untrusted provider
text that may embed them.
"""

from __future__ import annotations

from typing import Any

# Synthetic canary used in unit/isolated tests. Must never appear in public
# summaries, fixture outcomes or ordinary exception rendering.
SCREEN_TEXT_SENSITIVE_CANARY = "ATEST_SCREEN_TEXT_CANARY_7f3c9e2a"

# Structured public failure categories (no free-form provider text).
PUBLIC_FAILURE_CATEGORIES = frozenset(
    {
        "screen_text_unsupported_or_unavailable",
        "screen_text_malformed_or_ambiguous",
        "screen_text_provider_tool_error",
        "screen_text_communications_loss",
        "screen_text_setup_failed",
        "screen_text_host_processing_failed",
        "screen_text_interrupted",
        "screen_text_ordinary_refusal",
        "screen_text_unknown_failure",
    }
)


def public_failure_category(
    *,
    framework_kind: str | None = None,
    is_communications_loss: bool = False,
    interrupted: bool = False,
    unsupported: bool = False,
    malformed: bool = False,
) -> str:
    """Map a classified failure to a safe public category string."""
    if unsupported:
        return "screen_text_unsupported_or_unavailable"
    if malformed:
        return "screen_text_malformed_or_ambiguous"
    if interrupted or framework_kind == "interrupted":
        return "screen_text_interrupted"
    if is_communications_loss or framework_kind in {
        "uncertain_completion",
        "not_attempted",
        "held",
    }:
        return "screen_text_communications_loss"
    if framework_kind == "unsupported":
        return "screen_text_provider_tool_error"
    if framework_kind == "ordinary_refusal":
        return "screen_text_ordinary_refusal"
    if framework_kind == "host_processing_failed":
        return "screen_text_host_processing_failed"
    if framework_kind in {"identity_uncertain"}:
        return "screen_text_setup_failed"
    return "screen_text_unknown_failure"


def public_failure_message(category: str) -> str:
    if category not in PUBLIC_FAILURE_CATEGORIES:
        category = "screen_text_unknown_failure"
    return (
        f"restricted amiga_screen_text failed: {category} "
        "(screen content redacted from ordinary diagnostics)"
    )


def contains_screen_text_canary(value: Any) -> bool:
    """True if the canary appears anywhere in a JSON-able structure or string."""
    needle = SCREEN_TEXT_SENSITIVE_CANARY
    if isinstance(value, str):
        return needle in value
    if isinstance(value, dict):
        return any(contains_screen_text_canary(v) for v in value.values()) or any(
            contains_screen_text_canary(k) for k in value.keys()
        )
    if isinstance(value, (list, tuple)):
        return any(contains_screen_text_canary(v) for v in value)
    return False


def scrub_public_structure(value: Any) -> Any:
    """Deep-copy scrubber for public fixture / summary trees.

    Removes known local-only keys and replaces any string that looks like it
    carries screen content (canary, window rows, or long free-form bodies) with
    a redaction token. Does not rely on truncation alone.
    """
    drop_keys = {
        "raw_text",
        "formatted_text",
        "formatted_listing",
        "screen_text_local",
        "capture_local",
        "local_diagnostic",
        "sample_text",
        "error",  # free-form exception strings may embed provider/screen text
    }

    def _scrub(obj: Any) -> Any:
        if isinstance(obj, dict):
            out: dict[str, Any] = {}
            for k, v in obj.items():
                if k in drop_keys:
                    out[k] = "<redacted>"
                    continue
                if k in {"detail", "messages"} and isinstance(v, str):
                    out[k] = _scrub_message(v)
                elif k == "messages" and isinstance(v, list):
                    out[k] = [_scrub_message(x) if isinstance(x, str) else _scrub(x) for x in v]
                else:
                    out[k] = _scrub(v)
            return out
        if isinstance(obj, list):
            return [_scrub(v) for v in obj]
        if isinstance(obj, tuple):
            return tuple(_scrub(v) for v in obj)
        if isinstance(obj, str):
            return _scrub_message(obj)
        return obj

    return _scrub(value)


def _scrub_message(text: str) -> str:
    if SCREEN_TEXT_SENSITIVE_CANARY in text:
        return public_failure_message("screen_text_unknown_failure")
    # Window-row layout or long free-form bodies are not ordinary public detail.
    if text.startswith("window ") or "\n  (" in text or "\n  " in text:
        return public_failure_message("screen_text_unknown_failure")
    if text.startswith("restricted amiga_screen_text failed:"):
        return text
    if any(text == c or text.endswith(c) for c in PUBLIC_FAILURE_CATEGORIES):
        return text
    # Provider/status dumps and other free-form text stay out of public views.
    if len(text) > 160 or "amigentd" in text.lower() or "NOTEXT" in text:
        return public_failure_message("screen_text_unknown_failure")
    return text
