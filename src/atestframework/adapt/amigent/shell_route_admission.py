"""Exact-sequence admission for the autonomous Shell-route standalone run.

Does **not** open unrestricted MCP. Classic ``amiga_exec`` remains refused.
General ``REFUSED_CATEGORIES`` stay refused outside this sealed sequence.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

# Finite host evidence clamp for redirected harness stdout (disposable success ~837 B).
SHELL_ROUTE_RESULT_MAX_BYTES = 2048

LOAD_DIR = "RAM:atest-apollo-load"
NAMESPACE = "RAM:atest-apollo-standalone"
HARNESS_NAME = "bounded_output_physical_standalone_harness"
WRITER_NAME = "bounded_flood_writer"
APPROVED_NAME = "sa-approved"
RESULT_NAME = "sa-harness-out"

HARNESS_PATH = f"{LOAD_DIR}/{HARNESS_NAME}"
WRITER_PATH = f"{LOAD_DIR}/{WRITER_NAME}"
APPROVED_PATH = f"{LOAD_DIR}/{APPROVED_NAME}"
RESULT_PATH = f"{LOAD_DIR}/{RESULT_NAME}"

# Typed without Return; Return is a separate amiga_key('return') after screen verify.
INVOKE_COMMAND = (
    f"{HARNESS_PATH} ATTEST_RAM >{RESULT_PATH}"
)

SHELL_ROUTE_STEPS = (
    "P0_list_ram",
    "S1_mkdir_load",
    "S2_put_harness",
    "S3_put_writer",
    "S4_put_approved",
    "U0_ui_tree",
    "U1_verify_shell",
    "I1_type_command_no_return",
    "I2_verify_command_on_screen",
    "I3_key_return_once",
    "O1_read_result",
    "C1_cleanup_load",
    "C2_list_verify",
)

ALLOWED_OPS = frozenset(
    {
        "amiga_list",
        "amiga_mkdir",
        "amiga_put",
        "amiga_delete",
        "amiga_ui_tree",
        "amiga_type",
        "amiga_key",
        "amiga_screen_text",
        "amiga_read_text",
    }
)

FORBIDDEN_OPS = frozenset(
    {
        "amiga_exec",
        "amiga_run",
        "amiga_start",
        "amiga_job",
        "amiga_status",
    }
)


@dataclass(frozen=True)
class ShellRouteDecision:
    admitted: bool
    step: str
    operation: str
    reason: str


def assess_shell_route_op(
    step: str,
    operation: str,
    arguments: Mapping[str, Any] | None = None,
) -> ShellRouteDecision:
    """Admit one step of the sealed Shell-route sequence only."""
    args = dict(arguments or {})
    op = (operation or "").strip()
    if op in FORBIDDEN_OPS or op == "amiga_exec":
        return ShellRouteDecision(
            False, step, op, "classic EXEC / forbidden op refused on Shell route"
        )
    if op not in ALLOWED_OPS:
        return ShellRouteDecision(False, step, op, "operation outside Shell-route allowlist")
    if step not in SHELL_ROUTE_STEPS:
        return ShellRouteDecision(False, step, op, "unknown Shell-route step")

    if step == "P0_list_ram":
        if op != "amiga_list" or args.get("path") != "RAM:" or args.get("recursive") is not False:
            return ShellRouteDecision(False, step, op, "P0 requires amiga_list path=RAM: recursive=False")
    elif step == "S1_mkdir_load":
        if op != "amiga_mkdir" or args.get("path") != LOAD_DIR:
            return ShellRouteDecision(False, step, op, "S1 requires mkdir RAM:atest-apollo-load")
    elif step == "S2_put_harness":
        if op != "amiga_put" or args.get("amiga_path") != HARNESS_PATH:
            return ShellRouteDecision(False, step, op, "S2 requires put to harness path")
    elif step == "S3_put_writer":
        if op != "amiga_put" or args.get("amiga_path") != WRITER_PATH:
            return ShellRouteDecision(False, step, op, "S3 requires put to writer path")
    elif step == "S4_put_approved":
        if op != "amiga_put" or args.get("amiga_path") != APPROVED_PATH:
            return ShellRouteDecision(False, step, op, "S4 requires put to sa-approved path")
    elif step == "U0_ui_tree":
        if op != "amiga_ui_tree" or args.get("pictures", False) is not False:
            return ShellRouteDecision(False, step, op, "U0 requires amiga_ui_tree pictures=False")
    elif step == "U1_verify_shell":
        if op not in {"amiga_ui_tree", "amiga_screen_text"}:
            return ShellRouteDecision(False, step, op, "U1 requires ui_tree or screen_text verify")
    elif step == "I1_type_command_no_return":
        if op != "amiga_type" or args.get("text") != INVOKE_COMMAND or "\n" in str(args.get("text", "")):
            return ShellRouteDecision(
                False, step, op, "I1 requires exact invoke text without Return"
            )
        if float(args.get("settle", 0)) != 0:
            return ShellRouteDecision(False, step, op, "I1 requires settle=0")
    elif step == "I2_verify_command_on_screen":
        if op != "amiga_screen_text":
            return ShellRouteDecision(False, step, op, "I2 requires amiga_screen_text")
    elif step == "I3_key_return_once":
        if op != "amiga_key" or str(args.get("combo", "")).lower() not in {"return", "enter"}:
            return ShellRouteDecision(False, step, op, "I3 requires amiga_key return once")
    elif step == "O1_read_result":
        if op != "amiga_read_text" or args.get("path") != RESULT_PATH:
            return ShellRouteDecision(False, step, op, "O1 requires read of sa-harness-out")
    elif step in {"C1_cleanup_load", "C2_list_verify"}:
        if step == "C2_list_verify" and (
            op != "amiga_list" or args.get("path") != "RAM:" or args.get("recursive") is not False
        ):
            return ShellRouteDecision(False, step, op, "C2 requires list RAM: non-recursive")
        if step == "C1_cleanup_load" and op not in {"amiga_delete", "amiga_list"}:
            return ShellRouteDecision(False, step, op, "C1 allows delete/list only")
    else:
        return ShellRouteDecision(False, step, op, "step not handled")

    return ShellRouteDecision(True, step, op, "admitted Shell-route step")


def assert_sequence_plan(steps: Sequence[tuple[str, str, Mapping[str, Any]]]) -> None:
    """Refuse any plan that skips order, duplicates invoke Return, or injects EXEC."""
    expected = list(SHELL_ROUTE_STEPS)
    seen_return = 0
    idx = 0
    for step, op, args in steps:
        if op in FORBIDDEN_OPS:
            raise PermissionError(f"forbidden op in plan: {op}")
        decision = assess_shell_route_op(step, op, args)
        if not decision.admitted:
            raise PermissionError(decision.reason)
        if step == "I3_key_return_once":
            seen_return += 1
        # Allow U1 / C1 to use optional extra verify ops without advancing idx twice
        if step in expected[idx : idx + 1] or (
            step.startswith("U1") and expected[idx].startswith("U1")
        ):
            if step == expected[idx]:
                idx += 1
        elif step in expected:
            want = expected[idx] if idx < len(expected) else "<end>"
            if step != want and not (step.startswith("U1") or step.startswith("C1")):
                raise PermissionError(f"sequence drift at {step}, expected {want}")
    if seen_return != 1:
        raise PermissionError(f"Return must occur exactly once, got {seen_return}")
