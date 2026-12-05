"""Overall success policy — functional PASS must not mask other dimensions."""
from __future__ import annotations

from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
    InfrastructureOutcome,
    RunResult,
)

_CLEAN_OK = frozenset(
    {
        CleanupDisposition.CLEAN,
        CleanupDisposition.CLEANUP_NOT_REQUIRED,
    }
)


def dimensions_fully_successful(result: RunResult) -> bool:
    """True only when functional, infrastructure, cleanup and taint all succeed."""
    return (
        result.functional == FunctionalVerdict.PASS
        and result.infrastructure == InfrastructureOutcome.COMPLETED
        and result.cleanup in _CLEAN_OK
        and not result.tainted
        and not result.disposition_persist_failed
    )


def assertion_fail_with_clean_infra(result: RunResult) -> bool:
    """Functional FAIL with otherwise successful infrastructure/cleanup."""
    return (
        result.functional == FunctionalVerdict.FAIL
        and result.infrastructure == InfrastructureOutcome.COMPLETED
        and result.cleanup in _CLEAN_OK
        and not result.tainted
        and not result.disposition_persist_failed
    )


def annotate_non_masking(result: RunResult) -> None:
    """Record an explicit message when PASS assertions coexist with other failures."""
    if result.functional != FunctionalVerdict.PASS:
        return
    if dimensions_fully_successful(result):
        return
    parts: list[str] = []
    if result.infrastructure != InfrastructureOutcome.COMPLETED:
        parts.append(f"infrastructure={result.infrastructure.value}")
    if result.cleanup not in _CLEAN_OK:
        parts.append(f"cleanup={result.cleanup.value}")
    if result.tainted:
        parts.append(f"tainted={result.taint_reason or 'yes'}")
    if result.disposition_persist_failed:
        parts.append("disposition_persist_failed")
    msg = (
        "functional PASS does not mask "
        + ", ".join(parts)
        + "; overall run is unsuccessful"
    )
    if msg not in result.messages:
        result.messages.append(msg)
