"""Adapter creation — thin façade over the supported adapter registry.

Additional target integrations should call
:func:`atestframework.adapt.registry.register_adapter` from an extension
module rather than modifying this module.
"""
from __future__ import annotations

from typing import Any

from atestframework.adapt import builtins as _builtins  # noqa: F401 — register
from atestframework.adapt.builtins import ensure_builtin_adapters
from atestframework.adapt.protocol import TargetAdapter
from atestframework.adapt.registry import (
    create_adapter as _create,
)
from atestframework.adapt.registry import (
    list_adapters as _list,
)
from atestframework.adapt.registry import (
    register_adapter,
)


def list_adapters() -> tuple[str, ...]:
    ensure_builtin_adapters()
    return _list()


def create_adapter(
    name: str,
    *,
    options: dict[str, Any] | None = None,
) -> TargetAdapter:
    ensure_builtin_adapters()
    return _create(name, options=options)


__all__ = [
    "create_adapter",
    "list_adapters",
    "register_adapter",
]
