"""Crash-safer host persistence helpers (atomic replace + flush).

Durability limits (documented):
- Persistence uses write-to-temp, flush, fsync (where the platform supports it on
  the file descriptor), then ``os.replace``.
- Genuine ``fsync`` failures are **not** swallowed; they propagate as ``OSError``.
- Durability is only as strong as the host filesystem's fsync semantics. Some
  network or fused filesystems may report success without stable media commit;
  this host model does not claim distributed or battery-backed durability.
- Directory-entry durability after ``os.replace`` is best-effort; parent-directory
  fsync is not performed on all platforms.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Callable

# Test hook: when set, called instead of os.fsync (may raise OSError).
_fsync_hook: Callable[[int], None] | None = None


def set_fsync_hook(hook: Callable[[int], None] | None) -> None:
    """Install or clear a test-only fsync replacement."""
    global _fsync_hook
    _fsync_hook = hook


def atomic_write_text(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
        fh.flush()
        if _fsync_hook is not None:
            _fsync_hook(fh.fileno())
        else:
            # Propagate genuine fsync failures (R23).
            os.fsync(fh.fileno())
    os.replace(tmp, path)


def atomic_write_json(path: Path, data: Any) -> None:
    atomic_write_text(path, json.dumps(data, indent=2) + "\n")
