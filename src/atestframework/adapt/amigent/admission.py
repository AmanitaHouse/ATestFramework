"""Operation admission for the restricted AmiGent adapter (Increment 2).

Target-communicating allowlist is limited to ``amiga_baseline``. Other tools
may be documented as future candidates but are not admitted merely because the
server enumerates them. Unrestricted tool forwarding is not implemented.
Physical contact remains prohibited.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

# Sole admitted provider tool for target-communicating discovery this increment.
ADMITTED_PROVIDER_TOOLS = frozenset({"amiga_baseline"})

# Documented future candidates from the pinned seven-tool combined
# restricted/testing surface (excluding admitted amiga_baseline).
# ``amiga_status`` is not part of that combined surface.
# Presence in enumeration does **not** grant admission.
FUTURE_CANDIDATE_PROVIDER_TOOLS = frozenset({
    "amiga_list",
    "amiga_loaded",
    "amiga_tasks",
    "amiga_screen_text",
    "amiga_notes",
    "amiga_installs",
})

# Explicitly refused categories (provider tool names or framework op ids).
REFUSED_CATEGORIES = frozenset({
    "general_exec",
    "amiga_exec",
    "file_create",
    "file_transfer",
    "file_delete",
    "amiga_put",
    "amiga_get",
    "amiga_write_text",
    "amiga_mkdir",
    "amiga_move",
    "amiga_delete",
    "graphical_interaction",
    "amiga_screenshot",
    "amiga_screens",
    "amiga_run",
    "application_execution",
    "assignment_change",
    "recovery_restart",
    "amiga_restart",
    "amiga_power",
    "composite_unassessed",
})


@dataclass(frozen=True)
class AdmissionDecision:
    admitted: bool
    operation: str
    reason: str
    future_candidate: bool = False

    def to_dict(self) -> dict:
        return {
            "admitted": self.admitted,
            "operation": self.operation,
            "reason": self.reason,
            "future_candidate": self.future_candidate,
        }


def assess_operation_admission(operation: str) -> AdmissionDecision:
    name = (operation or "").strip()
    if not name:
        return AdmissionDecision(
            admitted=False,
            operation=name,
            reason="empty operation refused",
        )
    if name in ADMITTED_PROVIDER_TOOLS or name == "restricted_baseline_inspect":
        return AdmissionDecision(
            admitted=True,
            operation=name,
            reason="admitted restricted baseline discovery operation",
        )
    if name in FUTURE_CANDIDATE_PROVIDER_TOOLS:
        return AdmissionDecision(
            admitted=False,
            operation=name,
            reason=(
                "documented future candidate; not admitted in Increment 2 "
                "despite possible server exposure"
            ),
            future_candidate=True,
        )
    if name in REFUSED_CATEGORIES or name.startswith("amiga_"):
        return AdmissionDecision(
            admitted=False,
            operation=name,
            reason=(
                "refused: outside Increment 2 allowlist (no unrestricted "
                "tool forwarding; physical EXEC / mutation / recovery blocked)"
            ),
        )
    return AdmissionDecision(
        admitted=False,
        operation=name,
        reason="refused: unknown operation not on restricted allowlist",
    )


def assert_only_admitted(operations: Iterable[str]) -> None:
    for op in operations:
        decision = assess_operation_admission(op)
        if not decision.admitted:
            raise PermissionError(decision.reason)
