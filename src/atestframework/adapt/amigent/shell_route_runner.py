"""Host runner for one autonomous Shell-route standalone session.

Requires AMIGENT_TESTING=1. No classic amiga_exec. Human is not in the loop.
"""

from __future__ import annotations

import hashlib
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from atestframework.adapt.amigent.shell_route_admission import (
    APPROVED_PATH,
    HARNESS_PATH,
    INVOKE_COMMAND,
    LOAD_DIR,
    NAMESPACE,
    RESULT_PATH,
    SHELL_ROUTE_RESULT_MAX_BYTES,
    WRITER_PATH,
    assess_shell_route_op,
)


@dataclass
class ShellRouteEvidence:
    steps: list[dict[str, Any]] = field(default_factory=list)
    result_text: str = ""
    outcome: str = "NOT_STARTED"
    reason: str = ""


class ShellRouteHalt(Exception):
    def __init__(self, outcome: str, reason: str):
        super().__init__(reason)
        self.outcome = outcome
        self.reason = reason


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _require(step: str, op: str, args: dict[str, Any]) -> None:
    d = assess_shell_route_op(step, op, args)
    if not d.admitted:
        raise ShellRouteHalt("ADMISSION_REFUSED", d.reason)


@dataclass
class TipArtefacts:
    harness: Path
    writer: Path
    approved: Path
    harness_sha256: str
    writer_sha256: str
    harness_size: int
    writer_size: int


def load_tip(
    harness: Path,
    writer: Path,
    approved: Path,
    *,
    expect_harness_sha: str,
    expect_writer_sha: str,
    expect_harness_size: int,
    expect_writer_size: int,
) -> TipArtefacts:
    hs, ws = _sha256(harness), _sha256(writer)
    if harness.stat().st_size != expect_harness_size or hs != expect_harness_sha:
        raise ShellRouteHalt("DIGEST_MISMATCH", "harness digest/size mismatch")
    if writer.stat().st_size != expect_writer_size or ws != expect_writer_sha:
        raise ShellRouteHalt("DIGEST_MISMATCH", "writer digest/size mismatch")
    return TipArtefacts(
        harness=harness,
        writer=writer,
        approved=approved,
        harness_sha256=hs,
        writer_sha256=ws,
        harness_size=expect_harness_size,
        writer_size=expect_writer_size,
    )


def _entry_names(listing: Any) -> set[str]:
    if isinstance(listing, str):
        names = set()
        for line in listing.splitlines():
            line = line.strip()
            if not line:
                continue
            # AmiGent list lines vary; take last path-like token
            names.add(line.split()[-1].rstrip("/"))
        return names
    if isinstance(listing, list):
        out = set()
        for item in listing:
            if isinstance(item, dict) and "name" in item:
                out.add(str(item["name"]))
            else:
                out.add(str(item))
        return out
    return set()


