"""Confined Shell-route for a locked native micro-application.

Reuses Echo Shell-route staging (NewShell → cwd RAM: → C:Execute → EndShell)
but puts a host binary and an Execute script that invokes it. No amiga_exec.

**Trust model:** the native binary is trusted target code, not sandboxed. The
Shell-route confines *transfer and launch* to ``RAM:`` staging; once running,
the process has ordinary AmigaOS privileges. Callers must bind execution to a
``workload_id``, binary SHA-256 and size limit before invoking this route.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Callable

from atestframework.adapt.amigent.echo_shell_route_admission import (
    RC_PATH,
    SCRIPT_PATH,
    STAGING_DIR,
    STDOUT_PATH,
)
from atestframework.adapt.amigent.echo_shell_route_runner import (
    EchoShellRouteEvidence,
    run_echo_shell_route,
)
from atestframework.amiga_dos_oracle import normalise_amiga_dos_stdout

APP_NAME = "demo_app"
APP_PATH = f"{STAGING_DIR}/{APP_NAME}"
APP_TOKEN = "ATEST_APP_OK"

APP_SCRIPT = (
    f"{APP_PATH} >{STDOUT_PATH}\n"
    "IF WARN\n"
    f"Echo >{RC_PATH} 10\n"
    "ELSE\n"
    f"Echo >{RC_PATH} 0\n"
    "ENDIF\n"
)


def bind_native_app(
    binary: Path,
    *,
    workload_id: str,
    expected_binary_sha256: str,
    max_binary_bytes: int,
) -> bytes:
    """Validate workload identity, hash and size; return binary bytes.

    Raises ValueError on mismatch. Does not sandbox the application.
    """
    if not workload_id or not str(workload_id).strip():
        raise ValueError("workload_id required for trusted native application")
    if not binary.is_file():
        raise ValueError(f"app binary missing: {binary}")
    data = binary.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    expected = str(expected_binary_sha256).strip().lower()
    if expected.startswith("sha256:"):
        expected = expected[7:]
    if digest != expected:
        raise ValueError(
            f"app binary sha256 mismatch for workload {workload_id!r}: "
            f"got {digest}, expected {expected}"
        )
    if len(data) > int(max_binary_bytes):
        raise ValueError(
            f"app binary exceeds resource limit for workload {workload_id!r}: "
            f"{len(data)} > {max_binary_bytes}"
        )
    return data


def run_confined_app_shell_route(
    *,
    binary: Path,
    list_dir: Callable[..., Any],
    mkdir: Callable[..., Any],
    put_bytes: Callable[..., Any],
    delete: Callable[..., Any],
    read_text: Callable[..., str],
    screen_text: Callable[..., str],
    type_text: Callable[..., Any],
    key: Callable[..., Any],
    ui_tree: Callable[..., Any],
    menus: Callable[..., Any] | None = None,
    menu_select: Callable[..., Any] | None = None,
    move: Callable[..., Any] | None = None,
    button: Callable[..., Any] | None = None,
    click: Callable[..., Any] | None = None,
    poll_seconds: float = 90.0,
) -> EchoShellRouteEvidence:
    if not binary.is_file():
        ev = EchoShellRouteEvidence()
        ev.outcome = "ENV"
        ev.reason = f"app binary missing: {binary}"
        return ev

    app_bytes = binary.read_bytes()

    def put_wrapped(payload: bytes, amiga_path: str) -> Any:
        if amiga_path == SCRIPT_PATH:
            put_bytes(app_bytes, APP_PATH)
            return put_bytes(APP_SCRIPT.encode("ascii"), SCRIPT_PATH)
        return put_bytes(payload, amiga_path)

    def delete_wrapped(path: str) -> Any:
        if path == SCRIPT_PATH:
            try:
                delete(APP_PATH)
            except Exception:
                pass
        return delete(path)

    ev = run_echo_shell_route(
        command="C:Echo ATEST_ORACLE_OK",
        list_dir=list_dir,
        mkdir=mkdir,
        put_bytes=put_wrapped,
        delete=delete_wrapped,
        read_text=read_text,
        screen_text=screen_text,
        type_text=type_text,
        key=key,
        ui_tree=ui_tree,
        menus=menus,
        menu_select=menu_select,
        move=move,
        button=button,
        click=click,
        poll_seconds=poll_seconds,
    )
    # Never upgrade infrastructure/cleanup/uncertainty failures to PASS solely
    # because the application token matched.
    failure_outcomes = {
        "ENV",
        "COLLISION",
        "ADMISSION_REFUSED",
        "TIMEOUT",
        "CLEANUP-FAIL",
        "UNCERTAIN-HALT",
        "CAPTURE_CEILING",
        "COMMUNICATIONS_LOST",
        "NOT_STARTED",
    }
    if ev.outcome in failure_outcomes:
        return ev

    if ev.stdout_raw or ev.rc is not None:
        normalised = normalise_amiga_dos_stdout(ev.stdout_raw)
        ev.normalised_stdout = normalised
        if normalised == APP_TOKEN and ev.rc == 0 and ev.outcome == "PASS":
            # Echo-route already reported PASS (cleanup verified); retarget reason.
            ev.oracle_ok = True
            ev.reason = "app token satisfied; staging cleaned"
        elif normalised == APP_TOKEN and ev.rc == 0:
            # Token matched but route did not finish cleanly — keep route outcome.
            ev.oracle_ok = False
            ev.reason = (
                f"app token matched but route outcome {ev.outcome!r} "
                f"prevents success: {ev.reason}"
            )
        else:
            ev.outcome = "ORACLE_FAIL"
            ev.oracle_ok = False
            ev.reason = f"app token mismatch: got {normalised!r} rc={ev.rc}"
    return ev
