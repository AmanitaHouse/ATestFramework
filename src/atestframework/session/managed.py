"""Managed emulator sessions with mandatory, verified teardown.

A :class:`ManagedSession` launches a session-owned process, records it durably,
waits for its endpoint, and tears it down on every exit path: normal
completion, failure, timeout (watchdog), exception, cancellation (SIGINT,
SIGTERM, SIGBREAK, SIGHUP) and interpreter exit. If the harness process itself
dies, the operating system kills the session process (Windows job object with
kill-on-close; Linux parent-death signal), and :func:`reap_orphaned_sessions`
closes any recorded session whose harness is gone.

Session completion is reported only after process termination *and* release
of the session-owned endpoint are verified. Processes that the session did not
launch are never terminated: refusal is the only response to an occupied
endpoint, and every forced termination re-verifies the exact process identity
(PID plus creation token).
"""

from __future__ import annotations

import atexit
import _thread
import json
import os
import signal
import subprocess
import threading
import time
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from atestframework.persist import atomic_write_json
from atestframework.session import _platform as plat
from atestframework.session._platform import ProcessIdentity

SESSION_RECORD_ENV = "ATEST_MANAGED_SESSION_RECORD"

STATE_STARTING = "starting"
STATE_RUNNING = "running"
STATE_TEARING_DOWN = "tearing_down"
STATE_TERMINATED_VERIFIED = "terminated_verified"
STATE_TEARDOWN_FAILED = "teardown_failed"
STATE_ORPHAN_REAPED = "orphan_reaped"
STATE_LEFT_RUNNING_AUTHORISED = "left_running_operator_authorised"
FINAL_STATES = frozenset(
    {STATE_TERMINATED_VERIFIED, STATE_ORPHAN_REAPED, STATE_LEFT_RUNNING_AUTHORISED}
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SessionError(RuntimeError):
    """Base class for managed-session failures."""


class SessionRefused(SessionError):
    """Launch refused before any process was started (nothing to tear down)."""


class SessionLaunchError(SessionError):
    """The session process failed to start or become ready (teardown was performed)."""


class SessionTeardownError(SessionError):
    """Teardown could not verify termination and endpoint release."""

    def __init__(self, message: str, report: "TeardownReport") -> None:
        super().__init__(message)
        self.report = report


class SessionCancelled(BaseException):
    """Raised in the harness main thread on a termination signal or watchdog timeout.

    Derives from BaseException so broad ``except Exception`` handlers in
    workload code cannot swallow cancellation.
    """

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Endpoint:
    host: str
    port: int


@dataclass
class SessionSpec:
    name: str
    argv: Sequence[str]
    record_dir: Path
    endpoint: Endpoint | None = None
    cwd: Path | None = None
    env: Mapping[str, str] | None = None
    ready_timeout: float = 180.0
    ready_poll: float = 1.0
    max_duration: float | None = None
    graceful_stop: str = "terminate"
    graceful_timeout: float = 15.0
    kill_timeout: float = 10.0
    release_timeout: float = 15.0
    identity_image_needle: str | None = None
    install_signal_handlers: bool = True
    reap_orphans_on_start: bool = True


@dataclass
class TeardownReport:
    session_id: str
    reason: str
    verified: bool = False
    pid: int | None = None
    graceful_method: str = ""
    graceful_result: str = ""
    forced: bool = False
    force_result: str = ""
    exit_code: int | None = None
    process_gone: bool = False
    descendants_gone: bool | None = None
    endpoint: dict[str, Any] | None = None
    endpoint_released: bool | None = None
    endpoint_listeners_after: list[int] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    started_at: str = field(default_factory=_now)
    finished_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _poll(predicate: Callable[[], bool], timeout: float, interval: float = 0.2) -> bool:
    deadline = time.monotonic() + timeout
    while True:
        if predicate():
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(interval)


def _endpoint_released(endpoint: Endpoint, owned_pids: set[int]) -> tuple[bool, list[int], str]:
    view = plat.listener_view(endpoint.port)
    if not view.complete:
        return False, sorted(view.pids), "listener_ownership_unverifiable"
    still_ours = sorted(view.pids & owned_pids)
    if still_ours:
        return False, still_ours, "session_process_still_listening"
    if view.listener_count == 0 and plat.endpoint_accepting(endpoint.host, endpoint.port):
        return False, [], "endpoint_accepting_without_visible_listener"
    return True, sorted(view.pids), ""


class _TerminationTarget:
    """What teardown acts on: an identity, plus optional handles owned by the harness."""

    def __init__(
        self,
        identity: ProcessIdentity,
        *,
        popen: subprocess.Popen | None = None,
        job: Any = None,
        process_group: bool = False,
        new_process_group: bool = False,
    ) -> None:
        self.identity = identity
        self.popen = popen
        self.job = job
        self.process_group = process_group
        self.new_process_group = new_process_group

    def exited(self) -> bool:
        if self.popen is not None and self.popen.poll() is None:
            return False
        return not plat.identity_alive(self.identity)

    def exit_code(self) -> int | None:
        return self.popen.poll() if self.popen is not None else None

    def descendants_gone(self) -> bool | None:
        if self.job is not None:
            active = self.job.active_processes()
            return None if active is None else active == 0
        if self.process_group:
            return plat.process_group_empty(self.identity.pid)
        return None


def _terminate_and_verify(
    target: _TerminationTarget,
    report: TeardownReport,
    *,
    endpoint: Endpoint | None,
    graceful_method: str,
    graceful_timeout: float,
    kill_timeout: float,
    release_timeout: float,
) -> TeardownReport:
    report.pid = target.identity.pid
    report.graceful_method = graceful_method
    if not target.exited():
        report.graceful_result = plat.request_graceful_stop(
            target.identity.pid,
            graceful_method,
            new_process_group=target.new_process_group,
            process_group=target.process_group,
        )
        if graceful_method != "none":
            _poll(target.exited, graceful_timeout)
    else:
        report.graceful_result = "already_exited"

    if not target.exited():
        report.forced = True
        if target.job is not None and target.job.handle:
            report.force_result = (
                "job_terminated" if target.job.terminate() else "job_terminate_failed"
            )
        else:
            report.force_result = plat.force_terminate(
                target.identity, process_group=target.process_group
            )
        _poll(target.exited, kill_timeout)

    if target.popen is not None:
        try:
            target.popen.wait(timeout=0.1 if target.exited() else kill_timeout)
        except subprocess.TimeoutExpired:
            report.errors.append("popen_wait_timeout")

    report.exit_code = target.exit_code()
    report.process_gone = target.exited()
    if not report.process_gone:
        report.errors.append("process_still_running")

    descendants = target.descendants_gone()
    if descendants is False:
        if target.job is not None and target.job.handle:
            target.job.terminate()
        elif target.process_group:
            plat.kill_process_group(target.identity.pid)
        _poll(lambda: target.descendants_gone() is not False, kill_timeout)
        descendants = target.descendants_gone()
    report.descendants_gone = descendants
    if descendants is False:
        report.errors.append("descendant_processes_still_running")

    if target.job is not None:
        target.job.close()

    if endpoint is not None:
        report.endpoint = {"host": endpoint.host, "port": endpoint.port}
        owned = {target.identity.pid}
        state: dict[str, Any] = {}

        def released() -> bool:
            ok, pids, why = _endpoint_released(endpoint, owned)
            state.update(ok=ok, pids=pids, why=why)
            return ok

        report.endpoint_released = _poll(released, release_timeout, interval=0.5)
        report.endpoint_listeners_after = list(state.get("pids") or [])
        if not report.endpoint_released:
            report.errors.append(f"endpoint_not_released:{state.get('why')}")

    report.verified = bool(
        report.process_gone
        and descendants is not False
        and (endpoint is None or report.endpoint_released)
        and not report.errors
    )
    report.finished_at = _now()
    return report


class ManagedSession:
    """Launch, record and always tear down one session-owned process.

    Use as a context manager::

        with ManagedSession(spec) as session:
            run_workload(session)
        # teardown verified here, or SessionTeardownError raised
    """

    def __init__(self, spec: SessionSpec) -> None:
        self.spec = spec
        self.session_id = f"{spec.name}-{uuid.uuid4().hex[:12]}"
        self.record_path = Path(spec.record_dir) / f"{self.session_id}.json"
        self.identity: ProcessIdentity | None = None
        self.timed_out = False
        self.cancel_reason: str | None = None
        self.outcome: str | None = None
        self.teardown_report: TeardownReport | None = None
        self.reaped: list[dict[str, Any]] = []
        self._popen: subprocess.Popen | None = None
        self._job: Any = None
        self._lock = threading.RLock()
        self._watchdog: threading.Timer | None = None
        self._previous_handlers: dict[int, Any] = {}
        self._atexit_registered = False
        self._tearing_down = False
        self._record: dict[str, Any] = {}

    # --- record ---------------------------------------------------------
    def _write_record(self, **updates: Any) -> None:
        self._record.update(updates)
        self._record["updated_at"] = _now()
        atomic_write_json(self.record_path, self._record)

    # --- lifecycle -------------------------------------------------------
    def __enter__(self) -> "ManagedSession":
        self.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        if self.timed_out:
            reason = "timeout"
        elif exc_type is None:
            reason = "completed" if self.outcome is None else f"completed:{self.outcome}"
        elif issubclass(exc_type, SessionCancelled):
            reason = f"cancelled:{getattr(exc, 'reason', '')}"
        elif issubclass(exc_type, KeyboardInterrupt):
            reason = "cancelled:keyboard_interrupt"
        else:
            reason = f"exception:{exc_type.__name__}"
        report = self.teardown(reason)
        if not report.verified:
            raise SessionTeardownError(
                f"session {self.session_id} teardown not verified: {report.errors}", report
            ) from exc
        return False

    def start(self) -> "ManagedSession":
        spec = self.spec
        if not plat.SUPPORTED:
            raise SessionRefused("managed sessions require a Windows or Linux host")
        if spec.reap_orphans_on_start:
            self.reaped = reap_orphaned_sessions(spec.record_dir)
        if spec.endpoint is not None:
            view = plat.listener_view(spec.endpoint.port)
            if not view.complete:
                raise SessionRefused(
                    f"cannot verify listeners on port {spec.endpoint.port}; refusing launch"
                )
            if view.listener_count or plat.endpoint_accepting(
                spec.endpoint.host, spec.endpoint.port
            ):
                raise SessionRefused(
                    f"endpoint {spec.endpoint.host}:{spec.endpoint.port} already in use "
                    f"by pid(s) {sorted(view.pids)}; unrelated instances are never terminated"
                )

        harness = plat.process_identity(os.getpid())
        self._record = {
            "session_id": self.session_id,
            "name": spec.name,
            "state": STATE_STARTING,
            "argv": [str(a) for a in spec.argv],
            "endpoint": asdict(spec.endpoint) if spec.endpoint else None,
            "harness": harness.to_dict() if harness else None,
            "identity_image_needle": spec.identity_image_needle,
            "started_at": _now(),
        }
        self._write_record()

        env = dict(os.environ)
        if spec.env:
            env.update(spec.env)
        try:
            self._popen = subprocess.Popen(
                [str(a) for a in spec.argv],
                cwd=str(spec.cwd) if spec.cwd else None,
                env=env,
                stdin=subprocess.DEVNULL,
                **plat.popen_platform_kwargs(),
            )
        except OSError as exc:
            self._write_record(state=STATE_TERMINATED_VERIFIED, launch_error=str(exc))
            raise SessionLaunchError(f"launch failed: {exc}") from exc

        self._register_cleanup_hooks()
        try:
            if plat.IS_WINDOWS:
                self._job = plat.WindowsJob()
                self._job.assign(int(self._popen._handle))  # type: ignore[attr-defined]
            self.identity = plat.process_identity(self._popen.pid)
            if self.identity is None:
                raise SessionLaunchError("session process exited immediately after launch")
            self._write_record(
                state=STATE_RUNNING,
                process=self.identity.to_dict(),
                kill_on_harness_exit=(
                    "windows_job_kill_on_close" if plat.IS_WINDOWS else "linux_pdeathsig"
                ),
            )
            if spec.endpoint is not None:
                self._wait_ready()
        except BaseException as exc:
            report = self.teardown(f"start_failed:{type(exc).__name__}")
            if isinstance(exc, SessionError):
                if not report.verified:
                    raise SessionTeardownError(
                        f"start failed ({exc}) and teardown not verified: {report.errors}",
                        report,
                    ) from exc
                raise
            if isinstance(exc, Exception):
                raise SessionLaunchError(f"start failed: {exc}") from exc
            raise
        if spec.max_duration:
            self._watchdog = threading.Timer(spec.max_duration, self._on_timeout)
            self._watchdog.daemon = True
            self._watchdog.start()
        return self

    def _wait_ready(self) -> None:
        endpoint = self.spec.endpoint
        assert endpoint is not None and self._popen is not None
        deadline = time.monotonic() + self.spec.ready_timeout
        while time.monotonic() < deadline:
            if self._popen.poll() is not None:
                raise SessionLaunchError(
                    f"session process exited with {self._popen.returncode} before ready"
                )
            view = plat.listener_view(endpoint.port)
            if view.complete and self._popen.pid in view.pids:
                if plat.endpoint_accepting(endpoint.host, endpoint.port):
                    self._write_record(ready_at=_now())
                    return
            elif view.complete and view.listener_count and self._popen.pid not in view.pids:
                raise SessionLaunchError(
                    f"endpoint port {endpoint.port} taken by unrelated pid(s) {sorted(view.pids)}"
                )
            time.sleep(self.spec.ready_poll)
        raise SessionLaunchError(
            f"endpoint {endpoint.host}:{endpoint.port} not owned by session within "
            f"{self.spec.ready_timeout}s"
        )

    def mark_outcome(self, outcome: str) -> None:
        """Annotate the workload outcome (for example ``"failure"``) for the teardown record."""
        self.outcome = outcome

    # --- cancellation hooks ---------------------------------------------
    def _register_cleanup_hooks(self) -> None:
        atexit.register(self._atexit_teardown)
        self._atexit_registered = True
        if not self.spec.install_signal_handlers:
            return
        if threading.current_thread() is not threading.main_thread():
            return
        names = ["SIGINT", "SIGTERM", "SIGBREAK", "SIGHUP"]
        for name in names:
            signum = getattr(signal, name, None)
            if signum is None:
                continue
            try:
                self._previous_handlers[signum] = signal.signal(signum, self._on_signal)
            except (OSError, ValueError):
                continue

    def _restore_hooks(self) -> None:
        if self._atexit_registered:
            atexit.unregister(self._atexit_teardown)
            self._atexit_registered = False
        if threading.current_thread() is threading.main_thread():
            for signum, handler in self._previous_handlers.items():
                try:
                    signal.signal(signum, handler)
                except (OSError, ValueError, TypeError):
                    pass
            self._previous_handlers.clear()

    def _on_signal(self, signum: int, frame: Any) -> None:
        name = signal.Signals(signum).name
        if self.cancel_reason is None:
            self.cancel_reason = "timeout" if self.timed_out else name
        if self._tearing_down and not self.timed_out:
            return
        raise SessionCancelled(self.cancel_reason)

    def _on_timeout(self) -> None:
        self.timed_out = True
        self.teardown("timeout")
        _thread.interrupt_main()

    def _atexit_teardown(self) -> None:
        self.teardown("interpreter_exit")

    # --- teardown --------------------------------------------------------
    def teardown(self, reason: str) -> TeardownReport:
        """Terminate the session process and verify termination and endpoint release.

        Idempotent: later calls return the first report.
        """
        with self._lock:
            if self.teardown_report is not None:
                self._restore_hooks()
                return self.teardown_report
            self._tearing_down = True
            if self._watchdog is not None and threading.current_thread() is not self._watchdog:
                self._watchdog.cancel()
            report = TeardownReport(session_id=self.session_id, reason=reason)
            self.teardown_report = report
            if self._popen is None:
                report.verified = True
                report.process_gone = True
                report.finished_at = _now()
            else:
                self._write_record(state=STATE_TEARING_DOWN, teardown_reason=reason)
                identity = self.identity or ProcessIdentity(
                    pid=self._popen.pid, creation_token="unknown"
                )
                target = _TerminationTarget(
                    identity,
                    popen=self._popen,
                    job=self._job,
                    process_group=not plat.IS_WINDOWS,
                    new_process_group=True,
                )
                try:
                    _terminate_and_verify(
                        target,
                        report,
                        endpoint=self.spec.endpoint,
                        graceful_method=self.spec.graceful_stop,
                        graceful_timeout=self.spec.graceful_timeout,
                        kill_timeout=self.spec.kill_timeout,
                        release_timeout=self.spec.release_timeout,
                    )
                except Exception as exc:  # noqa: BLE001
                    report.errors.append(f"teardown_exception:{type(exc).__name__}:{exc}")
                    report.verified = False
                    report.finished_at = _now()
                self._write_record(
                    state=STATE_TERMINATED_VERIFIED if report.verified else STATE_TEARDOWN_FAILED,
                    teardown=report.to_dict(),
                    ended_at=_now(),
                )
            self._restore_hooks()
            return report

    def leave_running_with_operator_authorisation(self, authorisation_ref: str) -> None:
        """Detach without teardown. Requires an explicit operator authorisation reference."""
        if not authorisation_ref or not authorisation_ref.strip():
            raise PermissionError(
                "leaving a test-owned emulator running requires explicit operator authorisation"
            )
        if not plat.IS_WINDOWS:
            raise SessionError(
                "leave-running is unsupported on this host: the parent-death signal "
                "cannot be withdrawn"
            )
        with self._lock:
            if self.teardown_report is not None:
                raise SessionError("session already torn down")
            if self._watchdog is not None:
                self._watchdog.cancel()
            if self._job is not None:
                self._job.release_kill_on_close()
            report = TeardownReport(
                session_id=self.session_id,
                reason=f"left_running_operator_authorised:{authorisation_ref}",
                verified=True,
                pid=self.identity.pid if self.identity else None,
                finished_at=_now(),
            )
            self.teardown_report = report
            if self._job is not None:
                self._job.close()
                self._job = None
            self._write_record(
                state=STATE_LEFT_RUNNING_AUTHORISED,
                operator_authorisation=authorisation_ref,
            )
            self._restore_hooks()


class BoundProcess:
    """A helper process that cannot outlive the harness (job object / parent-death signal)."""

    def __init__(self, argv: Sequence[str], *, env: Mapping[str, str] | None = None,
                 cwd: Path | None = None) -> None:
        self.popen = subprocess.Popen(
            [str(a) for a in argv],
            env=dict(env) if env is not None else None,
            cwd=str(cwd) if cwd else None,
            **plat.popen_platform_kwargs(),
        )
        self._job: Any = None
        if plat.IS_WINDOWS:
            try:
                self._job = plat.WindowsJob()
                self._job.assign(int(self.popen._handle))  # type: ignore[attr-defined]
            except OSError:
                self.popen.kill()
                self.popen.wait()
                raise

    def wait(self, poll: float = 0.5) -> int:
        """Wait in short slices so signal handlers and the watchdog can interrupt."""
        while True:
            try:
                return self.popen.wait(timeout=poll)
            except subprocess.TimeoutExpired:
                continue

    def stop(self, timeout: float = 15.0) -> int | None:
        if self.popen.poll() is None:
            if plat.IS_WINDOWS and self._job is not None:
                self._job.terminate()
            else:
                plat.kill_process_group(self.popen.pid)
            try:
                self.popen.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                self.popen.kill()
                self.popen.wait(timeout=timeout)
        if self._job is not None:
            self._job.close()
            self._job = None
        return self.popen.returncode


def load_session_records(record_dir: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    root = Path(record_dir)
    if not root.is_dir():
        return records
    for path in sorted(root.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            records.append({"_path": str(path), "state": "corrupt"})
            continue
        data["_path"] = str(path)
        records.append(data)
    return records


def _image_matches(identity: ProcessIdentity, needle: str | None) -> bool:
    if not needle:
        return True
    return needle.lower() in identity.image.lower()


def reap_orphaned_sessions(
    record_dir: Path,
    *,
    graceful_timeout: float = 10.0,
    kill_timeout: float = 10.0,
    release_timeout: float = 15.0,
) -> list[dict[str, Any]]:
    """Close recorded sessions whose harness process is gone.

    Only the exact recorded process identity (PID + creation token, and the
    recorded image needle) is ever terminated. Sessions whose harness is still
    alive are left untouched.
    """
    results: list[dict[str, Any]] = []
    for record in load_session_records(record_dir):
        state = record.get("state")
        if state in FINAL_STATES or state == "corrupt":
            continue
        path = Path(record["_path"])
        harness = record.get("harness")
        if harness and plat.identity_alive(ProcessIdentity.from_dict(harness)):
            continue
        process = record.get("process")
        outcome: dict[str, Any] = {"session_id": record.get("session_id"), "path": str(path)}
        if not process:
            outcome["result"] = "no_process_recorded"
            record["state"] = STATE_ORPHAN_REAPED
        else:
            identity = ProcessIdentity.from_dict(process)
            current = plat.process_identity(identity.pid)
            endpoint_data = record.get("endpoint")
            endpoint = Endpoint(**endpoint_data) if endpoint_data else None
            if current is None or current.creation_token != identity.creation_token:
                report = TeardownReport(
                    session_id=str(record.get("session_id")), reason="orphan_already_gone"
                )
                if endpoint is not None:
                    ok, pids, why = _endpoint_released(endpoint, {identity.pid})
                    report.endpoint = asdict(endpoint)
                    report.endpoint_released = ok
                    report.endpoint_listeners_after = pids
                    if not ok:
                        report.errors.append(f"endpoint_not_released:{why}")
                report.process_gone = True
                report.verified = not report.errors
                report.finished_at = _now()
            elif not _image_matches(current, record.get("identity_image_needle")):
                outcome["result"] = "identity_image_mismatch_refused"
                results.append(outcome)
                continue
            else:
                report = TeardownReport(
                    session_id=str(record.get("session_id")), reason="orphan_reaped"
                )
                _terminate_and_verify(
                    _TerminationTarget(current, process_group=plat.is_group_leader(current.pid)),
                    report,
                    endpoint=endpoint,
                    graceful_method="window_close" if plat.IS_WINDOWS else "terminate",
                    graceful_timeout=graceful_timeout,
                    kill_timeout=kill_timeout,
                    release_timeout=release_timeout,
                )
            outcome["result"] = report.reason
            outcome["teardown"] = report.to_dict()
            record["state"] = STATE_ORPHAN_REAPED if report.verified else STATE_TEARDOWN_FAILED
            record["teardown"] = report.to_dict()
        record["reaped_at"] = _now()
        record.pop("_path", None)
        atomic_write_json(path, record)
        results.append(outcome)
    return results


def close_verified_process(
    identity: ProcessIdentity,
    *,
    endpoint: Endpoint | None,
    image_needle: str | None,
    graceful_stop: str = "window_close",
    graceful_timeout: float = 15.0,
    kill_timeout: float = 10.0,
    release_timeout: float = 15.0,
    reason: str = "verified_close",
) -> TeardownReport:
    """Close an already-running, ownership-verified process that this harness did not launch.

    Refuses (raises :class:`SessionRefused`) unless the live process matches
    ``identity`` exactly and its image contains ``image_needle``.
    """
    report = TeardownReport(session_id=f"external-{identity.pid}", reason=reason)
    current = plat.process_identity(identity.pid)
    if current is None:
        report.graceful_result = "already_exited"
        report.process_gone = True
        if endpoint is not None:
            ok, pids, why = _endpoint_released(endpoint, {identity.pid})
            report.endpoint = asdict(endpoint)
            report.endpoint_released = ok
            report.endpoint_listeners_after = pids
            if not ok:
                report.errors.append(f"endpoint_not_released:{why}")
        report.verified = not report.errors
        report.finished_at = _now()
        return report
    if current.creation_token != identity.creation_token:
        raise SessionRefused(
            f"pid {identity.pid} creation token differs from the verified identity; refusing"
        )
    if not _image_matches(current, image_needle):
        raise SessionRefused(f"pid {identity.pid} image {current.image!r} does not match")
    return _terminate_and_verify(
        _TerminationTarget(current, process_group=False),
        report,
        endpoint=endpoint,
        graceful_method=graceful_stop,
        graceful_timeout=graceful_timeout,
        kill_timeout=kill_timeout,
        release_timeout=release_timeout,
    )


def require_managed_session(endpoint: Endpoint) -> dict[str, Any]:
    """Refuse unless running inside a live managed session that owns ``endpoint``.

    Harness entry points that contact a session-owned target without launching
    it themselves call this so they cannot run against an unmanaged emulator.
    """
    raw = os.environ.get(SESSION_RECORD_ENV)
    if not raw:
        raise SessionRefused(
            f"{SESSION_RECORD_ENV} not set: run inside a managed session "
            "(for example tools/disposable_winuae_session.py run -- ...)"
        )
    path = Path(raw)
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SessionRefused(f"managed session record unreadable: {exc}") from exc
    if record.get("state") != STATE_RUNNING:
        raise SessionRefused(f"managed session state is {record.get('state')!r}, not running")
    rec_endpoint = record.get("endpoint") or {}
    if rec_endpoint.get("port") != endpoint.port or rec_endpoint.get("host") != endpoint.host:
        raise SessionRefused("managed session endpoint does not match")
    process = record.get("process")
    if not process or not plat.identity_alive(ProcessIdentity.from_dict(process)):
        raise SessionRefused("managed session process is not alive")
    view = plat.listener_view(endpoint.port)
    if not view.complete or int(process["pid"]) not in view.pids:
        raise SessionRefused("managed session process does not own the endpoint")
    harness = record.get("harness")
    if not harness or not plat.identity_alive(ProcessIdentity.from_dict(harness)):
        raise SessionRefused("managed session harness is not alive")
    return record
