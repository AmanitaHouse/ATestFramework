from __future__ import annotations

from atestframework.adapt.paths import WORKSPACE_PREFIX, path_in_workspace
from atestframework.model.types import (
    ALLOWED_ENVIRONMENTS,
    ALLOWED_WRITE_SCOPES,
    BLOCKED_PHYSICAL_OPS,
    KNOWN_ASSERTIONS,
    KNOWN_CLEANUP_VERIFY,
    KNOWN_EVIDENCE,
    KNOWN_OPS,
    Operation,
    TestDefinition,
)

OP_CAPABILITIES = {
    "echo": "sim.echo",
    "noop": "sim.echo",
    "mkdir": "sim.filesystem",
    "write": "sim.filesystem",
    "rmdir": "sim.filesystem",
    "consume_memory": "sim.filesystem",
}

MUTATING_OPS = frozenset({"mkdir", "write", "rmdir", "consume_memory"})


class ValidationError(ValueError):
    """Fail-closed definition validation failure."""


def required_capabilities_for(defn: TestDefinition) -> set[str]:
    needed: set[str] = set(defn.required_capabilities)
    for op in (*defn.prepare, *defn.execute, *defn.cleanup):
        cap = OP_CAPABILITIES.get(op.op.lower())
        if cap:
            needed.add(cap)
    needed.add("sim.baseline")
    if any(op.op.lower() in MUTATING_OPS for op in (*defn.prepare, *defn.execute)):
        needed.add("sim.cleanup")
    return needed


def _require_arg(op: Operation, field: str, name: str) -> None:
    if name not in op.args or op.args[name] in (None, ""):
        raise ValidationError(f"{field}: operation {op.op!r} requires {name!r}")


def _check_path(field: str, path: str) -> None:
    if not isinstance(path, str):
        raise ValidationError(f"{field}: path must be a string")
    if not path_in_workspace(path):
        raise ValidationError(
            f"{field}: path {path!r} outside simulated workspace "
            f"{WORKSPACE_PREFIX!r} (SYS:/persistent destinations refused)"
        )


def _check_ops(ops: tuple[Operation, ...], field: str, write_scope: str) -> None:
    for op in ops:
        name = op.op.lower()
        if name in BLOCKED_PHYSICAL_OPS:
            raise ValidationError(
                f"{field}: physical EXEC operation {op.op!r} is blocked "
                "(AmiGent Area C incomplete)"
            )
        if name not in KNOWN_OPS:
            raise ValidationError(f"{field}: unknown operation {op.op!r}")
        if name in MUTATING_OPS and write_scope != "ram_volatile":
            raise ValidationError(
                f"{field}: operation {op.op!r} requires write_scope ram_volatile"
            )
        if name == "echo":
            _require_arg(op, field, "text")
        elif name == "mkdir":
            _require_arg(op, field, "path")
            _check_path(field, str(op.args["path"]))
            if "bytes" in op.args and int(op.args["bytes"]) < 0:
                raise ValidationError(f"{field}: mkdir bytes must be non-negative")
        elif name == "write":
            _require_arg(op, field, "path")
            _require_arg(op, field, "data")
            _check_path(field, str(op.args["path"]))
            if "bytes" in op.args and int(op.args["bytes"]) < 0:
                raise ValidationError(f"{field}: write bytes must be non-negative")
        elif name == "rmdir":
            _require_arg(op, field, "path")
            _check_path(field, str(op.args["path"]))
        elif name == "consume_memory":
            _require_arg(op, field, "bytes")
            if int(op.args["bytes"]) < 0:
                raise ValidationError(f"{field}: consume_memory bytes must be >= 0")


def validate_test_definition(defn: TestDefinition, *, raw: dict | None = None) -> None:
    if raw is not None:
        safety = raw.get("safety") or {}
        if isinstance(safety, dict):
            unknown = set(safety) - {"write_scope", "allow_unclassified_writes"}
            if unknown:
                raise ValidationError(
                    f"unknown safety fields refused: {sorted(unknown)}"
                )
        resources = raw.get("resources") or {}
        if isinstance(resources, dict):
            unknown_r = set(resources) - {"min_free_bytes", "max_scratch_bytes"}
            if unknown_r:
                raise ValidationError(
                    f"unknown resource fields refused: {sorted(unknown_r)}"
                )

    if not defn.id.strip():
        raise ValidationError("id is required")
    if not defn.description.strip():
        raise ValidationError("description is required")
    if defn.environment not in ALLOWED_ENVIRONMENTS:
        raise ValidationError(f"unsupported environment {defn.environment!r}")
    if defn.safety.write_scope not in ALLOWED_WRITE_SCOPES:
        raise ValidationError(
            f"unclassified write_scope {defn.safety.write_scope!r} refused"
        )
    if defn.safety.allow_unclassified_writes:
        raise ValidationError("allow_unclassified_writes is refused (fail closed)")
    if defn.resources.min_free_bytes < 0 or defn.resources.max_scratch_bytes < 0:
        raise ValidationError("resource requirements must be non-negative")
    for cap in defn.required_capabilities:
        if not str(cap).strip():
            raise ValidationError("required_capabilities entries must be non-empty")

    _check_ops(defn.prepare, "prepare", defn.safety.write_scope)
    _check_ops(defn.execute, "execute", defn.safety.write_scope)
    _check_ops(defn.cleanup, "cleanup", defn.safety.write_scope)

    mutating = any(
        op.op.lower() in MUTATING_OPS for op in (*defn.prepare, *defn.execute)
    )
    if mutating:
        if not defn.cleanup:
            raise ValidationError("mutating tests require cleanup operations")
        if not defn.cleanup_verify:
            raise ValidationError("mutating tests require cleanup_verify entries")

    needed = required_capabilities_for(defn)
    missing = needed - set(defn.required_capabilities) - {
        # baseline/cleanup may be implicit for runner; still require filesystem/echo
        "sim.baseline", "sim.cleanup",
    }
    # Require declared caps cover operation-derived caps (except baseline/cleanup auto).
    op_caps = {
        OP_CAPABILITIES[op.op.lower()]
        for op in (*defn.prepare, *defn.execute, *defn.cleanup)
        if op.op.lower() in OP_CAPABILITIES
    }
    undeclared = op_caps - set(defn.required_capabilities)
    if undeclared:
        raise ValidationError(
            f"required_capabilities must declare operation capabilities: "
            f"{sorted(undeclared)}"
        )

    for a in defn.assertions:
        if a.kind not in KNOWN_ASSERTIONS:
            raise ValidationError(f"unknown assertion kind {a.kind!r}")
        if a.kind in {"output_equals", "output_contains"} and "value" not in a.args:
            raise ValidationError(f"assertion {a.kind} requires value")
        if a.kind in {"path_absent", "path_present"}:
            if "path" not in a.args:
                raise ValidationError(f"assertion {a.kind} requires path")
            _check_path("assertions", str(a.args["path"]))
    for e in defn.evidence:
        if e.kind not in KNOWN_EVIDENCE:
            raise ValidationError(f"unknown evidence kind {e.kind!r}")
    for c in defn.cleanup_verify:
        if c.kind not in KNOWN_CLEANUP_VERIFY:
            raise ValidationError(f"unknown cleanup_verify kind {c.kind!r}")
        if c.kind == "path_absent":
            if "path" not in c.args:
                raise ValidationError("cleanup_verify path_absent requires path")
            _check_path("cleanup_verify", str(c.args["path"]))
    if not defn.execute and not defn.assertions:
        raise ValidationError("execute or assertions required")
