from __future__ import annotations

from typing import Any

from atestframework.adapt.paths import WORKSPACE_PREFIX, validate_sim_path
from atestframework.amiga_dos_oracle import (
    ADMITTED_DISPOSABLE_LIFECYCLE_COMMANDS,
    AVAIL_COMMAND_ABSOLUTE,
    ORACLE_COMMAND_ABSOLUTE,
    ORACLE_RC,
    ORACLE_STDOUT,
)
from atestframework.amiga_dos_regression import SUITE_PASS_TOKEN
from atestframework.apolloos_native_coverage import (
    SUITE_PASS_TOKEN as NATIVE_SUITE_PASS_TOKEN,
)
from atestframework.extensions.registry import (
    get_assertion,
    get_operation,
    is_mutating_op,
    known_assertions,
    known_ops,
    mutating_ops,
    operation_capability,
)
from atestframework.lifecycle.application_lifecycle import lifecycle_required
from atestframework.model.types import (
    ALLOWED_ENVIRONMENTS,
    ALLOWED_WRITE_SCOPES,
    BEHAVIOURAL_OPS,
    BLOCKED_PHYSICAL_OPS,
    DIAGNOSTIC_OPS,
    KNOWN_CLEANUP_VERIFY,
    KNOWN_EVIDENCE,
    LIFECYCLE_OPS,
    OBSERVATION_OPS,
    AssertionSpec,
    CleanupVerifySpec,
    EvidenceReq,
    Operation,
    ResourceRequirements,
    SafetyConstraints,
    TestDefinition,
)

def _refresh_mutating_ops() -> frozenset[str]:
    """Effective mutating ops (built-ins + registered extensions)."""
    return mutating_ops()


# Imported by lifecycle/runner; always recompute via mutating_ops() for extensions.
MUTATING_OPS = mutating_ops()

OBSERVATION_ASSERTIONS = frozenset({
    "observation_entry_count_equals",
    "observation_empty_directory_equals",
    "observation_path_equals",
    "observation_recursive_equals",
})

OBSERVE_DIRECTORY_LISTING_ARGS = frozenset({"path", "recursive"})
OBSERVE_AMIGA_DOS_COMMAND_ARGS = frozenset({"command"})
OBSERVE_AMIGA_DOS_REGRESSION_ARGS = frozenset({"suite"})
OBSERVE_APOLLOOS_NATIVE_COVERAGE_ARGS = frozenset({"suite"})

ALLOWED_SAFETY_FIELDS = frozenset({"write_scope", "allow_unclassified_writes"})
ALLOWED_RESOURCE_FIELDS = frozenset({"min_free_bytes", "max_scratch_bytes"})
ALLOWED_TOP_FIELDS = frozenset({
    "id", "description", "environment", "required_capabilities",
    "resources", "safety", "prepare", "execute", "assertions",
    "evidence", "cleanup", "cleanup_verify",
})


class ValidationError(ValueError):
    """Fail-closed definition validation failure."""


def required_capabilities_for(defn: TestDefinition) -> set[str]:
    needed: set[str] = set(defn.required_capabilities)
    for op in (*defn.prepare, *defn.execute, *defn.cleanup):
        cap = operation_capability(op.op)
        if cap:
            needed.add(cap)
    needed.add("sim.baseline")
    if any(is_mutating_op(op.op) for op in (*defn.prepare, *defn.execute)):
        needed.add("sim.cleanup")
    return needed


def _require_arg(op: Operation, field: str, name: str) -> None:
    if name not in op.args or op.args[name] in (None, ""):
        raise ValidationError(f"{field}: operation {op.op!r} requires {name!r}")


def _require_type(value: Any, expected: type, field: str, name: str) -> None:
    if expected is int:
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValidationError(f"{field}: {name} must be int, got {type(value).__name__}")
    elif not isinstance(value, expected):
        raise ValidationError(
            f"{field}: {name} must be {expected.__name__}, got {type(value).__name__}"
        )


def _check_path(field: str, path: Any) -> None:
    if not isinstance(path, str):
        raise ValidationError(f"{field}: path must be a string")
    try:
        validate_sim_path(path, field=field)
    except ValueError as e:
        raise ValidationError(str(e)) from e


