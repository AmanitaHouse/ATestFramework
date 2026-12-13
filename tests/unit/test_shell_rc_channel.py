"""Runner to channel to retained evidence for the Shell return-code diagnostic.

The guest interpreter is the controlled transport's response to an admitted
``C:Execute``. It is not native Shell semantics. Resource figures come from
``read_resources`` during the run.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from atestframework.adapt.amigent.disposable_lifecycle_adapter import (
    DisposableLifecycleAdapter,
)
from atestframework.adapt.amigent.shell_rc_diagnostic import (
    ADMITTED_CAPABILITIES,
    ADMITTED_COMMANDS,
    OBJECTIVE_ID,
    PROPOSED_TARGET_ID,
    STAGING_DIR,
    proposed_shell_rc_grant,
    shell_rc_executable_grant,
)
from atestframework.adapt.protocol import ResourceSnapshot
from atestframework.admit.disposable_registry import ACTIVE_OBJECTIVE_ENV
from atestframework.disposition.store import DispositionStore, TargetDisposition
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
    InfrastructureOutcome,
)
from atestframework.session import _platform as plat
from atestframework.session.managed import (
    SESSION_RECORD_ENV,
    Endpoint,
    ManagedSession,
    SessionSpec,
)
from atestframework.validate.validate import load_and_validate
from tests.unit.test_common_echo_disposable_lifecycle import BASELINE_FREE, _Channel
from tests.unit.test_independent_disposable_admission import (
    FAKE_EMULATOR,
    TARGET_REGISTRY_ENV,
    _FixtureHarness,
    _free_port,
)
from atestframework.admit import host_authority

pytestmark = pytest.mark.skipif(
    not plat.SUPPORTED, reason="ManagedSession requires Windows or Linux"
)

REPO = Path(__file__).resolve().parents[2]
SPEC = (
    REPO
    / "examples"
    / "amigaos31-independent-consumer"
    / "specs"
    / "shell_rc_diagnostic.json"
)
SHORTFALL_FREE = BASELINE_FREE - 200


@pytest.fixture
def tmp_path(tmp_path: Path) -> Path:
    return tmp_path.resolve()


@pytest.fixture(autouse=True)
def _isolated_host_authority(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Keep this module off the workstation authority anchor."""
    anchor = tmp_path / "host-authority" / host_authority.AUTHORITY_FILENAME
    monkeypatch.setattr(host_authority, "authority_file_path", lambda: anchor)
    monkeypatch.setattr(host_authority, "_interpreter_package_family", lambda: None)
    monkeypatch.setattr(
        host_authority, "_package_private_root", lambda: tmp_path / "isolated-packages"
    )
    monkeypatch.setattr(host_authority, "_running_under_wsl", lambda: False)
    monkeypatch.delenv(TARGET_REGISTRY_ENV, raising=False)
    monkeypatch.delenv(ACTIVE_OBJECTIVE_ENV, raising=False)
    monkeypatch.delenv(SESSION_RECORD_ENV, raising=False)
    return anchor


def _parent(path: str) -> str | None:
    key = path.rstrip("/")
    if key.endswith(":"):
        return None
    if "/" in key:
        return key.rsplit("/", 1)[0]
    volume, _rest = key.split(":", 1)
    return volume + ":"


class _Quit(Exception):
    """Nested script ``Quit``. The parent ``$RC`` is the guest hypothesis only."""


class _Ram:
    def __init__(self) -> None:
        self.dirs = {"RAM:", "C:"}
        self.files: dict[str, bytes] = {"C:Execute": b""}
        self.retain_staging = False
        self.fault_ram_after_staging_delete: str | None = None
        self.fail_get: set[str] = set()
        self._staging_delete_seen = False

    def list_dir(self, path: str) -> list[dict[str, str]] | str:
        key = path.rstrip("/")
        if (
            key == "RAM:"
            and self._staging_delete_seen
            and self.fault_ram_after_staging_delete
        ):
            if self.fault_ram_after_staging_delete == "malformed":
                return "not-a-list"
            raise RuntimeError("ram enumeration failed")
        if key not in self.dirs:
            raise FileNotFoundError(f"object not found: {path}")
        rows: list[dict[str, str]] = []
        for directory in sorted(self.dirs):
            if _parent(directory) == key:
                rows.append(
                    {"name": directory.split(":")[-1].split("/")[-1], "type": "DIR"}
                )
        for file_path in sorted(self.files):
            if _parent(file_path) == key:
                rows.append({"name": file_path.split("/")[-1], "type": "FILE"})
        return rows

    def mkdir(self, path: str) -> None:
        key = path.rstrip("/")
        parent = _parent(key)
        if parent not in self.dirs:
            raise FileNotFoundError(f"object not found: {parent}")
        self.dirs.add(key)

    def put_bytes(self, data: bytes, path: str) -> None:
        key = path.rstrip("/")
        parent = _parent(key)
        if parent not in self.dirs:
            raise FileNotFoundError(f"object not found: {parent}")
        self.files[key] = bytes(data)

    def get_bytes(self, path: str) -> bytes:
        key = path.rstrip("/")
        if key in self.fail_get:
            raise OSError(f"read failed: {path}")
        if key not in self.files:
            raise FileNotFoundError(f"object not found: {path}")
        return bytes(self.files[key])

    def delete(self, path: str) -> None:
        key = path.rstrip("/")
        staging = STAGING_DIR.rstrip("/")
        if self.retain_staging and (key == staging or key.startswith(staging + "/")):
            return
        if key in self.files:
            del self.files[key]
            return
        if key in self.dirs:
            if key == staging:
                self._staging_delete_seen = True
            prefix = key + "/"
            self.dirs = {item for item in self.dirs if item != key and not item.startswith(prefix)}
            self.files = {
                item: payload
                for item, payload in self.files.items()
                if item != key and not item.startswith(prefix)
            }
            return
        raise FileNotFoundError(f"object not found: {path}")


