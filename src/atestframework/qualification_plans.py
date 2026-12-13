"""Pre-registered execution environment qualification plans.

Kept dependency-free so validation and admission gates can check plan
identifiers without importing any adapter. The order of each plan is fixed;
see ``docs/discovery/amigaos31-execution-environment-qualification-plan.md``.
"""

from __future__ import annotations

from typing import Mapping

REQUESTER_DIAGNOSTIC_COMMAND = "C:Avail >NIL:"
SHELL_WORKLOAD_COMMAND = "C:Avail"
RESIDENT_COMMAND = "C:Resident"
SHELL_OPEN_COMMANDS: Mapping[str, str] = {
    "newshell": "NewShell",
    "newcli": "NewCLI",
    "newshell_from_nil": "NewShell FROM NIL:",
}
STABILITY_CYCLES = 5

# The only plan the common Echo live objective may run.
ADR0015_QUALIFICATION_PLAN = "Q-amigaos31-a4000-workbench-newshell"
PLANS: Mapping[str, tuple[str, ...]] = {
    # ADR-0015 bounded profile: one explicit initialisation cycle followed by
    # five distinct post-initialisation qualification cycles.
    ADR0015_QUALIFICATION_PLAN: ("I:newshell", "C:newshell:5"),
    "P1": ("A", "B", "C:newshell:5", "R"),
    "P2-requester-repeat": ("A", "A", "C:newshell:5"),
    "P2-route-first": ("C:newshell:5",),
    "P2-newcli": ("A", "B", "C:newcli:5"),
    "P2-newshell-from-nil": ("A", "B", "C:newshell_from_nil:5"),
    # Amendment 1 (after target 1, before target 2): B without A.
    "P3-requester-command": ("B", "C:newshell:5"),
    # Amendment 2 (after target 2, before target 3): R last, after every measured unit.
    "P3-requester-command-resident": ("B", "C:newshell:5", "R"),
}


def plan_commands(plan_id: str) -> tuple[str, ...]:
    """Every command text a pre-registered plan types, for grant scope checks."""
    if plan_id not in PLANS:
        raise ValueError(f"qualification plan {plan_id!r} is not pre-registered")
    commands: list[str] = []
    for token in PLANS[plan_id]:
        if token == "B":
            commands.append(REQUESTER_DIAGNOSTIC_COMMAND)
        elif token == "R":
            commands += [SHELL_OPEN_COMMANDS["newshell"], RESIDENT_COMMAND]
        elif token.startswith(("I:", "C:")):
            commands += [SHELL_OPEN_COMMANDS[token.split(":")[1]], SHELL_WORKLOAD_COMMAND]
    return tuple(dict.fromkeys(commands))
