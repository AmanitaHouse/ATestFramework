"""Registered extension interfaces for custom operations and assertions.

Safety is preserved by:
- refusing physical EXEC op names
- requiring write_scope ram_volatile for mutating ops
- validating paths through the same workspace rules as built-ins
- never overriding built-in op/assertion names
"""
from __future__ import annotations

import importlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from atestframework.adapt.paths import validate_sim_path
from atestframework.model.types import (
    BLOCKED_PHYSICAL_OPS,
    KNOWN_ASSERTIONS,
    KNOWN_OPS,
    AssertionSpec,
    Operation,
)

# Built-in mutating set (must stay aligned with validate.MUTATING_OPS builtins).
_BUILTIN_MUTATING = frozenset({
    "mkdir",
    "write",
    "rmdir",
    "consume_memory",
    "observe_application_lifecycle",
    "diagnose_reclamation",
    "qualify_execution_environment",
    "diagnose_shell_return_code",
})

_BUILTIN_OP_CAPS = {
    "echo": "sim.echo",
    "noop": "sim.echo",
    "mkdir": "sim.filesystem",
    "write": "sim.filesystem",
    "rmdir": "sim.filesystem",
    "consume_memory": "sim.filesystem",
    "observe_directory_listing": "obs.directory_listing",
    "observe_amiga_dos_command": "obs.amiga_dos_command",
    "observe_amiga_dos_regression": "obs.amiga_dos_command",
    "observe_apolloos_native_coverage": "obs.amiga_dos_command",
    "observe_confined_shell_app": "obs.confined_shell_app",
    "observe_application_lifecycle": "lifecycle.application",
    "diagnose_reclamation": "diag.reclamation",
    "qualify_execution_environment": "diag.environment_qualification",
    "diagnose_shell_return_code": "diag.shell_return_code",
}


class ExtensionError(ValueError):
    """Fail-closed extension registration or dispatch error."""


SimulateFn = Callable[..., Any]
# view is AdapterStateView; typed as Any to avoid adapt↔extensions import cycles.
AssertEvalFn = Callable[
    [AssertionSpec, str, Any, dict[str, Any] | None],
    tuple[bool, str],
]
AssertValidateFn = Callable[[AssertionSpec], None]
OpValidateFn = Callable[[Operation, str], None]


@dataclass(frozen=True)
class OperationExtension:
    name: str
    capability: str
    mutating: bool = False
    write_scope: str = "none"  # none | ram_volatile
    allow_in_cleanup: bool = False
    validate: OpValidateFn | None = None
    simulate: SimulateFn | None = None


@dataclass(frozen=True)
class AssertionExtension:
    kind: str
    evaluate: AssertEvalFn
    validate: AssertValidateFn | None = None


_OPS: dict[str, OperationExtension] = {}
_ASSERTIONS: dict[str, AssertionExtension] = {}


def clear_extensions() -> None:
    """Remove all registered extensions (tests / process isolation)."""
    _OPS.clear()
    _ASSERTIONS.clear()


def register_operation(
    name: str,
    *,
    capability: str,
    mutating: bool = False,
    write_scope: str = "none",
    allow_in_cleanup: bool = False,
    validate: OpValidateFn | None = None,
    simulate: SimulateFn | None = None,
) -> None:
    key = name.strip().lower()
    if not key:
        raise ExtensionError("operation name must be non-empty")
    if key in BLOCKED_PHYSICAL_OPS:
        raise ExtensionError(f"refusing blocked physical operation {key!r}")
    if key in KNOWN_OPS:
        raise ExtensionError(f"cannot override built-in operation {key!r}")
    if key in _OPS:
        raise ExtensionError(f"operation already registered: {key!r}")
    if not capability.strip():
        raise ExtensionError("capability must be non-empty")
    if write_scope not in {"none", "ram_volatile"}:
        raise ExtensionError(f"invalid write_scope {write_scope!r}")
    if mutating and write_scope != "ram_volatile":
        raise ExtensionError("mutating operations require write_scope ram_volatile")
    if mutating and allow_in_cleanup:
        raise ExtensionError("mutating operations cannot be allowed in cleanup")
    _OPS[key] = OperationExtension(
        name=key,
        capability=capability.strip(),
        mutating=mutating,
        write_scope=write_scope,
        allow_in_cleanup=allow_in_cleanup,
        validate=validate,
        simulate=simulate,
    )


def register_assertion(
    kind: str,
    *,
    evaluate: AssertEvalFn,
    validate: AssertValidateFn | None = None,
) -> None:
    key = kind.strip()
    if not key:
        raise ExtensionError("assertion kind must be non-empty")
    if key in KNOWN_ASSERTIONS:
        raise ExtensionError(f"cannot override built-in assertion {key!r}")
    if key in _ASSERTIONS:
        raise ExtensionError(f"assertion already registered: {key!r}")
    _ASSERTIONS[key] = AssertionExtension(
        kind=key, evaluate=evaluate, validate=validate
    )


def known_ops() -> frozenset[str]:
    return frozenset(KNOWN_OPS | _OPS.keys())


def known_assertions() -> frozenset[str]:
    return frozenset(KNOWN_ASSERTIONS | _ASSERTIONS.keys())


def mutating_ops() -> frozenset[str]:
    extra = {n for n, ext in _OPS.items() if ext.mutating}
    return frozenset(_BUILTIN_MUTATING | extra)


def is_mutating_op(name: str) -> bool:
    return name.lower() in mutating_ops()


def operation_capability(name: str) -> str | None:
    key = name.lower()
    if key in _OPS:
        return _OPS[key].capability
    return _BUILTIN_OP_CAPS.get(key)


def get_operation(name: str) -> OperationExtension | None:
    return _OPS.get(name.lower())


def get_assertion(kind: str) -> AssertionExtension | None:
    return _ASSERTIONS.get(kind)


def import_extension_modules(modules: Sequence[str]) -> None:
    """Import modules for their register_* side effects.

    Consumer projects commonly keep extension modules beside the suite. The
    current working directory is therefore temporarily prepended to ``sys.path``
    for the import (not the framework source tree).
    """
    import sys
    from pathlib import Path

    cwd = str(Path.cwd().resolve())
    inserted = False
    if cwd not in sys.path:
        sys.path.insert(0, cwd)
        inserted = True
    try:
        for mod in modules:
            name = str(mod).strip()
            if not name:
                raise ExtensionError("empty extension module name")
            try:
                importlib.import_module(name)
            except Exception as exc:  # noqa: BLE001
                raise ExtensionError(
                    f"failed to import extension module {name!r}: {exc}"
                ) from exc
    finally:
        if inserted and sys.path and sys.path[0] == cwd:
            sys.path.pop(0)


def require_workspace_path(path: str, *, field: str = "extensions") -> None:
    """Shared path safety helper for extension validators."""
    try:
        validate_sim_path(path, field=field)
    except ValueError as exc:
        raise ExtensionError(str(exc)) from exc