def _check_observation_listing_path(field: str, path: Any) -> None:
    """Admit exact ``RAM:`` for observation ops without weakening workspace confinement.

    Mutating ops continue to use ``_check_path`` (``RAM:atest/`` workspace only).
    """
    if not isinstance(path, str):
        raise ValidationError(f"{field}: path must be a string")
    if path == "RAM:":
        return
    _check_path(field, path)


def _check_ops(ops: tuple[Operation, ...], field: str, write_scope: str) -> None:
    for op in ops:
        name = op.op.lower()
        if name in BLOCKED_PHYSICAL_OPS:
            raise ValidationError(
                f"{field}: physical EXEC operation {op.op!r} is blocked "
                "(AmiGent Area C incomplete)"
            )
        if name not in known_ops():
            raise ValidationError(f"{field}: unknown operation {op.op!r}")
        ext = get_operation(name)
        if ext is not None:
            if ext.mutating and write_scope != "ram_volatile":
                raise ValidationError(
                    f"{field}: operation {op.op!r} requires write_scope ram_volatile"
                )
            if write_scope == "none" and ext.write_scope == "ram_volatile":
                raise ValidationError(
                    f"{field}: operation {op.op!r} requires write_scope ram_volatile"
                )
            if field == "cleanup" and not ext.allow_in_cleanup and ext.mutating:
                raise ValidationError(
                    f"{field}: extension operation {op.op!r} refused in cleanup"
                )
            if ext.validate is not None:
                ext.validate(op, field)
            continue
        if is_mutating_op(name) and write_scope != "ram_volatile":
            raise ValidationError(
                f"{field}: operation {op.op!r} requires write_scope ram_volatile"
            )
        if name == "echo":
            _require_arg(op, field, "text")
            _require_type(op.args["text"], str, field, "text")
            if "rc" in op.args:
                _require_type(op.args["rc"], int, field, "rc")
        elif name == "mkdir":
            _require_arg(op, field, "path")
            _check_path(field, op.args["path"])
            if "bytes" in op.args:
                _require_type(op.args["bytes"], int, field, "bytes")
                if op.args["bytes"] < 0:
                    raise ValidationError(f"{field}: mkdir bytes must be non-negative")
        elif name == "write":
            _require_arg(op, field, "path")
            _check_path(field, op.args["path"])
            has_data = "data" in op.args
            has_hex = "data_hex" in op.args
            if has_data == has_hex:
                raise ValidationError(
                    f"{field}: write requires exactly one of data or data_hex"
                )
            if has_data:
                _require_type(op.args["data"], str, field, "data")
            else:
                _require_type(op.args["data_hex"], str, field, "data_hex")
                try:
                    bytes.fromhex(str(op.args["data_hex"]))
                except ValueError as exc:
                    raise ValidationError(
                        f"{field}: write data_hex is not valid hexadecimal"
                    ) from exc
            if "bytes" in op.args:
                _require_type(op.args["bytes"], int, field, "bytes")
                if op.args["bytes"] < 0:
                    raise ValidationError(f"{field}: write bytes must be non-negative")
        elif name == "rmdir":
            _require_arg(op, field, "path")
            _check_path(field, op.args["path"])
        elif name == "consume_memory":
            _require_arg(op, field, "bytes")
            _require_type(op.args["bytes"], int, field, "bytes")
            if op.args["bytes"] < 0:
                raise ValidationError(f"{field}: consume_memory bytes must be >= 0")
        elif name == "observe_directory_listing":
            unknown = set(op.args) - OBSERVE_DIRECTORY_LISTING_ARGS
            if unknown:
                raise ValidationError(
                    f"{field}: observe_directory_listing unknown args "
                    f"refused: {sorted(unknown)}"
                )
            _require_arg(op, field, "path")
            _require_arg(op, field, "recursive")
            _check_observation_listing_path(field, op.args["path"])
            _require_type(op.args["recursive"], bool, field, "recursive")
            if op.args["recursive"] is not False:
                raise ValidationError(
                    f"{field}: observe_directory_listing admits recursive=false only "
                    "(recursive simulation is not implemented in this slice)"
                )
            if field in {"prepare", "cleanup"}:
                raise ValidationError(
                    f"{field}: observe_directory_listing is only admitted in execute"
                )
        elif name == "observe_amiga_dos_command":
            unknown = set(op.args) - OBSERVE_AMIGA_DOS_COMMAND_ARGS
            if unknown:
                raise ValidationError(
                    f"{field}: observe_amiga_dos_command unknown args "
                    f"refused: {sorted(unknown)}"
                )
            _require_arg(op, field, "command")
            _require_type(op.args["command"], str, field, "command")
            if op.args["command"] != ORACLE_COMMAND_ABSOLUTE:
                raise ValidationError(
                    f"{field}: observe_amiga_dos_command admits only "
                    f"{ORACLE_COMMAND_ABSOLUTE!r} (absolute locked Echo oracle)"
                )
            if field in {"prepare", "cleanup"}:
                raise ValidationError(
                    f"{field}: observe_amiga_dos_command is only admitted in execute"
                )
        elif name == "observe_confined_shell_app":
            unknown = set(op.args) - set()
            if unknown:
                raise ValidationError(
                    f"{field}: observe_confined_shell_app unknown args "
                    f"refused: {sorted(unknown)}"
                )
            if field in {"prepare", "cleanup"}:
                raise ValidationError(
                    f"{field}: observe_confined_shell_app is only admitted in execute"
                )
        elif name == "observe_application_lifecycle":
            unknown = set(op.args) - {"scenario", "command"}
            if unknown:
                raise ValidationError(
                    f"{field}: observe_application_lifecycle unknown args "
                    f"refused: {sorted(unknown)}"
                )
            if "scenario" in op.args and not isinstance(op.args["scenario"], str):
                raise ValidationError(
                    f"{field}: observe_application_lifecycle scenario must be str"
                )
            if "command" in op.args:
                if not isinstance(op.args["command"], str):
                    raise ValidationError(
                        f"{field}: observe_application_lifecycle command must be str"
                    )
                if op.args["command"] not in ADMITTED_DISPOSABLE_LIFECYCLE_COMMANDS:
                    raise ValidationError(
                        f"{field}: observe_application_lifecycle command "
                        f"{op.args['command']!r} refused; allowed: "
                        f"{sorted(ADMITTED_DISPOSABLE_LIFECYCLE_COMMANDS)}"
                    )
            if field in {"prepare", "cleanup"}:
                raise ValidationError(
                    f"{field}: observe_application_lifecycle is only admitted "
                    "in execute"
                )
            if name in LIFECYCLE_OPS and field == "execute":
                pass  # capability enforced via required_capabilities_for
        elif name == "diagnose_reclamation":
            unknown = set(op.args) - {"command"}
            if unknown:
                raise ValidationError(
                    f"{field}: diagnose_reclamation unknown args "
                    f"refused: {sorted(unknown)}"
                )
            _require_arg(op, field, "command")
            if op.args["command"] != AVAIL_COMMAND_ABSOLUTE:
                raise ValidationError(
                    f"{field}: diagnose_reclamation admits only "
                    f"{AVAIL_COMMAND_ABSOLUTE!r}"
                )
            if field in {"prepare", "cleanup"}:
                raise ValidationError(
                    f"{field}: diagnose_reclamation is only admitted in execute"
                )
        elif name == "qualify_execution_environment":
            from atestframework.qualification_plans import PLANS

            unknown = set(op.args) - {"plan"}
            if unknown:
                raise ValidationError(
                    f"{field}: qualify_execution_environment unknown args "
                    f"refused: {sorted(unknown)}"
                )
            _require_arg(op, field, "plan")
            if op.args["plan"] not in PLANS:
                raise ValidationError(
                    f"{field}: qualify_execution_environment plan "
                    f"{op.args['plan']!r} is not pre-registered"
                )
            if field in {"prepare", "cleanup"}:
                raise ValidationError(
                    f"{field}: qualify_execution_environment is only admitted in execute"
                )
        elif name == "diagnose_shell_return_code":
            from atestframework.adapt.amigent.shell_rc_diagnostic import (
                INTERACTIVE_SEQUENCE_ID,
                SEQUENCE_ID,
            )

            unknown = set(op.args) - {"sequence"}
            if unknown:
                raise ValidationError(
                    f"{field}: diagnose_shell_return_code unknown args "
                    f"refused: {sorted(unknown)}"
                )
            _require_arg(op, field, "sequence")
            if op.args["sequence"] not in {SEQUENCE_ID, INTERACTIVE_SEQUENCE_ID}:
                raise ValidationError(
                    f"{field}: diagnose_shell_return_code admits only "
                    f"sequence {SEQUENCE_ID!r} or {INTERACTIVE_SEQUENCE_ID!r}"
                )
            if field in {"prepare", "cleanup"}:
                raise ValidationError(
                    f"{field}: diagnose_shell_return_code is only admitted in execute"
                )
        elif name == "observe_amiga_dos_regression":
            unknown = set(op.args) - OBSERVE_AMIGA_DOS_REGRESSION_ARGS
            if unknown:
                raise ValidationError(
                    f"{field}: observe_amiga_dos_regression unknown args "
                    f"refused: {sorted(unknown)}"
                )
            _require_arg(op, field, "suite")
            _require_type(op.args["suite"], str, field, "suite")
            if op.args["suite"] != "amiga_dos_small":
                raise ValidationError(
                    f"{field}: only suite 'amiga_dos_small' is admitted"
                )
            if field in {"prepare", "cleanup"}:
                raise ValidationError(
                    f"{field}: observe_amiga_dos_regression is only admitted in execute"
                )
        elif name == "observe_apolloos_native_coverage":
            unknown = set(op.args) - OBSERVE_APOLLOOS_NATIVE_COVERAGE_ARGS
            if unknown:
                raise ValidationError(
                    f"{field}: observe_apolloos_native_coverage unknown args "
                    f"refused: {sorted(unknown)}"
                )
            _require_arg(op, field, "suite")
            _require_type(op.args["suite"], str, field, "suite")
            if op.args["suite"] != "apolloos_native_coverage":
                raise ValidationError(
                    f"{field}: only suite 'apolloos_native_coverage' is admitted"
                )
            if field in {"prepare", "cleanup"}:
                raise ValidationError(
                    f"{field}: observe_apolloos_native_coverage is only "
                    "admitted in execute"
                )


