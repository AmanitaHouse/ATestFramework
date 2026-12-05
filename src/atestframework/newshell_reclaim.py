"""NewShell/EndShell free-memory reclaim — oracle and diagnostic evidence.

**Oracle (correct behaviour):** after verified ``NewShell``/``NewCLI`` →
``EndShell``/``EndCLI`` with the Shell/CLI window absent, ``sysinfo.total_free``
must reclaim to within ``RECLAIM_SLACK_BYTES`` (512).

**Diagnostic evidence only:** observed ApolloOS retention quanta (e.g. −53208)
document the open defect candidate; they are not pass criteria.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

# Framework reclaim slack — must not be inflated to mask retention.
RECLAIM_SLACK_BYTES = 512

DEFECT_ID = "newshell_endshell_unreclaimed_53208"
DEFECT_CLASSIFICATION = "apolloos_defect_candidate"

# --- Diagnostic evidence (not oracle expectations) ---
# Measured on apollo-v4-sa-phys-1; retained for defect reporting only.
DIAGNOSTIC_APOLLOOS_NEWSHELL_ENDSHELL_BYTES = -53208
DIAGNOSTIC_APOLLOOS_IDLE_SHELL_ROUTE_BYTES = -53896
DIAGNOSTIC_APOLLOOS_WARM_ALL_STEP_BYTES = -55152

# Back-compat aliases for older imports (diagnostic only).
APOLLOOS_NEWSHELL_ENDSHELL_QUANTUM_BYTES = DIAGNOSTIC_APOLLOOS_NEWSHELL_ENDSHELL_BYTES
APOLLOOS_IDLE_SHELL_ROUTE_QUANTUM_BYTES = DIAGNOSTIC_APOLLOOS_IDLE_SHELL_ROUTE_BYTES
APOLLOOS_WARM_ALL_STEP_QUANTUM_BYTES = DIAGNOSTIC_APOLLOOS_WARM_ALL_STEP_BYTES


@dataclass(frozen=True)
class ReclaimSample:
    """One open→close free-memory sample."""

    delta_bytes: int
    window_gone: bool
    process_task_still_listed: bool | None = None
    """None = process termination not established (e.g. no tasks() API)."""


def near_zero(delta: int, slack: int = RECLAIM_SLACK_BYTES) -> bool:
    return abs(delta) <= slack


def within_slack(delta: int, expected: int, slack: int = RECLAIM_SLACK_BYTES) -> bool:
    return abs(delta - expected) <= slack


def reclaim_oracle_pass(
    deltas: Iterable[int], *, slack: int = RECLAIM_SLACK_BYTES
) -> bool:
    """Oracle: every cycle reclaims free memory to within slack of zero."""
    rows = list(deltas)
    return bool(rows) and all(near_zero(d, slack) for d in rows)


def reclaim_oracle_fail_reason(
    deltas: Iterable[int], *, slack: int = RECLAIM_SLACK_BYTES
) -> str | None:
    rows = list(deltas)
    if not rows:
        return "no reclaim samples"
    bad = [d for d in rows if not near_zero(d, slack)]
    if not bad:
        return None
    return (
        f"reclaim oracle failed: {len(bad)}/{len(rows)} deltas outside "
        f"±{slack} B: {bad}"
    )


def diagnostic_quantum_match(
    deltas: Iterable[int],
    quantum: int = DIAGNOSTIC_APOLLOOS_NEWSHELL_ENDSHELL_BYTES,
    *,
    slack: int = RECLAIM_SLACK_BYTES,
) -> bool:
    """True when deltas match the recorded ApolloOS retention quantum (evidence)."""
    rows = list(deltas)
    return bool(rows) and all(within_slack(d, quantum, slack) for d in rows)


# Deprecated name used by earlier tests — diagnostic match, not oracle.
def apolloos_quantum_match(
    deltas: Iterable[int], *, slack: int = RECLAIM_SLACK_BYTES
) -> bool:
    return diagnostic_quantum_match(deltas, slack=slack)


def reference_reclaims(
    deltas: Iterable[int], *, slack: int = RECLAIM_SLACK_BYTES
) -> bool:
    """AmigaOS reference / fixed OS: same as reclaim oracle."""
    return reclaim_oracle_pass(deltas, slack=slack)


def process_terminated_with_window(samples: Iterable[ReclaimSample]) -> bool:
    """Window gone and process positively absent (not None) for every sample."""
    rows = list(samples)
    return bool(rows) and all(
        s.window_gone and s.process_task_still_listed is False for s in rows
    )


def classify_defect_status(
    *,
    apollo_deltas: Iterable[int],
    reference_deltas: Iterable[int],
) -> str:
    """Classify open defect vs fixed, using reclaim oracle + reference."""
    apollo_ok = reclaim_oracle_pass(apollo_deltas)
    ref_ok = reclaim_oracle_pass(reference_deltas)
    if apollo_ok and ref_ok:
        return "resolved_reclaim_within_slack"
    if (not apollo_ok) and ref_ok:
        if diagnostic_quantum_match(apollo_deltas):
            return DEFECT_CLASSIFICATION
        return "apolloos_reclaim_fail_unmatched_quantum"
    if apollo_ok and not ref_ok:
        return "reference_unexpected_retention"
    return "inconclusive"


def classify_vs_reference(
    *,
    apollo_deltas: Iterable[int],
    reference_deltas: Iterable[int],
) -> str:
    return classify_defect_status(
        apollo_deltas=apollo_deltas, reference_deltas=reference_deltas
    )
