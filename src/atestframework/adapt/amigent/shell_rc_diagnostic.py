"""Native Shell ``$RC`` capture diagnostic on the disposable Shell route.

The diagnostic question is whether a Commodore AmigaOS 3.1 Shell expands
``$RC`` to the preceding command's numeric return code. Nested ``Quit``
propagation into the parent script's ``$RC`` is the hypothesis under test,
not an established fact.

Outer and nested script invocation is absolute ``C:Execute``. The clean
Commodore AmigaOS 3.1 image contains ``C:Execute``; Startup-Sequence removes
resident ``Execute`` before Workbench. Resident ``Echo`` is used because that
image has no disk ``C:Echo``. This module does not install substitute
commands and does not alter a source image.

The AmiGent channel is admitted only for this objective on
``amigaos31-a4000-shell-rc-diag-1``, under an active grant and a managed
session. A controlled transport runs the same route through the existing
channel-helper binder. A numeric observation, cleanup, and a reclamation
classification stay separate, and none of them is application acceptance.
"""

from __future__ import annotations

import hashlib
import os
import time
from typing import Any, Callable, Mapping

from atestframework.adapt.amigent.echo_shell_route_runner import _find_shell
from atestframework.adapt.amigent.shell_command_delivery import (
    ShellCommandDeliveryError,
    confirm_shell_terminated,
    deliver_shell_command,
    interactive_shell_active_commands,
    is_command_line_empty,
)
from atestframework.admit.disposable_registry import (
    ObjectiveAuthorisationGrant,
    TargetAdmissionError,
)
from atestframework.lifecycle.application_lifecycle import (
    ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
)

OBJECTIVE_ID = "NATIVE_SHELL_RETURN_CODE_CAPTURE_DIAGNOSTIC"
PREPARATION_AUTHORITY = "NATIVE_SHELL_RETURN_CODE_CAPTURE_DIAGNOSTIC_PREPARATION"
DIAGNOSTIC_OP = "diagnose_shell_return_code"
DIAGNOSTIC_CAPABILITY = "diag.shell_return_code"
SEQUENCE_ID = "native_shell_rc_three_cases"

PROPOSED_TARGET_ID = "amigaos31-a4000-shell-rc-diag-1"
TAINTED_ECHO_TARGET_ID = "amigaos31-a4000-echo-1"

STAGING_DIR = "RAM:atest-shell-rc"
STAGING_NAME = "atest-shell-rc"
# Historical AmigaOS 3.1 initialisation signature. Recorded so accounting can
# show it was not subtracted. It is not a diagnostic adjustment.
HISTORICAL_INITIALISATION_SIGNATURE_BYTES = 1360

# The channel opens only for this objective on the proposed machine, and only
# inside a managed session whose grant is active. A controlled transport does
# not use the switch. ADR-0011's operation maximum bounds the diagnostic.
SHELL_RC_DIAGNOSTIC_CONTACT_ENABLED = True
SHELL_RC_DIAGNOSTIC_LIVE_CHANNEL_ENABLED = SHELL_RC_DIAGNOSTIC_CONTACT_ENABLED
OPERATION_TIMEOUT_SECONDS = 60.0

CASE_IDS = ("0", "7", "20")
EXPECTED_RC = {"0": 0, "7": 7, "20": 20}
EXPECTED_STDOUT = {"0": "ATEST_SHELL_RC_0", "7": None, "20": None}
CLASSIFIED_MECHANISMS = frozenset({"warn_class", "if_warn", "unavailable", "classified"})
SEVERITY_TOKENS = frozenset({"OK", "WARN", "ERROR", "FAIL"})
SHELL_OPEN_COMMANDS = frozenset({"NewShell", "C:NewShell"})
NUMERIC_OBSERVED_TOKEN = "SHELL_RC_NUMERIC_OBSERVED"
NUMERIC_REJECTED_TOKEN = "SHELL_RC_NUMERIC_REJECTED"

_CAPTURE_RC = {
    "0": f"{STAGING_DIR}/case0.rc",
    "7": f"{STAGING_DIR}/case7.rc",
    "20": f"{STAGING_DIR}/case20.rc",
}
_CAPTURE_STDOUT = {"0": f"{STAGING_DIR}/case0.stdout"}

BOUND_SCRIPTS: dict[str, str] = {
    f"{STAGING_DIR}/case0.script": (
        f"Echo ATEST_SHELL_RC_0 >{STAGING_DIR}/case0.stdout\n"
        f"Echo >{STAGING_DIR}/case0.rc $RC\n"
    ),
    f"{STAGING_DIR}/quit7.script": "Quit 7\n",
    f"{STAGING_DIR}/case7.script": (
        "FailAt 21\n"
        f"C:Execute {STAGING_DIR}/quit7.script\n"
        f"Echo >{STAGING_DIR}/case7.rc $RC\n"
    ),
    f"{STAGING_DIR}/quit20.script": "Quit 20\n",
    f"{STAGING_DIR}/case20.script": (
        "FailAt 21\n"
        f"C:Execute {STAGING_DIR}/quit20.script\n"
        f"Echo >{STAGING_DIR}/case20.rc $RC\n"
    ),
}

