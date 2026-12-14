"""Sealed Shell-route admission for the locked AmigaDOS Echo behavioural oracle.

Confined route: Workbench menu → NewShell → cwd ``RAM:`` → absolute
``C:Execute`` of a staging script that runs ``C:Echo ATEST_ORACLE_OK`` with
redirected stdout and IF WARN rc capture. Classic ``amiga_exec`` refused.
Does **not** claim general EXEC / ``resource_safe_ready``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from atestframework.amiga_dos_oracle import (
    DISPOSABLE_ECHO_ROUTE_COMMAND,
    ORACLE_COMMAND_ABSOLUTE,
    require_admitted_disposable_lifecycle_command,
    require_admitted_oracle_command,
    require_admitted_qualification_shell_command,
)

STAGING_DIR = "RAM:atest-apollo-behav"
SCRIPT_NAME = "run"
STDOUT_NAME = "stdout"
RC_NAME = "rc"
SCRIPT_PATH = f"{STAGING_DIR}/{SCRIPT_NAME}"
STDOUT_PATH = f"{STAGING_DIR}/{STDOUT_NAME}"
RC_PATH = f"{STAGING_DIR}/{RC_NAME}"

# Shell cwd must stay here — never CurrentDir into STAGING_DIR.
SHELL_CWD = "RAM:"

# Absolute execute of the staging script (Shell cwd remains RAM:).
INVOKE_EXECUTE = f"C:Execute {SCRIPT_PATH}"

# AmigaDOS script: absolute C:Echo; capture stdout; record WARN-class as rc.
# Shell CurrentDir is never the staging drawer.
ORACLE_SCRIPT = (
    f"{ORACLE_COMMAND_ABSOLUTE} >{STDOUT_PATH}\n"
    "IF WARN\n"
    f"Echo >{RC_PATH} 10\n"
    "ELSE\n"
    f"Echo >{RC_PATH} 0\n"
    "ENDIF\n"
)


def build_resident_echo_numeric_script() -> str:
    """Exact in-script capture for the common disposable resident Echo workload.

    The shared ``IF WARN`` script is unchanged and is not used here. The
    return-code line records ``$RC`` of the preceding Echo, not the status of
    ``C:Execute``.
    """
    return (
        f"{DISPOSABLE_ECHO_ROUTE_COMMAND} >{STDOUT_PATH}\n"
        f"Echo >{RC_PATH} $RC\n"
    )


def build_confined_shell_script(
    command: str, *, allow_disposable_utilities: bool = False
) -> str:
    """Build the confined RAM-staged Execute script for an allowlisted command."""
    if allow_disposable_utilities:
        require_admitted_disposable_lifecycle_command(command)
    else:
        require_admitted_oracle_command(command)
    return build_if_warn_capture_script(command)


def build_if_warn_capture_script(command: str) -> str:
    """Record IF WARN as 10 or 0. This is not a numeric ``$RC`` capture."""
    if not command.strip() or "\n" in command:
        raise ValueError("confined command must be a single line")
    return (
        f"{command} >{STDOUT_PATH}\n"
        "IF WARN\n"
        f"Echo >{RC_PATH} 10\n"
        "ELSE\n"
        f"Echo >{RC_PATH} 0\n"
        "ENDIF\n"
    )

def build_qualification_shell_script(command: str) -> str:
    """Script for an admitted qualification command that may fail.

    ``FailAt 21`` keeps a failing command (for example an unknown command)
    from aborting the script before the return code is recorded.
    """
    require_admitted_qualification_shell_command(command)
    return (
        "FailAt 21\n"
        f"{command} >{STDOUT_PATH}\n"
        "IF WARN\n"
        f"Echo >{RC_PATH} 10\n"
        "ELSE\n"
        f"Echo >{RC_PATH} 0\n"
        "ENDIF\n"
    )


ECHO_SHELL_ROUTE_STEPS = (
    "P0_list_ram",
    "S1_mkdir_staging",
    "S2_put_script",
    "U0_open_or_verify_shell",
    "I0_cd_ram",
    "I1_type_execute_no_return",
    "I2_verify_execute_on_screen",
    "I3_key_return_once",
    "O1_wait_results",
    "O2_read_stdout",
    "O3_read_rc",
    "R1_endshell",
    "C1_delete_staging",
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
        "amiga_get_bytes",
        "amiga_menus",
        "amiga_menu_select",
        "amiga_click",
        "amiga_button",
        "amiga_mouse_move",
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

RESULT_MAX_BYTES = 32


@dataclass(frozen=True)
class EchoShellRouteDecision:
    admitted: bool
    step: str
    operation: str
    reason: str


def assess_echo_shell_route_op(
    step: str,
    operation: str,
    arguments: Mapping[str, Any] | None = None,
) -> EchoShellRouteDecision:
    args = dict(arguments or {})
    op = (operation or "").strip()
    if op in FORBIDDEN_OPS:
        return EchoShellRouteDecision(
            False, step, op, "classic EXEC / forbidden op refused on Echo Shell route"
        )
    if op not in ALLOWED_OPS:
        return EchoShellRouteDecision(
            False, step, op, "operation outside Echo Shell-route allowlist"
        )
    if step not in ECHO_SHELL_ROUTE_STEPS:
        return EchoShellRouteDecision(False, step, op, "unknown Echo Shell-route step")

    if step == "P0_list_ram":
        if op != "amiga_list" or args.get("path") != "RAM:" or args.get("recursive") is not False:
            return EchoShellRouteDecision(
                False, step, op, "P0 requires amiga_list path=RAM: recursive=False"
            )
    elif step == "S1_mkdir_staging":
        if op != "amiga_mkdir" or args.get("path") != STAGING_DIR:
            return EchoShellRouteDecision(
                False, step, op, "S1 requires mkdir RAM:atest-apollo-behav"
            )
    elif step == "S2_put_script":
        put_ok = op == "amiga_put" and args.get("amiga_path") == SCRIPT_PATH
        read_ok = op == "amiga_get_bytes" and args.get("path") == SCRIPT_PATH
        if not put_ok and not read_ok:
            return EchoShellRouteDecision(
                False,
                step,
                op,
                "S2 requires put to the script path or get_bytes read-back of that path",
            )
    elif step == "U0_open_or_verify_shell":
        if op not in {
            "amiga_ui_tree",
            "amiga_screen_text",
            "amiga_menus",
            "amiga_menu_select",
            "amiga_click",
            "amiga_button",
            "amiga_mouse_move",
            "amiga_type",
            "amiga_key",
        }:
            return EchoShellRouteDecision(
                False, step, op, "U0 Shell open/verify ops only"
            )
    elif step == "I0_cd_ram":
        if op != "amiga_type" or args.get("text") != f"cd {SHELL_CWD}":
            return EchoShellRouteDecision(
                False, step, op, "I0 requires exact cd RAM: without Return in text"
            )
    elif step == "I1_type_execute_no_return":
        if op != "amiga_type" or args.get("text") != INVOKE_EXECUTE:
            return EchoShellRouteDecision(
                False, step, op, "I1 requires exact C:Execute script invoke"
            )
        if "\n" in str(args.get("text", "")):
            return EchoShellRouteDecision(False, step, op, "I1 must not include Return")
    elif step == "I2_verify_execute_on_screen":
        if op != "amiga_screen_text":
            return EchoShellRouteDecision(False, step, op, "I2 requires screen_text")
    elif step == "I3_key_return_once":
        if op != "amiga_key" or str(args.get("combo", "")).lower() not in {
            "return",
            "enter",
        }:
            return EchoShellRouteDecision(
                False, step, op, "I3 requires amiga_key return once"
            )
    elif step == "O1_wait_results":
        if op not in {"amiga_list", "amiga_read_text"}:
            return EchoShellRouteDecision(
                False, step, op, "O1 poll list/read of staging only"
            )
    elif step == "O2_read_stdout":
        text_ok = op == "amiga_read_text" and args.get("path") == STDOUT_PATH
        bytes_ok = op == "amiga_get_bytes" and args.get("path") == STDOUT_PATH
        if not text_ok and not bytes_ok:
            return EchoShellRouteDecision(
                False,
                step,
                op,
                "O2 requires read_text or get_bytes of the stdout path",
            )
    elif step == "O3_read_rc":
        text_ok = op == "amiga_read_text" and args.get("path") == RC_PATH
        bytes_ok = op == "amiga_get_bytes" and args.get("path") == RC_PATH
        if not text_ok and not bytes_ok:
            return EchoShellRouteDecision(
                False,
                step,
                op,
                "O3 requires read_text or get_bytes of the rc path",
            )
    elif step == "R1_endshell":
        if op not in {"amiga_type", "amiga_key", "amiga_ui_tree", "amiga_screen_text"}:
            return EchoShellRouteDecision(
                False, step, op, "R1 EndShell / verify release only"
            )
    elif step == "C1_delete_staging":
        if op not in {"amiga_delete", "amiga_list"}:
            return EchoShellRouteDecision(
                False, step, op, "C1 allows delete/list of owned staging only"
            )
    elif step == "C2_list_verify":
        if (
            op != "amiga_list"
            or args.get("path") != "RAM:"
            or args.get("recursive") is not False
        ):
            return EchoShellRouteDecision(
                False, step, op, "C2 requires list RAM: non-recursive"
            )
    else:
        return EchoShellRouteDecision(False, step, op, "step not handled")

    return EchoShellRouteDecision(True, step, op, "admitted Echo Shell-route step")


def assert_echo_sequence_plan(
    steps: Sequence[tuple[str, str, Mapping[str, Any]]],
) -> None:
    expected = list(ECHO_SHELL_ROUTE_STEPS)
    seen_return = 0
    idx = 0
    for step, op, args in steps:
        if op in FORBIDDEN_OPS:
            raise PermissionError(f"forbidden op in plan: {op}")
        decision = assess_echo_shell_route_op(step, op, args)
        if not decision.admitted:
            raise PermissionError(decision.reason)
        if step == "I3_key_return_once":
            seen_return += 1
        if idx < len(expected) and step == expected[idx]:
            idx += 1
    if seen_return != 1:
        raise PermissionError(f"Return must occur exactly once, got {seen_return}")
    if idx < len(expected):
        # Allow trailing optional verify repeats only for U0/R1/C1 style — require
        # that mandatory prefix reached cleanup verify.
        if "C2_list_verify" not in {s for s, _, _ in steps}:
            raise PermissionError("plan must include C2_list_verify")