def reject_unknown_fields(raw: dict[str, Any]) -> None:
    """Reject unknown safety/resource/top-level fields before model construction."""
    if not isinstance(raw, dict):
        raise ValidationError("test definition must be a JSON object")
    unknown_top = set(raw) - ALLOWED_TOP_FIELDS
    if unknown_top:
        raise ValidationError(f"unknown top-level fields refused: {sorted(unknown_top)}")
    safety = raw.get("safety") or {}
    if safety is None:
        safety = {}
    if not isinstance(safety, dict):
        raise ValidationError("safety must be an object")
    unknown = set(safety) - ALLOWED_SAFETY_FIELDS
    if unknown:
        raise ValidationError(f"unknown safety fields refused: {sorted(unknown)}")
    resources = raw.get("resources") or {}
    if resources is None:
        resources = {}
    if not isinstance(resources, dict):
        raise ValidationError("resources must be an object")
    unknown_r = set(resources) - ALLOWED_RESOURCE_FIELDS
    if unknown_r:
        raise ValidationError(f"unknown resource fields refused: {sorted(unknown_r)}")
    for key in ("min_free_bytes", "max_scratch_bytes"):
        if key in resources:
            val = resources[key]
            if not isinstance(val, int) or isinstance(val, bool):
                raise ValidationError(f"resources.{key} must be int")


