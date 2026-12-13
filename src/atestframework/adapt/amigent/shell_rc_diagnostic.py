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

The live AmiGent channel stays disabled. A controlled transport runs the same
route through the existing channel-helper binder. A numeric observation and a
reclamation classification stay separate, and neither is application
acceptance.
"""

from __future__ import annotations

import hashlib
import os
import time
from typing import Any, Callable, Mapping

from atestframework.adapt.amigent.echo_shell_route_runner import _find_shell
from atestframework.adapt.amigent.shell_command_delivery import (
    ShellCommandDeliveryError,
    deliver_shell_command,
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

# False refuses an AmiGent channel. A controlled transport is not this switch.
SHELL_RC_DIAGNOSTIC_CONTACT_ENABLED = False
SHELL_RC_DIAGNOSTIC_LIVE_CHANNEL_ENABLED = SHELL_RC_DIAGNOSTIC_CONTACT_ENABLED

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
    """Active grant shape. Issuing it is a separate authority this preparation does not exercise."""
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


def _entry_names(entries: Any) -> set[str]:
    if not isinstance(entries, list):
        raise ShellRcRouteHalt("LIST", "directory listing was not a list")
    names: set[str] = set()
    for entry in entries:
        if isinstance(entry, dict):
            raw = entry.get("name", "")
        else:
            raw = entry
        name = str(raw).strip().strip("/")
        if ":" in name:
            name = name.split(":")[-1]
        name = name.split("/")[-1].lower()
        if name:
            names.add(name)
    return names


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
) -> dict[str, Any]:
    """Stage the bound scripts and run each admitted ``C:Execute`` once.

    Capture bytes are whatever ``get_bytes`` returns. An invalid or unexpected
    case stops the sequence before the next admitted command. Owned paths are
    deleted afterwards. ``Quit`` propagation is not given a cause here.
    """
    if os.environ.get("AMIGENT_TESTING") != "1":
        raise ShellRcRouteHalt("ENV", "AMIGENT_TESTING=1 required")

    steps: list[str] = []
    commands_typed: list[str] = []
    created = False
    owned_files: list[str] = []
    captures: dict[str, dict[str, Any]] = {}
    cases: list[dict[str, Any]] = []
    numeric = "REJECTED"
    stopped_before: str | None = None
    staging_names: list[str] = []
    health: dict[str, Any] = {"observed": False, "healthy": False, "quality": "not_taken"}

    def cleanup_owned() -> None:
        nonlocal staging_names
        if not created:
            return
        for path in reversed(owned_files):
            try:
                delete(path)
            except Exception:  # noqa: BLE001 — absence is re-listed, not assumed
                pass
        try:
            delete(STAGING_DIR)
        except Exception:  # noqa: BLE001
            pass
        try:
            staging_names = sorted(_entry_names(list_dir("RAM:")))
        except Exception as exc:  # noqa: BLE001
            staging_names = []
            steps.append(f"post_cleanup_list_failed:{exc}")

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

        steps.append("list_ram_before")
        ram_before = _entry_names(list_dir("RAM:"))
        if STAGING_NAME in ram_before:
            raise ShellRcRouteHalt(
                "COLLISION",
                f"pre-existing {STAGING_DIR}; refusing to acquire it",
            )

        steps.append("mkdir_staging")
        mkdir(STAGING_DIR)
        created = True
        steps.append("stage_scripts")
        for path, text in BOUND_SCRIPTS.items():
            payload = text.encode("iso-8859-1")
            put_bytes(payload, path)
            owned_files.append(path)
            read_back = _read_capture_bytes(get_bytes, path)
            if read_back != payload:
                raise ShellRcRouteHalt(
                    "STAGING",
                    f"staged bytes for {path} do not match the bound script",
                )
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

        shell = _find_shell(ui_tree())
        if shell is None:
            if menu_select is None:
                raise ShellRcRouteHalt(
                    "UNCERTAIN-HALT",
                    "no Shell and no menu path available",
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
            deadline = time.monotonic() + 2.0
            while True:
                shell = _find_shell(ui_tree())
                if shell is not None and is_command_line_empty(screen_text()):
                    break
                if time.monotonic() >= deadline:
                    break
                time.sleep(0.05)
            if shell is None:
                raise ShellRcRouteHalt(
                    "UNCERTAIN-HALT",
                    f"{shell_open} did not yield a Shell window",
                )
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
            found = _poll_captures(
                list_dir,
                needed,
                poll_seconds=poll_seconds,
            )
            case_captures: dict[str, bytes | None] = {}
            for path in needed:
                data = _read_capture_bytes(get_bytes, path) if path in found else None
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
            cases.append(
                {
                    "case_id": case_id,
                    "command": command,
                    "capture_path": rc_path,
                    "rc": rc_obs,
                    "stdout": stdout_obs,
                }
            )
            steps.append(f"retrieved_case_{case_id}")
            rc_ok = rc_obs["status"] == "observed"
            stdout_ok = stdout_obs["status"] in {"observed", "not_required"}
            if not rc_ok or not stdout_ok:
                numeric = "REJECTED"
                later = CASE_IDS[CASE_IDS.index(case_id) + 1 :]
                stopped_before = later[0] if later else None
                steps.append(f"stopped_after_case_{case_id}")
                break
        else:
            numeric = "OBSERVED"
            steps.append("numeric_observed")

        _health_raw, health = observe_screen_health(screen_text)
        steps.append("screen_health")
    finally:
        cleanup_owned()
        steps.append("cleanup_owned")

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
        "numeric": numeric,
        "stopped_before": stopped_before,
        "staging_listed_absent": STAGING_NAME not in staging_names,
        "post_route_ram_names": staging_names,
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
) -> set[str]:
    leaves = {path.rsplit("/", 1)[-1].lower() for path in needed}
    deadline = time.monotonic() + max(float(poll_seconds), 0.0)
    while True:
        try:
            present = _entry_names(list_dir(STAGING_DIR))
        except Exception:  # noqa: BLE001
            present = set()
        if leaves <= present:
            return {path for path in needed if path.rsplit("/", 1)[-1].lower() in present}
        if time.monotonic() >= deadline:
            return {path for path in needed if path.rsplit("/", 1)[-1].lower() in present}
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
