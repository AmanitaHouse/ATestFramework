"""Offline regressions: Shell task-termination is capability-aware."""

from __future__ import annotations

from typing import Any

import pytest

from atestframework.adapt.amigent.echo_shell_route_admission import (
    RC_PATH,
    SCRIPT_PATH,
    STAGING_DIR,
    STDOUT_PATH,
)
from atestframework.adapt.amigent.echo_shell_route_runner import run_echo_shell_route
from atestframework.amiga_dos_oracle import ORACLE_COMMAND_ABSOLUTE, ORACLE_STDOUT


class _FakeScreen:
    def __init__(self) -> None:
        self.lines = ["1.RAM:> "]
        self.shell_present = True
        self.typed: list[str] = []

    def render(self) -> str:
        return "\n".join(self.lines) + "\n"

    def type_text(self, text: str) -> None:
        self.typed.append(text)
        if self.lines and self.lines[-1].startswith("1.RAM:>"):
            self.lines[-1] = f"1.RAM:> {text}"
        else:
            self.lines.append(f"1.RAM:> {text}")

    def key(self, combo: str) -> None:
        if combo == "backspace" and self.lines:
            line = self.lines[-1]
            if line.startswith("1.RAM:> ") and len(line) > len("1.RAM:> "):
                self.lines[-1] = line[:-1]
            return
        if combo != "return":
            return
        cmd = ""
        if self.lines and self.lines[-1].startswith("1.RAM:>"):
            cmd = self.lines[-1][len("1.RAM:> ") :].strip()
            self.lines.append(f"1.RAM:> {cmd}")
            self.lines.append("1.RAM:> ")
        if cmd == "EndShell":
            self.shell_present = False


def _helpers(
    screen: _FakeScreen,
    *,
    files: dict[str, str],
    task_rows: list[str],
    staging_ready: bool = False,
):
    state = {"staging": staging_ready}

    def list_dir(path: str) -> list[dict[str, str]]:
        if path.rstrip("/") == "RAM:":
            if state["staging"] or any(
                k.startswith(STAGING_DIR) for k in files
            ):
                # Only report collision drawer when intentionally seeded.
                if state.get("collision"):
                    return [{"name": "atest-apollo-behav"}]
            return []
        if path.rstrip("/") == STAGING_DIR.rstrip("/"):
            out = []
            for key in files:
                if key.startswith(STAGING_DIR):
                    out.append({"name": key.rsplit("/", 1)[-1]})
            return out
        return []

    def mkdir(path: str) -> None:
        if path.rstrip("/") == STAGING_DIR.rstrip("/"):
            state["staging"] = True

    def put_bytes(data: bytes, path: str) -> None:
        files[path] = data.decode("iso-8859-1", errors="replace")
        state["staging"] = True

    def delete(path: str) -> None:
        files.pop(path, None)
        for key in list(files):
            if key.startswith(path.rstrip("/")):
                files.pop(key, None)
        if path.rstrip("/") == STAGING_DIR.rstrip("/"):
            state["staging"] = False

    def read_text(path: str) -> str:
        return files[path]

    def ui_tree() -> list[dict[str, Any]]:
        if not screen.shell_present:
            return [
                {
                    "kind": "window",
                    "title": "Workbench",
                    "x": 0,
                    "y": 0,
                    "w": 100,
                    "h": 20,
                }
            ]
        return [
            {
                "kind": "window",
                "title": "Shell",
                "active": True,
                "x": 10,
                "y": 10,
                "w": 200,
                "h": 100,
            }
        ]

    def tasks() -> list[str]:
        return list(task_rows)

    return {
        "list_dir": list_dir,
        "mkdir": mkdir,
        "put_bytes": put_bytes,
        "delete": delete,
        "read_text": read_text,
        "ui_tree": ui_tree,
        "screen_text": screen.render,
        "type_text": screen.type_text,
        "key": screen.key,
        "tasks": tasks,
        "click": lambda *a, **k: None,
        "state": state,
    }


@pytest.fixture(autouse=True)
def _amigent_testing(monkeypatch):
    monkeypatch.setenv("AMIGENT_TESTING", "1")


def test_confined_route_without_task_requirement_allows_missing_tasks():
    screen = _FakeScreen()
    files: dict[str, str] = {}
    h = _helpers(screen, files=files, task_rows=["T\tx\tShell\t\tprocess"])
    ev = run_echo_shell_route(
        command=ORACLE_COMMAND_ABSOLUTE,
        list_dir=h["list_dir"],
        mkdir=h["mkdir"],
        put_bytes=h["put_bytes"],
        delete=h["delete"],
        ui_tree=h["ui_tree"],
        screen_text=h["screen_text"],
        type_text=h["type_text"],
        key=h["key"],
        read_text=h["read_text"],
        click=h["click"],
        tasks=None,
        require_shell_task_termination=False,
        poll_seconds=2.0,
    )
    # Must not fail closed solely because tasks() capability is absent.
    assert ev.outcome != "ENV"


def test_require_task_termination_needs_tasks_callback():
    screen = _FakeScreen()
    files: dict[str, str] = {}
    h = _helpers(screen, files=files, task_rows=[])
    ev = run_echo_shell_route(
        command=ORACLE_COMMAND_ABSOLUTE,
        list_dir=h["list_dir"],
        mkdir=h["mkdir"],
        put_bytes=h["put_bytes"],
        delete=h["delete"],
        ui_tree=h["ui_tree"],
        screen_text=h["screen_text"],
        type_text=h["type_text"],
        key=h["key"],
        read_text=h["read_text"],
        click=h["click"],
        tasks=None,
        require_shell_task_termination=True,
        poll_seconds=1.0,
    )
    assert ev.outcome == "ENV"
    assert "tasks()" in ev.reason


def test_require_task_termination_fails_if_shell_task_remains():
    screen = _FakeScreen()
    # Pre-seed capture artefacts so Execute wait succeeds quickly after put.
    files = {
        SCRIPT_PATH: "script",
        STDOUT_PATH: ORACLE_STDOUT,
        RC_PATH: "0",
    }
    task_rows = ["T\t078aaaaa\tShell\t\tprocess\t0\twait"]
    h = _helpers(screen, files=files, task_rows=task_rows, staging_ready=True)

    def put_bytes(data: bytes, path: str) -> None:
        files[path] = data.decode("iso-8859-1", errors="replace")

    def tasks() -> list[str]:
        return list(task_rows)

    ev = run_echo_shell_route(
        command=ORACLE_COMMAND_ABSOLUTE,
        list_dir=h["list_dir"],
        mkdir=h["mkdir"],
        put_bytes=put_bytes,
        delete=h["delete"],
        ui_tree=h["ui_tree"],
        screen_text=h["screen_text"],
        type_text=h["type_text"],
        key=h["key"],
        read_text=h["read_text"],
        click=h["click"],
        tasks=tasks,
        require_shell_task_termination=True,
        poll_seconds=2.0,
    )
    assert ev.outcome == "CLEANUP-FAIL"
    assert "task" in ev.reason.lower() or "terminated" in ev.reason.lower()
