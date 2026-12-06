"""Disposable WinUAE session specification.

WinUAE is launched directly (``winuae.exe -f <config>``) as a managed,
session-owned process. The configuration is verified, never rewritten.
"""

from __future__ import annotations

import os
from pathlib import Path

from atestframework.session.managed import Endpoint, SessionRefused, SessionSpec

WINUAE_EXE_ENV = "ATEST_WINUAE_EXE"
WINUAE_CONFIG_ENV = "ATEST_WINUAE_CONFIG"
DISPOSABLE_ENDPOINT = Endpoint(host="127.0.0.1", port=16801)
WINUAE_IMAGE_NEEDLE = "winuae"


def verify_disposable_uae_config(config: Path) -> list[str]:
    """Return issues that make ``config`` unsuitable for an unattended disposable session."""
    config = Path(config)
    if not config.is_file():
        return [f"uae_config_missing:{config}"]
    lines = {
        line.strip().lower()
        for line in config.read_text(encoding="utf-8", errors="replace").splitlines()
    }
    issues: list[str] = []
    if "bsdsocket_emu=true" not in lines:
        issues.append("bsdsocket_emu_not_true")
    if "use_gui=no" not in lines:
        issues.append("use_gui_not_no")
    return issues


def resolve_winuae_paths(
    exe: str | Path | None = None,
    config: str | Path | None = None,
) -> tuple[Path, Path]:
    exe_raw = exe or os.environ.get(WINUAE_EXE_ENV)
    config_raw = config or os.environ.get(WINUAE_CONFIG_ENV)
    if not exe_raw:
        raise SessionRefused(f"WinUAE executable not configured (--winuae-exe or {WINUAE_EXE_ENV})")
    if not config_raw:
        raise SessionRefused(
            f"WinUAE configuration not configured (--winuae-config or {WINUAE_CONFIG_ENV})"
        )
    return Path(exe_raw), Path(config_raw)


def disposable_winuae_spec(
    *,
    exe: Path,
    config: Path,
    record_dir: Path,
    endpoint: Endpoint = DISPOSABLE_ENDPOINT,
    name: str = "disposable-winuae",
    ready_timeout: float = 180.0,
    max_duration: float | None = None,
) -> SessionSpec:
    exe = Path(exe)
    if not exe.is_file():
        raise SessionRefused(f"WinUAE executable not found: {exe}")
    if WINUAE_IMAGE_NEEDLE not in exe.name.lower():
        raise SessionRefused(f"executable does not look like WinUAE: {exe.name}")
    issues = verify_disposable_uae_config(config)
    if issues:
        raise SessionRefused(f"disposable WinUAE configuration refused: {issues}")
    return SessionSpec(
        name=name,
        argv=[str(exe), "-f", str(Path(config))],
        record_dir=Path(record_dir),
        endpoint=endpoint,
        cwd=exe.parent,
        ready_timeout=ready_timeout,
        max_duration=max_duration,
        graceful_stop="window_close",
        graceful_timeout=20.0,
        kill_timeout=10.0,
        release_timeout=20.0,
        identity_image_needle=WINUAE_IMAGE_NEEDLE,
    )