def validate_test_definition(defn: TestDefinition, *, raw: dict | None = None) -> None:
    if raw is not None:
        reject_unknown_fields(raw)

    if not isinstance(defn.id, str) or not defn.id.strip():
        raise ValidationError("id is required")
    if not isinstance(defn.description, str) or not defn.description.strip():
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
        if not isinstance(cap, str) or not cap.strip():
            raise ValidationError("required_capabilities entries must be non-empty strings")

    _check_ops(defn.prepare, "prepare", defn.safety.write_scope)
    _check_ops(defn.execute, "execute", defn.safety.write_scope)
    _check_ops(defn.cleanup, "cleanup", defn.safety.write_scope)

    mutating = any(
        is_mutating_op(op.op) for op in (*defn.prepare, *defn.execute)
    )
    lifecycle = lifecycle_required(defn)
    if mutating and not lifecycle:
        if not defn.cleanup:
            raise ValidationError("mutating tests require cleanup operations")
        if not defn.cleanup_verify:
            raise ValidationError("mutating tests require cleanup_verify entries")
    if lifecycle:
        if defn.safety.write_scope != "ram_volatile":
            raise ValidationError(
                "lifecycle.application tests require safety.write_scope ram_volatile"
            )
        if not any(e.kind == "application_lifecycle" for e in defn.evidence):
            raise ValidationError(
                "lifecycle.application tests require application_lifecycle evidence"
            )
        if any(op.op.lower() in OBSERVATION_OPS for op in defn.execute):
            raise ValidationError(
                "lifecycle.application cannot mix with observe_directory_listing"
            )
        if any(op.op.lower() in BEHAVIOURAL_OPS for op in defn.execute):
            raise ValidationError(
                "lifecycle.application cannot mix with confined micro-app "
                "behavioural ops (no micro-app admission exception)"
            )

    diagnostic = [op.op.lower() for op in defn.execute if op.op.lower() in DIAGNOSTIC_OPS]
    if diagnostic:
        if lifecycle:
            raise ValidationError(
                f"{diagnostic[0]} cannot be an application lifecycle test"
            )
        if len(defn.execute) != 1:
            raise ValidationError(
                f"{diagnostic[0]} must be the only execute operation"
            )

    observation_ops = [
        op for op in (*defn.prepare, *defn.execute, *defn.cleanup)
        if op.op.lower() in OBSERVATION_OPS
    ]
    if observation_ops:
        if defn.resources.max_scratch_bytes != 0:
            raise ValidationError(
                "observation tests require resources.max_scratch_bytes == 0"
            )
        if mutating:
            raise ValidationError(
                "observation operations cannot mix with mutating prepare/execute"
            )
        if defn.prepare or defn.cleanup or defn.cleanup_verify:
            raise ValidationError(
                "observation-only tests must declare empty prepare, cleanup "
                "and cleanup_verify"
            )
        if defn.safety.write_scope != "none":
            raise ValidationError(
                "observation-only tests require safety.write_scope none"
            )
        listing_ops = [
            op for op in defn.execute if op.op.lower() == "observe_directory_listing"
        ]
        if len(listing_ops) != 1 or len(defn.execute) != 1:
            raise ValidationError(
                "observe_directory_listing requires exactly one execute operation"
            )
        if not any(a.kind in OBSERVATION_ASSERTIONS for a in defn.assertions):
            raise ValidationError(
                "observe_directory_listing requires at least one observation_* assertion"
            )
        unrelated_assertions = [
            a.kind for a in defn.assertions if a.kind not in OBSERVATION_ASSERTIONS
        ]
        if unrelated_assertions:
            raise ValidationError(
                "observation-only tests refuse unrelated assertions: "
                f"{sorted(set(unrelated_assertions))}"
            )
        if not any(e.kind == "directory_listing_observation" for e in defn.evidence):
            raise ValidationError(
                "observe_directory_listing requires directory_listing_observation evidence"
            )
        allowed_evidence = {"directory_listing_observation", "baseline"}
        bad_evidence = [
            e.kind for e in defn.evidence if e.kind not in allowed_evidence
        ]
        if bad_evidence:
            raise ValidationError(
                "observation-only tests refuse unrelated evidence kinds: "
                f"{sorted(set(bad_evidence))}"
            )

    has_observation_op = any(
        op.op.lower() == "observe_directory_listing" for op in defn.execute
    )
    if not has_observation_op:
        if any(a.kind in OBSERVATION_ASSERTIONS for a in defn.assertions):
            raise ValidationError(
                "observation_* assertions require observe_directory_listing execute"
            )
        if any(e.kind == "directory_listing_observation" for e in defn.evidence):
            raise ValidationError(
                "directory_listing_observation evidence requires "
                "observe_directory_listing execute"
            )

    behavioural_ops = [
        op for op in defn.execute if op.op.lower() in BEHAVIOURAL_OPS
    ]
    if behavioural_ops:
        if len(behavioural_ops) != 1 or len(defn.execute) != 1:
            raise ValidationError(
                "amiga_dos behavioural ops require exactly one execute operation"
            )
        if defn.prepare or defn.cleanup or defn.cleanup_verify:
            raise ValidationError(
                "amiga_dos behavioural tests must declare empty prepare, cleanup "
                "and cleanup_verify (adapter owns confined RAM staging lifecycle)"
            )
        if defn.safety.write_scope != "ram_volatile":
            raise ValidationError(
                "amiga_dos behavioural ops require safety.write_scope ram_volatile"
            )
        if defn.resources.max_scratch_bytes < 4096:
            raise ValidationError(
                "amiga_dos behavioural ops require max_scratch_bytes >= 4096"
            )
        kinds = {a.kind: a for a in defn.assertions}
        if "return_code_equals" not in kinds or "output_equals" not in kinds:
            raise ValidationError(
                "amiga_dos behavioural ops require return_code_equals and "
                "output_equals assertions"
            )
        op_name = behavioural_ops[0].op.lower()
        if op_name == "observe_amiga_dos_command":
            if kinds["return_code_equals"].args.get("value") != ORACLE_RC:
                raise ValidationError(
                    f"return_code_equals must be {ORACLE_RC} for locked Echo oracle"
                )
            if kinds["output_equals"].args.get("value") != ORACLE_STDOUT:
                raise ValidationError(
                    f"output_equals must be {ORACLE_STDOUT!r} for locked Echo oracle"
                )
        elif op_name == "observe_confined_shell_app":
            from atestframework.adapt.amigent.app_shell_route import APP_TOKEN

            if kinds["return_code_equals"].args.get("value") != ORACLE_RC:
                raise ValidationError(
                    f"return_code_equals must be {ORACLE_RC} for confined shell app"
                )
            if kinds["output_equals"].args.get("value") != APP_TOKEN:
                raise ValidationError(
                    f"output_equals must be {APP_TOKEN!r} for confined shell app"
                )
        elif op_name == "observe_amiga_dos_regression":
            if kinds["return_code_equals"].args.get("value") != ORACLE_RC:
                raise ValidationError(
                    f"return_code_equals must be {ORACLE_RC} for regression suite"
                )
            if kinds["output_equals"].args.get("value") != SUITE_PASS_TOKEN:
                raise ValidationError(
                    f"output_equals must be {SUITE_PASS_TOKEN!r} for regression suite"
                )
        elif op_name == "observe_apolloos_native_coverage":
            if kinds["return_code_equals"].args.get("value") != ORACLE_RC:
                raise ValidationError(
                    f"return_code_equals must be {ORACLE_RC} for native coverage"
                )
            if kinds["output_equals"].args.get("value") != NATIVE_SUITE_PASS_TOKEN:
                raise ValidationError(
                    f"output_equals must be {NATIVE_SUITE_PASS_TOKEN!r} "
                    "for native coverage"
                )
        allowed_assert = {"return_code_equals", "output_equals"}
        bad_a = [a.kind for a in defn.assertions if a.kind not in allowed_assert]
        if bad_a:
            raise ValidationError(
                "amiga_dos behavioural tests refuse unrelated assertions: "
                f"{sorted(set(bad_a))}"
            )
        if not any(e.kind == "stdout" for e in defn.evidence):
            raise ValidationError(
                "amiga_dos behavioural ops require stdout evidence"
            )
        allowed_ev = {"stdout", "baseline"}
        bad_e = [e.kind for e in defn.evidence if e.kind not in allowed_ev]
        if bad_e:
            raise ValidationError(
                "amiga_dos behavioural tests refuse unrelated evidence: "
                f"{sorted(set(bad_e))}"
            )
        if has_observation_op:
            raise ValidationError(
                "amiga_dos behavioural ops cannot mix with observe_directory_listing"
            )

    needed = required_capabilities_for(defn)
    undeclared = needed - set(defn.required_capabilities)
    if undeclared:
        raise ValidationError(
            f"required_capabilities must declare all applicable capabilities: "
            f"{sorted(undeclared)}"
        )

    for a in defn.assertions:
        if a.kind not in known_assertions():
            raise ValidationError(f"unknown assertion kind {a.kind!r}")
        ext_a = get_assertion(a.kind)
        if ext_a is not None:
            if ext_a.validate is not None:
                ext_a.validate(a)
            continue
        if a.kind in {"output_equals", "output_contains"}:
            if "value" not in a.args:
                raise ValidationError(f"assertion {a.kind} requires value")
            if not isinstance(a.args["value"], str):
                raise ValidationError(f"assertion {a.kind} value must be str")
        if a.kind == "return_code_equals":
            if "value" not in a.args:
                raise ValidationError("assertion return_code_equals requires value")
            if not isinstance(a.args["value"], int) or isinstance(a.args["value"], bool):
                raise ValidationError("assertion return_code_equals value must be int")
        if a.kind in {"path_absent", "path_present"}:
            if "path" not in a.args:
                raise ValidationError(f"assertion {a.kind} requires path")
            _check_path("assertions", a.args["path"])
        if a.kind in OBSERVATION_ASSERTIONS:
            if "value" not in a.args:
                raise ValidationError(f"assertion {a.kind} requires value")
            if set(a.args) - {"value"}:
                raise ValidationError(
                    f"assertion {a.kind} only admits 'value' (got {sorted(a.args)})"
                )
            if a.kind == "observation_entry_count_equals":
                _require_type(a.args["value"], int, "assertions", "value")
                if a.args["value"] < 0:
                    raise ValidationError(
                        "observation_entry_count_equals value must be non-negative"
                    )
            elif a.kind in {
                "observation_empty_directory_equals",
                "observation_recursive_equals",
            }:
                _require_type(a.args["value"], bool, "assertions", "value")
            elif a.kind == "observation_path_equals":
                _require_type(a.args["value"], str, "assertions", "value")
                _check_observation_listing_path("assertions", a.args["value"])
        if a.kind == "avail_memory_table_valid":
            extra = set(a.args) - {"min_chip_maximum", "min_fast_maximum"}
            if extra:
                raise ValidationError(
                    f"assertion avail_memory_table_valid unknown args refused: {sorted(extra)}"
                )
            for bound_key in ("min_chip_maximum", "min_fast_maximum"):
                if bound_key in a.args:
                    _require_type(a.args[bound_key], int, "assertions", bound_key)
                    if a.args[bound_key] < 0:
                        raise ValidationError(
                            f"assertion avail_memory_table_valid {bound_key} must be >= 0"
                        )
        if a.kind == "file_bytes_equals":
            if "path" not in a.args:
                raise ValidationError("assertion file_bytes_equals requires path")
            _check_path("assertions", a.args["path"])
            has_value = "value" in a.args
            has_hex = "data_hex" in a.args
            if has_value == has_hex:
                raise ValidationError(
                    "assertion file_bytes_equals requires exactly one of value or data_hex"
                )
            if has_value:
                _require_type(a.args["value"], str, "assertions", "value")
            else:
                _require_type(a.args["data_hex"], str, "assertions", "data_hex")
                try:
                    bytes.fromhex(str(a.args["data_hex"]))
                except ValueError as exc:
                    raise ValidationError(
                        "assertion file_bytes_equals data_hex is not valid hexadecimal"
                    ) from exc
            extra = set(a.args) - {"path", "value", "data_hex"}
            if extra:
                raise ValidationError(
                    f"assertion file_bytes_equals unknown args refused: {sorted(extra)}"
                )
    for e in defn.evidence:
        if e.kind not in KNOWN_EVIDENCE:
            raise ValidationError(f"unknown evidence kind {e.kind!r}")
    for c in defn.cleanup_verify:
        if c.kind not in KNOWN_CLEANUP_VERIFY:
            raise ValidationError(f"unknown cleanup_verify kind {c.kind!r}")
        if c.kind == "path_absent":
            if "path" not in c.args:
                raise ValidationError("cleanup_verify path_absent requires path")
            _check_path("cleanup_verify", c.args["path"])
    if not defn.execute and not defn.assertions:
        raise ValidationError("execute or assertions required")


