"""Reliable Amiga Shell command-line delivery (test infrastructure).

Prevents lost-Return / concatenated-command failures such as typing EndShell
twice onto an unsubmitted line (``EndShellEndShell``).

Seeing oracle text inside a *typed* command is never treated as execution
evidence.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable


class ShellCommandDeliveryError(RuntimeError):
    """Command-line delivery or postcondition failure."""


_PROMPT_RE = re.compile(
    r"^(?P<head>.*?[0-9A-Za-z\.].*?>)\s*(?P<body>.*)$"
)


def prompt_lines(screen_text: str) -> list[tuple[str, str]]:
    """Return (prompt_head, body) for lines that look like Shell prompts."""
    out: list[tuple[str, str]] = []
    for raw in (screen_text or "").splitlines():
        line = raw.rstrip("\r")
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
    for raw in (screen_text or "").splitlines():
        line = raw.strip()
        if line == target:
            return True
        # Prompt line containing only the oracle as body would be wrong evidence
        # for Echo (Echo prints a non-prompt line). Reject prompt-bodied match.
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


@dataclass
class DeliveryResult:
    command: str
    screen_before_type: str = ""
    screen_before_return: str = ""
    screen_after_return: str = ""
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
            # No prompt — cannot safely clear.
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
    refuse_retry_without_clear: bool = True,
) -> DeliveryResult:
    """Type exactly one command on a clean line, verify, Return once, confirm.

    Never appends a second attempt onto an unsubmitted line.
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
            # Clear leftover; if it already looks like a concat of this command, abort.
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

    # Re-focus the Shell immediately before submit; long commands can leave
    # focus ambiguous after typing.
    if shell is not None:
        focus_shell_window(shell=shell, click=click)
        time.sleep(0.1)
    key("return")
    time.sleep(max(float(settle_after_return), 0.8))
    after = screen_text()
    pending = pending_command_body(after)
    notes = ["delivered_once"]
    # Lost Return: exact command still pending on the prompt.
    if pending is not None and pending.strip() == command.strip():
        # One alternate submit key only; still fail closed if unresolved.
        if shell is not None:
            focus_shell_window(shell=shell, click=click)
            time.sleep(0.1)
        key("enter")
        notes.append("enter_retry_after_lost_return")
        time.sleep(max(float(settle_after_return), 0.8))
        after = screen_text()
        pending = pending_command_body(after)
    if pending is not None and pending.strip() == command.strip():
        raise ShellCommandDeliveryError(
            f"lost Return: command still pending after submit: {pending!r}"
        )
    if pending is not None and looks_concatenated(pending, command):
        raise ShellCommandDeliveryError(
            f"concatenated command after failed submit: {pending!r}"
        )
    notes.append("return_confirmed_not_pending")

    return DeliveryResult(
        command=command,
        screen_before_type=before[:2000],
        screen_before_return=pre_return[:2000],
        screen_after_return=after[:2000],
        notes=notes,
    )


def interactive_shell_task_rows(task_rows: list[str]) -> list[str]:
    """Return rows for interactive Shell/CLI processes only.

    Excludes disposable service CLIs such as ``Background CLI`` running
    ``C:amigentd`` — those are infrastructure, not NewShell sessions.
    """
    out: list[str] = []
    for row in task_rows or []:
        parts = str(row).split("\t")
        name = parts[2].strip().lower() if len(parts) > 2 else str(row).lower()
        cli = parts[3].strip().lower() if len(parts) > 3 else ""
        # AmiGent / system background CLI is not an interactive Shell under test.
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


def shell_process_present(task_rows: list[str]) -> bool:
    """True if tasks() lists an interactive Shell/CLI (not amigentd services)."""
    return bool(interactive_shell_task_rows(task_rows))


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
