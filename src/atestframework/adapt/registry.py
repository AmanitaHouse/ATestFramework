"""Supported adapter registration — extensions need not edit the core factory.

Registered factories receive ``adapter_options`` from target configuration.
Built-in adapters are installed by :mod:`atestframework.adapt.builtins`.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from atestframework.adapt.protocol import TargetAdapter
from atestframework.target_config import TargetConfigError

AdapterFactory = Callable[[Mapping[str, Any]], TargetAdapter]

_ADAPTERS: dict[str, AdapterFactory] = {}


class AdapterRegistryError(ValueError):
    """Fail-closed adapter registration error."""


def clear_adapter_registry() -> None:
    """Remove all registered adapters (tests / process isolation)."""
    _ADAPTERS.clear()


def register_adapter(
    name: str,
    factory: AdapterFactory,
    *,
    replace: bool = False,
) -> None:
    """Register a named adapter factory.

    Additional target integrations call this from an extension module loaded
    via ``--extension`` / target-config ``extensions``. Built-in names may not
    be replaced unless ``replace=True`` (reserved for tests).
    """
    key = name.strip().lower()
    if not key:
        raise AdapterRegistryError("adapter name must be non-empty")
    if not callable(factory):
        raise AdapterRegistryError("adapter factory must be callable")
    if key in _ADAPTERS and not replace:
        raise AdapterRegistryError(f"adapter already registered: {key!r}")
    _ADAPTERS[key] = factory


def list_adapters() -> tuple[str, ...]:
    return tuple(sorted(_ADAPTERS))


def get_adapter_factory(name: str) -> AdapterFactory | None:
    return _ADAPTERS.get(name.strip().lower())


def create_adapter(
    name: str,
    *,
    options: dict[str, Any] | None = None,
) -> TargetAdapter:
    key = name.strip().lower()
    factory = _ADAPTERS.get(key)
    if factory is None:
        raise TargetConfigError(
            f"unknown adapter {name!r}; allowed={sorted(_ADAPTERS)}"
        )
    return factory(dict(options or {}))