class _Guest:
    """Apply staged script bytes when the transport receives ``C:Execute``."""

    def __init__(self, ram: _Ram, overrides: dict[str, bytes | None]) -> None:
        self.ram = ram
        self.overrides = overrides
        self.rc = 0
        self.fail_limit = 10

    def command(self, cmd: str) -> None:
        text = cmd.strip()
        lower = text.lower()
        if lower.startswith("cd "):
            self.rc = 0
            return
        if lower.startswith("c:execute "):
            self._script(text.split(None, 1)[1].strip())
            return
        if lower.startswith("echo"):
            self._echo(text)
            return
        self.rc = 10

    def _script(self, path: str) -> None:
        saved = self.fail_limit
        try:
            body = self.ram.files[path.rstrip("/")].decode("latin-1")
        except KeyError:
            self.rc = 10
            return
        try:
            for line in body.splitlines():
                self._line(line)
                if self.rc >= self.fail_limit:
                    break
        except _Quit:
            pass
        finally:
            self.fail_limit = saved

    def _line(self, line: str) -> None:
        stripped = line.strip()
        if not stripped:
            return
        lower = stripped.lower()
        if lower.startswith("failat"):
            self.fail_limit = int(stripped.split()[-1])
            self.rc = 0
            return
        if lower.startswith("quit"):
            self.rc = int(stripped.split()[-1])
            raise _Quit()
        if lower.startswith("echo"):
            self._echo(stripped)
            return
        if lower.startswith("c:execute "):
            self._script(stripped.split(None, 1)[1].strip())
            return
        self.rc = 10

    def _echo(self, line: str) -> None:
        if ">" not in line:
            self.rc = 0
            return
        left, right = line.split(">", 1)
        parts = right.strip().split()
        path = parts[0]
        extra = parts[1:]
        text = left[4:].strip() if left.lower().startswith("echo") else ""
        if text == "" and extra == ["$RC"]:
            payload: bytes | None = f"{self.rc}\n".encode("ascii")
        elif text:
            payload = (text + "\n").encode("ascii")
        else:
            payload = b"\n"
        if path in self.overrides:
            payload = self.overrides[path]
        if payload is None:
            self.rc = 0
            return
        self.ram.files[path] = bytes(payload)
        self.rc = 0


@dataclass
class _Screen:
    title: str = ""
    lines: list[str] = field(default_factory=lambda: ["Workbench screen ready"])
    requester: bool = False
    req_text: str = ""
    typed: list[str] = field(default_factory=list)
    guest: _Guest | None = None
    refuse_endshell: bool = False
    fail_command: str | None = None
    hold_active_command: bool = False
    active_cli: str = ""

    def ui_tree(self) -> list[dict[str, Any]]:
        nodes: list[dict[str, Any]] = [
            {"kind": "window", "title": "Workbench", "x": 0, "y": 0, "w": 640, "h": 200}
        ]
        if self.title:
            nodes.append(
                {
                    "kind": "window",
                    "title": self.title,
                    "active": True,
                    "x": 10,
                    "y": 10,
                    "w": 400,
                    "h": 200,
                }
            )
        return nodes

    def menu_select(self, path: str) -> str:
        if path != "Workbench/Execute command...":
            raise ValueError(path)
        self.requester = True
        self.req_text = ""
        return path

    def render(self) -> str:
        if self.requester:
            return f"window 'Execute a File'\n  {self.req_text}\n"
        return "\n".join(self.lines) + "\n"

    def type_text(self, text: str) -> None:
        if self.requester:
            self.req_text += text
            return
        if self.lines and self.lines[-1].startswith("1.RAM:>"):
            self.lines[-1] = f"1.RAM:> {text}"
        else:
            self.lines.append(f"1.RAM:> {text}")

    def press(self, combo: str) -> None:
        if self.requester:
            if combo == "backspace" and self.req_text:
                self.req_text = self.req_text[:-1]
            elif combo == "return":
                self.requester = False
                self.title = "AmigaShell"
                self.lines = ["1.RAM:> "]
                self.typed.append(self.req_text)
            return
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
        self.typed.append(cmd)
        if cmd.lower() == "endshell":
            if self.refuse_endshell:
                self.lines.append("1.RAM:> ")
                return
            self.title = ""
            self.lines = ["Workbench screen ready"]
            return
        if self.fail_command and cmd == self.fail_command:
            raise RuntimeError(f"uncertain delivery of {cmd}")
        if self.guest is not None and cmd:
            self.guest.command(cmd)
        if self.hold_active_command and cmd and cmd.lower() != "endshell":
            self.active_cli = cmd
            self.hold_active_command = False
        if self.lines and self.lines[-1].startswith("1.RAM:>"):
            self.lines.append("1.RAM:> ")

    def click(self, *_args: Any, **_kwargs: Any) -> None:
        return None

    def close(self) -> None:
        return None


