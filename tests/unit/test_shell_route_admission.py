"""Shell-route exact admission — no classic EXEC, no unrestricted ops."""

from __future__ import annotations

import pytest

from atestframework.adapt.amigent.shell_route_admission import (
    HARNESS_PATH,
    INVOKE_COMMAND,
    assess_shell_route_op,
)
from atestframework.adapt.amigent.shell_route_runner import (
    ShellRouteHalt,
    TipArtefacts,
    run_shell_route,
)


def test_exec_refused():
    d = assess_shell_route_op("I3_key_return_once", "amiga_exec", {"command": "Echo"})
    assert not d.admitted


def test_type_must_be_exact_without_return():
    d = assess_shell_route_op(
        "I1_type_command_no_return",
        "amiga_type",
        {"text": INVOKE_COMMAND + "\n", "settle": 0},
    )
    assert not d.admitted
    d2 = assess_shell_route_op(
        "I1_type_command_no_return",
        "amiga_type",
        {"text": INVOKE_COMMAND, "settle": 0},
    )
    assert d2.admitted


def test_return_only_once_combo():
    d = assess_shell_route_op("I3_key_return_once", "amiga_key", {"combo": "return"})
    assert d.admitted
    d2 = assess_shell_route_op("I3_key_return_once", "amiga_key", {"combo": "esc"})
    assert not d2.admitted


def test_runner_fake_all_pass(monkeypatch, tmp_path):
    monkeypatch.setenv("AMIGENT_TESTING", "1")
    harness = tmp_path / "h"
    writer = tmp_path / "w"
    approved = tmp_path / "a"
    harness.write_bytes(b"H" * 10)
    writer.write_bytes(b"W" * 5)
    approved.write_text("ok\n", encoding="ascii")

    tip = TipArtefacts(
        harness=harness,
        writer=writer,
        approved=approved,
        harness_sha256=__import__("hashlib").sha256(harness.read_bytes()).hexdigest(),
        writer_sha256=__import__("hashlib").sha256(writer.read_bytes()).hexdigest(),
        harness_size=10,
        writer_size=5,
    )

    state = {"ram": set(), "typed": "", "return": 0, "result_ready": False}

    def list_ram():
        return sorted(state["ram"])

    def mkdir(path: str):
        state["ram"].add(path.split(":")[-1].rstrip("/").split("/")[0]
                         if path.startswith("RAM:") else path)

    def put(local: str, amiga: str):
        state["ram"].add("atest-apollo-load")

    def delete(path: str):
        if path.rstrip("/") == "RAM:atest-apollo-load" or path.endswith("atest-apollo-load"):
            state["ram"].discard("atest-apollo-load")
        state["ram"].discard("atest-apollo-standalone")

    def ui_tree():
        return [{"kind": "window", "id": "1", "title": "ATEST Shell", "active": True}]

    def screen_text(**kwargs):
        return f"prompt> {INVOKE_COMMAND}"

    def type_text(text: str):
        assert "\n" not in text
        state["typed"] = text

    def key(combo: str):
        assert combo == "return"
        state["return"] += 1
        state["result_ready"] = True

    def read_text(path: str):
        assert path.endswith("sa-harness-out")
        if not state["result_ready"]:
            raise FileNotFoundError
        return (
            "physical_standalone_harness tip-bound R99\n"
            "cleanup ok: namespace absent\n"
            "ALL PASS\n"
        )

    ev = run_shell_route(
        tip=tip,
        list_ram=list_ram,
        mkdir=mkdir,
        put=put,
        delete=delete,
        ui_tree=ui_tree,
        screen_text=screen_text,
        type_text=type_text,
        key=key,
        read_text=read_text,
        poll_seconds=2,
    )
    assert ev.outcome == "ALL_PASS"
    assert state["return"] == 1
    assert state["typed"] == INVOKE_COMMAND
    assert HARNESS_PATH in state["typed"]


def test_runner_stops_if_command_not_on_screen(monkeypatch, tmp_path):
    monkeypatch.setenv("AMIGENT_TESTING", "1")
    harness = tmp_path / "h"
    writer = tmp_path / "w"
    approved = tmp_path / "a"
    harness.write_bytes(b"H")
    writer.write_bytes(b"W")
    approved.write_text("a", encoding="ascii")
    tip = TipArtefacts(
        harness=harness,
        writer=writer,
        approved=approved,
        harness_sha256=__import__("hashlib").sha256(b"H").hexdigest(),
        writer_sha256=__import__("hashlib").sha256(b"W").hexdigest(),
        harness_size=1,
        writer_size=1,
    )
    ev = run_shell_route(
        tip=tip,
        list_ram=lambda: [],
        mkdir=lambda p: None,
        put=lambda a, b: None,
        delete=lambda p: None,
        ui_tree=lambda: [{"kind": "window", "id": "1", "title": "ATEST", "active": True}],
        screen_text=lambda **k: "AmigaShell>",
        type_text=lambda t: None,
        key=lambda c: (_ for _ in ()).throw(AssertionError("Return must not be sent")),
        read_text=lambda p: "",
        poll_seconds=1,
    )
    assert ev.outcome == "UNCERTAIN-HALT"
    assert "not observed" in ev.reason