ADMITTED_COMMANDS = (
    f"C:Execute {STAGING_DIR}/case0.script",
    f"C:Execute {STAGING_DIR}/case7.script",
    f"C:Execute {STAGING_DIR}/case20.script",
)

_CASE_COMMAND = {
    "0": ADMITTED_COMMANDS[0],
    "7": ADMITTED_COMMANDS[1],
    "20": ADMITTED_COMMANDS[2],
}

ADMITTED_CAPABILITIES = (
    DIAGNOSTIC_CAPABILITY,
    "sim.baseline",
    "sim.cleanup",
    "sim.filesystem",
)

CAPTURE_PATHS = (
    f"{STAGING_DIR}/case0.stdout",
    f"{STAGING_DIR}/case0.rc",
    f"{STAGING_DIR}/case7.rc",
    f"{STAGING_DIR}/case20.rc",
)


class ShellRcRouteHalt(RuntimeError):
    """The diagnostic route stopped before a later case or before contact work."""

    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}")


def proposed_shell_rc_grant() -> ObjectiveAuthorisationGrant:
    """Inactive preparation grant. It is not executable admission."""
    return _shell_rc_grant(active=False)


def shell_rc_executable_grant() -> ObjectiveAuthorisationGrant:
    """Active grant shape. The provisioner issues it only for the proposed machine."""
    return _shell_rc_grant(active=True)


def _shell_rc_grant(*, active: bool) -> ObjectiveAuthorisationGrant:
    return ObjectiveAuthorisationGrant(
        objective_id=OBJECTIVE_ID,
        authorised_under=PREPARATION_AUTHORITY,
        permitted_capabilities=ADMITTED_CAPABILITIES,
        allowed_commands=ADMITTED_COMMANDS,
        permitted_prepare_ops=("mkdir",),
        permitted_cleanup_ops=("rmdir",),
        permitted_execute_ops=(DIAGNOSTIC_OP,),
        max_reclaim_tolerance_bytes=ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
        active=active,
    )


def require_shell_rc_grant(grant: ObjectiveAuthorisationGrant) -> None:
    """Admit only the active three-command grant. An inactive grant is refused."""
    if not isinstance(grant, ObjectiveAuthorisationGrant):
        raise TargetAdmissionError(
            "shell return-code diagnostic requires an ObjectiveAuthorisationGrant"
        )
    if grant.objective_id != OBJECTIVE_ID:
        raise TargetAdmissionError(
            "shell return-code diagnostic is not permitted under objective "
            f"{grant.objective_id!r}"
        )
    if grant.authorised_under != PREPARATION_AUTHORITY:
        raise TargetAdmissionError(
            "shell return-code diagnostic grant is not the preparation authority"
        )
    if grant.active is not True:
        raise TargetAdmissionError(
            "inactive preparation grant is not executable admission"
        )
    if grant.max_reclaim_tolerance_bytes != ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES:
        raise TargetAdmissionError(
            "shell return-code diagnostic refuses reclaim tolerance "
            f"{grant.max_reclaim_tolerance_bytes}; the limit is "
            f"{ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES}"
        )
    if tuple(grant.permitted_execute_ops) != (DIAGNOSTIC_OP,):
        raise TargetAdmissionError(
            "shell return-code diagnostic admits only diagnose_shell_return_code"
        )
    if tuple(grant.allowed_commands) != ADMITTED_COMMANDS:
        raise TargetAdmissionError(
            "shell return-code diagnostic commands are not the three admitted "
            "C:Execute lines"
        )
    if tuple(grant.permitted_capabilities) != ADMITTED_CAPABILITIES:
        raise TargetAdmissionError(
            "shell return-code diagnostic capabilities are not the admitted set"
        )
    if tuple(grant.permitted_prepare_ops) != ("mkdir",):
        raise TargetAdmissionError(
            "shell return-code diagnostic prepare operations are not admitted"
        )
    if tuple(grant.permitted_cleanup_ops) != ("rmdir",):
        raise TargetAdmissionError(
            "shell return-code diagnostic cleanup operations are not admitted"
        )
    if grant.qualification_commands or grant.admitted_qualification_plan:
        raise TargetAdmissionError(
            "shell return-code diagnostic does not admit a qualification plan"
        )


def require_shell_rc_binding(
    *,
    machine_id: str,
    session_id: str,
    managed_session: bool,
    binding_genuine: bool,
) -> None:
    """One proposed target, one managed session, no historical Echo target."""
    if machine_id == TAINTED_ECHO_TARGET_ID:
        raise TargetAdmissionError(
            f"{TAINTED_ECHO_TARGET_ID} remains TAINTED and cannot be reused"
        )
    if machine_id != PROPOSED_TARGET_ID:
        raise TargetAdmissionError(
            "shell return-code diagnostic admits only "
            f"{PROPOSED_TARGET_ID!r}"
        )
    if not isinstance(session_id, str) or not session_id.strip():
        raise TargetAdmissionError(
            "shell return-code diagnostic requires one managed session id"
        )
    if managed_session is not True:
        raise TargetAdmissionError(
            "shell return-code diagnostic requires a managed session"
        )
    if binding_genuine is not True:
        raise TargetAdmissionError(
            "shell return-code diagnostic requires a genuine registered-target binding"
        )


