"""Reliable Amiga Shell command-line delivery (test infrastructure).

Prevents lost-Return / concatenated-command failures such as typing EndShell
twice onto an unsubmitted line (``EndShellEndShell``), and avoids false
``lost Return`` diagnosis during redirected-output ``C:Execute`` runs by
classifying actual target state into:

- ``pending_input``: command still sitting unsubmitted on an idle Shell prompt
- ``active_execution``: command submitted and currently executing (staging output
  open/present, active Shell CLI command in ``tasks()``, or live output rows)
- ``completed``: new empty/changed prompt, completed staging markers, or closed
  Shell window (when ``allow_window_close=True``)

Never retries with a second Return / Enter on ambiguous prompt output, so
duplicate submission cannot occur.
Seeing oracle text inside a *typed* command is never treated as execution
evidence.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable


class ShellCommandDeliveryError(RuntimeError):
    """Command-line delivery or postcondition failure."""


class ShellSubmissionState(str, Enum):
    PENDING_INPUT = "pending_input"
    ACTIVE_EXECUTION = "active_execution"
    COMPLETED = "completed"
    UNEXPECTED = "unexpected"


_PROMPT_RE = re.compile(
    r"^(?P<head>.*?[0-9A-Za-z\.].*?>)\s*(?P<body>.*)$"
)
_WINDOW_HDR_RE = re.compile(r"^window\s+'(?P<title>[^']*)'", re.IGNORECASE)
_POS_PREFIX_RE = re.compile(r"^\(\d+,\d+\)\s+")


def _shell_window_lines(screen_text: str) -> list[str]:
    """Extract visible lines of the Shell/ATEST window if structured, else all lines."""
    raw_lines = [ln.rstrip("\r") for ln in (screen_text or "").splitlines()]
    if not any(_WINDOW_HDR_RE.match(ln.strip()) for ln in raw_lines):
        return [ln.strip() for ln in raw_lines if ln.strip()]

    sections: list[tuple[str, bool, list[str]]] = []
    cur_title: str | None = None
    cur_active = False
    cur_lines: list[str] = []
    for raw in raw_lines:
        stripped = raw.strip()
        if not stripped:
            continue
        m = _WINDOW_HDR_RE.match(stripped)
        if m:
            if cur_title is not None:
                sections.append((cur_title, cur_active, cur_lines))
            cur_title = m.group("title")
            cur_active = " active" in stripped.lower()
            cur_lines = []
            continue
        if stripped.startswith("note:") or stripped.startswith("..."):
            continue
        if cur_title is not None:
            cur_lines.append(_POS_PREFIX_RE.sub("", stripped))
    if cur_title is not None:
        sections.append((cur_title, cur_active, cur_lines))

    hints = ("shell", "cli", "atest")
    shell_sections = [
        s for s in sections if any(h in s[0].lower() for h in hints)
    ]
    chosen = (
        [s for s in shell_sections if s[1]]
        or shell_sections
        or [s for s in sections if any(_PROMPT_RE.match(l) for l in s[2])]
    )
    if not chosen:
        return []
    return chosen[0][2]


def prompt_lines(screen_text: str) -> list[tuple[str, str]]:
    """Return (prompt_head, body) for lines that look like Shell prompts."""
    out: list[tuple[str, str]] = []
    for line in _shell_window_lines(screen_text):
        if ">" not in line:
            continue
        m = _PROMPT_RE.match(line.strip())
        if not m:
            continue
        out.append((m.group("head"), m.group("body")))
    return out


def pending_command_body(screen_text: str) -> str | None:
    """Body of the last prompt line, or None if no prompt found."""
    lines = prompt_lines(screen_text)
    if not lines:
        return None
    return lines[-1][1]


def is_command_line_empty(screen_text: str) -> bool:
    body = pending_command_body(screen_text)
    return body is not None and body.strip() == ""


def looks_concatenated(pending: str, intended: str) -> bool:
    """True when pending appears to be intended appended to leftover text."""
    p = (pending or "").strip()
    i = (intended or "").strip()
    if not p or not i:
        return False
    if p == i:
        return False
    if p.endswith(i) and len(p) > len(i):
        return True
    if i in p and p != i:
        # e.g. EndShellEndShell
        if p.count(i) >= 2:
            return True
        if p.replace(i, "", 1).find(i) >= 0:
            return True
        # leftover+intended without separator
        if p.endswith(i) and p[: -len(i)].rstrip() != "":
            return True
    return False


def command_visible_as_typed(screen_text: str, command: str) -> bool:
    """True when the exact command is the pending prompt body (not history alone)."""
    body = pending_command_body(screen_text)
    return body is not None and body.strip() == command.strip()


def oracle_output_line_present(screen_text: str, oracle_body: str) -> bool:
    """True when a standalone line equals the oracle body (not a typed command)."""
    target = oracle_body.strip()
    for raw in _shell_window_lines(screen_text):
        line = raw.strip()
        if line == target:
            return True
    return False


def typed_command_is_not_execution_evidence(
    screen_text: str, command: str, oracle_token: str
) -> bool:
    """Return True when oracle_token appears only inside the typed command."""
    if oracle_token not in (screen_text or ""):
        return True
    if oracle_output_line_present(screen_text, oracle_token):
        return False
    # Token only as substring of pending or historical command transcript.
    return True


def interactive_shell_task_rows(task_rows: list[str]) -> list[str]:
    """Return rows for interactive Shell/CLI processes only.

    Excludes disposable service CLIs such as ``Background CLI`` running
    ``C:amigentd`` or detached ``SystemTags(..., SYS_Asynch, TRUE)`` processes.
    """
    out: list[str] = []
    for row in task_rows or []:
        parts = str(row).split("\t")
        name = parts[2].strip().lower() if len(parts) > 2 else str(row).lower()
        cli = parts[3].strip().lower() if len(parts) > 3 else ""
        # AmiGent / detached Background CLI is not an interactive Shell.
        if "amigentd" in name or "amigentd" in cli:
            continue
        if name in {"background cli", "backgroundcli"}:
            continue
        if "shell" in name or name in {"cli", "newcli"} or name.startswith("newcli"):
            out.append(str(row))
            continue
        if name.startswith("cli "):
            out.append(str(row))
    return out


def interactive_shell_active_commands(task_rows: list[str]) -> list[str]:
    """Return non-empty CLI commands actively executing in interactive Shells."""
    cmds: list[str] = []
    for row in interactive_shell_task_rows(task_rows):
        parts = str(row).split("\t")
        cli = parts[3].strip() if len(parts) > 3 else ""
        if cli:
            cmds.append(cli)
    return cmds


def shell_process_present(task_rows: list[str]) -> bool:
    """True if tasks() lists an interactive Shell/CLI (not amigentd services)."""
    return bool(interactive_shell_task_rows(task_rows))


def _output_lines_after_command(screen_text: str, command: str) -> list[str]:
    """Return non-prompt lines appearing after the last prompt matching command."""
    lines = _shell_window_lines(screen_text)
    last_idx = -1
    target = command.strip()
    for idx, line in enumerate(lines):
        if ">" not in line:
            continue
        m = _PROMPT_RE.match(line.strip())
        if m and m.group("body").strip() == target:
            last_idx = idx
    if last_idx < 0:
        return []
    trailing: list[str] = []
    for line in lines[last_idx + 1 :]:
        if _PROMPT_RE.match(line.strip()):
            return []
        if line.strip():
            trailing.append(line.strip())
    return trailing


def classify_shell_submission(
    *,
    command: str,
    screen_before_return: str,
    screen_after_return: str,
    execution_probe_state: str | None = None,
    task_rows: list[str] | None = None,
    allow_window_close: bool = False,
) -> tuple[ShellSubmissionState, str]:
    """Classify target state after Return without assuming lost Return from prompt alone.

    Distinguishes:
    - ``COMPLETED``: new empty/different prompt, staging completed, or Shell closed
    - ``ACTIVE_EXECUTION``: staging active, Shell CLI running a command, or live output
    - ``PENDING_INPUT``: command still pending on prompt with no active execution signal
    - ``UNEXPECTED``: concatenation or inconsistent screen/prompt state
    """
    cmd = command.strip()
    pending = pending_command_body(screen_after_return)
    if pending is not None and looks_concatenated(pending, cmd):
        return (
            ShellSubmissionState.UNEXPECTED,
            f"concatenated command after submit: {pending!r}",
        )

    probe = (execution_probe_state or "").strip().lower()
    if probe == "completed":
        return (
            ShellSubmissionState.COMPLETED,
            "execution probe confirmed command completed",
        )

    if pending is None:
        if allow_window_close:
            return (
                ShellSubmissionState.COMPLETED,
                "shell window closed after command",
            )
        if probe == "active":
            return (
                ShellSubmissionState.ACTIVE_EXECUTION,
                "execution probe active while shell prompt absent",
            )
        return (
            ShellSubmissionState.UNEXPECTED,
            "no Shell prompt visible after submit",
        )

    pre_prompts = prompt_lines(screen_before_return)
    after_prompts = prompt_lines(screen_after_return)
    if pending.strip() == "":
        return (
            ShellSubmissionState.COMPLETED,
            "new empty Shell prompt observed",
        )
    if len(after_prompts) > len(pre_prompts) and pending.strip() != cmd:
        return (
            ShellSubmissionState.COMPLETED,
            f"new Shell prompt body observed: {pending!r}",
        )
    if pending.strip() != cmd:
        return (
            ShellSubmissionState.COMPLETED,
            f"prompt body changed after submit: {pending!r}",
        )

    # Prompt line still shows the command — check real target execution state.
    if probe == "active":
        return (
            ShellSubmissionState.ACTIVE_EXECUTION,
            "target staging shows active execution while output is redirected",
        )
    trailing_output = _output_lines_after_command(screen_after_return, cmd)
    if trailing_output:
        return (
            ShellSubmissionState.ACTIVE_EXECUTION,
            f"output lines observed after command: {trailing_output[0]!r}",
        )
    if task_rows is not None:
        active_cmds = interactive_shell_active_commands(task_rows)
        if active_cmds:
            return (
                ShellSubmissionState.ACTIVE_EXECUTION,
                f"interactive Shell task actively executing: {active_cmds!r}",
            )
        return (
            ShellSubmissionState.PENDING_INPUT,
            "command still on prompt and interactive Shell task is idle",
        )

    if probe == "pending":
        return (
            ShellSubmissionState.PENDING_INPUT,
            "command still on prompt and execution probe reports pending",
        )
    return (
        ShellSubmissionState.PENDING_INPUT,
        "command still pending on prompt with no active execution observed",
    )


@dataclass
class DeliveryResult:
    command: str
    screen_before_type: str = ""
    screen_before_return: str = ""
    screen_after_return: str = ""
    submission_state: ShellSubmissionState = ShellSubmissionState.COMPLETED
    notes: list[str] = field(default_factory=list)


def clear_pending_command_line(
    *,
    key: Callable[[str], Any],
    screen_text: Callable[[], str],
    max_backspace: int = 120,
) -> str:
    """Backspace until the pending prompt body is empty. Return final screen."""
    for _ in range(max_backspace):
        text = screen_text()
        body = pending_command_body(text)
        if body is None:
            raise ShellCommandDeliveryError(
                "cannot clear command line: no Shell prompt observed"
            )
        if body.strip() == "":
            return text
        key("backspace")
        time.sleep(0.02)
    text = screen_text()
    if not is_command_line_empty(text):
        raise ShellCommandDeliveryError(
            f"command line still not empty after clear: "
            f"{pending_command_body(text)!r}"
        )
    return text


def focus_shell_window(
    *,
    shell: dict[str, Any],
    click: Callable[..., Any] | None,
) -> None:
    if click is None or not shell:
        raise ShellCommandDeliveryError("cannot focus Shell: click/shell missing")
    click(
        int(shell["x"]) + max(40, int(shell["w"]) // 2),
        int(shell["y"]) + 8,
        "left",
        False,
    )
    time.sleep(0.3)


def deliver_shell_command(
    *,
    command: str,
    type_text: Callable[[str], Any],
    key: Callable[[str], Any],
    screen_text: Callable[[], str],
    shell: dict[str, Any] | None = None,
    click: Callable[..., Any] | None = None,
    require_empty_before: bool = True,
    settle_after_return: float = 0.8,
    post_submit_poll_seconds: float = 1.2,
    refuse_retry_without_clear: bool = True,
    observe_execution_state: Callable[[], str | None] | None = None,
    tasks: Callable[[], list[str]] | None = None,
    allow_window_close: bool = False,
) -> DeliveryResult:
    """Type exactly one command on a clean line, verify, press Return ONCE, classify.

    Never sends a second Return / Enter and never appends onto an unsubmitted
    line. Uses actual target state (``observe_execution_state`` and ``tasks``)
    when available to distinguish pending input from active execution.
    """
    if not command or "\n" in command or "\r" in command:
        raise ShellCommandDeliveryError(f"refusing unsafe command {command!r}")

    if shell is not None:
        focus_shell_window(shell=shell, click=click)

    before = screen_text()
    body = pending_command_body(before)
    if body is None:
        raise ShellCommandDeliveryError("no Shell prompt before typing")
    if body.strip():
        if require_empty_before:
            if looks_concatenated(body, command) or body.strip() == command.strip():
                if refuse_retry_without_clear:
                    raise ShellCommandDeliveryError(
                        "unsubmitted command already on line; refusing to append: "
                        f"{body!r}"
                    )
            clear_pending_command_line(key=key, screen_text=screen_text)
            before = screen_text()
            if not is_command_line_empty(before):
                raise ShellCommandDeliveryError(
                    f"command line not empty before type: "
                    f"{pending_command_body(before)!r}"
                )
        else:
            raise ShellCommandDeliveryError(
                f"command line not empty before type: {body!r}"
            )

    type_text(command)
    time.sleep(0.15)
    pre_return = screen_text()
    if looks_concatenated(pending_command_body(pre_return) or "", command):
        raise ShellCommandDeliveryError(
            "concatenated command detected before Return: "
            f"{pending_command_body(pre_return)!r}"
        )
    if not command_visible_as_typed(pre_return, command):
        raise ShellCommandDeliveryError(
            "exact command not pending before Return: "
            f"expected {command!r}, got {pending_command_body(pre_return)!r}"
        )

    # Re-focus the Shell immediately before single Return submit.
    if shell is not None:
        focus_shell_window(shell=shell, click=click)
        time.sleep(0.1)
    key("return")
    notes = ["delivered_once"]

    initial_wait = max(float(settle_after_return), 0.0)
    if initial_wait > 0:
        time.sleep(initial_wait)

    poll_window = max(float(post_submit_poll_seconds), 0.0) if initial_wait > 0 else 0.0
    deadline = time.monotonic() + poll_window
    after = screen_text()
    state = ShellSubmissionState.PENDING_INPUT
    reason = ""

    while True:
        probe_state = observe_execution_state() if observe_execution_state else None
        task_rows = tasks() if tasks is not None else None
        state, reason = classify_shell_submission(
            command=command,
            screen_before_return=pre_return,
            screen_after_return=after,
            execution_probe_state=probe_state,
            task_rows=task_rows,
            allow_window_close=allow_window_close,
        )
        if state in {
            ShellSubmissionState.COMPLETED,
            ShellSubmissionState.ACTIVE_EXECUTION,
        }:
            notes.append(f"return_confirmed_{state.value}:{reason}")
            return DeliveryResult(
                command=command,
                screen_before_type=before[:2000],
                screen_before_return=pre_return[:2000],
                screen_after_return=after[:2000],
                submission_state=state,
                notes=notes,
            )
        if state == ShellSubmissionState.UNEXPECTED:
            raise ShellCommandDeliveryError(reason)
        if time.monotonic() >= deadline:
            break
        time.sleep(0.25)
        after = screen_text()

    raise ShellCommandDeliveryError(
        f"lost Return: {reason} (pending={pending_command_body(after)!r})"
    )


def confirm_shell_terminated(
    *,
    ui_tree: Callable[[], Any],
    find_shell: Callable[[Any], Any],
    tasks: Callable[[], list[str]],
    window_gone_required: bool = True,
) -> dict[str, Any]:
    """Confirm Shell window absence and no Shell/CLI task remain."""
    tree = ui_tree()
    window = find_shell(tree)
    rows = tasks()
    proc = shell_process_present(rows)
    issues = []
    if window_gone_required and window is not None:
        issues.append("shell_window_still_present")
    if proc:
        issues.append("shell_or_cli_task_still_present")
    return {
        "window_present": window is not None,
        "shell_task_present": proc,
        "ok": not issues,
        "issues": issues,
        "task_sample": [str(r) for r in (rows or [])[:20]],
    }