def _ops(items: Any, field: str) -> tuple[Operation, ...]:
    if items is None:
        return ()
    if not isinstance(items, list):
        raise ValidationError(f"{field} must be a list")
    out: list[Operation] = []
    for i, raw in enumerate(items):
        if not isinstance(raw, dict) or "op" not in raw:
            raise ValidationError(f"{field}[{i}] must be an object with op")
        if not isinstance(raw["op"], str):
            raise ValidationError(f"{field}[{i}].op must be a string")
        args = {k: v for k, v in raw.items() if k != "op"}
        out.append(Operation(op=raw["op"], args=args))
    return tuple(out)


def _assertions(items: Any) -> tuple[AssertionSpec, ...]:
    if items is None:
        return ()
    if not isinstance(items, list):
        raise ValidationError("assertions must be a list")
    out: list[AssertionSpec] = []
    for i, raw in enumerate(items):
        if not isinstance(raw, dict) or "kind" not in raw:
            raise ValidationError(f"assertions[{i}] must be an object with kind")
        if not isinstance(raw["kind"], str):
            raise ValidationError(f"assertions[{i}].kind must be a string")
        args = {k: v for k, v in raw.items() if k != "kind"}
        out.append(AssertionSpec(kind=raw["kind"], args=args))
    return tuple(out)


