"""Explicitly registered consumer extensions for ops and assertions."""

from __future__ import annotations

from atestframework.extensions.registry import (
    AssertionExtension,
    ExtensionError,
    OperationExtension,
    clear_extensions,
    get_assertion,
    get_operation,
    import_extension_modules,
    is_mutating_op,
    known_assertions,
    known_ops,
    mutating_ops,
    operation_capability,
    register_assertion,
    register_operation,
)

__all__ = [
    "AssertionExtension",
    "ExtensionError",
    "OperationExtension",
    "clear_extensions",
    "get_assertion",
    "get_operation",
    "import_extension_modules",
    "is_mutating_op",
    "known_assertions",
    "known_ops",
    "mutating_ops",
    "operation_capability",
    "register_assertion",
    "register_operation",
]