@dataclass
class _Transport:
    ram: _Ram
    screen: _Screen
    free_bytes: int = BASELINE_FREE
    final_free_bytes: int | None = None
    switch_after_reads: int = 2
    reads: int = 0
    poll_seconds: float = 1.0
    shell_settle_seconds: float = 0.0
    retrieved: list[tuple[str, bytes]] = field(default_factory=list)

    def tasks(self) -> list[str]:
        rows = ["1\t1\tWorkbench\t\t5\t0"]
        if self.screen.title:
            rows.append(f"1\t2\tShell\t{self.screen.active_cli}\t5\t0")
        return rows

    def open_channel(self) -> _Channel:
        return _Channel(self.free_bytes)

    def read_resources(self, scratch_used_bytes: int = 0) -> ResourceSnapshot:
        self.reads += 1
        free = self.free_bytes
        if (
            self.final_free_bytes is not None
            and self.reads > self.switch_after_reads
        ):
            free = self.final_free_bytes
        return ResourceSnapshot(
            free_bytes=free,
            reserve_bytes=0,
            scratch_used_bytes=scratch_used_bytes,
            volumes={"RAM": free},
            verified=True,
        )

    def helpers(self) -> dict[str, Any]:
        def get_bytes(path: str) -> bytes:
            data = self.ram.get_bytes(path)
            self.retrieved.append((path, data))
            return data

        return {
            "screen": self.screen,
            "list_dir": self.ram.list_dir,
            "mkdir": self.ram.mkdir,
            "put_bytes": self.ram.put_bytes,
            "delete": self.ram.delete,
            "read_text": lambda path: self.ram.get_bytes(path).decode("latin-1"),
            "get_bytes": get_bytes,
            "screen_text": self.screen.render,
        }


def _definition(spec: Path = SPEC):
    return load_and_validate(json.loads(spec.read_text(encoding="utf-8")))


def _run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    transport: _Transport | None,
    bind_session: bool = True,
    objective_id: str = OBJECTIVE_ID,
    grant_objective: str | None = None,
    grant_active: bool = True,
    machine_id: str = PROPOSED_TARGET_ID,
    spec_path: Path | None = None,
    grant: Any | None = None,
):
    harness = _FixtureHarness(tmp_path)
    if grant is None:
        grant = shell_rc_executable_grant() if grant_active else proposed_shell_rc_grant()
    if grant_objective is not None:
        data = grant.to_dict()
        data["objective_id"] = grant_objective
        from atestframework.admit.disposable_registry import ObjectiveAuthorisationGrant

        grant = ObjectiveAuthorisationGrant.from_dict(data)
    reg, _uae = harness.build_registration(
        machine_id,
        emulator_kind="fake_winuae",
        emulator_exe=harness.fake_exe,
        port=_free_port(),
        grants=(grant,),
        adapters=("disposable_lifecycle",),
        caps=ADMITTED_CAPABILITIES,
    )
    harness.registry.register(reg)
    store = DispositionStore(Path(reg.authoritative_disposition_dir))
    monkeypatch.setenv(ACTIVE_OBJECTIVE_ENV, objective_id)
    spec = SessionSpec(
        name=f"shell-rc-{reg.machine_id}",
        argv=[sys.executable, str(FAKE_EMULATOR), "--port", str(reg.endpoint_port)],
        record_dir=tmp_path / "sessions-shell-rc",
        endpoint=Endpoint("127.0.0.1", reg.endpoint_port),
        ready_timeout=15.0,
        ready_poll=0.05,
        graceful_timeout=5.0,
        kill_timeout=5.0,
        release_timeout=5.0,
        metadata={
            "machine_id": reg.machine_id,
            "emulator_kind": reg.emulator_kind,
            "emulator_exe": reg.emulator_exe,
            "emulator_sha256": reg.emulator_sha256,
            "config_path": reg.config_path,
            "config_sha256": reg.config_sha256,
            "objective_id": objective_id,
        },
    )
    with ManagedSession(spec) as session:
        if bind_session:
            monkeypatch.setenv(SESSION_RECORD_ENV, str(session.record_path))
        adapter = DisposableLifecycleAdapter(
            host="127.0.0.1",
            port=reg.endpoint_port,
            roster="127.0.0.1",
            key="test-secret-key-indep",
            amigent_src=harness.amigent_stub,
            objective_authorised=True,
            require_tls=False,
            expected_machine_id=reg.machine_id,
            authorised_objective_id=objective_id,
            registration=reg,
            controlled_transport=transport,
        )
        runner = LifecycleRunner(
            store, adapter, target_id=reg.machine_id, machine_id=reg.machine_id
        )
        result = runner.run(_definition(spec_path or SPEC))
        held = session
    report = held.teardown_report
    assert report is not None and report.verified
    persisted = (
        json.loads((store.runs / result.run_id / "result.json").read_text(encoding="utf-8"))
        if (store.runs / result.run_id / "result.json").is_file()
        else None
    )
    return result, persisted, store, adapter