def parse_shell_rc_capture(
    text: str | None,
    *,
    expected: int,
    mechanism: str = "shell_rc_file",
) -> dict[str, Any]:
    """Interpret one capture file. A well-formed integer is never remapped.

    ``7`` stays ``7``. An unexpected integer is reported as that integer.
    This function does not infer why the integer differs from ``expected``.
    """
    if mechanism in CLASSIFIED_MECHANISMS:
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": (
                f"classified {mechanism} capture is not a numeric command return code"
            ),
        }
    if mechanism != "shell_rc_file":
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": f"capture mechanism {mechanism!r} is not a Shell $RC file",
        }
    if text is None:
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": "capture file missing",
        }
    if not isinstance(text, str):
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": "malformed rc capture",
        }
    if "$" in text:
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": "literal $RC was not expanded",
        }
    body = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not body:
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": "empty rc capture",
        }
    lines = body.split("\n")
    if len(lines) != 1:
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": "malformed rc capture",
        }
    line = lines[0]
    if line in SEVERITY_TOKENS:
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": "classified severity token is not a numeric return code",
        }
    if not line.isdigit() or line != str(int(line)):
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": "malformed rc capture",
        }
    value = int(line)
    if value != expected:
        return {
            "status": "rejected",
            "value": value,
            "expected": expected,
            "reason": (
                f"unexpected numeric return code {value}; expected {expected}; "
                "cause not inferred"
            ),
        }
    return {
        "status": "observed",
        "value": value,
        "expected": expected,
        "reason": "numeric return code matched the admitted case",
    }


def account_cold_baseline(
    *,
    cold_stage3_free_bytes: int,
    execute_free_bytes: int,
    cleanup_free_bytes: int,
) -> dict[str, Any]:
    """Raw cleanup-minus-cold delta. The 1360-byte signature is not applied."""
    cold = _require_free_bytes(cold_stage3_free_bytes, "cold_stage3_free_bytes")
    execute = _require_free_bytes(execute_free_bytes, "execute_free_bytes")
    cleanup = _require_free_bytes(cleanup_free_bytes, "cleanup_free_bytes")
    delta = cleanup - cold
    tolerance = ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES
    if abs(delta) > tolerance:
        classification = "RECLAMATION_REJECTED"
        reason = f"reclaim delta {delta} exceeds {tolerance}"
    else:
        classification = "WITHIN_TOLERANCE"
        reason = f"cold Stage 3 to cleanup delta within {tolerance}"
    return {
        "cold_stage3_free_bytes": cold,
        "execute_free_bytes": execute,
        "cleanup_free_bytes": cleanup,
        "execute_delta_bytes": execute - cold,
        "delta_bytes": delta,
        "tolerance_bytes": tolerance,
        "initialisation_signature_bytes_subtracted": 0,
        "historical_initialisation_signature_bytes": (
            HISTORICAL_INITIALISATION_SIGNATURE_BYTES
        ),
        "classification": classification,
        "reason": reason,
    }


def _require_free_bytes(value: Any, field: str) -> int:
    if type(value) is not int:  # noqa: E721 — bool is not a byte count
        raise TargetAdmissionError(f"{field} must be an int byte count")
    if value < 0:
        raise TargetAdmissionError(f"{field} must be non-negative")
    return value


def _stdout_observation(case_id: str, text: str | None) -> dict[str, Any]:
    expected = EXPECTED_STDOUT[case_id]
    if expected is None:
        return {"status": "not_required", "value": None, "expected": None, "reason": ""}
    if text is None:
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": "stdout capture file missing",
        }
    body = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if body == expected:
        return {
            "status": "observed",
            "value": body,
            "expected": expected,
            "reason": "stdout matched the admitted Echo text",
        }
    return {
        "status": "rejected",
        "value": body,
        "expected": expected,
        "reason": (
            f"unexpected stdout {body!r}; expected {expected!r}; cause not inferred"
        ),
    }


def strict_directory_names(entries: Any) -> list[str]:
    """Return leaf names from a successful directory listing.

    A non-list, a non-object entry, or an entry without a name is a malformed
    observation. Callers must not treat that as an empty directory.
    """
    if not isinstance(entries, list):
        raise ShellRcRouteHalt("LIST", "directory listing was not a list")
    names: list[str] = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ShellRcRouteHalt("LIST", "directory entry was not an object")
        raw = entry.get("name")
        if not isinstance(raw, str) or not raw.strip():
            raise ShellRcRouteHalt("LIST", "directory entry has no name")
        name = raw.strip().strip("/")
        if ":" in name:
            name = name.split(":")[-1]
        name = name.split("/")[-1].lower()
        if not name:
            raise ShellRcRouteHalt("LIST", "directory entry name was empty")
        names.append(name)
    return names


