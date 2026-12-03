"""Map AmiGent Area A failure markers to framework classifications.

Pinned source: AmiGent ``df51a3167c099ed63eb00e669c626e7b7d70fd5d``
(``safety.py`` markers ``AMIGENT_TESTING_ERR=…``).

Complete, unambiguous markers are required. Unknown suffixes, conflicting
markers and malformed marker values are rejected conservatively. Interrupted
exchanges never become harmless refusals merely because error text contains
``unsupported`` or ``read_only``. Broad substring matching is not used for
ordinary refusals.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from atestframework.adapt.mcp.exchange import McpErrorKind
from atestframework.disposition.store import TargetDisposition
from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
    InfrastructureOutcome,
)

MARKER_UNCERTAIN = "AMIGENT_TESTING_ERR=uncertain_completion"
MARKER_NOT_ATTEMPTED = "AMIGENT_TESTING_ERR=not_attempted"
MARKER_HELD = "AMIGENT_TESTING_ERR=held"
MARKER_UNSUPPORTED = "AMIGENT_TESTING_ERR=unsupported"

_KNOWN_MARKER_VALUES = frozenset({
    "uncertain_completion",
    "not_attempted",
    "held",
    "unsupported",
})

# Capture known and unknown suffixes; case-sensitive token after '='.
_MARKER_TOKEN_RE = re.compile(r"AMIGENT_TESTING_ERR=([A-Za-z0-9_]+)")

# Explicit AmiGent read-only refusal from pinned server.py — not broad search.
_READ_ONLY_REFUSAL_RE = re.compile(
    r"^AMIGENT_READ_ONLY:\s+\S+ is not offered by this server\s*$"
)


class FrameworkFailureKind(str, Enum):
    UNCERTAIN_COMPLETION = "uncertain_completion"
    NOT_ATTEMPTED = "not_attempted"
    HELD = "held"
    UNSUPPORTED = "unsupported"
    ORDINARY_REFUSAL = "ordinary_refusal"
    UNKNOWN_AMBIGUOUS = "unknown_ambiguous"
    INTERRUPTED = "interrupted"
    MALFORMED_MARKER = "malformed_marker"
    CONFLICTING_MARKERS = "conflicting_markers"


@dataclass(frozen=True)
class FailureClassification:
    kind: FrameworkFailureKind
    provider_marker: str | None
    is_communications_loss: bool
    is_uncertain_target_state: bool
    durable_disposition: TargetDisposition | None
    infrastructure: InfrastructureOutcome
    functional: FunctionalVerdict
    cleanup: CleanupDisposition
    refuse_further_ordinary_ops: bool
    detail: str
    forbids_automatic_recovery_actions: bool = True
    error_kind: str | None = None

    def to_dict(self) -> dict:
        return {
            "kind": self.kind.value,
            "provider_marker": self.provider_marker,
            "is_communications_loss": self.is_communications_loss,
            "is_uncertain_target_state": self.is_uncertain_target_state,
            "durable_disposition": (
                self.durable_disposition.value if self.durable_disposition else None
            ),
            "infrastructure": self.infrastructure.value,
            "functional": self.functional.value,
            "cleanup": self.cleanup.value,
            "refuse_further_ordinary_ops": self.refuse_further_ordinary_ops,
            "detail": self.detail,
            "forbids_automatic_recovery_actions": (
                self.forbids_automatic_recovery_actions
            ),
            "error_kind": self.error_kind,
        }


def extract_marker_tokens(text: str) -> tuple[list[str], list[str]]:
    """Return (known_values, unknown_values) from AMIGENT_TESTING_ERR tokens."""
    known: list[str] = []
    unknown: list[str] = []
    for match in _MARKER_TOKEN_RE.finditer(text or ""):
        value = match.group(1)
        if value in _KNOWN_MARKER_VALUES:
            known.append(value)
        else:
            unknown.append(value)
    return known, unknown


def extract_marker(text: str) -> str | None:
    known, unknown = extract_marker_tokens(text)
    if unknown or len(set(known)) != 1:
        return None
    return f"AMIGENT_TESTING_ERR={known[0]}"


def _conservative(
    kind: FrameworkFailureKind,
    detail: str,
    *,
    provider_marker: str | None = None,
    infrastructure: InfrastructureOutcome = InfrastructureOutcome.COMMUNICATIONS_LOST,
    error_kind: str | None = None,
) -> FailureClassification:
    return FailureClassification(
        kind=kind,
        provider_marker=provider_marker,
        is_communications_loss=True,
        is_uncertain_target_state=True,
        durable_disposition=TargetDisposition.UNKNOWN,
        infrastructure=infrastructure,
        functional=FunctionalVerdict.NOT_EXECUTED,
        cleanup=CleanupDisposition.UNCERTAIN,
        refuse_further_ordinary_ops=True,
        detail=detail,
        error_kind=error_kind,
    )


def classify_provider_failure(
    message: str,
    *,
    interrupted: bool = False,
    error_kind: McpErrorKind | str | None = None,
    operation_refusal: bool = False,
) -> FailureClassification:
    """Classify a provider failure using the explicit envelope contract."""
    text = message or ""
    kind = McpErrorKind(error_kind) if error_kind is not None else None
    if interrupted or kind is McpErrorKind.INTERRUPTED:
        # Interrupted transport never becomes a harmless refusal.
        return _conservative(
            FrameworkFailureKind.INTERRUPTED,
            text or "interrupted exchange",
            infrastructure=InfrastructureOutcome.INTERRUPTED,
            error_kind=McpErrorKind.INTERRUPTED.value,
        )

    known, unknown = extract_marker_tokens(text)
    if unknown:
        return _conservative(
            FrameworkFailureKind.MALFORMED_MARKER,
            f"malformed AMIGENT_TESTING_ERR suffix(es): {unknown}; {text}",
            error_kind=kind.value if kind else None,
        )
    distinct = sorted(set(known))
    if len(distinct) > 1:
        return _conservative(
            FrameworkFailureKind.CONFLICTING_MARKERS,
            f"conflicting AMIGENT_TESTING_ERR markers: {distinct}; {text}",
            error_kind=kind.value if kind else None,
        )

    marker = f"AMIGENT_TESTING_ERR={distinct[0]}" if distinct else None

    if marker == MARKER_UNCERTAIN:
        return FailureClassification(
            kind=FrameworkFailureKind.UNCERTAIN_COMPLETION,
            provider_marker=MARKER_UNCERTAIN,
            is_communications_loss=True,
            is_uncertain_target_state=True,
            durable_disposition=TargetDisposition.UNKNOWN,
            infrastructure=InfrastructureOutcome.COMMUNICATIONS_LOST,
            functional=FunctionalVerdict.NOT_EXECUTED,
            cleanup=CleanupDisposition.UNCERTAIN,
            refuse_further_ordinary_ops=True,
            detail=text,
            error_kind=kind.value if kind else None,
        )

    if marker == MARKER_NOT_ATTEMPTED:
        return FailureClassification(
            kind=FrameworkFailureKind.NOT_ATTEMPTED,
            provider_marker=MARKER_NOT_ATTEMPTED,
            is_communications_loss=True,
            is_uncertain_target_state=False,
            durable_disposition=TargetDisposition.TAINTED,
            infrastructure=InfrastructureOutcome.COMMUNICATIONS_LOST,
            functional=FunctionalVerdict.NOT_EXECUTED,
            cleanup=CleanupDisposition.CLEANUP_WITHHELD,
            refuse_further_ordinary_ops=True,
            detail=text,
            error_kind=kind.value if kind else None,
        )

    if marker == MARKER_HELD:
        return FailureClassification(
            kind=FrameworkFailureKind.HELD,
            provider_marker=MARKER_HELD,
            is_communications_loss=False,
            is_uncertain_target_state=True,
            durable_disposition=TargetDisposition.TAINTED,
            infrastructure=InfrastructureOutcome.PREREQUISITE_BLOCKED,
            functional=FunctionalVerdict.NOT_EXECUTED,
            cleanup=CleanupDisposition.CLEANUP_WITHHELD,
            refuse_further_ordinary_ops=True,
            detail=text,
            error_kind=kind.value if kind else None,
        )

    if marker == MARKER_UNSUPPORTED:
        return FailureClassification(
            kind=FrameworkFailureKind.UNSUPPORTED,
            provider_marker=MARKER_UNSUPPORTED,
            is_communications_loss=False,
            is_uncertain_target_state=False,
            durable_disposition=None,
            infrastructure=InfrastructureOutcome.PREREQUISITE_BLOCKED,
            functional=FunctionalVerdict.NOT_EXECUTED,
            cleanup=CleanupDisposition.CLEANUP_NOT_REQUIRED,
            refuse_further_ordinary_ops=False,
            detail=text,
            error_kind=kind.value if kind else None,
        )

    # Ordinary refusal only via explicit contract — no broad substring matching.
    if operation_refusal or (
        kind is McpErrorKind.TOOL_ERROR and _READ_ONLY_REFUSAL_RE.match(text.strip())
    ):
        return FailureClassification(
            kind=FrameworkFailureKind.ORDINARY_REFUSAL,
            provider_marker=None,
            is_communications_loss=False,
            is_uncertain_target_state=False,
            durable_disposition=None,
            infrastructure=InfrastructureOutcome.PREREQUISITE_BLOCKED,
            functional=FunctionalVerdict.NOT_EXECUTED,
            cleanup=CleanupDisposition.CLEANUP_NOT_REQUIRED,
            refuse_further_ordinary_ops=False,
            detail=text,
            error_kind=kind.value if kind else None,
        )

    if kind is McpErrorKind.PROTOCOL_ERROR:
        return _conservative(
            FrameworkFailureKind.UNKNOWN_AMBIGUOUS,
            text or "protocol error without stable Area A marker",
            infrastructure=InfrastructureOutcome.SETUP_FAILED,
            error_kind=kind.value,
        )

    return _conservative(
        FrameworkFailureKind.UNKNOWN_AMBIGUOUS,
        text or "unknown or ambiguous provider failure",
        error_kind=kind.value if kind else None,
    )