def _transport(**overrides: Any) -> _Transport:
    ram = overrides.pop("ram", None) or _Ram()
    overrides_map = overrides.pop("capture_overrides", {})
    initial_title = overrides.pop("initial_title", "")
    refuse_endshell = overrides.pop("refuse_endshell", False)
    fail_command = overrides.pop("fail_command", None)
    hold_active_command = overrides.pop("hold_active_command", False)
    guest = _Guest(ram, overrides_map)
    screen = _Screen(
        guest=guest,
        title=initial_title,
        refuse_endshell=refuse_endshell,
        fail_command=fail_command,
        hold_active_command=hold_active_command,
    )
    return _Transport(ram=ram, screen=screen, **overrides)


def _execute_payload(store: DispositionStore, run_id: str) -> dict[str, Any]:
    matches = list((store.runs / run_id / "evidence").glob("*_execute.json"))
    assert len(matches) == 1, [path.name for path in (store.runs / run_id / "evidence").glob("*")]
    return json.loads(matches[0].read_text(encoding="utf-8"))["payload"]


def _retained_capture(store: DispositionStore, run_id: str, artefact_id: str) -> dict[str, Any]:
    body = store.root / "artefacts" / run_id / f"{artefact_id}.bin"
    return json.loads(body.read_bytes())


def _assert_bound_capture(payload: dict[str, Any], run_id: str) -> None:
    binding = payload["binding"]
    assert binding["run_id"] == run_id
    assert binding["run_id"] != ""
    assert binding["objective_id"] == OBJECTIVE_ID
    assert binding["target_id"] == PROPOSED_TARGET_ID
    assert binding["session_id"]
    assert binding["verification_stage"] == "execute"


def _cleanup_verify(store: DispositionStore, run_id: str) -> list[str]:
    matches = list((store.runs / run_id / "evidence").glob("*_cleanup.json"))
    assert len(matches) == 1
    payload = json.loads(matches[0].read_text(encoding="utf-8"))["payload"]
    return [str(item) for item in payload["verify"]]


def _commands(route: dict[str, Any]) -> list[str]:
    return [cmd for cmd in route["commands_typed"] if cmd.startswith("C:Execute ")]


def test_three_cases_are_retrieved_in_order_and_staging_is_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    transport = _transport()
    result, persisted, store, adapter = _run(tmp_path, monkeypatch, transport=transport)
    assert result.functional == FunctionalVerdict.PASS
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    assert result.cleanup == CleanupDisposition.CLEAN
    assert persisted["functional"] == "PASS"
    payload = _execute_payload(store, result.run_id)
    route = payload["shell_rc_diagnostic"]
    assert route["diagnostic_only"] is True
    assert route["acceptance_result"] is False
    assert route["native_shell_semantics"] is False
    assert route["observation_kind"] == "simulated_controlled_transport"
    assert "authoritative_disposition" not in route
    assert _commands(route) == list(ADMITTED_COMMANDS)
    assert [case["rc"]["value"] for case in route["cases"]] == [0, 7, 20]
    assert route["cases"][0]["stdout"]["value"] == "ATEST_SHELL_RC_0"
    assert route["numeric"] == "OBSERVED"
    assert "list_ram_before" in route["steps"]
    assert route["steps"].index("list_ram_before") < route["steps"].index("mkdir_staging")
    assert route["staging_listed_absent"] is True
    assert route["shell_created_by_session"] is True
    assert route["shell_termination"]["ok"] is True
    assert "EndShell" in transport.screen.typed
    assert transport.screen.title == ""
    assert all("\tShell\t" not in row for row in transport.tasks())
    assert STAGING_DIR.rstrip("/") not in transport.ram.dirs
    retained = _retained_capture(store, result.run_id, route["artefact_id"])
    _assert_bound_capture(retained, result.run_id)
    assert route["case_artefact_ids"]
    for artefact_id in route["case_artefact_ids"]:
        _assert_bound_capture(
            _retained_capture(store, result.run_id, artefact_id), result.run_id
        )
    captures = retained["raw"]["captures"]
    assert bytes.fromhex(captures[f"{STAGING_DIR}/case0.rc"]["hex"]) == b"0\n"
    assert bytes.fromhex(captures[f"{STAGING_DIR}/case7.rc"]["hex"]) == b"7\n"
    assert bytes.fromhex(captures[f"{STAGING_DIR}/case20.rc"]["hex"]) == b"20\n"
    assert bytes.fromhex(captures[f"{STAGING_DIR}/case0.stdout"]["hex"]) == b"ATEST_SHELL_RC_0\n"
    assert retained["semantic"]["diagnostic_only"] is True
    assert retained["semantic"]["acceptance_result"] is False
    assert adapter.last_shell_rc_reclamation["initialisation_signature_bytes_subtracted"] == 0
    assert adapter.last_shell_rc_reclamation["classification"] == "WITHIN_TOLERANCE"
    record = store.load_target(PROPOSED_TARGET_ID)
    assert record.disposition == TargetDisposition.CLEAN
    assert transport.reads >= 3


