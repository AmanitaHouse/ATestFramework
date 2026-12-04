"""Map AmiGent Area A failure markers to framework classifications.

Pinned source: AmiGent ``df51a3167c099ed63eb00e669c626e7b7d70fd5d``.

Non-tainting provider refusal markers are accepted only from an unambiguous
``tool_error`` envelope. Protocol and transport failures remain conservative
regardless of refusal-like text. Malformed delimiters, empty values,
punctuation suffixes and conflicting tokens are rejected.

Marker grammar is owned by ``adapt.mcp.failure_contract`` so session-level
hold decisions and adapter classification stay aligned. Callers must pass the
**complete** provider error text into ``classify_provider_failure`` before any
diagnostic truncation.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from atestframework.adapt.mcp.exchange import McpErrorKind
from atestframework.adapt.mcp.failure_contract import (
    MARKER_HELD,
    MARKER_NOT_ATTEMPTED,
    MARKER_UNCERTAIN,
    MARKER_UNSUPPORTED,
    READ_ONLY_REFUSAL_RE,
    extract_marker,
    extract_marker_tokens,
)
from atestframework.disposition.store import TargetDisposition
from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
    InfrastructureOutcome,
)

__all__ = [
    "FailureClassification",
    "FrameworkFailureKind",
    "MARKER_HELD",
    "MARKER_NOT_ATTEMPTED",
    "MARKER_UNCERTAIN",
    "MARKER_UNSUPPORTED",
    "classify_provider_failure",
    "extract_marker",
    "extract_marker_tokens",
    "host_baseline_processing_failure",
    "identity_uncertainty",
]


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
    IDENTITY_UNCERTAIN = "identity_uncertain"
    HOST_PROCESSING_FAILED = "host_processing_failed"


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


def identity_uncertainty(detail: str) -> FailureClassification:
    """Missing / malformed / mismatched roster identity — refuse further ops."""
    return FailureClassification(
        kind=FrameworkFailureKind.IDENTITY_UNCERTAIN,
        provider_marker=None,
        is_communications_loss=False,
        is_uncertain_target_state=True,
        durable_disposition=TargetDisposition.UNKNOWN,
        infrastructure=InfrastructureOutcome.SETUP_FAILED,
        functional=FunctionalVerdict.NOT_EXECUTED,
        cleanup=CleanupDisposition.UNCERTAIN,
        refuse_further_ordinary_ops=True,
        detail=detail,
        error_kind=None,
    )


def host_baseline_processing_failure(detail: str) -> FailureClassification:
    """Host-side baseline extraction/mapping defect — not target identity failure.

    Distinguishes schema/provenance/processing errors from genuine missing,
    malformed or mismatched target roster identity. Target state is not marked
    uncertain solely because the host mapper refused the payload.
    """
    return FailureClassification(
        kind=FrameworkFailureKind.HOST_PROCESSING_FAILED,
        provider_marker=None,
        is_communications_loss=False,
        is_uncertain_target_state=False,
        durable_disposition=TargetDisposition.UNKNOWN,
        infrastructure=InfrastructureOutcome.SETUP_FAILED,
        functional=FunctionalVerdict.NOT_EXECUTED,
        cleanup=CleanupDisposition.UNCERTAIN,
        refuse_further_ordinary_ops=True,
        detail=detail,
        error_kind=None,
    )


def provider_startup_failure(
    detail: str,
    *,
    subprocess_may_have_started: bool = True,
) -> FailureClassification:
    """Deferred provider launch / pre-compatibility failure (conservative hold).

    The provider subprocess may already exist, so target state is treated as
    uncertain and further ordinary operations are refused. Never retried.
    """
    return _conservative(
        FrameworkFailureKind.INTERRUPTED,
        detail or "provider startup failure",
        infrastructure=(
            InfrastructureOutcome.INTERRUPTED
            if subprocess_may_have_started
            else InfrastructureOutcome.SETUP_FAILED
        ),
        error_kind=McpErrorKind.INTERRUPTED.value,
    )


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
    """Classify a provider failure using the explicit envelope contract.

    ``message`` must be the complete provider error text. Callers may bound
    ``detail`` afterwards for disposition reasons / result messages; they must
    not truncate before classification.
    """
    text = message or ""
    kind = McpErrorKind(error_kind) if error_kind is not None else None

    # Transport / interrupted: always conservative; ignore refusal-like text.
    if interrupted or kind is McpErrorKind.INTERRUPTED:
        return _conservative(
            FrameworkFailureKind.INTERRUPTED,
            text or "interrupted exchange",
            infrastructure=InfrastructureOutcome.INTERRUPTED,
            error_kind=McpErrorKind.INTERRUPTED.value,
        )

    # Protocol errors: always conservative regardless of marker text.
    if kind is McpErrorKind.PROTOCOL_ERROR:
        return _conservative(
            FrameworkFailureKind.UNKNOWN_AMBIGUOUS,
            text or "protocol error",
            infrastructure=InfrastructureOutcome.SETUP_FAILED,
            error_kind=kind.value,
        )

    known, unknown, malformed = extract_marker_tokens(text)
    if malformed or unknown:
        return _conservative(
            FrameworkFailureKind.MALFORMED_MARKER,
            f"malformed AMIGENT_TESTING_ERR token(s); {text}",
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

    # Non-tainting unsupported / ordinary refusal: tool_error envelope only.
    if marker == MARKER_UNSUPPORTED:
        if kind is not McpErrorKind.TOOL_ERROR:
            return _conservative(
                FrameworkFailureKind.UNKNOWN_AMBIGUOUS,
                f"unsupported marker outside tool_error envelope; {text}",
                provider_marker=MARKER_UNSUPPORTED,
                error_kind=kind.value if kind else None,
            )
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
            error_kind=kind.value,
        )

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

    if operation_refusal or (
        kind is McpErrorKind.TOOL_ERROR and READ_ONLY_REFUSAL_RE.match(text.strip())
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

    return _conservative(
        FrameworkFailureKind.UNKNOWN_AMBIGUOUS,
        text or "unknown or ambiguous provider failure",
        error_kind=kind.value if kind else None,
    )