def run_shell_route(
    *,
    tip: TipArtefacts,
    list_ram: Callable[[], Any],
    mkdir: Callable[[str], Any],
    put: Callable[[str, str], Any],
    delete: Callable[[str], Any],
    ui_tree: Callable[[], Any],
    screen_text: Callable[..., str],
    type_text: Callable[[str], Any],
    key: Callable[[str], Any],
    read_text: Callable[[str], str],
    shell_title_substr: str = "ATEST",
    poll_seconds: float = 120.0,
) -> ShellRouteEvidence:
    """Execute the sealed sequence using injected AmiGent-compatible callables."""
    if os.environ.get("AMIGENT_TESTING") != "1":
        raise ShellRouteHalt("ENV", "AMIGENT_TESTING=1 required")

    ev = ShellRouteEvidence()

    def note(step: str, op: str, detail: str = "") -> None:
        ev.steps.append({"step": step, "op": op, "detail": detail})

    try:
        _require("P0_list_ram", "amiga_list", {"path": "RAM:", "recursive": False})
        listing = list_ram()
        names = _entry_names(listing)
        note("P0_list_ram", "amiga_list", f"names={sorted(names)}")
        if "atest-apollo-load" in names or "atest-apollo-standalone" in names:
            raise ShellRouteHalt("COLLISION", "pre-existing load or namespace on RAM:")

        _require("S1_mkdir_load", "amiga_mkdir", {"path": LOAD_DIR})
        mkdir(LOAD_DIR)
        note("S1_mkdir_load", "amiga_mkdir")

        _require("S2_put_harness", "amiga_put", {"amiga_path": HARNESS_PATH})
        put(str(tip.harness), HARNESS_PATH)
        note("S2_put_harness", "amiga_put")

        _require("S3_put_writer", "amiga_put", {"amiga_path": WRITER_PATH})
        put(str(tip.writer), WRITER_PATH)
        note("S3_put_writer", "amiga_put")

        _require("S4_put_approved", "amiga_put", {"amiga_path": APPROVED_PATH})
        put(str(tip.approved), APPROVED_PATH)
        note("S4_put_approved", "amiga_put")

        _require("U0_ui_tree", "amiga_ui_tree", {"pictures": False})
        tree = ui_tree()
        note("U0_ui_tree", "amiga_ui_tree", str(tree)[:500])

        _require("U1_verify_shell", "amiga_ui_tree", {"pictures": False})
        windows = []
        if isinstance(tree, list):
            # amiga_ui_tree MCP returns [text] or [text, image]; runner injects parsed windows
            windows = [i for i in tree if isinstance(i, dict) and i.get("kind") == "window"]
        shell = next(
            (
                w
                for w in windows
                if shell_title_substr.lower() in str(w.get("title", "")).lower()
                and w.get("active")
            ),
            None,
        )
        if shell is None:
            # second look
            tree2 = ui_tree()
            windows = [i for i in tree2 if isinstance(i, dict) and i.get("kind") == "window"]
            shell = next(
                (
                    w
                    for w in windows
                    if shell_title_substr.lower() in str(w.get("title", "")).lower()
                ),
                None,
            )
        if shell is None:
            raise ShellRouteHalt("UNCERTAIN-HALT", "verified Shell window not identified")
        note("U1_verify_shell", "amiga_ui_tree", f"shell={shell.get('title')}")

        _require(
            "I1_type_command_no_return",
            "amiga_type",
            {"text": INVOKE_COMMAND, "settle": 0},
        )
        type_text(INVOKE_COMMAND)
        note("I1_type_command_no_return", "amiga_type")

        _require("I2_verify_command_on_screen", "amiga_screen_text", {})
        text = screen_text()
        if INVOKE_COMMAND not in text and HARNESS_PATH not in text:
            raise ShellRouteHalt(
                "UNCERTAIN-HALT",
                "typed command not observed in Shell screen_text before Return",
            )
        note("I2_verify_command_on_screen", "amiga_screen_text", "command observed")

        _require("I3_key_return_once", "amiga_key", {"combo": "return"})
        key("return")
        note("I3_key_return_once", "amiga_key", "return")

        _require("O1_read_result", "amiga_read_text", {"path": RESULT_PATH})
        deadline = time.monotonic() + poll_seconds
        body = ""
        while time.monotonic() < deadline:
            try:
                body = read_text(RESULT_PATH)
            except Exception:
                body = ""
            if body and ("ALL PASS" in body or "FAIL-STOP" in body or "UNCERTAIN" in body):
                break
            time.sleep(1.0)
        if not body:
            raise ShellRouteHalt("UNCERTAIN-HALT", "result file not readable in time")
        raw = body.encode("iso-8859-1", errors="replace")
        if len(raw) > SHELL_ROUTE_RESULT_MAX_BYTES:
            raise ShellRouteHalt(
                "BUDGET",
                f"result exceeds finite budget {SHELL_ROUTE_RESULT_MAX_BYTES}",
            )
        ev.result_text = body
        note("O1_read_result", "amiga_read_text", f"bytes={len(raw)}")

        if "ALL PASS" not in body or "cleanup ok: namespace absent" not in body:
            raise ShellRouteHalt("FAIL-STOP", "harness did not report ALL PASS + cleanup ok")

        for path in (RESULT_PATH, HARNESS_PATH, WRITER_PATH, APPROVED_PATH, LOAD_DIR):
            _require("C1_cleanup_load", "amiga_delete", {"path": path})
            try:
                delete(path)
            except Exception as exc:  # noqa: BLE001
                raise ShellRouteHalt("CLEANUP-FAIL", f"delete {path}: {exc}") from exc
        note("C1_cleanup_load", "amiga_delete")

        _require("C2_list_verify", "amiga_list", {"path": "RAM:", "recursive": False})
        after = _entry_names(list_ram())
        note("C2_list_verify", "amiga_list", f"names={sorted(after)}")
        if "atest-apollo-load" in after or "atest-apollo-standalone" in after:
            raise ShellRouteHalt("CLEANUP-FAIL", "load or namespace still present")

        ev.outcome = "ALL_PASS"
        ev.reason = "autonomous Shell-route complete"
        return ev
    except ShellRouteHalt as halt:
        ev.outcome = halt.outcome
        ev.reason = halt.reason
        return ev