def test_unexpected_case_seven_stops_case_twenty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    transport = _transport(capture_overrides={f"{STAGING_DIR}/case7.rc": b"10\n"})
    result, _persisted, store, adapter = _run(tmp_path, monkeypatch, transport=transport)
    route = _execute_payload(store, result.run_id)["shell_rc_diagnostic"]
    assert _commands(route) == list(ADMITTED_COMMANDS[:2])
    assert route["cases"][1]["rc"]["value"] == 10
    assert "cause not inferred" in route["cases"][1]["rc"]["reason"]
    assert route["stopped_before"] == "20"
    assert route["numeric"] == "REJECTED"
    retained = _retained_capture(store, result.run_id, route["artefact_id"])
    assert bytes.fromhex(retained["raw"]["captures"][f"{STAGING_DIR}/case7.rc"]["hex"]) == b"10\n"
    assert result.functional == FunctionalVerdict.FAIL
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    assert result.cleanup == CleanupDisposition.CLEAN
    assert store.load_target(PROPOSED_TARGET_ID).disposition == TargetDisposition.CLEAN
    assert adapter.transport_transmissions > 0


def test_mismatched_identity_is_not_retained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    real_execute = DisposableLifecycleAdapter.execute

    def execute(self, ops, *, max_scratch_bytes):
        if ops and ops[0].op.lower() == "diagnose_shell_return_code":
            self.lifecycle_objective_id = "OTHER"
        return real_execute(self, ops, max_scratch_bytes=max_scratch_bytes)

    monkeypatch.setattr(DisposableLifecycleAdapter, "execute", execute)
    result, _persisted, store, _adapter = _run(
        tmp_path, monkeypatch, transport=_transport()
    )
    assert result.infrastructure == InfrastructureOutcome.SETUP_FAILED
    assert any("does not match the active binding" in msg for msg in result.messages)
    root = store.root / "artefacts" / result.run_id
    if root.is_dir():
        for body in root.glob("art-filesystem-*.bin"):
            payload = json.loads(body.read_bytes())
            assert payload["binding"]["run_id"] == result.run_id
            assert payload["binding"]["objective_id"] != "OTHER"


def test_missing_capture_refuses_the_diagnostic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    missing = _transport(capture_overrides={f"{STAGING_DIR}/case7.rc": None}, poll_seconds=0.2)
    result, _persisted, store, _adapter = _run(tmp_path, monkeypatch, transport=missing)
    route = _execute_payload(store, result.run_id)["shell_rc_diagnostic"]
    assert route["cases"][1]["rc"]["reason"] == "capture file missing"
    assert route["cases"][1]["rc"]["value"] is None
    assert route["stopped_before"] == "20"
    absent = _retained_capture(store, result.run_id, route["case_artefact_ids"][1])
    _assert_bound_capture(absent, result.run_id)
    missing_record = absent["raw"]["captures"][f"{STAGING_DIR}/case7.rc"]
    assert missing_record["present"] is False
    assert missing_record["hex"] is None
    assert absent["raw"]["case"]["rc"]["value"] is None
    assert result.functional == FunctionalVerdict.FAIL


def test_malformed_capture_refuses_the_diagnostic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    malformed = _transport(capture_overrides={f"{STAGING_DIR}/case7.rc": b"xx\n"})
    result, _persisted, store, _adapter = _run(tmp_path, monkeypatch, transport=malformed)
    route = _execute_payload(store, result.run_id)["shell_rc_diagnostic"]
    assert route["cases"][1]["rc"]["reason"] == "malformed rc capture"
    assert route["cases"][1]["rc"]["value"] is None
    assert _commands(route) == list(ADMITTED_COMMANDS[:2])
    assert bytes.fromhex(route["captures"][f"{STAGING_DIR}/case7.rc"]["hex"]) == b"xx\n"
    assert result.functional == FunctionalVerdict.FAIL


def test_reclamation_shortfall_keeps_the_numeric_observation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    transport = _transport(final_free_bytes=SHORTFALL_FREE, switch_after_reads=2)
    result, persisted, store, adapter = _run(tmp_path, monkeypatch, transport=transport)
    route = _execute_payload(store, result.run_id)["shell_rc_diagnostic"]
    assert [case["rc"]["value"] for case in route["cases"]] == [0, 7, 20]
    assert result.functional == FunctionalVerdict.PASS
    assert result.cleanup == CleanupDisposition.CLEANUP_FAILED
    assert persisted["cleanup"] == "CLEANUP_FAILED"
    account = adapter.last_shell_rc_reclamation
    assert account["cold_stage3_free_bytes"] == BASELINE_FREE
    assert account["cleanup_free_bytes"] == SHORTFALL_FREE
    assert account["delta_bytes"] == -200
    assert account["initialisation_signature_bytes_subtracted"] == 0
    assert account["classification"] == "RECLAMATION_REJECTED"
    assert store.load_target(PROPOSED_TARGET_ID).disposition == TargetDisposition.TAINTED
    assert route["acceptance_result"] is False


def test_owned_staging_that_remains_fails_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    ram = _Ram()
    ram.retain_staging = True
    transport = _transport(ram=ram)
    result, _persisted, store, _adapter = _run(tmp_path, monkeypatch, transport=transport)
    route = _execute_payload(store, result.run_id)["shell_rc_diagnostic"]
    assert route["numeric"] == "OBSERVED"
    assert result.functional == FunctionalVerdict.PASS
    assert result.cleanup == CleanupDisposition.CLEANUP_FAILED
    verify = " ".join(_cleanup_verify(store, result.run_id))
    assert "owned shell return-code staging remains" in verify
    assert STAGING_DIR.rstrip("/") in transport.ram.dirs
    assert store.load_target(PROPOSED_TARGET_ID).disposition == TargetDisposition.TAINTED


