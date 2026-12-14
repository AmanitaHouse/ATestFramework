"""Offline admission and execution for the confined physical application lifecycle."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from atestframework.adapt.amigent.echo_shell_route_admission import (
    INVOKE_EXECUTE,
    RC_PATH,
    STAGING_DIR,
    STDOUT_PATH,
)
from atestframework.adapt.amigent.physical_application_lifecycle import (
    PHYSICAL_APPLICATION_LIVE_CONTACT_ENABLED,
    ApplicationWorkload,
    PhysicalApplicationBlocked,
    assess_physical_application_op,
    run_physical_application,
    seal_physical_application_authorisation,
    search_unterminated_line_workload,
)
from atestframework.lifecycle.application_lifecycle import (
    ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
)

FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "discovery"
    / "fixtures"
    / "apolloos-search-unterminated-line"
    / "expected.json"
)
SESSION = "phys-app-session-1"


@pytest.fixture(autouse=True)
def _amigent_testing(monkeypatch):
    monkeypatch.setenv("AMIGENT_TESTING", "1")


def test_live_contact_stays_disabled_and_makes_no_target_call():
    assert PHYSICAL_APPLICATION_LIVE_CONTACT_ENABLED is False
    auth = seal_physical_application_authorisation(
        session_id=SESSION,
        workload=search_unterminated_line_workload(),
    )
    calls = {"n": 0}

    def boom(*_a, **_k):
        calls["n"] += 1
        raise AssertionError("target call")

    with pytest.raises(PhysicalApplicationBlocked, match="not enabled"):
        run_physical_application(
            authorisation=auth,
            managed_session_id=SESSION,
            contact_mode="physical",
            get_bytes=boom,
            put_bytes=boom,
            read_free_bytes=boom,
            route_kwargs={},
        )
    assert calls["n"] == 0


def test_admission_binds_command_path_and_fixture_bytes():
    workload = search_unterminated_line_workload()
    auth = seal_physical_application_authorisation(
        session_id=SESSION, workload=workload
    )
    assert assess_physical_application_op(
        auth, "amiga_get_bytes", {"path": workload.identity_path}
    ).admitted
    assert assess_physical_application_op(
        auth,
        "amiga_put",
        {"amiga_path": workload.fixture_path, "data": workload.fixture_bytes},
    ).admitted
    assert (
        assess_physical_application_op(
            auth,
            "amiga_put",
            {"amiga_path": workload.fixture_path, "data": b"needle\n"},
        ).admitted
        is False
    )
    assert (
        assess_physical_application_op(
            auth, "amiga_get_bytes", {"path": "C:Copy"}
        ).admitted
        is False
    )
    assert (
        assess_physical_application_op(
            auth, "amiga_put", {"amiga_path": "DH0:hay.txt", "data": b"needle"}
        ).admitted
        is False
    )
    assert assess_physical_application_op(auth, "amiga_exec", {"command": "Search"}).admitted is False
    other = seal_physical_application_authorisation(
        session_id=SESSION,
        workload=ApplicationWorkload(
            workload_id="example.other",
            command=f"C:Echo FROM {STAGING_DIR}/hay.txt",
            identity_path="C:Echo",
            identity_version=b"$VER: Echo 1",
            fixture_path=workload.fixture_path,
            fixture_bytes=b"x",
            expected_stdout=b"x\n",
        ),
    )
    assert other.permits_command(workload.command) is False
    assert other.permits_command(other.workload.command) is True


def test_version_mismatch_stops_before_the_fixture_and_the_shell():
    auth = seal_physical_application_authorisation(
        session_id=SESSION,
        workload=search_unterminated_line_workload(),
    )
    puts = []

    result = run_physical_application(
        authorisation=auth,
        managed_session_id=SESSION,
        contact_mode="offline",
        get_bytes=lambda _path: b"$VER: Search 37.1 (1.1.1992)",
        put_bytes=lambda data, path: puts.append((path, data)),
        read_free_bytes=lambda: (_ for _ in ()).throw(AssertionError("measured")),
        route_kwargs={},
    )
    assert result.version_matched is False
    assert result.functional == "NOT_EXECUTED"
    assert result.tainted is False
    assert puts == []


def test_search_offline_route_matches_the_fixture_without_newshell():
    record = json.loads(FIXTURE.read_text(encoding="utf-8"))
    workload = search_unterminated_line_workload()
    assert workload.fixture_bytes == bytes.fromhex(record["haystack_hex"])
    assert workload.expected_stdout == bytes.fromhex(record["expected_stdout_hex"])
    assert b"\n" not in workload.fixture_bytes
    auth = seal_physical_application_authorisation(
        session_id=SESSION, workload=workload
    )
    state = _target(expected=workload.expected_stdout)
    result = run_physical_application(
        authorisation=auth,
        managed_session_id=SESSION,
        contact_mode="offline",
        get_bytes=state["get_bytes"],
        put_bytes=state["put_bytes"],
        read_free_bytes=state["read_free_bytes"],
        route_kwargs=state["route_kwargs"],
    )
    assert result.functional == "PASS"
    assert result.stdout_matches is True
    assert result.return_code_capture == "if_warn"
    assert result.if_warn is False
    assert result.recorded_classification == 0
    assert result.cleanup == "COMPLETED"
    assert result.tainted is False
    assert result.reclamation_shortfall_bytes == 0
    assert result.tolerance_bytes == ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES
    assert result.version_matched is True
    typed = " ".join(state["typed"])
    assert "NewShell" not in typed
    assert "EndShell" not in typed
    assert INVOKE_EXECUTE in typed
    assert workload.fixture_path not in state["files"]
    assert "IF WARN" in state["state"]["script"]
    assert "Echo >" in state["state"]["script"]


def test_reclamation_beyond_tolerance_stays_separate_from_the_stdout():
    auth = seal_physical_application_authorisation(
        session_id=SESSION,
        workload=search_unterminated_line_workload(),
    )
    state = _target(
        expected=search_unterminated_line_workload().expected_stdout,
        final_free=1_000_000 - 65,
    )
    result = run_physical_application(
        authorisation=auth,
        managed_session_id=SESSION,
        contact_mode="offline",
        get_bytes=state["get_bytes"],
        put_bytes=state["put_bytes"],
        read_free_bytes=state["read_free_bytes"],
        route_kwargs=state["route_kwargs"],
    )
    assert result.stdout_matches is True
    assert result.functional == "PASS"
    assert result.reclamation_shortfall_bytes == 65
    assert result.cleanup == "CLEANUP_FAILED"
    assert result.tainted is True


def test_session_mismatch_is_refused_before_identity_read():
    auth = seal_physical_application_authorisation(
        session_id=SESSION,
        workload=search_unterminated_line_workload(),
    )
    with pytest.raises(PhysicalApplicationBlocked, match="session"):
        run_physical_application(
            authorisation=auth,
            managed_session_id="other-session",
            contact_mode="offline",
            get_bytes=lambda _p: (_ for _ in ()).throw(AssertionError("read")),
            put_bytes=lambda *_a: None,
            read_free_bytes=lambda: 0,
            route_kwargs={},
        )


def _target(*, expected: bytes, final_free: int = 1_000_000):
    state = {
        "files": {},
        "typed": [],
        "lines": ["window 'ATEST-FW' 1 (0,11 640x100) active", "  (4,30) 3.Ram Disk:> "],
        "dir_present": False,
        "reads": 0,
        "script": "",
    }

    def list_dir(path: str):
        if path.rstrip("/") == "RAM:":
            if state["dir_present"]:
                return [{"name": "atest-apollo-behav"}]
            return []
        if path.rstrip("/") == STAGING_DIR.rstrip("/"):
            return [{"name": key.rsplit("/", 1)[-1]} for key in state["files"]]
        return []

    def mkdir(path: str):
        if path.rstrip("/") == STAGING_DIR.rstrip("/"):
            state["dir_present"] = True

    def put_bytes(data: bytes, path: str):
        state["files"][path] = data
        if path.endswith("/run"):
            state["script"] = data.decode("iso-8859-1")
        state["dir_present"] = True

    def delete(path: str):
        state["files"].pop(path, None)
        prefix = path.rstrip("/")
        for key in list(state["files"]):
            if key == prefix or key.startswith(prefix + "/"):
                state["files"].pop(key, None)
        if prefix == STAGING_DIR.rstrip("/"):
            state["dir_present"] = False

    def read_text(path: str) -> str:
        data = state["files"][path]
        return data.decode("iso-8859-1") if isinstance(data, bytes) else data

    def screen_text() -> str:
        return "\n".join(state["lines"]) + "\n"

    def type_text(text: str) -> None:
        state["typed"].append(text)
        head = state["lines"][-1].split(">", 1)[0] + "> "
        state["lines"][-1] = head + text

    def key(combo: str) -> None:
        if combo != "return":
            return
        cmd = state["lines"][-1].split(">", 1)[1].strip()
        if cmd == "cd RAM:":
            state["lines"].append("  (4,38) 3.Ram Disk:> ")
        elif cmd == INVOKE_EXECUTE:
            state["files"][STDOUT_PATH] = expected
            state["files"][RC_PATH] = b"0\n"
            state["lines"].append("  (4,46) 3.Ram Disk:> ")

    def ui_tree():
        return [
            {
                "kind": "window",
                "title": "ATEST-FW",
                "active": True,
                "x": 0,
                "y": 11,
                "w": 640,
                "h": 100,
            }
        ]

    def get_bytes(path: str) -> bytes:
        if path == "C:Search":
            return b"hunk $VER: Search 42.4 (6.4.2008)"
        data = state["files"][path]
        return data if isinstance(data, bytes) else data.encode("iso-8859-1")

    def read_free_bytes() -> int:
        state["reads"] += 1
        if state["reads"] == 1:
            return 1_000_000
        return final_free

    return {
        "files": state["files"],
        "typed": state["typed"],
        "script": "",
        "get_bytes": get_bytes,
        "put_bytes": put_bytes,
        "read_free_bytes": read_free_bytes,
        "state": state,
        "route_kwargs": {
            "list_dir": list_dir,
            "mkdir": mkdir,
            "put_bytes": put_bytes,
            "delete": delete,
            "ui_tree": ui_tree,
            "screen_text": screen_text,
            "type_text": type_text,
            "key": key,
            "read_text": read_text,
            "click": lambda *a, **k: None,
            "poll_seconds": 3.0,
        },
    }