def _entry_names(entries: Any) -> set[str]:
    return set(strict_directory_names(entries))


def _enumerate_directory(list_dir: Callable[[str], Any], path: str) -> dict[str, Any]:
    """List one directory without turning a failed or malformed list into absence."""
    try:
        listed = list_dir(path)
    except Exception as exc:  # noqa: BLE001 — the failure is the observation
        return {"status": "failed", "names": None, "error": str(exc), "path": path}
    try:
        names = strict_directory_names(listed)
    except ShellRcRouteHalt as exc:
        return {"status": "malformed", "names": None, "error": str(exc), "path": path}
    if path == "RAM:":
        status = "present" if STAGING_NAME in names else "confirmed_absent"
    else:
        status = "listed"
    return {"status": status, "names": names, "error": None, "path": path}


def _read_capture_bytes(get_bytes: Callable[[str], Any], path: str) -> bytes | None:
    try:
        data = get_bytes(path)
    except Exception:  # noqa: BLE001 — a missing capture is a diagnostic rejection
        return None
    if not isinstance(data, (bytes, bytearray)):
        raise ShellRcRouteHalt(
            "CAPTURE",
            f"{path} retrieval did not return bytes",
        )
    return bytes(data)


def _capture_record(data: bytes | None) -> dict[str, Any]:
    if data is None:
        return {"present": False, "byte_count": 0, "sha256": None, "hex": None}
    return {
        "present": True,
        "byte_count": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "hex": data.hex(),
    }


def _decode_capture(data: bytes | None) -> str | None:
    if data is None:
        return None
    return data.decode("latin-1")


def _shell_windows(tree: Any) -> list[dict[str, Any]]:
    """Interactive Shell, CLI or ATEST windows. Workbench is not one of them."""
    if not isinstance(tree, list):
        return []
    found: list[dict[str, Any]] = []
    for window in tree:
        if not isinstance(window, dict) or window.get("kind") != "window":
            continue
        title = str(window.get("title", "")).lower()
        if any(hint in title for hint in ("shell", "cli", "atest")):
            found.append(window)
    return found