def test_pre_existing_staging_is_not_deleted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    ram = _Ram()
    ram.dirs.add(STAGING_DIR)
    transport = _transport(ram=ram)
    result, _persisted, _store, adapter = _run(tmp_path, monkeypatch, transport=transport)
    assert result.infrastructure == InfrastructureOutcome.SETUP_FAILED
    assert "pre-existing" in " ".join(result.messages)
    assert STAGING_DIR in transport.ram.dirs
    assert not any(cmd.startswith("C:Execute ") for cmd in transport.screen.typed)
    assert adapter.transport_transmissions > 0


def test_missing_session_refuses_before_contact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    missing = _transport()
    result, _persisted, _store, adapter = _run(
        tmp_path,
        monkeypatch,
        transport=missing,
        bind_session=False,
    )
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert result.functional != FunctionalVerdict.PASS
    assert missing.reads == 0
    assert missing.screen.typed == []
    assert adapter.transport_transmissions == 0


def test_unrelated_objective_refuses_before_contact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    unrelated = _transport()
    result, _persisted, _store, adapter = _run(
        tmp_path,
        monkeypatch,
        transport=unrelated,
        objective_id="COMMON_ECHO_DISPOSABLE_LIVE_VALIDATION",
    )
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert unrelated.reads == 0
    assert unrelated.screen.typed == []
    assert adapter.transport_transmissions == 0


def test_inactive_grant_refuses_before_contact_with_the_channel_enabled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from atestframework.adapt.amigent.shell_rc_diagnostic import (
        SHELL_RC_DIAGNOSTIC_LIVE_CHANNEL_ENABLED,
    )

    assert SHELL_RC_DIAGNOSTIC_LIVE_CHANNEL_ENABLED is False
    result, _persisted, _store, adapter = _run(
        tmp_path, monkeypatch, transport=None, grant_active=False
    )
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert "not authorised" in " ".join(result.messages)
    assert adapter.transport_transmissions == 0
    assert adapter.controlled_transport is None


def test_pre_existing_shell_is_not_acquired(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    transport = _transport(initial_title="AmigaShell")
    result, _persisted, _store, _adapter = _run(tmp_path, monkeypatch, transport=transport)
    assert result.infrastructure == InfrastructureOutcome.SETUP_FAILED
    assert "already present" in " ".join(result.messages)
    assert "EndShell" not in transport.screen.typed
    assert not any(cmd.startswith("C:Execute ") for cmd in transport.screen.typed)
    assert STAGING_DIR not in transport.ram.dirs
    assert transport.screen.title == "AmigaShell"


def test_shell_termination_failure_retains_staging(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    transport = _transport(refuse_endshell=True)
    result, _persisted, store, _adapter = _run(tmp_path, monkeypatch, transport=transport)
    route = _execute_payload(store, result.run_id)["shell_rc_diagnostic"]
    assert [case["rc"]["value"] for case in route["cases"]] == [0, 7, 20]
    assert route["numeric"] == "OBSERVED"
    assert route["shell_termination"]["ok"] is False
    assert result.functional == FunctionalVerdict.PASS
    assert result.cleanup == CleanupDisposition.CLEANUP_FAILED
    verify = " ".join(_cleanup_verify(store, result.run_id))
    assert "session-created Shell termination was not verified" in verify
    assert STAGING_DIR in transport.ram.dirs
    assert transport.screen.title == "AmigaShell"
    assert store.load_target(PROPOSED_TARGET_ID).disposition == TargetDisposition.TAINTED


@pytest.mark.parametrize("fault", ["raise", "malformed"])
def test_final_enumeration_failure_is_not_treated_as_absence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
):
    ram = _Ram()
    ram.fault_ram_after_staging_delete = fault
    transport = _transport(ram=ram)
    result, _persisted, store, adapter = _run(tmp_path, monkeypatch, transport=transport)
    route = _execute_payload(store, result.run_id)["shell_rc_diagnostic"]
    assert route["numeric"] == "OBSERVED"
    assert route["enumeration_status"] == ("failed" if fault == "raise" else "malformed")
    assert route["staging_listed_absent"] is False
    assert result.functional == FunctionalVerdict.PASS
    assert result.cleanup == CleanupDisposition.CLEANUP_FAILED
    verify = " ".join(_cleanup_verify(store, result.run_id))
    assert "positive absence was not observed" in verify
    assert adapter.last_shell_rc_reclamation["classification"] == "WITHIN_TOLERANCE"
    assert store.load_target(PROPOSED_TARGET_ID).disposition == TargetDisposition.TAINTED


def test_later_execution_failure_preserves_earlier_captures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    transport = _transport(fail_command=ADMITTED_COMMANDS[1])
    result, _persisted, store, _adapter = _run(tmp_path, monkeypatch, transport=transport)
    route = _execute_payload(store, result.run_id)["shell_rc_diagnostic"]
    assert route["numeric"] == "INCOMPLETE"
    assert [case["case_id"] for case in route["cases"]] == ["0"]
    assert route["cases"][0]["rc"]["value"] == 0
    assert route["cases"][0]["command"] == ADMITTED_COMMANDS[0]
    assert ADMITTED_COMMANDS[2] not in route["commands_typed"]
    assert "EndShell" not in transport.screen.typed
    assert STAGING_DIR in transport.ram.dirs
    assert route["case_artefact_ids"]
    retained = _retained_capture(store, result.run_id, route["case_artefact_ids"][0])
    _assert_bound_capture(retained, result.run_id)
    assert retained["raw"]["case"]["case_id"] == "0"
    assert bytes.fromhex(retained["raw"]["captures"][f"{STAGING_DIR}/case0.rc"]["hex"]) == b"0\n"
    assert result.functional == FunctionalVerdict.FAIL
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    assert result.cleanup == CleanupDisposition.CLEANUP_FAILED
    assert store.load_target(PROPOSED_TARGET_ID).disposition == TargetDisposition.TAINTED


INTERACTIVE_SPEC = (
    REPO / "examples" / "amigaos31-independent-consumer" / "specs" / "shell_interactive_rc.json"
)


def _interactive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **transport_kwargs: Any):
    from atestframework.adapt.amigent.shell_rc_diagnostic import (
        INTERACTIVE_OBJECTIVE_ID,
        INTERACTIVE_TARGET_ID,
        interactive_shell_rc_grant,
    )

    transport = _transport(**transport_kwargs)
    result, persisted, store, adapter = _run(
        tmp_path,
        monkeypatch,
        transport=transport,
        objective_id=INTERACTIVE_OBJECTIVE_ID,
        machine_id=INTERACTIVE_TARGET_ID,
        spec_path=INTERACTIVE_SPEC,
        grant=interactive_shell_rc_grant(),
    )
    return transport, result, persisted, store, adapter


