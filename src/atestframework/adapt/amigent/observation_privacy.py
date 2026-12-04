"""Safe public failure categories for lifecycle directory-observation failures.

Provider response text and exception chains must not enter ordinary result
messages, taint reasons, or public diagnostics.
"""

from __future__ import annotations

from typing import Any

# Synthetic canaries for adversarial privacy regressions.
OBSERVATION_SENSITIVE_CANARY = "ATEST_OBS_SENSITIVE_CANARY_9b2e4d1c"
OBSERVATION_PROVIDER_ERROR_CANARY = "ATEST_OBS_PROVIDER_ERR_CANARY_4a8f01e7"

PUBLIC_OBSERVATION_FAILURE_CATEGORIES = frozenset(
    {
        "observation_communications_loss",
        "observation_interrupted",
        "observation_uncertain_completion",
        "observation_held",
        "observation_not_attempted",
        "observation_malformed_or_ambiguous",
        "observation_conflicting_markers",
        "observation_ordinary_refusal",
        "observation_unsupported",
        "observation_identity_uncertain",
        "observation_host_processing_failed",
        "observation_setup_failed",
        "observation_unknown_failure",
    }
)


def public_observation_failure_category(
    *,
    framework_kind: str | None = None,
    is_communications_loss: bool = False,
) -> str:
    kind = framework_kind or ""
    if kind == "interrupted":
        return "observation_interrupted"
    if kind == "uncertain_completion":
        return "observation_uncertain_completion"
    if kind == "held":
        return "observation_held"
    if kind == "not_attempted":
        return "observation_not_attempted"
    if kind == "malformed_marker":
        return "observation_malformed_or_ambiguous"
    if kind == "conflicting_markers":
        return "observation_conflicting_markers"
    if kind == "ordinary_refusal":
        return "observation_ordinary_refusal"
    if kind == "unsupported":
        return "observation_unsupported"
    if kind == "identity_uncertain":
        return "observation_identity_uncertain"
    if kind == "host_processing_failed":
        return "observation_host_processing_failed"
    if is_communications_loss or kind in {"unknown_ambiguous"}:
        return "observation_communications_loss"
    return "observation_unknown_failure"


def public_observation_failure_category_from_classification(classification: Any) -> str:
    kind = getattr(classification, "kind", None)
    kind_value = kind.value if hasattr(kind, "value") else (str(kind) if kind else None)
    return public_observation_failure_category(
        framework_kind=kind_value,
        is_communications_loss=bool(
            getattr(classification, "is_communications_loss", False)
        ),
    )


def public_observation_failure_message(category: str) -> str:
    if category not in PUBLIC_OBSERVATION_FAILURE_CATEGORIES:
        category = "observation_unknown_failure"
    return (
        f"restricted directory observation failed: {category} "
        "(provider detail redacted from ordinary diagnostics)"
    )


def contains_observation_canary(value: Any) -> bool:
    needles = (OBSERVATION_SENSITIVE_CANARY, OBSERVATION_PROVIDER_ERROR_CANARY)
    if isinstance(value, str):
        return any(n in value for n in needles)
    if isinstance(value, dict):
        return any(contains_observation_canary(v) for v in value.values()) or any(
            contains_observation_canary(k) for k in value.keys()
        )
    if isinstance(value, (list, tuple)):
        return any(contains_observation_canary(v) for v in value)
    return False
