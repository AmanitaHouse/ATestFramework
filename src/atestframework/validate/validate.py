from __future__ import annotations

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


class ValidationError(ValueError):
    """Fail-closed definition validation failure."""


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
        if name in {"mkdir", "write", "rmdir", "consume_memory"} and write_scope == "none":
            raise ValidationError(
                f"{field}: operation {op.op!r} implies writes but write_scope is none"
            )
        if name in {"mkdir", "write"} and write_scope not in ALLOWED_WRITE_SCOPES - {"none"}:
            if write_scope not in ALLOWED_WRITE_SCOPES:
                raise ValidationError(f"unclassified write_scope {write_scope!r}")
            raise ValidationError(
                f"{field}: write operation {op.op!r} requires write_scope ram_volatile"
            )


def validate_test_definition(defn: TestDefinition) -> None:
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
    for a in defn.assertions:
        if a.kind not in KNOWN_ASSERTIONS:
            raise ValidationError(f"unknown assertion kind {a.kind!r}")
    for e in defn.evidence:
        if e.kind not in KNOWN_EVIDENCE:
            raise ValidationError(f"unknown evidence kind {e.kind!r}")
    for c in defn.cleanup_verify:
        if c.kind not in KNOWN_CLEANUP_VERIFY:
            raise ValidationError(f"unknown cleanup_verify kind {c.kind!r}")
    if not defn.execute and not defn.assertions:
        raise ValidationError("execute or assertions required")
