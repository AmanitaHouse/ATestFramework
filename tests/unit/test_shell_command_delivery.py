"""Regressions for Shell command-delivery infrastructure failures."""

from __future__ import annotations

import pytest

from atestframework.adapt.amigent.shell_command_delivery import (
    ShellCommandDeliveryError,
    ShellSubmissionState,
    classify_shell_submission,
    command_visible_as_typed,
    deliver_shell_command,
    interactive_shell_active_commands,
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


def test_pending_command_ignores_workbench_and_notes_below_shell_window():
    rendered = (
        "window 'ATEST' 07839fec (0,11 640x100) active\n"
        "  (4,12) ATEST\n"
        "  (4,30) 3.System:> cd RAM:\n"
        "  (4,38) 3.Ram Disk:> C:Execute RAM:atest-apollo-behav/run\n"
        "window '' 07832c44 (0,11 640x245)\n"
        "  (25,108) System\n"
        "note: text drawn as pictures\n"
    )
    assert pending_command_body(rendered) == "C:Execute RAM:atest-apollo-behav/run"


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


def test_lost_return_detected_without_duplicate_submit():
    """Return pressed once, command stays pending on idle Shell → fails without retry."""
    state = {"screen": "1.RAM:> \n", "keys": []}

    def screen_text() -> str:
        return state["screen"]

    def type_text(text: str) -> None:
        head = "1.RAM:> "
        body = pending_command_body(state["screen"]) or ""
        state["screen"] = head + body + text + "\n"

    def key(combo: str) -> None:
        state["keys"].append(combo)
        if combo == "return":
            # Simulate lost Return: leave command pending.
            return
        if combo == "backspace":
            body = pending_command_body(state["screen"]) or ""
            state["screen"] = "1.RAM:> " + body[:-1] + "\n"

    idle_tasks = ["T\t078d1da8\tShell Process\t\tprocess\t0\twait\t3200"]

    with pytest.raises(ShellCommandDeliveryError, match="lost Return"):
        deliver_shell_command(
            command="C:Execute RAM:atest-apollo-behav/run",
            type_text=type_text,
            key=key,
            screen_text=screen_text,
            settle_after_return=0.0,
            observe_execution_state=lambda: "pending",
            tasks=lambda: idle_tasks,
        )
    # Exactly one Return keystroke; never retried with Enter or second Return.
    assert state["keys"] == ["return"]


def test_active_redirected_execute_not_misclassified_as_lost_return():
    """Redirected C:Execute leaves last displayed prompt unchanged while executing."""
    rendered_during_exec = (
        "window 'ATEST' 07839fec (0,11 640x100) active\n"
        "  (4,30) 3.System:> cd RAM:\n"
        "  (4,38) 3.Ram Disk:> C:Execute RAM:atest-apollo-behav/run\n"
        "window '' 07832c44 (0,11 640x245)\n"
        "  (25,108) System\n"
        "note: text drawn as pictures\n"
    )
    keys: list[str] = []
    state = {
        "screen": (
            "window 'ATEST' 07839fec (0,11 640x100) active\n"
            "  (4,30) 3.System:> cd RAM:\n"
            "  (4,38) 3.Ram Disk:> \n"
        )
    }

    def screen_text() -> str:
        return state["screen"]

    def type_text(text: str) -> None:
        state["screen"] = (
            "window 'ATEST' 07839fec (0,11 640x100) active\n"
            "  (4,30) 3.System:> cd RAM:\n"
            f"  (4,38) 3.Ram Disk:> {text}\n"
        )

    def key(combo: str) -> None:
        keys.append(combo)
        if combo == "return":
            # Redirected command executes silently: screen prompt line looks identical!
            state["screen"] = rendered_during_exec

    # Case 1: staging stdout probe indicates active execution
    res = deliver_shell_command(
        command="C:Execute RAM:atest-apollo-behav/run",
        type_text=type_text,
        key=key,
        screen_text=screen_text,
        settle_after_return=0.0,
        observe_execution_state=lambda: "active",
    )
    assert res.submission_state == ShellSubmissionState.ACTIVE_EXECUTION
    assert keys == ["return"]

    # Case 2: tasks() shows Shell Process executing foreground command
    state["screen"] = (
        "window 'ATEST' 07839fec (0,11 640x100) active\n"
        "  (4,30) 3.System:> cd RAM:\n"
        "  (4,38) 3.Ram Disk:> \n"
    )
    keys.clear()
    active_tasks = [
        "T\t0784c7f8\tBackground CLI\tC:amigentd\tprocess\t2\twait",
        "T\t078d1da8\tShell Process\tRAM:atest-apollo-behav/demo_app\tprocess\t0\twait",
    ]
    res2 = deliver_shell_command(
        command="C:Execute RAM:atest-apollo-behav/run",
        type_text=type_text,
        key=key,
        screen_text=screen_text,
        settle_after_return=0.0,
        observe_execution_state=lambda: "pending",
        tasks=lambda: active_tasks,
    )
    assert res2.submission_state == ShellSubmissionState.ACTIVE_EXECUTION
    assert keys == ["return"]


def test_classify_shell_submission_distinguishes_all_three_states():
    pre = "window 'ATEST' 1 (0,11 640x100) active\n  (4,38) 3.Ram Disk:> C:Execute RAM:atest-apollo-behav/run\n"
    same_screen = pre + "window '' 2 (0,11 640x245)\n  (25,108) System\n"
    done_screen = pre + "  (4,46) 3.Ram Disk:>\n"

    st_pending, _ = classify_shell_submission(
        command="C:Execute RAM:atest-apollo-behav/run",
        screen_before_return=pre,
        screen_after_return=same_screen,
        execution_probe_state="pending",
        task_rows=["T\t1\tShell Process\t\tprocess\t0\twait"],
    )
    assert st_pending == ShellSubmissionState.PENDING_INPUT

    st_active, _ = classify_shell_submission(
        command="C:Execute RAM:atest-apollo-behav/run",
        screen_before_return=pre,
        screen_after_return=same_screen,
        execution_probe_state="pending",
        task_rows=["T\t1\tShell Process\tC:Wait\tprocess\t0\twait"],
    )
    assert st_active == ShellSubmissionState.ACTIVE_EXECUTION

    st_done, _ = classify_shell_submission(
        command="C:Execute RAM:atest-apollo-behav/run",
        screen_before_return=pre,
        screen_after_return=done_screen,
        execution_probe_state="completed",
        task_rows=["T\t1\tShell Process\t\tprocess\t0\twait"],
    )
    assert st_done == ShellSubmissionState.COMPLETED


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
    assert "EndShellEndShell" not in state["screen"]


def test_stale_output_not_confused_with_pending_command():
    stale = (
        "1.RAM:> C:Echo ATEST_ORACLE_OK\n"
        "ATEST_ORACLE_OK\n"
        "1.RAM:> \n"
    )
    assert is_command_line_empty(stale)
    assert oracle_output_line_present(stale, "ATEST_ORACLE_OK")
    assert not command_visible_as_typed(stale, "C:Echo ATEST_ORACLE_OK")


def test_amigentd_background_cli_is_not_interactive_shell():
    rows = [
        "T\t0784c7f8\tBackground CLI\tC:amigentd\tprocess\t2\twait\t4096",
        "T\t078d8170\tWorkbench\tWorkbench\tprocess\t1\twait\t6000",
    ]
    assert interactive_shell_task_rows(rows) == []
    assert interactive_shell_active_commands(rows) == []
    assert not shell_process_present(rows)
    rows2 = rows + ["T\t078aaaaa\tShell Process\tC:Wait\tprocess\t0\twait\t4000"]
    assert shell_process_present(rows2)
    assert interactive_shell_active_commands(rows2) == ["C:Wait"]


def test_successful_delivery_clears_pending_and_allows_endshell_window_close():
    state = {"screen": "1.RAM:> \n"}

    def screen_text() -> str:
        return state["screen"]

    def type_text(text: str) -> None:
        body = pending_command_body(state["screen"]) or ""
        state["screen"] = "1.RAM:> " + body + text + "\n"

    def key(combo: str) -> None:
        if combo == "return":
            # EndShell closes window — no prompts remain on screen.
            state["screen"] = "window '' 07832c44 (0,11 640x245) active\n  (25,108) System\n"

    result = deliver_shell_command(
        command="EndShell",
        type_text=type_text,
        key=key,
        screen_text=screen_text,
        settle_after_return=0.0,
        allow_window_close=True,
    )
    assert result.command == "EndShell"
    assert result.submission_state == ShellSubmissionState.COMPLETED
