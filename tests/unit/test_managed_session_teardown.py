"""Managed session lifecycle: mandatory, verified teardown on every exit path."""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from atestframework.session import (
    Endpoint,
    ManagedSession,
    ProcessIdentity,
    SessionCancelled,
    SessionLaunchError,
    SessionRefused,
    SessionSpec,
    close_verified_process,
    load_session_records,
    process_identity,
    reap_orphaned_sessions,
    require_managed_session,
)
from atestframework.session import _platform as plat
from atestframework.session.managed import SESSION_RECORD_ENV
from atestframework.session.winuae import disposable_winuae_spec, verify_disposable_uae_config

pytestmark = pytest.mark.skipif(not plat.SUPPORTED, reason="managed sessions need Windows or Linux")

FAKE = Path(__file__).with_name("_fake_emulator.py")
SRC = Path(__file__).resolve().parents[2] / "src"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _spec(tmp_path: Path, port: int, *extra: str, **overrides) -> SessionSpec:
    values = dict(
        name="fake-emulator",
        argv=[sys.executable, str(FAKE), "--port", str(port), *extra],
        record_dir=tmp_path / "sessions",
        endpoint=Endpoint("127.0.0.1", port),
        ready_timeout=20.0,
        ready_poll=0.1,
        graceful_timeout=5.0,
        kill_timeout=10.0,
        release_timeout=10.0,
    )
    values.update(overrides)
    return SessionSpec(**values)


def _start_unmanaged(port: int) -> subprocess.Popen:
    proc = subprocess.Popen([sys.executable, str(FAKE), "--port", str(port)])
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if plat.endpoint_accepting("127.0.0.1", port):
            return proc
        time.sleep(0.1)
    proc.kill()
    raise AssertionError("unmanaged fake emulator did not listen")


def _assert_gone(report, port: int) -> None:
    assert report.verified, report.errors
    assert report.process_gone
    assert report.endpoint_released is True
    assert process_identity(report.pid) is None
    assert report.pid not in plat.listener_view(port).pids


def _record(session: ManagedSession) -> dict:
    return json.loads(session.record_path.read_text(encoding="utf-8"))


def test_success_teardown_verifies_termination_and_endpoint_release(tmp_path):
    port = _free_port()
    with ManagedSession(_spec(tmp_path, port)) as session:
        assert session.identity is not None
        assert session.identity.pid in plat.listener_view(port).pids
        assert _record(session)["state"] == "running"
    report = session.teardown_report
    assert report.reason == "completed"
    _assert_gone(report, port)
    assert _record(session)["state"] == "terminated_verified"


def test_failed_workload_outcome_still_tears_down(tmp_path):
    port = _free_port()
    with ManagedSession(_spec(tmp_path, port)) as session:
        session.mark_outcome("failure")
    assert session.teardown_report.reason == "completed:failure"
    _assert_gone(session.teardown_report, port)


def test_exception_tears_down_and_propagates(tmp_path):
    port = _free_port()
    with pytest.raises(RuntimeError, match="workload exploded"):
        with ManagedSession(_spec(tmp_path, port)) as session:
            raise RuntimeError("workload exploded")
    assert session.teardown_report.reason == "exception:RuntimeError"
    _assert_gone(session.teardown_report, port)


def test_watchdog_timeout_tears_down_and_cancels_workload(tmp_path):
    port = _free_port()
    with pytest.raises(SessionCancelled):
        with ManagedSession(_spec(tmp_path, port, max_duration=1.5)) as session:
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                try:
                    time.sleep(0.05)
                except Exception:  # noqa: BLE001 - broad handlers must not swallow cancellation
                    pass
            pytest.fail("watchdog did not cancel the workload")
    assert session.timed_out
    assert session.teardown_report.reason == "timeout"
    _assert_gone(session.teardown_report, port)


def test_signal_cancellation_tears_down_and_restores_handlers(tmp_path):
    port = _free_port()
    before = signal.getsignal(signal.SIGINT)
    with pytest.raises(SessionCancelled):
        with ManagedSession(_spec(tmp_path, port)) as session:
            signal.raise_signal(signal.SIGINT)
            time.sleep(5)
    assert session.teardown_report.reason == "cancelled:SIGINT"
    _assert_gone(session.teardown_report, port)
    assert signal.getsignal(signal.SIGINT) is before


def test_unresponsive_process_is_force_terminated(tmp_path):
    port = _free_port()
    spec = _spec(tmp_path, port, "--ignore-term", graceful_timeout=1.0)
    with ManagedSession(spec) as session:
        pass
    report = session.teardown_report
    assert report.forced
    _assert_gone(report, port)


def test_descendant_processes_are_terminated(tmp_path):
    port = _free_port()
    with ManagedSession(_spec(tmp_path, port, "--spawn-child")) as session:
        time.sleep(1.0)
    report = session.teardown_report
    assert report.descendants_gone in (True, None)
    _assert_gone(report, port)


