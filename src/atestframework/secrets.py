"""Resolve credential references without embedding secrets in target configs.

Supported adapter_options forms (first match wins):

* ``key_path`` — read key material from a filesystem path
* ``key_env`` — read key material from an environment variable name
* ``key`` — literal (discouraged; refused when ``ATEST_REFUSE_INLINE_KEYS=1``)

Paths may use ``~`` and environment variables via ``os.path.expandvars``.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Mapping

from atestframework.target_config import TargetConfigError


def resolve_secret_ref(
    options: Mapping[str, Any],
    *,
    path_key: str = "key_path",
    env_key: str = "key_env",
    literal_key: str = "key",
    field: str = "key",
) -> str:
    """Return secret text from path/env/literal references."""
    if path_key in options and options[path_key] not in (None, ""):
        raw = str(options[path_key]).strip()
        path = Path(os.path.expandvars(os.path.expanduser(raw)))
        if not path.is_file():
            raise TargetConfigError(f"adapter_options.{path_key} not a file: {path}")
        return path.read_text(encoding="utf-8").strip()
    if env_key in options and options[env_key] not in (None, ""):
        name = str(options[env_key]).strip()
        value = os.environ.get(name)
        if value is None or not str(value).strip():
            raise TargetConfigError(
                f"adapter_options.{env_key} names unset/empty env var {name!r}"
            )
        return str(value).strip()
    if literal_key in options and options[literal_key] not in (None, ""):
        if os.environ.get("ATEST_REFUSE_INLINE_KEYS", "").strip() in {"1", "true", "yes"}:
            raise TargetConfigError(
                f"adapter_options.{literal_key} refused; use {path_key} or {env_key}"
            )
        return str(options[literal_key]).strip()
    raise TargetConfigError(
        f"adapter_options require {path_key}, {env_key}, or {literal_key} for {field}"
    )


def resolve_path_option(options: Mapping[str, Any], key: str) -> Path:
    raw = options.get(key)
    if not isinstance(raw, str) or not raw.strip():
        raise TargetConfigError(f"adapter_options.{key} is required")
    path = Path(os.path.expandvars(os.path.expanduser(raw.strip())))
    return path
