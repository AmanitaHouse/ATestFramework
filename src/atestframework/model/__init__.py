"""Format-independent test definition model."""

from typing import Any

from .types import (
    AssertionSpec,
    CleanupVerifySpec,
    EvidenceReq,
    Operation,
    ResourceRequirements,
    SafetyConstraints,
    TestDefinition,
)


def __getattr__(name: str) -> Any:
    # Loading pulls in validation, which imports the extension registry and
    # adapters; importing it eagerly here makes ``atestframework.extensions``
    # and ``atestframework.validate`` fail when imported first.
    if name in {"load_test_definition", "load_test_file"}:
        from . import load

        return getattr(load, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "AssertionSpec",
    "CleanupVerifySpec",
    "EvidenceReq",
    "Operation",
    "ResourceRequirements",
    "SafetyConstraints",
    "TestDefinition",
    "load_test_definition",
    "load_test_file",
]