def run_shell_rc_shell_route(
    *,
    list_dir: Callable[[str], Any],
    mkdir: Callable[[str], Any],
    put_bytes: Callable[[bytes, str], Any],
    get_bytes: Callable[[str], Any],
    delete: Callable[[str], Any],
    ui_tree: Callable[[], Any],
    screen_text: Callable[[], str],
    type_text: Callable[[str], Any],
    key: Callable[[str], Any],
    menu_select: Callable[[str], Any] | None,
    click: Callable[..., Any] | None,
    tasks: Callable[[], list[str]] | None,
    observe_screen_health: Callable[[Callable[[], str]], tuple[dict[str, Any], dict[str, Any]]],
    poll_seconds: float = 5.0,
    settle_after_return: float = 0.5,
    observation_kind: str = "simulated_controlled_transport",
    operation_timeout_seconds: float = OPERATION_TIMEOUT_SECONDS,
    on_case: Callable[[dict[str, Any], dict[str, Any]], str | None] | None = None,
) -> dict[str, Any]:
    """Stage the bound scripts and run each admitted ``C:Execute`` once.

    Capture bytes are whatever ``get_bytes`` returns. Each completed case is
    handed to ``on_case`` before the next command. An invalid or unexpected
    case stops the sequence. The session-created Shell is ended only after
    that command has completed and the prompt is quiescent. Owned paths are
    deleted only after that termination is verified. ``Quit`` propagation is
    not given a cause here.
    """
    if os.environ.get("AMIGENT_TESTING") != "1":
        raise ShellRcRouteHalt("ENV", "AMIGENT_TESTING=1 required")

    steps: list[str] = []
    commands_typed: list[str] = []
    created_established = False
    shell_created = False
    command_delivery_certain = True
    owned_files: list[str] = []
    captures: dict[str, dict[str, Any]] = {}
    cases: list[dict[str, Any]] = []
    case_artefact_ids: list[str] = []
    acquisition_uncertain: list[dict[str, str]] = []
    numeric = "INCOMPLETE"
    stopped_before: str | None = None
    sequence_fault: str | None = None
    evidence_failure: str | None = None
    enumeration: dict[str, Any] = {
        "status": "not_attempted",
        "names": None,
        "error": None,
        "path": "RAM:",
    }
    shell_termination: dict[str, Any] = {
        "ok": False,
        "attempted": False,
        "reason": "not_attempted",
        "issues": [],
    }
    health: dict[str, Any] = {"observed": False, "healthy": False, "quality": "not_taken"}
    operation_deadline = time.monotonic() + max(float(operation_timeout_seconds), 0.0)
    finalized = False

    def _task_rows() -> list[str]:
        if tasks is None:
            return []
        rows = tasks()
        if not isinstance(rows, list):
            raise ShellRcRouteHalt("LIST", "task listing was not a list")
        return [str(row) for row in rows]

    def _quiescent() -> bool:
        if len(_shell_windows(ui_tree())) != 1:
            return False
        if not is_command_line_empty(screen_text()):
            return False
        return not interactive_shell_active_commands(_task_rows())

    def _terminate_owned_shell() -> dict[str, Any]:
        """End the Shell this session opened, after the prompt is idle.

        Reuses ``deliver_shell_command`` and ``confirm_shell_terminated``.
        A busy or ambiguous Shell is left in place.
        """
        settle_deadline = min(time.monotonic() + 5.0, operation_deadline)
        while True:
            if _quiescent():
                break
            if len(_shell_windows(ui_tree())) == 0:
                break
            if time.monotonic() >= settle_deadline:
                return {
                    "ok": False,
                    "attempted": False,
                    "reason": "shell command line was not quiescent",
                    "issues": ["not_quiescent"],
                }
            time.sleep(0.05)
        for _attempt in (1, 2):
            windows = _shell_windows(ui_tree())
            if len(windows) == 0:
                term = confirm_shell_terminated(
                    ui_tree=ui_tree,
                    find_shell=_find_shell,
                    tasks=_task_rows,
                )
                if term.get("shell_task_present"):
                    return {
                        "ok": False,
                        "attempted": True,
                        "reason": "Shell window absent but a Shell task remains",
                        "issues": list(term.get("issues") or []),
                        "confirm": term,
                    }
                return {
                    "ok": True,
                    "attempted": True,
                    "reason": "shell window and task are absent",
                    "issues": [],
                    "confirm": term,
                }
            if len(windows) != 1:
                return {
                    "ok": False,
                    "attempted": False,
                    "reason": "Shell identity was ambiguous",
                    "issues": ["ambiguous_shell"],
                }
            try:
                deliver_shell_command(
                    command="EndShell",
                    type_text=type_text,
                    key=key,
                    screen_text=screen_text,
                    shell=windows[0],
                    click=click,
                    tasks=tasks,
                    settle_after_return=settle_after_return,
                    allow_window_close=True,
                )
            except ShellCommandDeliveryError as exc:
                return {
                    "ok": False,
                    "attempted": True,
                    "reason": f"EndShell delivery failed: {exc}",
                    "issues": ["endshell_delivery_failed"],
                }
            commands_typed.append("EndShell")
            steps.append("endshell")
        term = confirm_shell_terminated(
            ui_tree=ui_tree,
            find_shell=_find_shell,
            tasks=_task_rows,
        )
        if term.get("ok"):
            return {
                "ok": True,
                "attempted": True,
                "reason": "shell window and task are absent",
                "issues": [],
                "confirm": term,
            }
        return {
            "ok": False,
            "attempted": True,
            "reason": "Shell termination was not verified",
            "issues": list(term.get("issues") or []),
            "confirm": term,
        }

    def _finalize() -> None:
        nonlocal enumeration, shell_termination, finalized
        if finalized:
            return
        finalized = True
        if not created_established and not shell_created and not acquisition_uncertain:
            return
        delete_staging = (
            created_established
            and command_delivery_certain
            and not acquisition_uncertain
        )
        if shell_created and command_delivery_certain:
            shell_termination = _terminate_owned_shell()
            if shell_termination.get("ok") is True:
                steps.append("shell_terminated")
            else:
                steps.append("shell_termination_failed")
                delete_staging = False
        elif shell_created:
            shell_termination = {
                "ok": False,
                "attempted": False,
                "reason": "command delivery or execution was uncertain",
                "issues": ["uncertain_delivery"],
            }
            steps.append("shell_left_after_uncertain_command")
            delete_staging = False
        if not delete_staging:
            if created_established or acquisition_uncertain:
                enumeration = {
                    "status": "not_attempted",
                    "names": None,
                    "error": "staging retained; safe cleanup was not established",
                    "path": "RAM:",
                }
                steps.append("cleanup_retained")
            return
        delete_errors: list[str] = []
        for path in reversed(owned_files):
            try:
                delete(path)
            except Exception as exc:  # noqa: BLE001 — the failure stays visible
                delete_errors.append(f"{path}: {exc}")
                break
        if not delete_errors:
            try:
                delete(STAGING_DIR)
            except Exception as exc:  # noqa: BLE001
                delete_errors.append(f"{STAGING_DIR}: {exc}")
        enumeration = _enumerate_directory(list_dir, "RAM:")
        if delete_errors:
            enumeration = dict(enumeration)
            enumeration["delete_errors"] = delete_errors
            if enumeration.get("status") == "confirmed_absent":
                enumeration["status"] = "delete_failed"
        if enumeration.get("status") == "confirmed_absent":
            steps.append("cleanup_owned")
        else:
            steps.append("cleanup_enumeration_failed")

    try:
        steps.append("list_c")
        c_names = _entry_names(list_dir("C:"))
        if "execute" not in c_names:
            raise ShellRcRouteHalt(
                "PREREQUISITE",
                "C:Execute is absent on the source image; resident Execute is not substituted",
            )
        if "echo" in c_names:
            raise ShellRcRouteHalt(
                "PREREQUISITE",
                "disk C:Echo is present; the diagnostic uses resident Echo only",
            )
        shell_open = "C:NewShell" if "newshell" in c_names else "NewShell"
        if shell_open not in SHELL_OPEN_COMMANDS:
            raise ShellRcRouteHalt("PREREQUISITE", f"shell open {shell_open!r} is not admitted")
        if _shell_windows(ui_tree()):
            raise ShellRcRouteHalt(
                "PREEXISTING_SHELL",
                "a Shell window is already present; refusing to acquire it",
            )

        steps.append("list_ram_before")
        ram_before = _enumerate_directory(list_dir, "RAM:")
        if ram_before["status"] in {"failed", "malformed"}:
            raise ShellRcRouteHalt(
                "LIST",
                f"RAM: could not be listed before staging: {ram_before['error']}",
            )
        if STAGING_NAME in set(ram_before["names"] or []):
            raise ShellRcRouteHalt(
                "COLLISION",
                f"pre-existing {STAGING_DIR}; refusing to acquire it",
            )

        steps.append("mkdir_staging")
        try:
            mkdir(STAGING_DIR)
        except Exception as exc:  # noqa: BLE001 — creation outcome stays unestablished
            acquisition_uncertain.append(
                {"path": STAGING_DIR, "error": f"mkdir result was not established: {exc}"}
            )
            sequence_fault = f"ACQUISITION: {exc}"
            raise ShellRcRouteHalt("ACQUISITION", sequence_fault) from exc
        created_listing = _enumerate_directory(list_dir, "RAM:")
        if (
            created_listing["status"] in {"failed", "malformed"}
            or STAGING_NAME not in set(created_listing["names"] or [])
        ):
            acquisition_uncertain.append(
                {
                    "path": STAGING_DIR,
                    "error": created_listing["error"]
                    or "mkdir returned without the staging directory in the listing",
                }
            )
            sequence_fault = "ACQUISITION: staging directory was not confirmed"
            raise ShellRcRouteHalt("ACQUISITION", sequence_fault)
        created_established = True
        steps.append("stage_scripts")
        for path, text in BOUND_SCRIPTS.items():
            payload = text.encode("iso-8859-1")
            try:
                put_bytes(payload, path)
            except Exception as exc:  # noqa: BLE001
                acquisition_uncertain.append(
                    {"path": path, "error": f"put_bytes result was not established: {exc}"}
                )
                sequence_fault = f"ACQUISITION: {path}"
                raise ShellRcRouteHalt("ACQUISITION", sequence_fault) from exc
            read_back = _read_capture_bytes(get_bytes, path)
            if read_back != payload:
                acquisition_uncertain.append(
                    {"path": path, "error": "staged bytes could not be confirmed"}
                )
                sequence_fault = f"STAGING: {path} result was not established"
                raise ShellRcRouteHalt("STAGING", sequence_fault)
            owned_files.append(path)
        steps.append("scripts_verified")

        present = _entry_names(list_dir(STAGING_DIR))
        for path in CAPTURE_PATHS:
            leaf = path.rsplit("/", 1)[-1].lower()
            if leaf in present:
                raise ShellRcRouteHalt(
                    "ACQUISITION",
                    f"{path} was present before the sequence",
                )
        steps.append("captures_absent_before")

        if menu_select is None:
            raise ShellRcRouteHalt(
                "UNCERTAIN-HALT",
                "no menu path available to open a session Shell",
            )
        steps.append("open_shell")
        menu_select("Workbench/Execute command...")
        for _ in range(8):
            key("backspace")
        type_text(shell_open)
        shown = screen_text()
        if shell_open not in shown:
            raise ShellRcRouteHalt(
                "UNCERTAIN-HALT",
                f"{shell_open} was not observed in the Execute requester",
            )
        key("return")
        open_deadline = min(time.monotonic() + 2.0, operation_deadline)
        while time.monotonic() < open_deadline:
            windows = _shell_windows(ui_tree())
            if len(windows) > 1:
                shell_created = True
                raise ShellRcRouteHalt(
                    "UNCERTAIN-HALT",
                    "more than one Shell window appeared",
                )
            if len(windows) == 1:
                shell_created = True
                if is_command_line_empty(screen_text()):
                    break
            time.sleep(0.05)
        windows = _shell_windows(ui_tree())
        if len(windows) != 1 or not is_command_line_empty(screen_text()):
            if windows:
                shell_created = True
            raise ShellRcRouteHalt(
                "UNCERTAIN-HALT",
                f"{shell_open} did not yield one quiescent session Shell",
            )
        shell_created = True
        steps.append("shell_ready")

        _deliver(
            "cd RAM:",
            type_text=type_text,
            key=key,
            screen_text=screen_text,
            ui_tree=ui_tree,
            click=click,
            tasks=tasks,
            settle_after_return=settle_after_return,
        )
        commands_typed.append("cd RAM:")
        steps.append("cd_ram")

        for case_id in CASE_IDS:
            if time.monotonic() >= operation_deadline:
                sequence_fault = "operation deadline reached before the next case"
                stopped_before = case_id
                steps.append("operation_deadline")
                break
            command = _CASE_COMMAND[case_id]
            needed = [_CAPTURE_RC[case_id]]
            stdout_path = _CAPTURE_STDOUT.get(case_id)
            if stdout_path is not None:
                needed.insert(0, stdout_path)
            leaves = _entry_names(list_dir(STAGING_DIR))
            if any(path.rsplit("/", 1)[-1].lower() in leaves for path in needed):
                raise ShellRcRouteHalt(
                    "ACQUISITION",
                    f"case {case_id} capture was present before its command",
                )
            _deliver(
                command,
                type_text=type_text,
                key=key,
                screen_text=screen_text,
                ui_tree=ui_tree,
                click=click,
                tasks=tasks,
                settle_after_return=settle_after_return,
            )
            commands_typed.append(command)
            steps.append(f"execute_case_{case_id}")
            found, poll_state = _poll_captures(
                list_dir,
                needed,
                poll_seconds=poll_seconds,
                operation_deadline=operation_deadline,
            )
            if poll_state == "timeout" and not _quiescent():
                command_delivery_certain = False
                sequence_fault = (
                    "capture wait expired while the Shell command was still active"
                )
                stopped_before = case_id
                steps.append(f"uncertain_case_{case_id}")
                break
            case_captures: dict[str, bytes | None] = {}
            for path in needed:
                data = _read_capture_bytes(get_bytes, path) if path in found else None
                if path in found and data is None:
                    acquisition_uncertain.append(
                        {"path": path, "error": "listed capture could not be read"}
                    )
                    sequence_fault = f"CAPTURE: {path} result was not established"
                    raise ShellRcRouteHalt("CAPTURE", sequence_fault)
                case_captures[path] = data
                captures[path] = _capture_record(data)
                if data is not None:
                    owned_files.append(path)
            rc_path = _CAPTURE_RC[case_id]
            rc_obs = parse_shell_rc_capture(
                _decode_capture(case_captures.get(rc_path)),
                expected=EXPECTED_RC[case_id],
            )
            stdout_obs = _stdout_observation(
                case_id,
                _decode_capture(case_captures.get(stdout_path)) if stdout_path else None,
            )
            case = {
                "case_id": case_id,
                "command": command,
                "capture_path": rc_path,
                "rc": rc_obs,
                "stdout": stdout_obs,
                "provenance": {
                    "observer": "shell_route.get_bytes",
                    "observation_kind": observation_kind,
                    "command": command,
                },
            }
            cases.append(case)
            steps.append(f"retrieved_case_{case_id}")
            if on_case is not None:
                try:
                    artefact_id = on_case(
                        case,
                        {path: captures[path] for path in needed if path in captures},
                    )
                except Exception as exc:  # noqa: BLE001 — keep the case already stored
                    evidence_failure = str(exc)
                    steps.append(f"evidence_failed_case_{case_id}")
                    later = CASE_IDS[CASE_IDS.index(case_id) + 1 :]
                    stopped_before = later[0] if later else None
                    break
                if artefact_id:
                    case_artefact_ids.append(str(artefact_id))
            rc_ok = rc_obs["status"] == "observed"
            stdout_ok = stdout_obs["status"] in {"observed", "not_required"}
            if not rc_ok or not stdout_ok:
                numeric = "REJECTED"
                later = CASE_IDS[CASE_IDS.index(case_id) + 1 :]
                stopped_before = later[0] if later else None
                steps.append(f"stopped_after_case_{case_id}")
                break
        else:
            if not sequence_fault and not evidence_failure:
                numeric = "OBSERVED"
                steps.append("numeric_observed")

        try:
            _health_raw, health = observe_screen_health(screen_text)
            steps.append("screen_health")
        except Exception as exc:  # noqa: BLE001 — health does not discard captures
            health = {
                "observed": False,
                "healthy": False,
                "quality": "not_taken",
                "error": str(exc),
            }
            steps.append("screen_health_failed")
    except ShellRcRouteHalt as exc:
        sequence_fault = sequence_fault or f"{exc.code}: {exc.detail}"
        uncertain_command = exc.code in {"DELIVERY", "LIST"} or (
            exc.code == "UNCERTAIN-HALT" and (bool(commands_typed) or shell_created)
        )
        if uncertain_command:
            command_delivery_certain = False
        if exc.code in {"CAPTURE", "STAGING", "ACQUISITION"} and not any(
            item["path"] == STAGING_DIR or item["path"] in BOUND_SCRIPTS for item in acquisition_uncertain
        ):
            acquisition_uncertain.append({"path": STAGING_DIR, "error": str(exc)})
        if (
            not cases
            and not created_established
            and not shell_created
            and not acquisition_uncertain
        ):
            raise
    except Exception as exc:
        sequence_fault = sequence_fault or str(exc)
        command_delivery_certain = False
        if not cases and not created_established and not shell_created:
            raise
    finally:
        _finalize()

    if numeric != "REJECTED":
        observed = [
            case
            for case in cases
            if case["rc"]["status"] == "observed"
            and case["stdout"]["status"] in {"observed", "not_required"}
        ]
        if len(observed) == len(CASE_IDS) and not sequence_fault:
            numeric = "OBSERVED"
        else:
            numeric = "INCOMPLETE"
    names = enumeration.get("names")
    return {
        "observation_source": "shell_route",
        "observation_kind": observation_kind,
        "native_shell_semantics": False,
        "native_shell_semantics_reason": (
            "controlled transport is not native Shell"
            if observation_kind == "simulated_controlled_transport"
            else "capture bytes are the diagnostic question; the harness does not infer the mechanism"
        ),
        "live_channel": observation_kind == "live_channel",
        "diagnostic_only": True,
        "acceptance_result": False,
        "application_qualification": False,
        "objective_id": OBJECTIVE_ID,
        "sequence": SEQUENCE_ID,
        "admitted_commands": list(ADMITTED_COMMANDS),
        "commands_typed": commands_typed,
        "steps": steps,
        "cases": cases,
        "captures": captures,
        "case_artefact_ids": case_artefact_ids,
        "numeric": numeric,
        "stopped_before": stopped_before,
        "sequence_fault": sequence_fault,
        "evidence_failure": evidence_failure,
        "shell_created_by_session": shell_created,
        "shell_termination": shell_termination,
        "acquisition_uncertain": acquisition_uncertain,
        "enumeration_status": enumeration.get("status"),
        "enumeration": enumeration,
        "staging_listed_absent": enumeration.get("status") == "confirmed_absent",
        "post_route_ram_names": list(names) if isinstance(names, list) else [],
        "screen_health": health,
        "owned_files": list(owned_files),
    }


