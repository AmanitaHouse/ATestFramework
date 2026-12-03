"""Explicit logical-target binding for restricted discovery.

An omitted AmiGent machine selector may resolve AMIGENT_HOST, the saved default
or the sole registered machine. This adapter never relies on that default.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from atestframework.adapt.paths import validate_target_id


def _require_nonempty_str(value: Any, *, field: str) -> str:
    if type(value) is not str:
        raise ValueError(f"{field} must be a non-empty string, got {type(value).__name__}")
    if not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value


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
        target = _require_nonempty_str(
            self.framework_target_id, field="framework_target_id"
        )
        validate_target_id(target)
        object.__setattr__(self, "framework_target_id", target)
        object.__setattr__(
            self,
            "machine_selector",
            _require_nonempty_str(self.machine_selector, field="machine_selector"),
        )
        object.__setattr__(
            self,
            "expected_roster_id",
            _require_nonempty_str(self.expected_roster_id, field="expected_roster_id"),
        )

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
