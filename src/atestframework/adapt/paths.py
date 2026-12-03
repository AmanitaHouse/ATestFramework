"""Simple explicit simulated path model (not full AmigaDOS)."""

from __future__ import annotations

WORKSPACE_PREFIX = "RAM:atest/"


def path_in_workspace(path: str) -> bool:
    p = path.replace("\\", "/")
    return p.upper().startswith("RAM:ATEST/") or p.lower().startswith("ram:atest/")
