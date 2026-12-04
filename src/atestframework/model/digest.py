"""Canonical test-specification digest (Phase 3 formal observation binding).

The digest covers every field of the loaded ``TestDefinition`` (identity,
environment, capabilities, resources, safety, operations, assertions, evidence
and cleanup). A formal_observation session contract binds this digest so a
substituted assertion, evidence kind, path, resource or argument is refused.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from atestframework.model.types import TestDefinition


def _ops(ops: Any) -> list[dict[str, Any]]:
    return [{"op": o.op, "args": dict(o.args)} for o in ops]


def _kinds(items: Any) -> list[dict[str, Any]]:
    return [{"kind": i.kind, "args": dict(i.args)} for i in items]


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
        "prepare": _ops(defn.prepare),
        "execute": _ops(defn.execute),
        "assertions": _kinds(defn.assertions),
        "evidence": _kinds(defn.evidence),
        "cleanup": _ops(defn.cleanup),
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

__all__ = [
    "canonical_test_specification",
    "canonical_test_specification_bytes",
    "test_specification_digest",
]
