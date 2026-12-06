"""Write-once output files for verification and release tools.

A report or checksum file is only ever created, never overwritten: an existing
path (including a symlink) is refused, as is a path inside or containing a
guarded location such as a distribution directory or a checkout. The final
write uses exclusive creation, so a file that appears meanwhile is not replaced.
"""
from __future__ import annotations

from pathlib import Path
from typing import Mapping

from owned_scratch import overlaps


class OutputRefused(Exception):
    """The requested output path could overwrite or pollute something it must not."""


def check_new_output(path: Path, *, keep_clear_of: Mapping[str, Path | None]) -> Path:
    """Return the absolute output path, or refuse it before any work starts."""
    raw = Path(path).expanduser()
    if raw.is_symlink() or raw.exists():
        raise OutputRefused(f"{path} already exists; outputs are never overwritten, choose a new path")
    resolved = raw.resolve()
    clash = [label for label, guarded in keep_clear_of.items() if guarded is not None and overlaps(resolved, guarded)]
    if clash:
        raise OutputRefused(f"{path} lies inside or contains the {', '.join(clash)}")
    return resolved


def write_new_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "x", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
