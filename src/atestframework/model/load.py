from __future__ import annotations

import json
from pathlib import Path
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


def _ops(items: Any, field: str) -> tuple[Operation, ...]:
    if items is None:
        return ()
    if not isinstance(items, list):
        raise ValueError(f"{field} must be a list")
    out: list[Operation] = []
    for i, raw in enumerate(items):
        if not isinstance(raw, dict) or "op" not in raw:
            raise ValueError(f"{field}[{i}] must be an object with op")
        args = {k: v for k, v in raw.items() if k != "op"}
        out.append(Operation(op=str(raw["op"]), args=args))
    return tuple(out)


def _assertions(items: Any) -> tuple[AssertionSpec, ...]:
    if items is None:
        return ()
    if not isinstance(items, list):
        raise ValueError("assertions must be a list")
    out: list[AssertionSpec] = []
    for i, raw in enumerate(items):
        if not isinstance(raw, dict) or "kind" not in raw:
            raise ValueError(f"assertions[{i}] must be an object with kind")
        args = {k: v for k, v in raw.items() if k != "kind"}
        out.append(AssertionSpec(kind=str(raw["kind"]), args=args))
    return tuple(out)


def _evidence(items: Any) -> tuple[EvidenceReq, ...]:
    if items is None:
        return ()
    if not isinstance(items, list):
        raise ValueError("evidence must be a list")
    out: list[EvidenceReq] = []
    for i, raw in enumerate(items):
        if not isinstance(raw, dict) or "kind" not in raw:
            raise ValueError(f"evidence[{i}] must be an object with kind")
        args = {k: v for k, v in raw.items() if k != "kind"}
        out.append(EvidenceReq(kind=str(raw["kind"]), args=args))
    return tuple(out)


def _cleanup_verify(items: Any) -> tuple[CleanupVerifySpec, ...]:
    if items is None:
        return ()
    if not isinstance(items, list):
        raise ValueError("cleanup_verify must be a list")
    out: list[CleanupVerifySpec] = []
    for i, raw in enumerate(items):
        if not isinstance(raw, dict) or "kind" not in raw:
            raise ValueError(f"cleanup_verify[{i}] must be an object with kind")
        args = {k: v for k, v in raw.items() if k != "kind"}
        out.append(CleanupVerifySpec(kind=str(raw["kind"]), args=args))
    return tuple(out)


def load_test_definition(data: dict[str, Any]) -> TestDefinition:
    if not isinstance(data, dict):
        raise ValueError("test definition must be a JSON object")
    resources = data.get("resources") or {}
    safety = data.get("safety") or {}
    if not isinstance(resources, dict) or not isinstance(safety, dict):
        raise ValueError("resources and safety must be objects")
    caps = data.get("required_capabilities") or []
    if not isinstance(caps, list):
        raise ValueError("required_capabilities must be a list")
    return TestDefinition(
        id=str(data.get("id") or ""),
        description=str(data.get("description") or ""),
        environment=str(data.get("environment") or ""),
        required_capabilities=tuple(str(c) for c in caps),
        resources=ResourceRequirements(
            min_free_bytes=int(resources.get("min_free_bytes") or 0),
            max_scratch_bytes=int(resources.get("max_scratch_bytes") or 0),
        ),
        safety=SafetyConstraints(
            write_scope=str(safety.get("write_scope") or "none"),
            allow_unclassified_writes=bool(safety.get("allow_unclassified_writes", False)),
        ),
        prepare=_ops(data.get("prepare"), "prepare"),
        execute=_ops(data.get("execute"), "execute"),
        assertions=_assertions(data.get("assertions")),
        evidence=_evidence(data.get("evidence")),
        cleanup=_ops(data.get("cleanup"), "cleanup"),
        cleanup_verify=_cleanup_verify(data.get("cleanup_verify")),
    )


def load_test_file(path: str | Path) -> TestDefinition:
    text = Path(path).read_text(encoding="utf-8")
    data = json.loads(text)
    return load_test_definition(data)


def load_test_file_with_raw(path: str | Path) -> tuple[TestDefinition, dict[str, Any]]:
    text = Path(path).read_text(encoding="utf-8")
    data = json.loads(text)
    return load_test_definition(data), data