def test_process_exiting_before_ready_is_launch_error(tmp_path):
    port = _free_port()
    spec = _spec(tmp_path, port, "--no-listen", "--exit-after", "0.5")
    session = ManagedSession(spec)
    with pytest.raises(SessionLaunchError):
        session.start()
    assert session.teardown_report.verified
    assert session.teardown_report.process_gone


def test_endpoint_never_ready_tears_down(tmp_path):
    port = _free_port()
    session = ManagedSession(_spec(tmp_path, port, "--no-listen", ready_timeout=1.5))
    with pytest.raises(SessionLaunchError):
        session.start()
    assert session.teardown_report.reason.startswith("start_failed")
    _assert_gone(session.teardown_report, port)


def test_occupied_endpoint_is_refused_and_unrelated_instance_preserved(tmp_path):
    port = _free_port()
    unrelated = _start_unmanaged(port)
    try:
        session = ManagedSession(_spec(tmp_path, port))
        with pytest.raises(SessionRefused, match="already in use"):
            session.start()
        assert session.teardown_report is None
        assert unrelated.poll() is None
        assert plat.endpoint_accepting("127.0.0.1", port)
    finally:
        unrelated.kill()
        unrelated.wait(10)


def test_teardown_preserves_unrelated_instance_on_other_endpoint(tmp_path):
    other_port = _free_port()
    unrelated = _start_unmanaged(other_port)
    try:
        port = _free_port()
        with ManagedSession(_spec(tmp_path, port)) as session:
            pass
        _assert_gone(session.teardown_report, port)
        assert unrelated.poll() is None
        assert unrelated.pid in plat.listener_view(other_port).pids
    finally:
        unrelated.kill()
        unrelated.wait(10)


def test_harness_hard_kill_terminates_session_process(tmp_path):
    port = _free_port()
    record_dir = tmp_path / "sessions"
    script = textwrap.dedent(
        f"""
        import sys, time
        sys.path.insert(0, {str(SRC)!r})
        from atestframework.session import Endpoint, ManagedSession, SessionSpec
        spec = SessionSpec(
            name="fake-emulator",
            argv=[sys.executable, {str(FAKE)!r}, "--port", "{port}"],
            record_dir={str(record_dir)!r},
            endpoint=Endpoint("127.0.0.1", {port}),
            ready_timeout=20.0,
            ready_poll=0.1,
        )
        session = ManagedSession(spec).start()
        print(session.identity.pid, flush=True)
        time.sleep(120)
        """
    )
    harness = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, text=True)
    try:
        line = harness.stdout.readline().strip()
        assert line.isdigit(), line
        emulator_pid = int(line)
        assert emulator_pid in plat.listener_view(port).pids
        harness.kill()
        harness.wait(10)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and process_identity(emulator_pid) is not None:
            time.sleep(0.2)
        assert process_identity(emulator_pid) is None
    finally:
        if harness.poll() is None:
            harness.kill()
    results = reap_orphaned_sessions(record_dir, release_timeout=10.0)
    assert [r["result"] for r in results] == ["orphan_already_gone"]
    assert results[0]["teardown"]["verified"] is True
    assert load_session_records(record_dir)[0]["state"] == "orphan_reaped"


def test_bound_workload_process_dies_with_harness():
    script = textwrap.dedent(
        f"""
        import sys, time
        sys.path.insert(0, {str(SRC)!r})
        from atestframework.session import BoundProcess
        child = BoundProcess([sys.executable, "-c", "import time; time.sleep(120)"])
        print(child.popen.pid, flush=True)
        time.sleep(120)
        """
    )
    harness = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, text=True)
    try:
        line = harness.stdout.readline().strip()
        assert line.isdigit(), line
        child_pid = int(line)
        assert process_identity(child_pid) is not None
        harness.kill()
        harness.wait(10)
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline and process_identity(child_pid) is not None:
            time.sleep(0.2)
        assert process_identity(child_pid) is None
    finally:
        if harness.poll() is None:
            harness.kill()


def test_bound_process_stop_terminates_running_workload():
    from atestframework.session import BoundProcess

    child = BoundProcess([sys.executable, "-c", "import time; time.sleep(120)"])
    pid = child.popen.pid
    assert child.stop(timeout=10) is not None
    assert process_identity(pid) is None


def _dead_identity() -> ProcessIdentity:
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(1)"])
    identity = process_identity(proc.pid)
    proc.wait(10)
    assert identity is not None
    return identity


def _write_orphan_record(record_dir: Path, harness: ProcessIdentity, process: ProcessIdentity,
                         port: int, needle: str | None) -> Path:
    record_dir.mkdir(parents=True, exist_ok=True)
    path = record_dir / "orphan.json"
    path.write_text(
        json.dumps(
            {
                "session_id": "orphan",
                "state": "running",
                "harness": harness.to_dict(),
                "process": process.to_dict(),
                "endpoint": {"host": "127.0.0.1", "port": port},
                "identity_image_needle": needle,
            }
        ),
        encoding="utf-8",
    )
    return path