def _evidence(items: Any) -> tuple[EvidenceReq, ...]:
    if items is None:
        return ()
    if not isinstance(items, list):
        raise ValidationError("evidence must be a list")
    out: list[EvidenceReq] = []
    for i, raw in enumerate(items):
        if not isinstance(raw, dict) or "kind" not in raw:
            raise ValidationError(f"evidence[{i}] must be an object with kind")
        if not isinstance(raw["kind"], str):
            raise ValidationError(f"evidence[{i}].kind must be a string")
        args = {k: v for k, v in raw.items() if k != "kind"}
        out.append(EvidenceReq(kind=raw["kind"], args=args))
    return tuple(out)


def _cleanup_verify(items: Any) -> tuple[CleanupVerifySpec, ...]:
    if items is None:
        return ()
    if not isinstance(items, list):
        raise ValidationError("cleanup_verify must be a list")
    out: list[CleanupVerifySpec] = []
    for i, raw in enumerate(items):
        if not isinstance(raw, dict) or "kind" not in raw:
            raise ValidationError(f"cleanup_verify[{i}] must be an object with kind")
        if not isinstance(raw["kind"], str):
            raise ValidationError(f"cleanup_verify[{i}].kind must be a string")
        args = {k: v for k, v in raw.items() if k != "kind"}
        out.append(CleanupVerifySpec(kind=raw["kind"], args=args))
    return tuple(out)


