"""Sealed execution lease for confined Echo Shell-route behavioural tests.

Distinct from formal_observation leases: admits only
``observe_amiga_dos_command`` under the locked absolute Echo oracle.
Does not enable general EXEC.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from atestframework.amiga_dos_oracle import ORACLE_COMMAND_ABSOLUTE
from atestframework.model.digest import test_specification_digest
from atestframework.model.types import TestDefinition

_BEHAVIOURAL_SEAL = object()


@dataclass(frozen=True)
class BehaviouralEchoShellLease:
    """Single-use lease for confined Echo Shell-route behavioural execution."""

    run_id: str
    target_id: str
    test_specification_digest: str
    command: str
    fictional: bool
    objective: str
    _seal: object
    _consumed: bool = False
    _admitted: bool = False

    def __post_init__(self) -> None:
        if self._seal is not _BEHAVIOURAL_SEAL:
            raise PermissionError(
                "BehaviouralEchoShellLease must be created via "
                "seal_behavioural_echo_shell_lease"
            )
        if self.command != ORACLE_COMMAND_ABSOLUTE:
            raise PermissionError("lease command must be locked absolute Echo oracle")
        if self.fictional is not False:
            raise PermissionError("physical behavioural lease must be non-fictional")

    def consume(self) -> None:
        object.__setattr__(self, "_consumed", True)

    def mark_admitted(self) -> None:
        object.__setattr__(self, "_admitted", True)


def is_genuine_behavioural_echo_lease(obj: Any) -> bool:
    return (
        isinstance(obj, BehaviouralEchoShellLease)
        and getattr(obj, "_seal", None) is _BEHAVIOURAL_SEAL
    )


def seal_behavioural_echo_shell_lease(
    *,
    run_id: str,
    target_id: str,
    defn: TestDefinition,
    objective: str,
) -> BehaviouralEchoShellLease:
    if len(defn.execute) != 1 or defn.execute[0].op.lower() != "observe_amiga_dos_command":
        raise PermissionError("lease requires observe_amiga_dos_command execute")
    command = str(defn.execute[0].args.get("command", ""))
    if command != ORACLE_COMMAND_ABSOLUTE:
        raise PermissionError("lease refuses non-oracle command")
    digest = test_specification_digest(defn)
    return BehaviouralEchoShellLease(
        run_id=run_id,
        target_id=target_id,
        test_specification_digest=digest,
        command=command,
        fictional=False,
        objective=objective,
        _seal=_BEHAVIOURAL_SEAL,
    )