def _deliver(
    command: str,
    *,
    type_text: Callable[[str], Any],
    key: Callable[[str], Any],
    screen_text: Callable[[], str],
    ui_tree: Callable[[], Any],
    click: Callable[..., Any] | None,
    tasks: Callable[[], list[str]] | None,
    settle_after_return: float,
) -> None:
    shell = _find_shell(ui_tree())
    try:
        deliver_shell_command(
            command=command,
            type_text=type_text,
            key=key,
            screen_text=screen_text,
            shell=shell,
            click=click,
            tasks=tasks,
            settle_after_return=settle_after_return,
        )
    except ShellCommandDeliveryError as exc:
        raise ShellRcRouteHalt("DELIVERY", f"{command}: {exc}") from exc


def _poll_captures(
    list_dir: Callable[[str], Any],
    needed: list[str],
    *,
    poll_seconds: float,
    operation_deadline: float,
) -> tuple[set[str], str]:
    """Wait until each capture name is listed, the poll ends, or the operation deadline hits.

    A failed or malformed listing is raised. It is not treated as an empty directory.
    """
    leaves = {path.rsplit("/", 1)[-1].lower() for path in needed}
    poll_deadline = time.monotonic() + max(float(poll_seconds), 0.0)
    while True:
        present = _entry_names(list_dir(STAGING_DIR))
        found = {path for path in needed if path.rsplit("/", 1)[-1].lower() in present}
        if leaves <= present:
            return found, "complete"
        now = time.monotonic()
        if now >= poll_deadline or now >= operation_deadline:
            return found, "timeout"
        time.sleep(0.05)


