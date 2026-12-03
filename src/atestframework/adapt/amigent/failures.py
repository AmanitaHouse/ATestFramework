"""Map AmiGent Area A failure markers to framework classifications.

Pinned source: AmiGent ``df51a3167c099ed63eb00e669c626e7b7d70fd5d``
(``safety.py`` markers ``AMIGENT_TESTING_ERR=…``).

Process-local AmiGent holds are **not** substitutes for durable ATestFramework
taint. Unknown / malformed / ambiguous failures are handled conservatively.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from atestframework.disposition.store import TargetDisposition
from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
    InfrastructureOutcome,
)

# Stable markers from AmiGent safety.py at Area A pin.
MARKER_UNCERTAIN = "AMIGENT_TESTING_ERR=uncertain_completion"
MARKER_NOT_ATTEMPTED = "AMIGENT_TESTING_ERR=not_attempted"
MARKER_HELD = "AMIGENT_TESTING_ERR=held"
MARKER_UNSUPPORTED = "AMIGENT_TESTING_ERR=unsupported"

_MARKER_RE = re.compile(
    r"AMIGENT_TESTING_ERR=(uncertain_completion|not_attempted|held|unsupported)",
    re.IGNORECASE,
)


class FrameworkFailureKind(str, Enum):
    UNCERTAIN_COMPLETION = "uncertain_completion"
    NOT_ATTEMPTED = "not_attempted"
    HELD = "held"
    UNSUPPORTED = "unsupported"
    ORDINARY_REFUSAL = "ordinary_refusal"
    UNKNOWN_AMBIGUOUS = "unknown_ambiguous"
    INTERRUPTED = "interrupted"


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
    # Adapter must not retry / reconnect / fallback / probe after this.
    forbids_automatic_recovery_actions: bool = True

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
        }


def extract_marker(text: str) -> str | None:
    match = _MARKER_RE.search(text or "")
    if not match:
        return None
    return f"AMIGENT_TESTING_ERR={match.group(1).lower()}"


def classify_provider_failure(
    message: str,
    *,
    interrupted: bool = False,
    operation_refusal: bool = False,
) -> FailureClassification:
    """Classify a provider error string conservatively.

    Distinguishes ordinary operation refusal from communications loss and
    uncertain completion. Functional verdicts stay ``NOT_EXECUTED`` so
    infrastructure classifications never replace functional results.
    """
    text = message or ""
    marker = extract_marker(text)
    lower = text.lower()

    if interrupted and marker is None:
        return FailureClassification(
            kind=FrameworkFailureKind.INTERRUPTED,
            provider_marker=None,
            is_communications_loss=True,
            is_uncertain_target_state=True,
            durable_disposition=TargetDisposition.UNKNOWN,
            infrastructure=InfrastructureOutcome.INTERRUPTED,
            functional=FunctionalVerdict.NOT_EXECUTED,
            cleanup=CleanupDisposition.UNCERTAIN,
            refuse_further_ordinary_ops=True,
            detail=text or "interrupted exchange without stable marker",
        )

    if marker == MARKER_UNCERTAIN or "uncertain_completion" in lower:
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
        )

    if marker == MARKER_NOT_ATTEMPTED or (
        "not_attempted" in lower and "amigent_testing_err" in lower
    ):
        return FailureClassification(
            kind=FrameworkFailureKind.NOT_ATTEMPTED,
            provider_marker=MARKER_NOT_ATTEMPTED,
            is_communications_loss=True,
            is_uncertain_target_state=False,
            # Link failed before known transmission; still hold/taint per Area A.
            durable_disposition=TargetDisposition.TAINTED,
            infrastructure=InfrastructureOutcome.COMMUNICATIONS_LOST,
            functional=FunctionalVerdict.NOT_EXECUTED,
            cleanup=CleanupDisposition.CLEANUP_WITHHELD,
            refuse_further_ordinary_ops=True,
            detail=text,
        )

    if marker == MARKER_HELD or (
        "amigent_testing_err=held" in lower
        or "this amiga is held after a communications loss" in lower
    ):
        return FailureClassification(
            kind=FrameworkFailureKind.HELD,
            provider_marker=MARKER_HELD,
            is_communications_loss=False,  # notice of prior hold, not a new drop
            is_uncertain_target_state=True,
            durable_disposition=TargetDisposition.TAINTED,
            infrastructure=InfrastructureOutcome.PREREQUISITE_BLOCKED,
            functional=FunctionalVerdict.NOT_EXECUTED,
            cleanup=CleanupDisposition.CLEANUP_WITHHELD,
            refuse_further_ordinary_ops=True,
            detail=text,
        )

    if marker == MARKER_UNSUPPORTED or (
        "amigent_testing_err=unsupported" in lower
        or "outside the testing-compatible server scope" in lower
    ):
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
        )

    if operation_refusal or _looks_like_ordinary_refusal(lower):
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
        )

    # Unknown / malformed / ambiguous → conservative communications hold.
    return FailureClassification(
        kind=FrameworkFailureKind.UNKNOWN_AMBIGUOUS,
        provider_marker=marker,
        is_communications_loss=True,
        is_uncertain_target_state=True,
        durable_disposition=TargetDisposition.UNKNOWN,
        infrastructure=InfrastructureOutcome.COMMUNICATIONS_LOST,
        functional=FunctionalVerdict.NOT_EXECUTED,
        cleanup=CleanupDisposition.UNCERTAIN,
        refuse_further_ordinary_ops=True,
        detail=text or "unknown or ambiguous provider failure",
    )


def _looks_like_ordinary_refusal(lower: str) -> bool:
    needles = (
        "amigent_read_only",
        "command refused",
        "object not found",
        "is not offered by this server",
        "refused the key",
        "read_only",
    )
    return any(n in lower for n in needles)
