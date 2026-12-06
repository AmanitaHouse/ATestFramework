"""Scratch directories that a verification tool creates, owns and alone may delete.

A requested path must not exist yet: it is created exclusively, so an existing
user directory or release artefact can never be adopted and later removed.
Ownership is recorded with a random token in a marker file, and cleanup deletes
the directory only while that marker still matches.
"""
from __future__ import annotations

import secrets
import shutil
import tempfile
from pathlib import Path
from typing import Mapping

MARKER = ".atest-owned-scratch"


class ScratchRefused(Exception):
    """The requested scratch location is unsafe; nothing was created or deleted."""


def _absolute(path: Path) -> Path:
    return Path(path).expanduser().resolve()


def overlaps(a: Path, b: Path) -> bool:
    a, b = _absolute(a), _absolute(b)
    return a == b or a in b.parents or b in a.parents


class OwnedScratch:
    def __init__(self, path: Path, token: str) -> None:
        self.path = path
        self._token = token

    @classmethod
    def create(
        cls,
        requested: Path | None,
        *,
        prefix: str,
        keep_clear_of: Mapping[str, Path | None],
    ) -> "OwnedScratch":
        """Create a fresh scratch directory that overlaps none of ``keep_clear_of``."""
        guarded = {label: _absolute(p) for label, p in keep_clear_of.items() if p is not None}
        if requested is None:
            path = _absolute(Path(tempfile.mkdtemp(prefix=prefix)))
            clash = [label for label, p in guarded.items() if overlaps(path, p)]
            if clash:
                path.rmdir()
                raise ScratchRefused(
                    f"the temporary directory {path} overlaps the {', '.join(clash)}; "
                    "pass --workdir with a separate location"
                )
        else:
            path = _absolute(requested)
            if Path(requested).expanduser().is_symlink() or path.exists():
                raise ScratchRefused(
                    f"scratch directory {requested} already exists; give a path that does "
                    "not exist yet (existing directories are never reused or deleted)"
                )
            if not path.parent.is_dir():
                raise ScratchRefused(f"parent directory of {requested} does not exist")
            clash = [label for label, p in guarded.items() if overlaps(path, p)]
            if clash:
                raise ScratchRefused(
                    f"scratch directory {requested} overlaps the {', '.join(clash)}"
                )
            try:
                path.mkdir()
            except FileExistsError as exc:
                raise ScratchRefused(f"scratch directory {requested} appeared concurrently") from exc
        token = secrets.token_hex(16)
        (path / MARKER).write_text(token, encoding="ascii")
        return cls(path, token)

    def owns(self) -> bool:
        marker = self.path / MARKER
        if self.path.is_symlink() or not self.path.is_dir() or marker.is_symlink():
            return False
        try:
            return marker.read_text(encoding="ascii") == self._token
        except OSError:
            return False

    def cleanup(self) -> bool:
        """Delete the scratch directory if it is still ours; report whether it was removed."""
        if not self.owns():
            return False
        shutil.rmtree(self.path)
        return True
