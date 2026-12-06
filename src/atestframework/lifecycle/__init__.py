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
    VerifiedAcquisition,
    build_orderly_lifecycle_evidence,
    disposition_for_lifecycle_issues,
    is_genuine_lifecycle_authorisation,
    lifecycle_required,
    seal_lifecycle_objective_authorisation,
    validate_application_lifecycle_evidence,
)
from .retained_artefacts import RetainedArtefactStore, sha256_hex

__all__ = [
    "LIFECYCLE_CAPABILITY",
    "ApplicationLifecycleEvidence",
    "EvidenceProvenance",
    "LifecycleEvidenceBinding",
    "LifecycleObjectiveAuthorisation",
    "LifecycleRunner",
    "ObservationArtefact",
    "PermittedOperation",
    "RetainedArtefactStore",
    "SessionOwnershipLedger",
    "SessionOwnershipRecord",
    "TerminationClass",
    "VerificationStage",
    "VerifiedAcquisition",
    "build_orderly_lifecycle_evidence",
    "disposition_for_lifecycle_issues",
    "is_genuine_lifecycle_authorisation",
    "lifecycle_required",
    "seal_lifecycle_objective_authorisation",
    "sha256_hex",
    "validate_application_lifecycle_evidence",
]


def __getattr__(name: str) -> Any:
    if name == "LifecycleRunner":
        from .runner import LifecycleRunner

        return LifecycleRunner
    if name == "ReferenceLifecycleFixture":
        from .reference_fixture import ReferenceLifecycleFixture

        return ReferenceLifecycleFixture
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
