"""Screen-text privacy helpers for public vs local diagnostics.

Full screen content and provider diagnostics may be retained in the local
authoritative evidence store. Ordinary result messages, exception strings used
in public summaries, CI fixtures and disposition reasons must expose only safe
structured failure categories — never raw screen bodies or untrusted provider
text that may embed them.
"""

from __future__ import annotations

from typing import Any, Mapping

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

# Explicit allowlist for committed public fixture outcomes (R80).
# Anything outside this tree is dropped — no heuristic retention of free-form
# diagnostic strings.
_PUBLIC_FIXTURE_TOP_KEYS = frozenset(
    {
        "label",
        "collection_kind",
        "empty_text",
        "window_header_count",
        "row_line_count",
        "char_count",
        "note_line_count",
        "opcodes",
        "opcodes_ok",
        "text_seen",
        "handshakes",
        "plaintext_knocks",
        "path_verification",
        "restricted_physical_exchange",
        "disposition",
        "provider_termination",
        "public_summary",
        "further_request_refused",
        "failure_observed",
        "failure_exception_type",
        "public_failure_category",
        "public_failure_message",
        "case_harness_failed",
        "close_failed",
        "close_exception_type",
        # Host isolation / admission-gate metadata (never provider/screen text).
        "net_ns",
        "digest",
        "admission_refused",
        "unexpected_success",
    }
)
_PUBLIC_DISPOSITION_KEYS = frozenset(
    {
        "fully_complete",
        "exclusion_retained",
        "successful_baseline_collection",
        "autonomous_discovery",
        "is_verified_operational_baseline",
        "permitted_operation",
    }
)
_PUBLIC_PROVIDER_TERMINATION_KEYS = frozenset(
    {
        "verified_exited",
        "returncode",
        "is_target_recovery",
    }
)
_PUBLIC_SUMMARY_KEYS = frozenset(
    {
        "collection_kind",
        "empty_text",
        "window_header_count",
        "row_line_count",
        "char_count",
        "note_line_count",
        "provenance_tier",
        "provenance_source",
        "interpretation_limits",
        "contents_sensitivity",
        "raw_text_redacted",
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
    if framework_kind == "unsupported":
        return "screen_text_provider_tool_error"
    if framework_kind == "ordinary_refusal":
        return "screen_text_ordinary_refusal"
    if framework_kind == "host_processing_failed":
        return "screen_text_host_processing_failed"
    if framework_kind in {"identity_uncertain"}:
        return "screen_text_setup_failed"
    if framework_kind in {"malformed_marker", "conflicting_markers"}:
        return "screen_text_malformed_or_ambiguous"
    if is_communications_loss or framework_kind in {
        "uncertain_completion",
        "not_attempted",
        "held",
    }:
        return "screen_text_communications_loss"
    return "screen_text_unknown_failure"


def public_failure_category_from_classification(classification: Any) -> str:
    """Derive the public category from an actual FailureClassification."""
    kind = getattr(classification, "kind", None)
    kind_value = kind.value if hasattr(kind, "value") else (str(kind) if kind else None)
    return public_failure_category(
        framework_kind=kind_value,
        is_communications_loss=bool(
            getattr(classification, "is_communications_loss", False)
        ),
        interrupted=kind_value == "interrupted",
    )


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


def publish_screen_text_fixture_outcome(outcome: Mapping[str, Any]) -> dict[str, Any]:
    """Build a public fixture outcome from an explicit safe-field allowlist.

    Free-form diagnostic strings (``error``, ``close_error``, tracebacks,
    nested exception text, short arbitrary secrets) are dropped rather than
    heuristically scrubbed.
    """
    src = dict(outcome)
    out: dict[str, Any] = {}

    for key in (
        "label",
        "collection_kind",
        "empty_text",
        "window_header_count",
        "row_line_count",
        "char_count",
        "note_line_count",
        "opcodes_ok",
        "text_seen",
        "handshakes",
        "plaintext_knocks",
        "path_verification",
        "restricted_physical_exchange",
        "failure_observed",
        "case_harness_failed",
        "close_failed",
        "admission_refused",
        "unexpected_success",
        "net_ns",
        "digest",
    ):
        if key in src:
            out[key] = src[key]

    if "opcodes" in src and isinstance(src["opcodes"], dict):
        out["opcodes"] = {
            str(k): int(v) for k, v in sorted(src["opcodes"].items(), key=lambda kv: str(kv[0]))
        }

    if "disposition" in src and isinstance(src["disposition"], dict):
        out["disposition"] = {
            k: src["disposition"][k]
            for k in _PUBLIC_DISPOSITION_KEYS
            if k in src["disposition"]
        }

    if "provider_termination" in src and isinstance(src["provider_termination"], dict):
        out["provider_termination"] = {
            k: src["provider_termination"][k]
            for k in _PUBLIC_PROVIDER_TERMINATION_KEYS
            if k in src["provider_termination"]
        }

    if "public_summary" in src and isinstance(src["public_summary"], dict):
        summary = {
            k: src["public_summary"][k]
            for k in _PUBLIC_SUMMARY_KEYS
            if k in src["public_summary"]
        }
        summary.pop("raw_text", None)
        summary["raw_text_redacted"] = True
        out["public_summary"] = summary

    # Bool-only: never publish exception strings for further-request probes.
    if "further_request_refused" in src:
        val = src["further_request_refused"]
        out["further_request_refused"] = val if isinstance(val, bool) else bool(val)

    # Type names only (no messages).
    for key in ("failure_exception_type", "close_exception_type"):
        if key in src and isinstance(src[key], str):
            out[key] = src[key]

    cat = src.get("public_failure_category")
    if isinstance(cat, str) and cat in PUBLIC_FAILURE_CATEGORIES:
        out["public_failure_category"] = cat
        msg = src.get("public_failure_message")
        if isinstance(msg, str) and msg.startswith("restricted amiga_screen_text failed:"):
            out["public_failure_message"] = msg
        else:
            out["public_failure_message"] = public_failure_message(cat)

    # Defence: never emit keys outside the allowlist.
    return {k: v for k, v in out.items() if k in _PUBLIC_FIXTURE_TOP_KEYS}


def scrub_public_structure(value: Any) -> Any:
    """Legacy deep scrubber retained for unit-test helpers.

    Public fixture publication must use ``publish_screen_text_fixture_outcome``
    (allowlist). This scrubber is not the fixture publication boundary.
    """
    drop_keys = {
        "raw_text",
        "formatted_text",
        "formatted_listing",
        "screen_text_local",
        "capture_local",
        "local_diagnostic",
        "sample_text",
        "error",
        "close_error",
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
                    out[k] = [
                        _scrub_message(x) if isinstance(x, str) else _scrub(x) for x in v
                    ]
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
    if text.startswith("window ") or "\n  (" in text or "\n  " in text:
        return public_failure_message("screen_text_unknown_failure")
    if text.startswith("restricted amiga_screen_text failed:"):
        return text
    if any(text == c or text.endswith(c) for c in PUBLIC_FAILURE_CATEGORIES):
        return text
    if len(text) > 160 or "amigentd" in text.lower() or "NOTEXT" in text:
        return public_failure_message("screen_text_unknown_failure")
    return text