def _session_record(tmp_path: Path) -> dict[str, Any]:
    records = list((tmp_path / "sessions-shell-rc").glob("*.json"))
    assert len(records) == 1
    return json.loads(records[0].read_text(encoding="utf-8"))


def test_interactive_pair_observes_7_and_binds_the_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from atestframework.adapt.amigent.shell_rc_diagnostic import (
        INTERACTIVE_COMMANDS,
        INTERACTIVE_OBJECTIVE_ID,
        INTERACTIVE_SCRIPT,
        INTERACTIVE_TARGET_ID,
    )

    transport, result, _persisted, store, adapter = _interactive(tmp_path, monkeypatch)
    route = _execute_payload(store, result.run_id)["shell_rc_diagnostic"]
    workload = [cmd for cmd in route["commands_typed"] if cmd != "EndShell"]
    assert workload == list(INTERACTIVE_COMMANDS)
    assert "cd RAM:" not in transport.screen.typed
    assert route["commands_typed"].count("C:Execute RAM:atest-shell-rc/quit7.script") == 1
    assert route["steps"].index("execute_complete") < route["steps"].index("echo_rc")
    assert route["numeric"] == "OBSERVED"
    assert route["cases"][0]["rc"]["value"] == 7
    assert route["cases"][0]["provenance"]["retrieval_occurred"] is True
    assert route["cases"][0]["provenance"]["observer"] == "shell_route.get_bytes"
    assert route["staged_script"]["read_back_matches"] is True
    assert bytes.fromhex(route["staged_script"]["read_back_hex"]) == INTERACTIVE_SCRIPT.encode(
        "iso-8859-1"
    )
    assert route["capture_absence_before"]["capture_listed"] is False
    assert route["shell_identity"]["title"] == "AmigaShell"
    assert route["screen_after_execute"]
    assert route["screen_after_capture"]
    assert route["directory_observations"]
    assert route["deliveries"][0]["submission_state"] == "completed"
    assert route["deliveries"][1]["command"] == INTERACTIVE_COMMANDS[1]
    assert route["shell_termination"]["ok"] is True
    assert route["staging_listed_absent"] is True
    assert STAGING_DIR.rstrip("/") not in transport.ram.dirs
    retained = _retained_capture(store, result.run_id, route["artefact_id"])
    record = _session_record(tmp_path)
    assert retained["binding"]["run_id"] == result.run_id
    assert retained["binding"]["session_id"] == record["session_id"]
    assert retained["binding"]["target_id"] == INTERACTIVE_TARGET_ID
    assert retained["binding"]["objective_id"] == INTERACTIVE_OBJECTIVE_ID
    assert record["metadata"]["machine_id"] == INTERACTIVE_TARGET_ID
    assert bytes.fromhex(retained["raw"]["captures"][f"{STAGING_DIR}/case7.rc"]["hex"]) == b"7\n"
    assert adapter.last_shell_rc_reclamation["initialisation_signature_bytes_subtracted"] == 0
    assert adapter.last_shell_rc_reclamation["classification"] == "WITHIN_TOLERANCE"
    assert result.functional == FunctionalVerdict.PASS
    assert result.cleanup == CleanupDisposition.CLEAN
    assert result.infrastructure == InfrastructureOutcome.COMPLETED


