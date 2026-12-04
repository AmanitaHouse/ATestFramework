"""Canonical test-specification digest (Phase 3 formal observation binding).

The digest covers every field of the loaded ``TestDefinition`` (identity,
environment, capabilities, resources, safety, operations, assertions, evidence
and cleanup). A formal_observation session contract binds this digest so a
substituted assertion, evidence kind, path, resource or argument is refused.

``freeze_test_specification`` builds a private deep-frozen snapshot of the
approved specification (nested operation / assertion / evidence arguments are
read-only mappings) that is used for the whole formal run.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from atestframework.model.types import (
    AssertionSpec,
    CleanupVerifySpec,
    EvidenceReq,
    Operation,
    ResourceRequirements,
    SafetyConstraints,
    TestDefinition,
)


def _plain(value: Any) -> Any:
    """Deep plain-JSON copy (read-only mappings and tuples become dict / list)."""
    if isinstance(value, Mapping):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return value


def _frozen(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType({str(k): _frozen(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_frozen(v) for v in value)
    return value


def canonical_operations(ops: Any) -> list[dict[str, Any]]:
    """Plain-JSON canonical form of an operation sequence."""
    return [{"op": o.op, "args": _plain(o.args)} for o in ops]



def _kinds(items: Any) -> list[dict[str, Any]]:
    return [{"kind": i.kind, "args": _plain(i.args)} for i in items]


def canonical_test_specification(defn: TestDefinition) -> dict[str, Any]:
    """Plain-JSON canonical form of the complete test definition."""
    return {
        "id": defn.id,
        "description": defn.description,
        "environment": defn.environment,
        "required_capabilities": list(defn.required_capabilities),
        "resources": {
            "min_free_bytes": defn.resources.min_free_bytes,
            "max_scratch_bytes": defn.resources.max_scratch_bytes,
        },
        "safety": {
            "write_scope": defn.safety.write_scope,
            "allow_unclassified_writes": defn.safety.allow_unclassified_writes,
        },
        "prepare": canonical_operations(defn.prepare),
        "execute": canonical_operations(defn.execute),
        "assertions": _kinds(defn.assertions),
        "evidence": _kinds(defn.evidence),
        "cleanup": canonical_operations(defn.cleanup),
        "cleanup_verify": _kinds(defn.cleanup_verify),
    }


def canonical_test_specification_bytes(defn: TestDefinition) -> bytes:
    return json.dumps(
        canonical_test_specification(defn),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("ascii")


def test_specification_digest(defn: TestDefinition) -> str:
    """sha256 hex of the canonical test JSON."""
    return hashlib.sha256(canonical_test_specification_bytes(defn)).hexdigest()


# Imported into test modules; pytest must not collect it as a test.
test_specification_digest.__test__ = False  # type: ignore[attr-defined]


@dataclass(frozen=True)
class FrozenTestSpecification:
    """Private deep-frozen snapshot of an approved canonical specification."""

    definition: TestDefinition
    canonical_bytes: bytes
    digest: str

    def canonical(self) -> dict[str, Any]:
        return json.loads(self.canonical_bytes.decode("ascii"))

    def revalidate(self, expected_digest: str | None = None) -> None:
        """Raise ``PermissionError`` if the snapshot no longer matches itself."""
        if hashlib.sha256(self.canonical_bytes).hexdigest() != self.digest:
            raise PermissionError("frozen specification bytes do not match digest")
        if canonical_test_specification_bytes(self.definition) != self.canonical_bytes:
            raise PermissionError(
                "frozen specification definition differs from the approved snapshot"
            )
        if expected_digest is not None and expected_digest != self.digest:
            raise PermissionError(
                "frozen specification digest differs from the approved digest"
            )

    def matches(self, defn: TestDefinition) -> bool:
        return canonical_test_specification_bytes(defn) == self.canonical_bytes


def freeze_test_specification(defn: TestDefinition) -> FrozenTestSpecification:
    """Deep-copy ``defn`` into a read-only snapshot with an identical digest."""
    data = canonical_test_specification(defn)
    blob = canonical_test_specification_bytes(defn)

    def ops(items: list[dict[str, Any]]) -> tuple[Operation, ...]:
        return tuple(Operation(op=i["op"], args=_frozen(i["args"])) for i in items)

    def kinds(items: list[dict[str, Any]], cls: Any) -> tuple[Any, ...]:
        return tuple(cls(kind=i["kind"], args=_frozen(i["args"])) for i in items)

    frozen = TestDefinition(
        id=data["id"],
        description=data["description"],
        environment=data["environment"],
        required_capabilities=tuple(data["required_capabilities"]),
        resources=ResourceRequirements(**data["resources"]),
        safety=SafetyConstraints(**data["safety"]),
        prepare=ops(data["prepare"]),
        execute=ops(data["execute"]),
        assertions=kinds(data["assertions"], AssertionSpec),
        evidence=kinds(data["evidence"], EvidenceReq),
        cleanup=ops(data["cleanup"]),
        cleanup_verify=kinds(data["cleanup_verify"], CleanupVerifySpec),
    )
    snapshot = FrozenTestSpecification(
        definition=frozen,
        canonical_bytes=blob,
        digest=hashlib.sha256(blob).hexdigest(),
    )
    snapshot.revalidate()
    return snapshot


__all__ = [
    "FrozenTestSpecification",
    "canonical_operations",
    "canonical_test_specification",
    "canonical_test_specification_bytes",
    "freeze_test_specification",
    "test_specification_digest",
]
