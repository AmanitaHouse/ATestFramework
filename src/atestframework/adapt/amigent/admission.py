"""Operation admission for the restricted AmiGent adapter.

Target-communicating allowlist:
- ``amiga_baseline`` (no arguments beyond machine selector at the call site)
- ``amiga_list`` only with exact ``path='RAM:'`` and ``recursive=False``
- ``amiga_screen_text`` only with frozen defaults (empty filters / zero region)

Other tools may be documented as future candidates but are not admitted merely
because the server enumerates them. Unrestricted tool forwarding is not
implemented.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from atestframework.adapt.amigent.list_admission import (
    ADMITTED_LIST_TOOL,
    assess_amiga_list_arguments,
)
from atestframework.adapt.amigent.screen_text_admission import (
    ADMITTED_SCREEN_TEXT_TOOL,
    assess_amiga_screen_text_arguments,
)

ADMITTED_BASELINE_TOOL = "amiga_baseline"
ADMITTED_PROVIDER_TOOLS = frozenset(
    {ADMITTED_BASELINE_TOOL, ADMITTED_LIST_TOOL, ADMITTED_SCREEN_TEXT_TOOL}
)

# Documented future candidates from the pinned seven-tool combined
# restricted/testing surface (excluding currently admitted tools).
# Presence in enumeration does **not** grant admission.
FUTURE_CANDIDATE_PROVIDER_TOOLS = frozenset({
    "amiga_loaded",
    "amiga_tasks",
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
    normalised_arguments: dict[str, Any] | None = None

    def to_dict(self) -> dict:
        return {
            "admitted": self.admitted,
            "operation": self.operation,
            "reason": self.reason,
            "future_candidate": self.future_candidate,
            "normalised_arguments": self.normalised_arguments,
        }


def assess_operation_admission(
    operation: str,
    arguments: Mapping[str, Any] | None = None,
    *,
    require_machine: str | None = None,
) -> AdmissionDecision:
    name = (operation or "").strip()
    if not name:
        return AdmissionDecision(
            admitted=False,
            operation=name,
            reason="empty operation refused",
        )
    if name == ADMITTED_BASELINE_TOOL or name == "restricted_baseline_inspect":
        return AdmissionDecision(
            admitted=True,
            operation=name,
            reason="admitted restricted baseline discovery operation",
        )
    if name == ADMITTED_LIST_TOOL:
        decision = assess_amiga_list_arguments(
            arguments, require_machine=require_machine
        )
        return AdmissionDecision(
            admitted=decision.admitted,
            operation=name,
            reason=decision.reason,
            normalised_arguments=decision.normalised_arguments,
        )
    if name == ADMITTED_SCREEN_TEXT_TOOL:
        decision = assess_amiga_screen_text_arguments(
            arguments, require_machine=require_machine
        )
        return AdmissionDecision(
            admitted=decision.admitted,
            operation=name,
            reason=decision.reason,
            normalised_arguments=decision.normalised_arguments,
        )
    if name in FUTURE_CANDIDATE_PROVIDER_TOOLS:
        return AdmissionDecision(
            admitted=False,
            operation=name,
            reason=(
                "documented future candidate; not admitted despite possible "
                "server exposure"
            ),
            future_candidate=True,
        )
    if name in REFUSED_CATEGORIES or name.startswith("amiga_"):
        return AdmissionDecision(
            admitted=False,
            operation=name,
            reason=(
                "refused: outside restricted allowlist (no unrestricted "
                "tool forwarding; physical EXEC / mutation / recovery blocked)"
            ),
        )
    return AdmissionDecision(
        admitted=False,
        operation=name,
        reason="refused: unknown operation not on restricted allowlist",
    )


def assert_only_admitted(
    operations: Iterable[str],
    *,
    arguments_by_operation: Mapping[str, Mapping[str, Any]] | None = None,
) -> None:
    args_map = arguments_by_operation or {}
    for op in operations:
        decision = assess_operation_admission(op, args_map.get(op))
        if not decision.admitted:
            raise PermissionError(decision.reason)
