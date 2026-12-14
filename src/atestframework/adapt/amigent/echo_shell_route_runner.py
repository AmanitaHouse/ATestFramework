"""Execute the sealed Echo Shell-route behavioural sequence.

Lock-recurrence controls:
- absolute ``C:Echo`` / ``C:Execute`` paths
- Shell cwd forced to ``RAM:`` (never staging drawer)
- wait for stdout+rc before EndShell
- EndShell / verify no Shell holds staging before delete
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from atestframework.adapt.amigent.echo_shell_route_admission import (
    INVOKE_EXECUTE,
    RC_PATH,
    RESULT_MAX_BYTES,
    SCRIPT_PATH,
    SHELL_CWD,
    STAGING_DIR,
    STDOUT_PATH,
    assess_echo_shell_route_op,
    build_confined_shell_script,
    build_qualification_shell_script,
    build_resident_echo_numeric_script,
)
from atestframework.adapt.amigent.environment_qualification import SHELL_OPEN_COMMANDS
from atestframework.adapt.amigent.shell_command_delivery import (
    ShellCommandDeliveryError,
    command_visible_as_typed,
    confirm_shell_terminated,
    deliver_shell_command,
    interactive_shell_active_commands,
    is_command_line_empty,
    looks_concatenated,
    pending_command_body,
)
from atestframework.amiga_dos_oracle import (
    AVAIL_CAPTURE_CEILING_BYTES,
    AVAIL_COMMAND_ABSOLUTE,
    DISPOSABLE_ECHO_ROUTE_COMMAND,
    FILE_UTILITY_CAPTURE_CEILING_BYTES,
    FILE_UTILITY_COMMANDS,
    RESIDENT_CAPTURE_CEILING_BYTES,
    evaluate_avail_oracle,
    evaluate_file_utility_capture,
    evaluate_oracle_capture,
    normalise_amiga_dos_stdout,
    parse_resident_echo_return_code,
    require_admitted_disposable_lifecycle_command,
    require_admitted_oracle_command,
    require_admitted_qualification_shell_command,
)


@dataclass
class EchoShellRouteEvidence:
    steps: list[dict[str, Any]] = field(default_factory=list)
    stdout_raw: str = ""
    rc: int | None = None
    # Original transport bytes when ``get_bytes`` supplied them. Absent means
    # the transport did not provide bytes; ``stdout_raw`` is not a substitute.
    stdout_bytes: bytes | None = None
    rc_bytes: bytes | None = None
    normalised_stdout: str = ""
    # Transport/lifecycle/route outcome only (PASS = route completed cleanly).
    outcome: str = "NOT_STARTED"
    reason: str = ""
    # Workload-specific oracle evaluation — never rewritten into ``outcome``.
    oracle_ok: bool = False
    oracle_detail: str = ""
    capture_mechanism: str = ""
    script_staged_hex: str = ""
    script_read_back_hex: str = ""
    script_read_back_matches: bool = False
    rc_parse_reason: str = ""


class EchoShellRouteHalt(Exception):
    def __init__(self, outcome: str, reason: str):
        super().__init__(reason)
        self.outcome = outcome
        self.reason = reason


def _require(step: str, op: str, args: dict[str, Any]) -> None:
    d = assess_echo_shell_route_op(step, op, args)
    if not d.admitted:
        raise EchoShellRouteHalt("ADMISSION_REFUSED", d.reason)


def _entry_names(listing: Any) -> set[str]:
    if isinstance(listing, list):
        out: set[str] = set()
        for item in listing:
            if isinstance(item, dict) and "name" in item:
                out.add(str(item["name"]))
            else:
                out.add(str(item))
        return out
    return set()


def _find_shell(tree: Any) -> dict | None:
    if not isinstance(tree, list):
        return None
    windows = [
        w for w in tree if isinstance(w, dict) and w.get("kind") == "window"
    ]
    # Disposable Shell-route boots an idle window titled ATEST (no "Shell"/"CLI").
    title_hints = ("shell", "cli", "atest")
    for w in windows:
        title = str(w.get("title", "")).lower()
        if any(h in title for h in title_hints) and w.get("active"):
            return w
    for w in windows:
        title = str(w.get("title", "")).lower()
        if any(h in title for h in title_hints):
            return w
    for w in windows:
        title = str(w.get("title", "")).lower()
        if "shell" in title or "cli" in title:
            return w
    return None


def _find_dedicated_framework_shell(tree: Any) -> dict | None:
    """Locate the dedicated ATEST-FW Shell; refuse ambiguous unrelated Shells."""
    from atestframework.adapt.amigent.native_coverage_shell_route import (
        FRAMEWORK_SHELL_TITLE,
        _find_framework_shell,
    )

    fw = _find_framework_shell(tree)
    if fw is None:
        return None
    # Ambiguous if other interactive Shell/CLI windows exist alongside ATEST-FW.
    if not isinstance(tree, list):
        return fw
    others = []
    needle = FRAMEWORK_SHELL_TITLE.lower()
    for w in tree:
        if not isinstance(w, dict) or w.get("kind") != "window":
            continue
        title = str(w.get("title", "")).lower()
        if needle in title:
            continue
        if "shell" in title or "cli" in title:
            others.append(title)
    if others:
        raise EchoShellRouteHalt(
            "ADMISSION_REFUSED",
            f"dedicated {FRAMEWORK_SHELL_TITLE} present but unrelated Shell/CLI "
            f"windows make ownership ambiguous: {others}",
        )
    return fw


def _active_shell(tree: Any, *, dedicated: bool) -> dict | None:
    if dedicated:
        return _find_dedicated_framework_shell(tree)
    return _find_shell(tree)


def _centre(entry: dict) -> tuple[int, int]:
    return (
        int(entry["x"]) + max(1, int(entry["w"]) // 2),
        int(entry["y"]) + max(1, int(entry["h"]) // 2),
    )


def run_echo_shell_route(
    *,
    command: str,
    list_dir: Callable[[str], Any],
    mkdir: Callable[[str], Any],
    put_bytes: Callable[[bytes, str], Any],
    delete: Callable[[str], Any],
    ui_tree: Callable[[], Any],
    screen_text: Callable[[], str],
    type_text: Callable[[str], Any],
    key: Callable[[str], Any],
    read_text: Callable[[str], str],
    get_bytes: Callable[[str], Any] | None = None,
    menus: Callable[[], list] | None = None,
    menu_select: Callable[[str], str] | None = None,
    move: Callable[[int, int], Any] | None = None,
    button: Callable[[str, bool], Any] | None = None,
    click: Callable[..., Any] | None = None,
    tasks: Callable[[], list[str]] | None = None,
    require_shell_task_termination: bool = False,
    poll_seconds: float = 60.0,
    evaluate_oracle: bool = True,
    allow_disposable_utilities: bool = False,
    checkpoint: Callable[[str], Any] | None = None,
    shell_open_command: str | None = None,
    diagnostic_command: bool = False,
    dedicated_framework_shell_only: bool = False,
    sealed_application: object | None = None,
    prepare_owned_files: Callable[[], None] | None = None,
    owned_file_paths: tuple[str, ...] = (),
) -> EchoShellRouteEvidence:
    """Run sealed Echo behavioural Shell-route. Requires AMIGENT_TESTING=1.

    ``outcome`` reports transport/lifecycle success only. When
    ``evaluate_oracle`` is true, Echo oracle results are stored in
    ``oracle_ok`` / ``oracle_detail`` and never rewrite a successful route
    outcome to ``ORACLE_FAIL``. Callers that supply a different workload
    (e.g. confined native app) should pass ``evaluate_oracle=False``.

    Shell commands are delivered with empty-line / exact-command / single-Return
    verification. EndShell is never appended onto an unsubmitted line.
    Oracle satisfaction requires captured stdout/rc — not oracle text merely
    visible inside a typed command.

    ``require_shell_task_termination`` is capability-aware: when False (default),
    confined Shell routes that only observe windows keep prior behaviour
    (window absence suffices). When True, a ``tasks`` callback is required and
    interactive Shell/CLI tasks must be gone after EndShell.

    ``checkpoint`` (diagnostics only) is called with a step label at quiescent
    points; its failures are noted and never alter the route.

    ``shell_open_command`` (qualification only) selects an admitted
    Shell-opening command instead of ``NewShell``. ``diagnostic_command`` runs
    an admitted qualification command that may fail: its return code is
    recorded rather than enforced, and a missing stdout file is not awaited.

    ``dedicated_framework_shell_only`` (portable Echo live contract) requires an
    existing dedicated ATEST-FW Shell, refuses create/terminate, and accounts for
    residency inside the measured baseline. Absent or ambiguous Shells halt.
    """
    if os.environ.get("AMIGENT_TESTING") != "1":
        raise EchoShellRouteHalt("ENV", "AMIGENT_TESTING=1 required")
    if dedicated_framework_shell_only and shell_open_command is not None:
        raise EchoShellRouteHalt(
            "ADMISSION_REFUSED",
            "dedicated_framework_shell_only refuses shell_open_command overrides",
        )
    if shell_open_command is not None and shell_open_command not in set(
        SHELL_OPEN_COMMANDS.values()
    ):
        raise EchoShellRouteHalt(
            "ADMISSION_REFUSED", f"Shell-opening command {shell_open_command!r} refused"
        )
    from atestframework.adapt.amigent.physical_application_lifecycle import (
        SEALED_APPLICATION_ROUTE,
    )

    sealed = sealed_application is not None
    if sealed and sealed_application is not SEALED_APPLICATION_ROUTE:
        raise EchoShellRouteHalt(
            "ADMISSION_REFUSED",
            "sealed application route token refused",
        )
    if sealed and not dedicated_framework_shell_only:
        raise EchoShellRouteHalt(
            "ADMISSION_REFUSED",
            "sealed application route requires the dedicated ATEST-FW Shell",
        )
    if sealed and ("NewShell" in command or "EndShell" in command):
        raise EchoShellRouteHalt(
            "ADMISSION_REFUSED",
            "sealed application command refuses NewShell and EndShell",
        )
    numeric_echo = False
    if diagnostic_command and sealed:
        raise EchoShellRouteHalt(
            "ADMISSION_REFUSED",
            "sealed application route refuses qualification diagnostics",
        )
    if diagnostic_command:
        try:
            require_admitted_qualification_shell_command(command)
        except ValueError as exc:
            raise EchoShellRouteHalt("ADMISSION_REFUSED", str(exc)) from exc
        script_text = build_qualification_shell_script(command)
        evaluate_oracle = False
        max_capture_bytes = RESIDENT_CAPTURE_CEILING_BYTES
    else:
        if sealed:
            from atestframework.adapt.amigent.echo_shell_route_admission import (
                build_if_warn_capture_script,
            )

            script_text = build_if_warn_capture_script(command)
            max_capture_bytes = FILE_UTILITY_CAPTURE_CEILING_BYTES
            evaluate_oracle = False
        else:
            if allow_disposable_utilities:
                require_admitted_disposable_lifecycle_command(command)
            else:
                require_admitted_oracle_command(command)
            numeric_echo = (
                command == DISPOSABLE_ECHO_ROUTE_COMMAND
                and not dedicated_framework_shell_only
            )
            if numeric_echo:
                script_text = build_resident_echo_numeric_script()
            else:
                script_text = build_confined_shell_script(
                    command, allow_disposable_utilities=allow_disposable_utilities
                )
            if command == AVAIL_COMMAND_ABSOLUTE:
                max_capture_bytes = AVAIL_CAPTURE_CEILING_BYTES
            elif command in FILE_UTILITY_COMMANDS:
                max_capture_bytes = FILE_UTILITY_CAPTURE_CEILING_BYTES
            else:
                max_capture_bytes = RESULT_MAX_BYTES

    ev = EchoShellRouteEvidence()
    if numeric_echo:
        ev.capture_mechanism = "resident_echo_dollar_rc"
    elif sealed:
        ev.capture_mechanism = "if_warn"

    def note(step: str, op: str, detail: str = "") -> None:
        ev.steps.append({"step": step, "op": op, "detail": detail[:800]})

    def mark(label: str) -> None:
        if checkpoint is None:
            return
        try:
            checkpoint(label)
        except Exception as exc:  # noqa: BLE001
            note("diagnostic_checkpoint", "host", f"{label} failed: {exc!r}")

    try:
        if require_shell_task_termination and tasks is None:
            raise EchoShellRouteHalt(
                "ENV",
                "require_shell_task_termination needs a tasks() capability callback",
            )
        _require("P0_list_ram", "amiga_list", {"path": "RAM:", "recursive": False})
        names = _entry_names(list_dir("RAM:"))
        note("P0_list_ram", "amiga_list", f"names={sorted(names)}")
        if "atest-apollo-behav" in names:
            raise EchoShellRouteHalt("COLLISION", "pre-existing RAM:atest-apollo-behav")

        _require("S1_mkdir_staging", "amiga_mkdir", {"path": STAGING_DIR})
        mkdir(STAGING_DIR)
        note("S1_mkdir_staging", "amiga_mkdir")
        mark("S1_staging_dir")

        _require("S2_put_script", "amiga_put", {"amiga_path": SCRIPT_PATH})
        script_bytes = script_text.encode("iso-8859-1")
        put_bytes(script_bytes, SCRIPT_PATH)
        ev.script_staged_hex = script_bytes.hex()
        if numeric_echo:
            if not callable(get_bytes):
                raise EchoShellRouteHalt(
                    "STAGING",
                    "resident Echo numeric capture requires get_bytes read-back",
                )
            _require("S2_put_script", "amiga_get_bytes", {"path": SCRIPT_PATH})
            try:
                read_back = get_bytes(SCRIPT_PATH)
            except Exception as exc:  # noqa: BLE001
                raise EchoShellRouteHalt(
                    "STAGING", f"resident Echo script read-back failed: {exc}"
                ) from exc
            if not isinstance(read_back, (bytes, bytearray)) or bytes(read_back) != script_bytes:
                raise EchoShellRouteHalt(
                    "STAGING", "resident Echo script read-back does not match the staged bytes"
                )
            ev.script_read_back_hex = bytes(read_back).hex()
            ev.script_read_back_matches = True
        note("S2_put_script", "amiga_put")
        mark("S2_script")
        if sealed and prepare_owned_files is not None:
            prepare_owned_files()
            note("S3_prepare_owned", "amiga_put", "owned fixtures prepared")

        _require("U0_open_or_verify_shell", "amiga_ui_tree", {})
        if dedicated_framework_shell_only:
            from atestframework.adapt.amigent.native_coverage_shell_route import (
                FRAMEWORK_SHELL_TITLE,
            )

            try:
                shell = _find_dedicated_framework_shell(ui_tree())
            except EchoShellRouteHalt:
                raise
            note("U0_ui_tree", "amiga_ui_tree", f"dedicated_shell={shell}")
            if shell is None:
                raise EchoShellRouteHalt(
                    "ADMISSION_REFUSED",
                    f"dedicated {FRAMEWORK_SHELL_TITLE} Shell absent; "
                    "refusing to create a replacement Shell",
                )
            note(
                "U0_shell_ready",
                "amiga_ui_tree",
                f"reusing dedicated {FRAMEWORK_SHELL_TITLE}; create/terminate refused",
            )
            mark("U0_shell_ready")
        else:
            shell = _find_shell(ui_tree())
            note("U0_ui_tree", "amiga_ui_tree", f"shell={shell}")

        if shell is None and not dedicated_framework_shell_only:
            opened = False
            if menu_select is not None:
                _require(
                    "U0_open_or_verify_shell",
                    "amiga_menu_select",
                    {"path": "Workbench/Execute command..."},
                )
                menu_select("Workbench/Execute command...")
                note(
                    "U0_menu_execute",
                    "amiga_menu_select",
                    "Workbench/Execute command...",
                )
                time.sleep(0.6)
                mark("U0_requester_open")
                opened = True
            elif menus is not None and move is not None and button is not None:
                _require("U0_open_or_verify_shell", "amiga_menus", {})
                entries = menus()
                note("U0_menus", "amiga_menus", f"count={len(entries)}")
                menu = next(
                    (
                        e
                        for e in entries
                        if e.get("kind") == "menu"
                        and str(e.get("text", "")).lower() == "workbench"
                    ),
                    None,
                )
                item = next(
                    (
                        e
                        for e in entries
                        if e.get("kind") == "item"
                        and str(e.get("text", ""))
                        .lower()
                        .startswith("execute command")
                    ),
                    None,
                )
                if not menu or not item:
                    raise EchoShellRouteHalt(
                        "UNCERTAIN-HALT", "Execute command menu item not found"
                    )
                move(*_centre(menu))
                time.sleep(0.05)
                button("right", True)
                time.sleep(0.15)
                move(*_centre(item))
                time.sleep(0.15)
                button("right", False)
                note("U0_menu_manual", "amiga_button", "Execute command...")
                time.sleep(0.6)
                opened = True
            if not opened:
                raise EchoShellRouteHalt(
                    "UNCERTAIN-HALT", "no Shell and no menu path available"
                )

            shell_open_cmd = "C:NewShell"
            if shell_open_command is not None:
                shell_open_cmd = shell_open_command
            elif allow_disposable_utilities:
                try:
                    c_entries = {n.lower() for n in _entry_names(list_dir("C:"))}
                except Exception:  # noqa: BLE001
                    c_entries = set()
                if "newshell" not in c_entries:
                    shell_open_cmd = "NewShell"

            for _ in range(24):
                key("backspace")
            time.sleep(0.1)
            _require("U0_open_or_verify_shell", "amiga_type", {"text": shell_open_cmd})
            type_text(shell_open_cmd)
            note("U0_type_C_NewShell", "amiga_type", shell_open_cmd)
            time.sleep(0.3)
            shown = screen_text()
            if shell_open_cmd not in shown and "NewShell" not in shown:
                raise EchoShellRouteHalt(
                    "UNCERTAIN-HALT",
                    "C:NewShell not observed in Execute before Return",
                )
            mark("U0_command_typed")
            key("return")
            note("U0_return_NewShell", "amiga_key", "return")
            time.sleep(1.8)
            shell = _find_shell(ui_tree())
            if shell is None:
                raise EchoShellRouteHalt(
                    "UNCERTAIN-HALT", "C:NewShell did not yield Shell window"
                )
            note("U0_shell_ready", "amiga_ui_tree", str(shell.get("title")))
            mark("U0_shell_window")
            if checkpoint is not None:
                ready_deadline = time.monotonic() + 5.0
                ready = False
                while time.monotonic() < ready_deadline:
                    if is_command_line_empty(screen_text()):
                        ready = True
                        break
                    time.sleep(0.25)
                note("U0_prompt_ready", "amiga_screen_text", f"ready={ready}")
        mark("U0_shell_ready")

        shell = _active_shell(ui_tree(), dedicated=dedicated_framework_shell_only)
        cd_cmd = f"cd {SHELL_CWD}"
        _require("I0_cd_ram", "amiga_type", {"text": cd_cmd})
        try:
            deliver_shell_command(
                command=cd_cmd,
                type_text=type_text,
                key=key,
                screen_text=screen_text,
                shell=shell,
                click=click,
                settle_after_return=0.5,
            )
        except ShellCommandDeliveryError as exc:
            raise EchoShellRouteHalt(
                "UNCERTAIN-HALT", f"cd delivery failed: {exc}"
            ) from exc
        note("I0_cd_ram", "amiga_type", cd_cmd)
        note("I0_cd_ram_return", "amiga_key", "return")
        text_cd = screen_text()
        note("I0_cd_verify", "amiga_screen_text", text_cd[:400])
        if "atest-apollo-behav" in text_cd and ":>" in text_cd:
            for line in text_cd.splitlines():
                if ":>" in line and "atest-apollo-behav" in line:
                    raise EchoShellRouteHalt(
                        "STOP", "Shell cwd appears inside staging drawer"
                    )
        mark("I0_cd")

        shell = _active_shell(ui_tree(), dedicated=dedicated_framework_shell_only)
        _require("I1_type_execute_no_return", "amiga_type", {"text": INVOKE_EXECUTE})
        _require("I3_key_return_once", "amiga_key", {"combo": "return"})

        def _observe_execute_state() -> str:
            _require(
                "O1_wait_results",
                "amiga_list",
                {"path": STAGING_DIR, "recursive": False},
            )
            try:
                names_now = _entry_names(list_dir(STAGING_DIR))
            except Exception:  # noqa: BLE001
                names_now = set()
            if STDOUT_NAME_OK(names_now) and RC_NAME_OK(names_now):
                return "completed"
            if STDOUT_NAME_OK(names_now):
                return "active"
            if tasks is not None:
                try:
                    if interactive_shell_active_commands(list(tasks())):
                        return "active"
                except Exception:  # noqa: BLE001
                    pass
            return "pending"

        try:
            delivery = deliver_shell_command(
                command=INVOKE_EXECUTE,
                type_text=type_text,
                key=key,
                screen_text=screen_text,
                shell=shell,
                click=click,
                settle_after_return=0.8,
                post_submit_poll_seconds=1.5,
                observe_execution_state=_observe_execute_state,
                tasks=tasks,
            )
        except ShellCommandDeliveryError as exc:
            raise EchoShellRouteHalt(
                "UNCERTAIN-HALT", f"Execute delivery failed: {exc}"
            ) from exc
        note("I1_type_execute_no_return", "amiga_type", INVOKE_EXECUTE)
        note("I3_key_return_once", "amiga_key", "return")
        note(
            "I2_verify_execute_on_screen",
            "amiga_screen_text",
            (
                f"state={delivery.submission_state.value}; "
                f"notes={delivery.notes}; "
                + (delivery.screen_after_return or "")[:400]
            ),
        )

        deadline = time.monotonic() + poll_seconds
        have_out = have_rc = False
        stdout_present = False
        while time.monotonic() < deadline:
            _require(
                "O1_wait_results",
                "amiga_list",
                {"path": STAGING_DIR, "recursive": False},
            )
            try:
                staging_names = _entry_names(list_dir(STAGING_DIR))
            except Exception as exc:  # noqa: BLE001
                note("O1_wait_results", "amiga_list", repr(exc))
                staging_names = set()
            if diagnostic_command and RC_NAME_OK(staging_names):
                stdout_present = STDOUT_NAME_OK(staging_names)
                have_out = have_rc = True
                break
            if STDOUT_NAME_OK(staging_names) and RC_NAME_OK(staging_names):
                if numeric_echo:
                    have_out = have_rc = True
                else:
                    try:
                        _require(
                            "O1_wait_results",
                            "amiga_read_text",
                            {"path": STDOUT_PATH},
                        )
                        ev.stdout_raw = read_text(STDOUT_PATH)
                        have_out = True
                    except Exception:
                        have_out = False
                    try:
                        _require(
                            "O1_wait_results", "amiga_read_text", {"path": RC_PATH}
                        )
                        rc_try = read_text(RC_PATH)
                        ev.rc = int(normalise_amiga_dos_stdout(rc_try).strip())
                        have_rc = True
                    except Exception:
                        have_rc = False
            if have_out and have_rc:
                break
            time.sleep(0.5)
        else:
            raise EchoShellRouteHalt(
                "TIMEOUT",
                f"stdout/rc not ready within {poll_seconds}s "
                f"(out={have_out} rc={have_rc})",
            )
        note("O1_wait_results", "amiga_list", f"out={have_out} rc={ev.rc}")

        if diagnostic_command:
            if stdout_present:
                _require("O2_read_stdout", "amiga_read_text", {"path": STDOUT_PATH})
                ev.stdout_raw = read_text(STDOUT_PATH)
            note(
                "O2_read_stdout",
                "amiga_read_text",
                f"present={stdout_present} bytes={len(ev.stdout_raw)}",
            )
            if len(ev.stdout_raw.encode("iso-8859-1", errors="replace")) > max_capture_bytes:
                raise EchoShellRouteHalt(
                    "CAPTURE_CEILING", f"stdout exceeds {max_capture_bytes} bytes"
                )
            _require("O3_read_rc", "amiga_read_text", {"path": RC_PATH})
            rc_text = read_text(RC_PATH)
            try:
                ev.rc = int(normalise_amiga_dos_stdout(rc_text).strip())
            except ValueError:
                ev.rc = None
            note("O3_read_rc", "amiga_read_text", f"rc={ev.rc} raw={rc_text[:40]!r}")
        else:
            if numeric_echo:
                if not callable(get_bytes):
                    raise EchoShellRouteHalt(
                        "CAPTURE",
                        "resident Echo numeric capture requires get_bytes",
                    )

                def _retrieve_once(step: str, path: str) -> bytes | None:
                    _require(step, "amiga_get_bytes", {"path": path})
                    try:
                        fetched = get_bytes(path)
                    except Exception as exc:  # noqa: BLE001
                        note(step, "amiga_get_bytes", f"failed: {exc}")
                        return None
                    if not isinstance(fetched, (bytes, bytearray)):
                        note(step, "amiga_get_bytes", "did not return bytes")
                        return None
                    payload = bytes(fetched)
                    note(step, "amiga_get_bytes", f"bytes={len(payload)}")
                    return payload

                stdout_payload = _retrieve_once("O2_read_stdout", STDOUT_PATH)
                rc_payload = _retrieve_once("O3_read_rc", RC_PATH)
                ev.stdout_bytes = stdout_payload
                ev.rc_bytes = rc_payload
                if stdout_payload is None:
                    ev.stdout_raw = ""
                elif len(stdout_payload) > max_capture_bytes:
                    raise EchoShellRouteHalt(
                        "CAPTURE_CEILING",
                        f"stdout exceeds {max_capture_bytes} bytes",
                    )
                else:
                    ev.stdout_raw = stdout_payload.decode("iso-8859-1")
                if rc_payload is None:
                    ev.rc = None
                    ev.rc_parse_reason = "return-code byte retrieval failed"
                else:
                    parsed, reason = parse_resident_echo_return_code(rc_payload)
                    ev.rc = parsed
                    ev.rc_parse_reason = reason
            else:
                raw_bytes = ev.stdout_raw.encode("iso-8859-1", errors="replace")
                if len(raw_bytes) > max_capture_bytes:
                    raise EchoShellRouteHalt(
                        "CAPTURE_CEILING",
                        f"stdout exceeds {max_capture_bytes} bytes",
                    )

                _require("O2_read_stdout", "amiga_read_text", {"path": STDOUT_PATH})
                ev.stdout_raw = read_text(STDOUT_PATH)
                note("O2_read_stdout", "amiga_read_text", f"bytes={len(ev.stdout_raw)}")

                _require("O3_read_rc", "amiga_read_text", {"path": RC_PATH})
                rc_text = read_text(RC_PATH)
                ev.rc = int(normalise_amiga_dos_stdout(rc_text).strip())
                note("O3_read_rc", "amiga_read_text", f"rc={ev.rc}")

        def _captured(path: str) -> bytes | None:
            if not callable(get_bytes):
                return None
            try:
                data = get_bytes(path)
            except Exception:  # noqa: BLE001
                return None
            if isinstance(data, (bytes, bytearray)):
                return bytes(data)
            return None

        if not numeric_echo:
            if have_out:
                ev.stdout_bytes = _captured(STDOUT_PATH)
            if have_rc:
                ev.rc_bytes = _captured(RC_PATH)
        if ev.stdout_bytes is not None and len(ev.stdout_bytes) > max_capture_bytes:
            raise EchoShellRouteHalt(
                "CAPTURE_CEILING",
                f"stdout exceeds {max_capture_bytes} bytes",
            )
        mark("O3_results_read")

        ev.normalised_stdout = normalise_amiga_dos_stdout(ev.stdout_raw)
        # Typed-command visibility of ATEST_ORACLE_OK is not execution evidence.
        screen_now = screen_text()
        if diagnostic_command or checkpoint is not None:
            note("O4_screen_after_results", "amiga_screen_text", screen_now[-800:])
        if command_visible_as_typed(screen_now, command) or looks_concatenated(
            pending_command_body(screen_now) or "", command
        ):
            raise EchoShellRouteHalt(
                "UNCERTAIN-HALT",
                "Echo command still pending on Shell line after supposed submit",
            )
        if evaluate_oracle:
            if command == AVAIL_COMMAND_ABSOLUTE:
                ok, detail, _rep = evaluate_avail_oracle(ev.stdout_raw, ev.rc)
            elif command in FILE_UTILITY_COMMANDS:
                ok, detail = evaluate_file_utility_capture(ev.stdout_raw, ev.rc)
            elif numeric_echo:
                if ev.stdout_bytes is None or ev.rc is None:
                    ok, detail = (
                        False,
                        ev.rc_parse_reason or "numeric capture bytes unavailable",
                    )
                else:
                    ok, detail = evaluate_oracle_capture(ev.stdout_bytes, ev.rc)
            else:
                ok, detail = evaluate_oracle_capture(ev.stdout_raw, ev.rc)
            ev.oracle_ok = ok
            ev.oracle_detail = detail
            note("oracle_eval", "host", detail)
        else:
            ok, detail = False, "workload oracle deferred"
            ev.oracle_ok = False
            ev.oracle_detail = detail
            note("oracle_eval", "host", detail)

        def _tasks_rows() -> list[str]:
            if tasks is None:
                return []
            return list(tasks())

        # Wait briefly for Execute's ENDIF / prompt redraw before EndShell (or
        # dedicated-shell quiescence) so an unredrawn previous prompt line is not
        # mistaken for pending input.
        settle_deadline = time.monotonic() + 5.0
        while time.monotonic() < settle_deadline:
            if not dedicated_framework_shell_only and _find_shell(ui_tree()) is None:
                break
            if is_command_line_empty(screen_text()) and (
                tasks is None or not interactive_shell_active_commands(_tasks_rows())
            ):
                break
            time.sleep(0.25)

        if dedicated_framework_shell_only:
            from atestframework.adapt.amigent.native_coverage_shell_route import (
                FRAMEWORK_SHELL_TITLE,
            )

            # Portable Echo live contract: do not terminate the dedicated Shell.
            # Command/window quiescence is observed; process termination is not claimed.
            if not is_command_line_empty(screen_text()):
                raise EchoShellRouteHalt(
                    "CLEANUP-FAIL",
                    f"dedicated {FRAMEWORK_SHELL_TITLE} command line not quiescent",
                )
            note(
                "R1_shell_residency",
                "amiga_ui_tree",
                f"{FRAMEWORK_SHELL_TITLE} left resident; EndShell refused; "
                "process termination not claimed",
            )
            mark("R1_shell_left_resident")
        else:
            terminated = False
            for attempt in (1, 2):
                shell = _find_shell(ui_tree())
                if shell is None:
                    if not require_shell_task_termination:
                        terminated = True
                        note(
                            "R1_endshell",
                            "amiga_ui_tree",
                            "shell window absent; task termination not required",
                        )
                        break
                    term = confirm_shell_terminated(
                        ui_tree=ui_tree,
                        find_shell=_find_shell,
                        tasks=_tasks_rows,
                    )
                    if term.get("shell_task_present"):
                        raise EchoShellRouteHalt(
                            "CLEANUP-FAIL",
                            "Shell window absent but Shell/CLI task still present",
                        )
                    terminated = True
                    note(
                        "R1_endshell",
                        "amiga_ui_tree",
                        f"window+task terminated attempt={attempt}",
                    )
                    break

                _require("R1_endshell", "amiga_type", {"text": "EndShell"})
                try:
                    # Clears any unsubmitted line first; never appends EndShellEndShell.
                    deliver_shell_command(
                        command="EndShell",
                        type_text=type_text,
                        key=key,
                        screen_text=screen_text,
                        shell=shell,
                        click=click,
                        settle_after_return=1.0,
                        tasks=tasks,
                        allow_window_close=True,
                    )
                except ShellCommandDeliveryError as exc:
                    raise EchoShellRouteHalt(
                        "CLEANUP-FAIL",
                        f"EndShell delivery failed (no append retry): {exc}",
                    ) from exc
                note("R1_type_EndShell", "amiga_type", f"attempt={attempt}")
                note("R1_return_EndShell", "amiga_key", "return")
                time.sleep(0.5)

            if not terminated:
                if require_shell_task_termination:
                    term = confirm_shell_terminated(
                        ui_tree=ui_tree,
                        find_shell=_find_shell,
                        tasks=_tasks_rows,
                    )
                    raise EchoShellRouteHalt(
                        "CLEANUP-FAIL",
                        "Shell not terminated after EndShell; refusing staging delete; "
                        f"issues={term.get('issues')}",
                    )
                raise EchoShellRouteHalt(
                    "CLEANUP-FAIL",
                    "Shell window still present after EndShell; refusing staging delete",
                )
            mark("R1_shell_terminated")

        to_delete: tuple[str, ...] = (STDOUT_PATH, RC_PATH, SCRIPT_PATH, STAGING_DIR)
        if sealed and owned_file_paths:
            to_delete = tuple(owned_file_paths) + to_delete
        if diagnostic_command:
            _require("C1_delete_staging", "amiga_list", {"path": STAGING_DIR})
            present = _entry_names(list_dir(STAGING_DIR))
            to_delete = tuple(
                p for p in (STDOUT_PATH, RC_PATH, SCRIPT_PATH) if p.rsplit("/", 1)[1] in present
            ) + (STAGING_DIR,)
            note("C1_delete_staging", "amiga_list", f"present={sorted(present)}")
        for path in to_delete:
            _require("C1_delete_staging", "amiga_delete", {"path": path})
            try:
                delete(path)
                note("C1_delete_staging", "amiga_delete", path)
                mark(f"C1_deleted:{path}")
            except Exception as exc:  # noqa: BLE001
                note("C1_delete_staging", "amiga_delete", f"{path} err={exc!r}")
                raise EchoShellRouteHalt(
                    "CLEANUP-FAIL", f"delete failed for {path}: {exc}"
                ) from exc

        _require("C2_list_verify", "amiga_list", {"path": "RAM:", "recursive": False})
        final_names = _entry_names(list_dir("RAM:"))
        note("C2_list_verify", "amiga_list", f"names={sorted(final_names)}")
        mark("C2_listed")
        if "atest-apollo-behav" in final_names:
            raise EchoShellRouteHalt(
                "CLEANUP-FAIL", "staging still present after delete"
            )

        # Route completed: transport/lifecycle PASS regardless of oracle.
        ev.outcome = "PASS"
        if evaluate_oracle:
            ev.reason = (
                "oracle satisfied; staging absent; Shell released"
                if ok
                else f"route complete; oracle failed: {detail}"
            )
        else:
            ev.reason = "route complete; workload oracle deferred"
        return ev

    except EchoShellRouteHalt as halt:
        ev.outcome = halt.outcome
        ev.reason = halt.reason
        return ev


def STDOUT_NAME_OK(names: set[str]) -> bool:
    return "stdout" in names


def RC_NAME_OK(names: set[str]) -> bool:
    return "rc" in names
