"""Explicit logical-target binding for restricted discovery.

An omitted AmiGent machine selector may resolve AMIGENT_HOST, the saved default
or the sole registered machine. This adapter never relies on that default.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TargetBinding:
    """Bind a framework target id to an explicit AmiGent machine selector.

    ``expected_roster_id`` is a **host roster** identity. A matching returned
    roster identifier does **not** prove physical hardware identity.
    """

    framework_target_id: str
    machine_selector: str
    expected_roster_id: str

    def __post_init__(self) -> None:
        if not self.framework_target_id or not str(self.framework_target_id).strip():
            raise ValueError("framework_target_id is required")
        if not self.machine_selector or not str(self.machine_selector).strip():
            raise ValueError(
                "machine_selector is required; refusing AmiGent default resolution"
            )
        if not self.expected_roster_id or not str(self.expected_roster_id).strip():
            raise ValueError("expected_roster_id is required")

    def tool_arguments(self) -> dict[str, str]:
        return {"machine": self.machine_selector}

    def to_dict(self) -> dict[str, Any]:
        return {
            "framework_target_id": self.framework_target_id,
            "machine_selector": self.machine_selector,
            "expected_roster_id": self.expected_roster_id,
            "identity_note": (
                "expected_roster_id is host-roster identity only; it does not "
                "prove physical hardware identity"
            ),
        }