def test_interactive_unexpected_integer_is_preserved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from atestframework.adapt.amigent.shell_rc_diagnostic import INTERACTIVE_CAPTURE_PATH

    _transport_obj, result, _persisted, store, _adapter = _interactive(
        tmp_path,
        monkeypatch,
        capture_overrides={INTERACTIVE_CAPTURE_PATH: b"10\n"},
    )
    route = _execute_payload(store, result.run_id)["shell_rc_diagnostic"]
    assert route["numeric"] == "REJECTED"
    assert route["cases"][0]["rc"]["value"] == 10
    assert route["cases"][0]["rc"]["status"] == "rejected"
    assert result.functional == FunctionalVerdict.FAIL
    assert result.cleanup == CleanupDisposition.CLEAN


def test_interactive_verified_absence_is_not_labelled_as_retrieval(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from atestframework.adapt.amigent.shell_rc_diagnostic import INTERACTIVE_CAPTURE_PATH

    _transport_obj, result, _persisted, store, _adapter = _interactive(
        tmp_path,
        monkeypatch,
        capture_overrides={INTERACTIVE_CAPTURE_PATH: None},
    )
    route = _execute_payload(store, result.run_id)["shell_rc_diagnostic"]
    assert route["numeric"] == "REJECTED"
    assert route["cases"][0]["capture_classification"] == "verified_absence"
    assert route["cases"][0]["provenance"]["observer"] == "directory_listing"
    assert route["cases"][0]["provenance"]["retrieval_occurred"] is False
    assert route["cases"][0]["rc"]["value"] is None
    assert result.functional == FunctionalVerdict.FAIL


def test_interactive_failed_retrieval_is_distinct_from_absence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from atestframework.adapt.amigent.shell_rc_diagnostic import INTERACTIVE_CAPTURE_PATH

    ram = _Ram()
    ram.fail_get.add(INTERACTIVE_CAPTURE_PATH)
    _transport_obj, result, _persisted, store, _adapter = _interactive(
        tmp_path, monkeypatch, ram=ram
    )
    route = _execute_payload(store, result.run_id)["shell_rc_diagnostic"]
    assert route["cases"][0]["capture_classification"] == "failed_retrieval"
    assert route["cases"][0]["provenance"]["observer"] == "failed_retrieval"
    assert route["cases"][0]["provenance"]["retrieval_occurred"] is False
    assert route["numeric"] == "REJECTED"


def test_interactive_stops_when_the_first_command_stays_active(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from atestframework.adapt.amigent.shell_rc_diagnostic import INTERACTIVE_COMMANDS

    transport, result, _persisted, store, _adapter = _interactive(
        tmp_path, monkeypatch, hold_active_command=True, poll_seconds=0.2
    )
    route = _execute_payload(store, result.run_id)["shell_rc_diagnostic"]
    assert route["commands_typed"] == [INTERACTIVE_COMMANDS[0]]
    assert INTERACTIVE_COMMANDS[1] not in transport.screen.typed
    assert "EndShell" not in transport.screen.typed
    assert route["numeric"] == "INCOMPLETE"
    assert route["stopped_before"] == "capture"
    assert STAGING_DIR.rstrip("/") in transport.ram.dirs
    assert result.functional == FunctionalVerdict.FAIL
    assert result.cleanup == CleanupDisposition.CLEANUP_FAILED


def test_exhausted_three_case_objective_refuses_without_a_transport(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    result, _persisted, _store, adapter = _run(
        tmp_path, monkeypatch, transport=None, grant_active=True
    )
    assert result.infrastructure != InfrastructureOutcome.COMPLETED
    assert "exhausted" in " ".join(result.messages)
    assert adapter.transport_transmissions == 0


def test_exhausted_interactive_objective_refuses_without_a_transport(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from atestframework.adapt.amigent.shell_rc_diagnostic import (
        INTERACTIVE_OBJECTIVE_ID,
        INTERACTIVE_TARGET_ID,
        interactive_shell_rc_grant,
    )

    result, _persisted, _store, adapter = _run(
        tmp_path,
        monkeypatch,
        transport=None,
        objective_id=INTERACTIVE_OBJECTIVE_ID,
        machine_id=INTERACTIVE_TARGET_ID,
        spec_path=INTERACTIVE_SPEC,
        grant=interactive_shell_rc_grant(),
        grant_active=True,
    )
    assert result.infrastructure != InfrastructureOutcome.COMPLETED
    assert "exhausted" in " ".join(result.messages)
    assert adapter.transport_transmissions == 0


def test_interactive_objective_refuses_an_exhausted_machine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from atestframework.adapt.amigent.shell_rc_diagnostic import (
        INTERACTIVE_OBJECTIVE_ID,
        interactive_shell_rc_grant,
    )

    transport = _transport()
    result, _persisted, _store, _adapter = _run(
        tmp_path,
        monkeypatch,
        transport=transport,
        objective_id=INTERACTIVE_OBJECTIVE_ID,
        machine_id=PROPOSED_TARGET_ID,
        spec_path=INTERACTIVE_SPEC,
        grant=interactive_shell_rc_grant(),
    )
    text = " ".join(result.messages)
    assert result.infrastructure != InfrastructureOutcome.COMPLETED
    assert "exhausted" in text.lower() or "TAINTED" in text or "cannot be reused" in text
    assert not any(cmd.startswith("C:Execute ") for cmd in transport.screen.typed)
