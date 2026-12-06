"""Lifecycle package — application contract and nine-stage runner."""

from __future__ import annotations

from typing import Any

from .application_lifecycle import (
    LIFECYCLE_CAPABILITY,
    ApplicationLifecycleEvidence,
    EvidenceProvenance,
    LifecycleEvidenceBinding,
    LifecycleObjectiveAuthorisation,
    ObservationArtefact,
    PermittedOperation,
    SessionOwnershipLedger,
    SessionOwnershipRecord,
    TerminationClass,
    VerificationStage,
    build_orderly_lifecycle_evidence,
    default_observed_artefacts,
    disposition_for_lifecycle_issues,
    is_genuine_lifecycle_authorisation,
    lifecycle_required,
    seal_lifecycle_objective_authorisation,
    validate_application_lifecycle_evidence,
)

__all__ = [
    "LIFECYCLE_CAPABILITY",
    "ApplicationLifecycleEvidence",
    "EvidenceProvenance",
    "LifecycleEvidenceBinding",
    "LifecycleObjectiveAuthorisation",
    "LifecycleRunner",
    "ObservationArtefact",
    "PermittedOperation",
    "SessionOwnershipLedger",
    "SessionOwnershipRecord",
    "TerminationClass",
    "VerificationStage",
    "build_orderly_lifecycle_evidence",
    "default_observed_artefacts",
    "disposition_for_lifecycle_issues",
    "is_genuine_lifecycle_authorisation",
    "lifecycle_required",
    "seal_lifecycle_objective_authorisation",
    "validate_application_lifecycle_evidence",
]


def __getattr__(name: str) -> Any:
    # Lazy import avoids validate ↔ runner circular import at package load.
    if name == "LifecycleRunner":
        from .runner import LifecycleRunner

        return LifecycleRunner
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
