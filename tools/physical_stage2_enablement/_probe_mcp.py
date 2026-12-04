"""Controlled-env AmiGent tool-surface probe (no target contact)."""

from __future__ import annotations

import importlib.metadata as md
import json
import os
import sys

import amigent

names: list[str] = []
err: str | None = None
try:
    import amigent.server as srv

    mcp_obj = getattr(srv, "mcp", None) or getattr(srv, "app", None)
    if mcp_obj is not None and hasattr(mcp_obj, "_tool_manager"):
        tools = mcp_obj._tool_manager.list_tools()
        names = sorted(t.name for t in tools)
except Exception as e:  # noqa: BLE001
    err = f"{type(e).__name__}:{e}"

try:
    import amigent.safety as safety

    testing = sorted(set(getattr(safety, "TESTING_TOOLS", ()) or ()))
    read_only = sorted(set(getattr(safety, "READ_ONLY_TOOLS", ()) or ()))
except Exception:
    testing, read_only = [], []

def _pkg_ver(name: str) -> str:
    try:
        return md.version(name)
    except Exception:
        try:
            mod = __import__(name)
            return str(getattr(mod, "__version__", "unknown"))
        except Exception as e:  # noqa: BLE001
            return f"unavailable:{type(e).__name__}"


print(
    json.dumps(
        {
            "executable": sys.executable,
            "version": sys.version,
            "package_file": amigent.__file__,
            "package_version": getattr(amigent, "__version__", None)
            or _pkg_ver("amigent"),
            "mcp_version": _pkg_ver("mcp"),
            "mcp_tool_names": names,
            "mcp_enum_error": err,
            "testing_tools": testing,
            "read_only_tools": read_only,
            "xdg_config_home": os.environ.get("XDG_CONFIG_HOME"),
            "amigent_testing": os.environ.get("AMIGENT_TESTING"),
            "amigent_read_only": os.environ.get("AMIGENT_READ_ONLY"),
        }
    )
)