def test_reaper_closes_orphaned_live_session(tmp_path):
    port = _free_port()
    orphan = _start_unmanaged(port)
    try:
        identity = process_identity(orphan.pid)
        _write_orphan_record(tmp_path / "s", _dead_identity(), identity, port, "python")
        results = reap_orphaned_sessions(tmp_path / "s", graceful_timeout=2.0)
        assert results[0]["result"] == "orphan_reaped"
        assert results[0]["teardown"]["verified"] is True
        orphan.wait(10)
        assert load_session_records(tmp_path / "s")[0]["state"] == "orphan_reaped"
    finally:
        if orphan.poll() is None:
            orphan.kill()


def test_reaper_refuses_identity_image_mismatch(tmp_path):
    port = _free_port()
    other = _start_unmanaged(port)
    try:
        identity = process_identity(other.pid)
        _write_orphan_record(tmp_path / "s", _dead_identity(), identity, port, "winuae")
        results = reap_orphaned_sessions(tmp_path / "s")
        assert results[0]["result"] == "identity_image_mismatch_refused"
        assert other.poll() is None
    finally:
        other.kill()
        other.wait(10)


def test_reaper_skips_sessions_with_live_harness(tmp_path):
    port = _free_port()
    other = _start_unmanaged(port)
    try:
        me = process_identity(os.getpid())
        _write_orphan_record(tmp_path / "s", me, process_identity(other.pid), port, None)
        assert reap_orphaned_sessions(tmp_path / "s") == []
        assert other.poll() is None
    finally:
        other.kill()
        other.wait(10)


def test_reaper_refuses_reused_pid_with_different_creation_token(tmp_path):
    port = _free_port()
    other = _start_unmanaged(port)
    try:
        live = process_identity(other.pid)
        stale = ProcessIdentity(pid=live.pid, creation_token="stale-token", image=live.image)
        _write_orphan_record(tmp_path / "s", _dead_identity(), stale, port, None)
        results = reap_orphaned_sessions(tmp_path / "s", release_timeout=1.0)
        assert results[0]["result"] == "orphan_already_gone"
        assert other.poll() is None
    finally:
        other.kill()
        other.wait(10)


def test_close_verified_process_refuses_mismatched_identity(tmp_path):
    port = _free_port()
    other = _start_unmanaged(port)
    try:
        live = process_identity(other.pid)
        stale = ProcessIdentity(pid=live.pid, creation_token="stale-token", image=live.image)
        with pytest.raises(SessionRefused):
            close_verified_process(stale, endpoint=Endpoint("127.0.0.1", port), image_needle=None)
        with pytest.raises(SessionRefused):
            close_verified_process(live, endpoint=Endpoint("127.0.0.1", port), image_needle="winuae")
        assert other.poll() is None
        report = close_verified_process(
            live, endpoint=Endpoint("127.0.0.1", port), image_needle="python",
            graceful_stop="none", release_timeout=10.0,
        )
        _assert_gone(report, port)
        assert report.forced
    finally:
        if other.poll() is None:
            other.kill()


def test_require_managed_session_refuses_outside_session(tmp_path, monkeypatch):
    monkeypatch.delenv(SESSION_RECORD_ENV, raising=False)
    with pytest.raises(SessionRefused, match="not set"):
        require_managed_session(Endpoint("127.0.0.1", 16801))


def test_require_managed_session_accepts_live_session_only(tmp_path, monkeypatch):
    port = _free_port()
    with ManagedSession(_spec(tmp_path, port)) as session:
        monkeypatch.setenv(SESSION_RECORD_ENV, str(session.record_path))
        record = require_managed_session(Endpoint("127.0.0.1", port))
        assert record["session_id"] == session.session_id
        with pytest.raises(SessionRefused, match="endpoint"):
            require_managed_session(Endpoint("127.0.0.1", _free_port()))
    with pytest.raises(SessionRefused):
        require_managed_session(Endpoint("127.0.0.1", port))


def test_leaving_session_running_requires_operator_authorisation(tmp_path):
    port = _free_port()
    with ManagedSession(_spec(tmp_path, port)) as session:
        with pytest.raises(PermissionError, match="operator authorisation"):
            session.leave_running_with_operator_authorisation("  ")
    _assert_gone(session.teardown_report, port)


def test_disposable_winuae_config_verification(tmp_path):
    cfg = tmp_path / "d.uae"
    assert verify_disposable_uae_config(cfg) == [f"uae_config_missing:{cfg}"]
    cfg.write_text("use_gui=yes\nbsdsocket_emu=false\n", encoding="utf-8")
    assert verify_disposable_uae_config(cfg) == ["bsdsocket_emu_not_true", "use_gui_not_no"]
    cfg.write_text("use_gui=no\nbsdsocket_emu=true\n", encoding="utf-8")
    assert verify_disposable_uae_config(cfg) == []
    exe = tmp_path / "winuae.exe"
    exe.write_bytes(b"")
    spec = disposable_winuae_spec(exe=exe, config=cfg, record_dir=tmp_path / "s")
    assert spec.argv == [str(exe), "-f", str(cfg)]
    assert spec.graceful_stop == "window_close"
    assert spec.identity_image_needle == "winuae"
    with pytest.raises(SessionRefused):
        disposable_winuae_spec(exe=tmp_path / "missing.exe", config=cfg, record_dir=tmp_path)
