"""Regressions for Shell command-delivery infrastructure failures."""

from __future__ import annotations

import pytest

from atestframework.adapt.amigent.shell_command_delivery import (
    ShellCommandDeliveryError,
    command_visible_as_typed,
    deliver_shell_command,
    interactive_shell_task_rows,
    is_command_line_empty,
    looks_concatenated,
    oracle_output_line_present,
    pending_command_body,
    shell_process_present,
    typed_command_is_not_execution_evidence,
)


def test_detects_endshell_concatenation():
    assert looks_concatenated("EndShellEndShell", "EndShell")
    assert looks_concatenated("cd RAM:EndShell", "EndShell")
    assert not looks_concatenated("EndShell", "EndShell")


def test_pending_command_and_empty_line():
    screen = "Workbench Screen\n1.RAM:> \n"
    assert is_command_line_empty(screen)
    assert pending_command_body(screen) == ""
    screen2 = "1.RAM:> EndShell\n"
    assert pending_command_body(screen2) == "EndShell"
    assert command_visible_as_typed(screen2, "EndShell")


def test_typed_oracle_is_not_execution_evidence():
    typed = "1.RAM:> C:Echo ATEST_ORACLE_OK\n"
    assert typed_command_is_not_execution_evidence(
        typed, "C:Echo ATEST_ORACLE_OK", "ATEST_ORACLE_OK"
    )
    executed = (
        "1.RAM:> C:Echo ATEST_ORACLE_OK\n"
        "ATEST_ORACLE_OK\n"
        "1.RAM:> \n"
    )
    assert oracle_output_line_present(executed, "ATEST_ORACLE_OK")
    assert not typed_command_is_not_execution_evidence(
        executed, "C:Echo ATEST_ORACLE_OK", "ATEST_ORACLE_OK"
    )


def test_lost_return_detected():
    """Return pressed but command remains pending → infrastructure failure."""
    state = {"screen": "1.RAM:> \n", "returns": 0}

    def screen_text() -> str:
        return state["screen"]

    def type_text(text: str) -> None:
        head = "1.RAM:> "
        body = pending_command_body(state["screen"]) or ""
        state["screen"] = head + body + text + "\n"

    def key(combo: str) -> None:
        if combo == "return":
            state["returns"] += 1
            # Simulate lost Return: leave command pending.
            return
        if combo == "backspace":
            body = pending_command_body(state["screen"]) or ""
            state["screen"] = "1.RAM:> " + body[:-1] + "\n"

    with pytest.raises(ShellCommandDeliveryError, match="lost Return"):
        deliver_shell_command(
            command="EndShell",
            type_text=type_text,
            key=key,
            screen_text=screen_text,
            settle_after_return=0.0,
        )
    assert state["returns"] == 1


def test_refuses_append_onto_unsubmitted_line():
    state = {"screen": "1.RAM:> EndShell\n"}

    def screen_text() -> str:
        return state["screen"]

    def type_text(text: str) -> None:
        body = pending_command_body(state["screen"]) or ""
        state["screen"] = "1.RAM:> " + body + text + "\n"

    def key(combo: str) -> None:
        if combo == "backspace":
            body = pending_command_body(state["screen"]) or ""
            state["screen"] = "1.RAM:> " + body[:-1] + "\n"

    with pytest.raises(ShellCommandDeliveryError, match="unsubmitted command"):
        deliver_shell_command(
            command="EndShell",
            type_text=type_text,
            key=key,
            screen_text=screen_text,
            settle_after_return=0.0,
        )
    # Must not have appended to produce EndShellEndShell.
    assert "EndShellEndShell" not in state["screen"]


def test_stale_output_not_confused_with_pending_command():
    stale = (
        "1.RAM:> C:Echo ATEST_ORACLE_OK\n"
        "ATEST_ORACLE_OK\n"
        "1.RAM:> \n"
    )
    assert is_command_line_empty(stale)
    assert oracle_output_line_present(stale, "ATEST_ORACLE_OK")
    # New command must still be verified as pending body, not stale history.
    assert not command_visible_as_typed(stale, "C:Echo ATEST_ORACLE_OK")


def test_amigentd_background_cli_is_not_interactive_shell():
    rows = [
        "T\t0784c7f8\tBackground CLI\tC:amigentd\tprocess\t2\twait\t4096",
        "T\t078d8170\tWorkbench\tWorkbench\tprocess\t1\twait\t6000",
    ]
    assert interactive_shell_task_rows(rows) == []
    assert not shell_process_present(rows)
    rows2 = rows + ["T\t078aaaaa\tShell\t\tprocess\t0\twait\t4000"]
    assert shell_process_present(rows2)


def test_successful_delivery_clears_pending():
    state = {"screen": "1.RAM:> \n"}

    def screen_text() -> str:
        return state["screen"]

    def type_text(text: str) -> None:
        body = pending_command_body(state["screen"]) or ""
        state["screen"] = "1.RAM:> " + body + text + "\n"

    def key(combo: str) -> None:
        if combo == "return":
            # Command executes: history keeps text but new empty prompt.
            prev = pending_command_body(state["screen"]) or ""
            state["screen"] = f"1.RAM:> {prev}\n1.RAM:> \n"
        if combo == "backspace":
            body = pending_command_body(state["screen"]) or ""
            state["screen"] = "1.RAM:> " + body[:-1] + "\n"

    result = deliver_shell_command(
        command="EndShell",
        type_text=type_text,
        key=key,
        screen_text=screen_text,
        settle_after_return=0.0,
    )
    assert result.command == "EndShell"
    assert is_command_line_empty(state["screen"])
