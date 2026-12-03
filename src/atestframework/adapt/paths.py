"""Simple explicit simulated path model (not full AmigaDOS)."""

from __future__ import annotations

import re

WORKSPACE_PREFIX = "RAM:atest/"

# Safe host filename component for target ids (not a path).
SAFE_TARGET_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def path_in_workspace(path: str) -> bool:
    p = path.replace("\\", "/")
    return p.upper().startswith("RAM:ATEST/") or p.lower().startswith("ram:atest/")


def validate_sim_path(path: str, *, field: str = "path") -> None:
    """Reject ambiguous, traversing, or control-bearing simulated paths."""
    if not isinstance(path, str):
        raise ValueError(f"{field}: path must be a string")
    if not path:
        raise ValueError(f"{field}: path must be non-empty")
    if any(ord(c) < 32 for c in path):
        raise ValueError(f"{field}: path contains control characters")
    if "\\" in path:
        raise ValueError(f"{field}: backslash path separators refused")
    if path.count(":") != 1:
        raise ValueError(f"{field}: path must contain exactly one volume separator")
    volume, body = path.split(":", 1)
    if not volume:
        raise ValueError(f"{field}: missing volume name")
    if "//" in body:
        raise ValueError(f"{field}: empty path components refused")
    parts = body.split("/")
    # Allow a single trailing empty part for directory form RAM:atest/x/
    if parts and parts[-1] == "":
        parts = parts[:-1]
    if any(p == "" for p in parts):
        raise ValueError(f"{field}: empty path components refused")
    for part in parts:
        if part in {".", ".."}:
            raise ValueError(f"{field}: ambiguous path component {part!r} refused")
    if not path_in_workspace(path):
        raise ValueError(
            f"{field}: path {path!r} outside simulated workspace "
            f"{WORKSPACE_PREFIX!r} (SYS:/persistent destinations refused)"
        )


def is_path_under(child: str, root: str) -> bool:
    """True if child equals root or is a descendant; component-boundary safe."""
    root_n = root.rstrip("/") + "/"
    child_as_dir = child.rstrip("/") + "/"
    if child_as_dir == root_n:
        return True
    return child_as_dir.startswith(root_n) or (
        not child.endswith("/") and child.startswith(root_n)
    )


def validate_target_id(target_id: str) -> str:
    if not isinstance(target_id, str) or not SAFE_TARGET_ID.match(target_id):
        raise ValueError(
            f"invalid target_id {target_id!r}: must match {SAFE_TARGET_ID.pattern}"
        )
    return target_id
