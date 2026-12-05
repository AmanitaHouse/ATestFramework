"""Confined Shell-route for a locked native micro-application.

Reuses Echo Shell-route staging (NewShell → cwd RAM: → C:Execute → EndShell)
but puts a host binary and an Execute script that invokes it. No amiga_exec.
"""
from __future__ import annotations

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
    if ev.stdout_raw or ev.rc is not None:
        normalised = normalise_amiga_dos_stdout(ev.stdout_raw)
        ev.normalised_stdout = normalised
        if normalised == APP_TOKEN and ev.rc == 0:
            ev.outcome = "PASS"
            ev.oracle_ok = True
            ev.reason = "app token satisfied; staging cleaned"
        elif ev.outcome not in {
            "ENV",
            "COLLISION",
            "ADMISSION_REFUSED",
            "TIMEOUT",
            "CLEANUP-FAIL",
            "UNCERTAIN-HALT",
            "CAPTURE_CEILING",
            "COMMUNICATIONS_LOST",
        }:
            ev.outcome = "ORACLE_FAIL"
            ev.oracle_ok = False
            ev.reason = f"app token mismatch: got {normalised!r} rc={ev.rc}"
    return ev
