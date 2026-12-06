"""Lifecycle package — application contract and nine-stage runner."""

from __future__ import annotations

from typing import Any

from .application_lifecycle import (
    LIFECYCLE_CAPABILITY,
    ApplicationLifecycleEvidence,
    SessionOwnershipRecord,
    TerminationClass,
    build_orderly_lifecycle_evidence,
    disposition_for_lifecycle_issues,
    lifecycle_required,
    validate_application_lifecycle_evidence,
)

__all__ = [
    "LIFECYCLE_CAPABILITY",
    "ApplicationLifecycleEvidence",
    "LifecycleRunner",
    "SessionOwnershipRecord",
    "TerminationClass",
    "build_orderly_lifecycle_evidence",
    "disposition_for_lifecycle_issues",
    "lifecycle_required",
    "validate_application_lifecycle_evidence",
]


def __getattr__(name: str) -> Any:
    # Lazy import avoids validate ↔ runner circular import at package load.
    if name == "LifecycleRunner":
        from .runner import LifecycleRunner

        return LifecycleRunner
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
