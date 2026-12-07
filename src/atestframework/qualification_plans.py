"""Pre-registered execution environment qualification plans.

Kept dependency-free so validation and admission gates can check plan
identifiers without importing any adapter. The order of each plan is fixed;
see ``docs/discovery/amigaos31-execution-environment-qualification-plan.md``.
"""

from __future__ import annotations

from typing import Mapping

SHELL_OPEN_COMMANDS: Mapping[str, str] = {
    "newshell": "NewShell",
    "newcli": "NewCLI",
    "newshell_from_nil": "NewShell FROM NIL:",
}
STABILITY_CYCLES = 5

PLANS: Mapping[str, tuple[str, ...]] = {
    "P1": ("A", "B", "C:newshell:5", "R"),
    "P2-requester-repeat": ("A", "A", "C:newshell:5"),
    "P2-route-first": ("C:newshell:5",),
    "P2-newcli": ("A", "B", "C:newcli:5"),
    "P2-newshell-from-nil": ("A", "B", "C:newshell_from_nil:5"),
}
