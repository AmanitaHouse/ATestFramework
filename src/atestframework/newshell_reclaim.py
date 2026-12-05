"""NewShell/EndShell free-memory reclaim defect — constants and analysis.

ApolloOS defect candidate: after Workbench ``NewShell`` → ``EndShell``,
``sysinfo.total_free`` drops by a reproducible quantum while the Shell window
is absent and no Shell task remains listed.

AmigaOS 3.1 disposable WinUAE reference reclaims to within reclaim slack.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

# Measured on apollo-v4-sa-phys-1 (ApolloOS), ADR-0012 Shell-route isolation.
APOLLOOS_NEWSHELL_ENDSHELL_QUANTUM_BYTES = -53208

# Idle full Shell-route (stage/run idle harness/cleanup) on the same target.
APOLLOOS_IDLE_SHELL_ROUTE_QUANTUM_BYTES = -53896

# Warm full-suite successive step after RexxMast-resident baseline (r6).
APOLLOOS_WARM_ALL_STEP_QUANTUM_BYTES = -55152

# Framework reclaim slack (must not be inflated to mask this defect).
RECLAIM_SLACK_BYTES = 512

DEFECT_ID = "newshell_endshell_unreclaimed_53208"
DEFECT_CLASSIFICATION = "apolloos_defect_candidate"


@dataclass(frozen=True)
class ReclaimSample:
    """One open→close free-memory sample."""

    delta_bytes: int
    window_gone: bool
    process_task_still_listed: bool


def within_slack(delta: int, expected: int, slack: int = RECLAIM_SLACK_BYTES) -> bool:
    return abs(delta - expected) <= slack


def near_zero(delta: int, slack: int = RECLAIM_SLACK_BYTES) -> bool:
    return abs(delta) <= slack


def apolloos_quantum_match(
    deltas: Iterable[int], *, slack: int = RECLAIM_SLACK_BYTES
) -> bool:
    """True when every delta matches the ApolloOS NewShell quantum within slack."""
    rows = list(deltas)
    return bool(rows) and all(
        within_slack(d, APOLLOOS_NEWSHELL_ENDSHELL_QUANTUM_BYTES, slack) for d in rows
    )


def reference_reclaims(
    deltas: Iterable[int], *, slack: int = RECLAIM_SLACK_BYTES
) -> bool:
    """True when every delta is within reclaim slack of zero (AmigaOS reference)."""
    rows = list(deltas)
    return bool(rows) and all(near_zero(d, slack) for d in rows)


def process_terminated_with_window(samples: Iterable[ReclaimSample]) -> bool:
    """Window gone and Shell process not still listed for every sample."""
    rows = list(samples)
    return bool(rows) and all(
        s.window_gone and not s.process_task_still_listed for s in rows
    )


def classify_vs_reference(
    *,
    apollo_deltas: Iterable[int],
    reference_deltas: Iterable[int],
) -> str:
    """Return a short classification string for fixture/regression assertions."""
    apollo_ok = apolloos_quantum_match(apollo_deltas)
    ref_ok = reference_reclaims(reference_deltas)
    if apollo_ok and ref_ok:
        return DEFECT_CLASSIFICATION
    if apollo_ok and not ref_ok:
        return "apolloos_and_reference_both_retain"
    if not apollo_ok and ref_ok:
        return "apolloos_quantum_not_matched"
    return "inconclusive"