def shell_rc_ownership_shape(defn: Any, adapter: Any) -> bool:
    """Structural ownership for the diagnostic operation."""
    from atestframework.admit.registered_binding import is_genuine_binding
    from atestframework.lifecycle.application_lifecycle import lifecycle_required

    if adapter is None or lifecycle_required(defn):
        return False
    if getattr(adapter, "shell_rc_diagnostic_contract", False) is not True:
        return False
    if getattr(adapter, "disposable_lifecycle_observation", False) is not True:
        return False
    if not is_genuine_binding(getattr(adapter, "registered_loopback_binding", None)):
        return False
    allowed = getattr(adapter, "physical_contact_allowed", None)
    if not callable(allowed) or allowed() is not True:
        return False
    execute = tuple(getattr(defn, "execute", ()) or ())
    if len(execute) != 1:
        return False
    op = execute[0]
    return (
        str(op.op).lower() == DIAGNOSTIC_OP
        and op.args.get("sequence") == SEQUENCE_ID
        and set(op.args) == {"sequence"}
    )


def shell_rc_nonfictional_ownership(defn: Any, adapter: Any) -> bool:
    """Non-fictional admission of the bound diagnostic shape.

    The live channel switch is enforced by the adapter before contact. It does
    not replace this ownership check.
    """
    return shell_rc_ownership_shape(defn, adapter)


def admitted_script_inventory() -> Mapping[str, str]:
    """Exact script bytes the diagnostic may stage."""
    return dict(BOUND_SCRIPTS)