def build_test_definition(data: dict[str, Any]) -> TestDefinition:
    """Construct a TestDefinition after rejecting unknown fields (no coercion)."""
    reject_unknown_fields(data)
    resources = data.get("resources") or {}
    safety = data.get("safety") or {}
    caps = data.get("required_capabilities") or []
    if not isinstance(caps, list):
        raise ValidationError("required_capabilities must be a list")
    for c in caps:
        if not isinstance(c, str):
            raise ValidationError("required_capabilities entries must be strings")
    id_v = data.get("id", "")
    desc_v = data.get("description", "")
    env_v = data.get("environment", "")
    if id_v is None:
        id_v = ""
    if desc_v is None:
        desc_v = ""
    if env_v is None:
        env_v = ""
    if not isinstance(id_v, str) or not isinstance(desc_v, str) or not isinstance(env_v, str):
        raise ValidationError("id, description and environment must be strings")
    min_free = resources.get("min_free_bytes", 0)
    max_scratch = resources.get("max_scratch_bytes", 0)
    if min_free is None:
        min_free = 0
    if max_scratch is None:
        max_scratch = 0
    if not isinstance(min_free, int) or isinstance(min_free, bool):
        raise ValidationError("resources.min_free_bytes must be int")
    if not isinstance(max_scratch, int) or isinstance(max_scratch, bool):
        raise ValidationError("resources.max_scratch_bytes must be int")
    write_scope = safety.get("write_scope", "none")
    if write_scope is None:
        write_scope = "none"
    if not isinstance(write_scope, str):
        raise ValidationError("safety.write_scope must be a string")
    allow = safety.get("allow_unclassified_writes", False)
    if not isinstance(allow, bool):
        raise ValidationError("safety.allow_unclassified_writes must be bool")
    return TestDefinition(
        id=id_v,
        description=desc_v,
        environment=env_v,
        required_capabilities=tuple(caps),
        resources=ResourceRequirements(
            min_free_bytes=min_free,
            max_scratch_bytes=max_scratch,
        ),
        safety=SafetyConstraints(
            write_scope=write_scope,
            allow_unclassified_writes=allow,
        ),
        prepare=_ops(data.get("prepare"), "prepare"),
        execute=_ops(data.get("execute"), "execute"),
        assertions=_assertions(data.get("assertions")),
        evidence=_evidence(data.get("evidence")),
        cleanup=_ops(data.get("cleanup"), "cleanup"),
        cleanup_verify=_cleanup_verify(data.get("cleanup_verify")),
    )


def load_and_validate(data: dict[str, Any]) -> TestDefinition:
    """Single validation path for CLI and programmatic loading."""
    defn = build_test_definition(data)
    validate_test_definition(defn, raw=data)
    return defn
