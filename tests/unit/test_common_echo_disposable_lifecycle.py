"""Production disposable lifecycle path for the common Echo contract.

The workload is the AmigaOS 3.1 resident command ``Echo ATEST_ORACLE_OK``.
Disk ``C:Echo`` is absent from the simulated ``C:`` listing and is not rewritten
into the resident command. Admission, the managed-session receipt, the
nine-stage runner and Stage 8 cleanup are the production objects. The target
observations are simulated controlled-transport readings, not live evidence.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from atestframework.adapt.amigent.disposable_lifecycle_adapter import (
    DisposableLifecycleAdapter,
)
from atestframework.adapt.amigent.echo_shell_route_admission import (
    INVOKE_EXECUTE,
    RC_PATH,
    SCRIPT_PATH,
    STDOUT_PATH,
    STAGING_DIR,
    build_confined_shell_script,
    build_resident_echo_numeric_script,
)
from atestframework.adapt.protocol import ResourceSnapshot
from atestframework.admit import host_authority
from atestframework.admit.disposable_registry import (
    ACTIVE_OBJECTIVE_ENV,
    TARGET_REGISTRY_ENV,
    ObjectiveAuthorisationGrant,
)
from atestframework.amiga_dos_oracle import (
    COPY_COMMAND_ABSOLUTE,
    DISPOSABLE_ECHO_ROUTE_COMMAND,
    DISPOSABLE_LIFECYCLE_SESSION_PATH,
    ORACLE_COMMAND_ABSOLUTE,
    ORACLE_STDOUT,
)
from atestframework.disposition.store import DispositionStore
from atestframework.lifecycle.application_lifecycle import (
    ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
    seal_lifecycle_objective_authorisation,
)
from atestframework.lifecycle.durable_artefacts import (
    DurableRetainedArtefactStore,
    decode_observation_payload,
)
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.results.types import (
    CleanupDisposition,
    EvidenceCompleteness,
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
from test_independent_disposable_admission import (
    DEFAULT_CAPS,
    FAKE_EMULATOR,
    _FixtureHarness,
    _free_port,
)

OBJECTIVE = "COMMON_ECHO_DISPOSABLE_LIFECYCLE_INTEGRATION"
TEST_ID = "amigaos31.echo_disposable_lifecycle"
BASELINE_FREE = 8_000_000
SHORTFALL_FREE = BASELINE_FREE - 200
C_COMMANDS = (
    "Avail",
    "Copy",
    "Sort",
    "Execute",
    "Assign",
    "Delete",
    "List",
    "Type",
    "CD",
    "Dir",
)

ASSESSMENT_DIR = (
    Path(__file__).resolve().parents[1] / "fixtures" / "common_echo_disposable"
)


def _check_assessment(name: str, document: dict[str, Any]) -> None:
    """Compare a stable extract of runner evidence with the committed assessment."""
    path = ASSESSMENT_DIR / name
    if os.environ.get("ATEST_WRITE_ECHO_ASSESSMENT") == "1":
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
        return
    committed = json.loads(path.read_text(encoding="utf-8"))
    assert document == committed


pytestmark = pytest.mark.skipif(
    not plat.SUPPORTED, reason="ManagedSession requires Windows or Linux"
)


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


class _Ram:
    """Simulated AmigaDOS volumes. Missing paths raise object-not-found."""

    def __init__(self) -> None:
        self.dirs = {"RAM:", "C:"}
        self.files: dict[str, bytes] = {f"C:{name}": b"" for name in C_COMMANDS}
        self.retain_staging = False

    def list_dir(self, path: str) -> list[dict[str, str]]:
        key = path.rstrip("/")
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

    def read_text(self, path: str) -> str:
        key = path.rstrip("/")
        if key not in self.files:
            raise FileNotFoundError(f"object not found: {path}")
        return self.files[key].decode("latin-1")

    def delete(self, path: str) -> None:
        key = path.rstrip("/")
        staging = STAGING_DIR.rstrip("/")
        if self.retain_staging and (key == staging or key.startswith(staging + "/")):
            return
        if key in self.files:
            del self.files[key]
            return
        if key in self.dirs:
            prefix = key + "/"
            self.dirs = {item for item in self.dirs if item != key and not item.startswith(prefix)}
            self.files = {
                item: payload
                for item, payload in self.files.items()
                if item != key and not item.startswith(prefix)
            }
            return
        raise FileNotFoundError(f"object not found: {path}")


@dataclass
class _Screen:
    title: str = "AmigaShell"
    lines: list[str] = field(default_factory=lambda: ["1.RAM:> "])
    on_execute: Any = None
    blank_after_close: bool = False
    requester: bool = False
    req_text: str = ""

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
        if cmd == "EndShell":
            self.title = ""
            self.lines = [] if self.blank_after_close else ["Workbench screen ready"]
            return
        if self.lines and self.lines[-1].startswith("1.RAM:>"):
            self.lines.append(f"1.RAM:> {cmd}")
            self.lines.append("1.RAM:> ")
        if self.on_execute is not None and cmd == INVOKE_EXECUTE:
            self.on_execute()

    def click(self, *_args: Any, **_kwargs: Any) -> None:
        return None

    def close(self) -> None:
        return None


def _diagnostic_memory() -> bytes:
    """Stable exec and DOS image for qualification observations."""
    memory = bytearray(0x6000)
    memory[4:8] = (0x1000).to_bytes(4, "big")
    memory[0x2000 + 34 : 0x2000 + 38] = (0x3000).to_bytes(4, "big")
    memory[0x3000:0x3004] = (0x1000).to_bytes(4, "big")
    memory[0x3000 + 24 : 0x3000 + 28] = (0x1400).to_bytes(4, "big")
    return bytes(memory)


class _Channel:
    def __init__(self, free_bytes: int) -> None:
        self.free_bytes = free_bytes
        self._memory = _diagnostic_memory()

    def sysinfo(self) -> dict[str, Any]:
        chip = 1_000_000
        fast = self.free_bytes - chip
        return {
            "kickstart": "40.68",
            "os": "AmigaOS 3.1",
            "cpu": "68040",
            "total_free": self.free_bytes,
            "chip_free": chip,
            "fast_free": fast,
            "chip_largest": chip,
            "fast_largest": fast,
            "chip_total": chip,
            "fast_total": fast,
            "observation_kind": "simulated_controlled_transport",
        }

    def tree(self, _path: str) -> list[dict[str, Any]]:
        return []

    def tasks(self) -> list[str]:
        return ["T\t00000001\tWorkbench\t\tprocess\t0\twait"]

    def loaded(self) -> list[str]:
        return ["L\tdos.library\t0\t0\t0\t2000"]

    def peek(self, address: int, length: int) -> bytes:
        start = int(address)
        end = start + int(length)
        if start < 0 or end > len(self._memory):
            return bytes(int(length))
        return self._memory[start:end]

    def volumes(self) -> list[dict[str, Any]]:
        return [{"name": "RAM", "free": self.free_bytes}, {"name": "Workbench"}]

    def close(self) -> None:
        return None


@dataclass
class _Transport:
    """Controlled transport. Resource switches are counted reads, not flags."""

    ram: _Ram
    screen: _Screen
    free_bytes: int = BASELINE_FREE
    final_free_bytes: int | None = None
    switch_after_reads: int = 2
    reads: int = 0
    force_stdout: str | None = None
    force_rc: int | None = None
    force_rc_bytes: bytes | None = None
    omit_rc: bool = False
    fail_byte_paths: tuple[str, ...] = ()
    alternate_rc_bytes: tuple[bytes, ...] = ()
    byte_retrievals: list[str] = field(default_factory=list)
    poll_seconds: float = 4.0
    shortfall_armed: bool = False
    shortfall_after_reads: int = 1
    _armed_reads: int = 0

    def tasks(self) -> list[str]:
        return ["Workbench"]

    def open_channel(self) -> _Channel:
        return _Channel(self.free_bytes)

    def read_resources(self, scratch_used_bytes: int = 0) -> ResourceSnapshot:
        self.reads += 1
        free = self.free_bytes
        if self.shortfall_armed and self.final_free_bytes is not None:
            self._armed_reads += 1
            if self._armed_reads > self.shortfall_after_reads:
                free = self.final_free_bytes
        elif (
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
        self.screen.on_execute = self._interpret_script
        return {
            "screen": self.screen,
            "list_dir": self.ram.list_dir,
            "mkdir": self.ram.mkdir,
            "put_bytes": self.ram.put_bytes,
            "delete": self.ram.delete,
            "read_text": self.ram.read_text,
            "get_bytes": self.get_bytes,
            "screen_text": self.screen.render,
        }

    def get_bytes(self, path: str) -> bytes:
        self.byte_retrievals.append(path)
        if path in self.fail_byte_paths:
            raise OSError(f"byte retrieval failed for {path}")
        if path == RC_PATH and self.alternate_rc_bytes:
            seen = sum(1 for item in self.byte_retrievals if item == RC_PATH)
            return self.alternate_rc_bytes[min(seen - 1, len(self.alternate_rc_bytes) - 1)]
        return self.ram.read_text(path).encode("latin-1")

    def _interpret_script(self) -> None:
        script = self.ram.read_text(SCRIPT_PATH)
        workload = script.splitlines()[0].split(">", 1)[0].strip()
        if self.force_stdout is not None:
            body = self.force_stdout
            rc = 0 if self.force_rc is None else self.force_rc
        elif self.force_rc is not None:
            body = ORACLE_STDOUT + "\n"
            rc = self.force_rc
        elif workload == DISPOSABLE_ECHO_ROUTE_COMMAND:
            body = ORACLE_STDOUT + "\n"
            rc = 0
        elif workload == "C:Avail":
            chip = 1_000_000
            fast = self.free_bytes - chip
            body = (
                "Type Available In-Use Maximum Largest\n"
                f"chip {chip} 0 {chip} {chip}\n"
                f"fast {fast} 0 {fast} {fast}\n"
                f"total {self.free_bytes} 0 {self.free_bytes} {fast}\n"
            )
            rc = 0
        elif workload.upper().startswith("C:ECHO"):
            body = "C:Echo: Unknown command\n"
            rc = 10
        else:
            body = "\n"
            rc = 20
        self.ram.put_bytes(body.encode("latin-1"), STDOUT_PATH)
        if self.omit_rc:
            return
        rc_bytes = (
            self.force_rc_bytes
            if self.force_rc_bytes is not None
            else f"{rc}\n".encode("latin-1")
        )
        self.ram.put_bytes(rc_bytes, RC_PATH)


def _definition(
    command: str = DISPOSABLE_ECHO_ROUTE_COMMAND,
    *,
    extra_prepare: list[dict[str, Any]] | None = None,
) -> Any:
    prepare: list[dict[str, Any]] = [
        {"op": "mkdir", "path": DISPOSABLE_LIFECYCLE_SESSION_PATH}
    ]
    if extra_prepare:
        prepare.extend(extra_prepare)
    return load_and_validate(
        {
            "id": TEST_ID,
            "description": "Common Echo contract on the disposable lifecycle path",
            "environment": "workbench",
            "required_capabilities": [
                "lifecycle.application",
                "sim.baseline",
                "sim.cleanup",
                "sim.filesystem",
            ],
            "resources": {"min_free_bytes": 0, "max_scratch_bytes": 4096},
            "safety": {"write_scope": "ram_volatile"},
            "prepare": prepare,
            "execute": [
                {"op": "observe_application_lifecycle", "command": command}
            ],
            "assertions": [
                {"kind": "output_equals", "value": ORACLE_STDOUT},
                {"kind": "return_code_equals", "value": 0},
            ],
            "evidence": [
                {"kind": "stdout"},
                {"kind": "baseline"},
                {"kind": "application_lifecycle"},
            ],
            "cleanup": [{"op": "rmdir", "path": DISPOSABLE_LIFECYCLE_SESSION_PATH}],
            "cleanup_verify": [
                {"kind": "path_absent", "path": DISPOSABLE_LIFECYCLE_SESSION_PATH}
            ],
        }
    )


def _grant(*commands: str) -> ObjectiveAuthorisationGrant:
    return ObjectiveAuthorisationGrant(
        objective_id=OBJECTIVE,
        authorised_under="ADR-0012",
        permitted_capabilities=(
            "lifecycle.application",
            "obs.amiga_dos_command",
            "sim.baseline",
            "sim.cleanup",
            "sim.filesystem",
        ),
        allowed_commands=commands or (DISPOSABLE_ECHO_ROUTE_COMMAND,),
        permitted_prepare_ops=("mkdir",),
        permitted_cleanup_ops=("rmdir",),
        permitted_execute_ops=("observe_application_lifecycle",),
        max_reclaim_tolerance_bytes=ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
    )


def _authorisation(session_id: str, machine_id: str, command: str) -> Any:
    path = DISPOSABLE_LIFECYCLE_SESSION_PATH
    return seal_lifecycle_objective_authorisation(
        objective_id=OBJECTIVE,
        target_id=machine_id,
        session_id=session_id,
        test_id=TEST_ID,
        fictional=False,
        max_reclaim_tolerance_bytes=ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
        permitted_prepare=[{"op": "mkdir", "args": {"path": path}}],
        permitted_execute=[
            {
                "op": "observe_application_lifecycle",
                "args": {"command": command},
            }
        ],
        permitted_cleanup=[{"op": "rmdir", "args": {"path": path}}],
    )


def _text(result: Any) -> str:
    parts = list(result.messages)
    parts.extend(stage.detail for stage in result.stages)
    parts.append(result.taint_reason)
    return "\n".join(parts)


def _persisted(store: DispositionStore, run_id: str) -> dict[str, Any]:
    return json.loads((store.runs / run_id / "result.json").read_text(encoding="utf-8"))


def _evidence(store: DispositionStore, run_id: str, name: str) -> dict[str, Any]:
    matches = list((store.runs / run_id / "evidence").glob(f"*_{name}.json"))
    assert len(matches) == 1, sorted(p.name for p in (store.runs / run_id / "evidence").glob("*"))
    return json.loads(matches[0].read_text(encoding="utf-8"))


def _run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    machine: str,
    transport: _Transport | None = None,
    command: str = DISPOSABLE_ECHO_ROUTE_COMMAND,
    commands: tuple[str, ...] = (),
    extra_prepare: list[dict[str, Any]] | None = None,
    taint: str | None = None,
    bind_session: bool = True,
    foreign_machine: bool = False,
    authorise_command: str | None = None,
    repeat: int = 1,
    mutate_between: Any = None,
    sink: list | None = None,
):
    harness = _FixtureHarness(tmp_path)
    reg, _uae = harness.build_registration(
        machine,
        emulator_kind="fake_winuae",
        emulator_exe=harness.fake_exe,
        port=_free_port(),
        grants=(_grant(*(commands or (command,))),),
        adapters=("disposable_lifecycle",),
    )
    harness.registry.register(reg)
    store = DispositionStore(Path(reg.authoritative_disposition_dir))
    if taint is not None:
        store.mark_tainted(reg.machine_id, reason=taint, run_id="held-before-echo")
    monkeypatch.setenv(ACTIVE_OBJECTIVE_ENV, OBJECTIVE)
    spec = SessionSpec(
        name=f"echo-{reg.machine_id}",
        argv=[sys.executable, str(FAKE_EMULATOR), "--port", str(reg.endpoint_port)],
        record_dir=tmp_path / f"sessions-{machine}",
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
            "objective_id": OBJECTIVE,
        },
    )
    chosen = transport or _Transport(ram=_Ram(), screen=_Screen())
    with ManagedSession(spec) as session:
        if bind_session:
            monkeypatch.setenv(SESSION_RECORD_ENV, str(session.record_path))
        if foreign_machine:
            record = json.loads(session.record_path.read_text(encoding="utf-8"))
            record["metadata"]["machine_id"] = "foreign-machine"
            session.record_path.write_text(json.dumps(record), encoding="utf-8")
        results = []
        for attempt in range(repeat):
            if attempt and mutate_between is not None:
                mutate_between(chosen)
            adapter = DisposableLifecycleAdapter(
                host="127.0.0.1",
                port=reg.endpoint_port,
                roster="127.0.0.1",
                key="test-secret-key-indep",
                amigent_src=harness.amigent_stub,
                objective_authorised=True,
                require_tls=False,
                expected_machine_id=reg.machine_id,
                authorised_objective_id=OBJECTIVE,
                registration=reg,
                controlled_transport=chosen,
            )
            runner = LifecycleRunner(
                store, adapter, target_id=reg.machine_id, machine_id=reg.machine_id
            )
            result = runner.run(
                _definition(command, extra_prepare=extra_prepare),
                lifecycle_authorisation=_authorisation(
                    session.session_id,
                    reg.machine_id,
                    authorise_command or command,
                ),
            )
            results.append(result)
        if sink is not None:
            sink.append(
                {
                    "registration": reg,
                    "store": store,
                    "session_id": session.session_id,
                    "machine_id": reg.machine_id,
                    "adapter": adapter,
                }
            )
        result = results[0]
        persisted = (
            _persisted(store, result.run_id)
            if (store.runs / result.run_id / "result.json").is_file()
            else None
        )
        held_session = session
    report = held_session.teardown_report
    assert report is not None and report.verified
    if repeat > 1:
        return results, store, chosen
    return result, persisted, store, chosen


def test_production_path_passes_with_clean_stage8_and_persisted_oracle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    result, persisted, store, transport = _run(
        tmp_path, monkeypatch, machine="amigaos31-echo-pass"
    )
    assert result.functional == FunctionalVerdict.PASS
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    assert result.cleanup == CleanupDisposition.CLEAN
    assert result.evidence_completeness == EvidenceCompleteness.COMPLETE
    assert persisted["functional"] == result.functional.value
    assert persisted["infrastructure"] == result.infrastructure.value
    assert persisted["cleanup"] == result.cleanup.value
    assert persisted["run_id"] == result.run_id
    execute = _evidence(store, result.run_id, "execute")
    payload = execute["payload"]
    assert payload["output"] == ORACLE_STDOUT
    assert payload["rc"] == 0
    capture = _echo_capture_payload(store, result.run_id)
    expected_script = build_resident_echo_numeric_script().encode("iso-8859-1").hex()
    assert capture["raw"]["capture_mechanism"] == "resident_echo_dollar_rc"
    assert capture["raw"]["script_staged_hex"] == expected_script
    assert capture["raw"]["script_read_back_hex"] == expected_script
    assert bytes.fromhex(capture["raw"]["rc_data_hex"]) == b"0\n"
    assert payload["command"] == DISPOSABLE_ECHO_ROUTE_COMMAND
    route = payload["echo_route"]
    assert route["simulated"] is True
    assert route["observation_kind"] == "simulated_controlled_transport"
    assert route["route_command"] == DISPOSABLE_ECHO_ROUTE_COMMAND
    assert route["common_contract_command"] == ORACLE_COMMAND_ABSOLUTE
    assert route["disk_c_echo_assumed"] is False
    assert "Echo" not in C_COMMANDS
    cleanup = _evidence(store, result.run_id, "cleanup")
    assert cleanup["payload"]["verify"] == []
    assert transport.reads >= 3
    assert not result.tainted
    stage8 = next(stage for stage in persisted["stages"] if stage["stage"] == 8)
    _check_assessment(
        "positive-lifecycle.json",
        {
            "observation_kind": "simulated_controlled_transport",
            "live_target": False,
            "functional": persisted["functional"],
            "infrastructure": persisted["infrastructure"],
            "cleanup": persisted["cleanup"],
            "evidence_completeness": persisted["evidence_completeness"],
            "command": payload["command"],
            "output": payload["output"],
            "rc": payload["rc"],
            "echo_route": route,
            "cleanup_verify": cleanup["payload"]["verify"],
            "stage8_status": stage8["status"],
        },
    )


def test_incorrect_stdout_is_a_functional_rejection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    transport = _Transport(ram=_Ram(), screen=_Screen(), force_stdout="NOPE\n")
    result, persisted, _store, _transport = _run(
        tmp_path, monkeypatch, machine="amigaos31-echo-stdout", transport=transport
    )
    text = _text(result)
    assert result.functional == FunctionalVerdict.FAIL
    assert persisted["functional"] == FunctionalVerdict.FAIL.value
    assert "output_equals: got 'NOPE' want 'ATEST_ORACLE_OK'" in text
    assert result.cleanup == CleanupDisposition.CLEAN


def test_nonzero_return_code_is_a_functional_rejection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    transport = _Transport(ram=_Ram(), screen=_Screen(), force_rc=5)
    result, persisted, _store, _transport = _run(
        tmp_path, monkeypatch, machine="amigaos31-echo-rc", transport=transport
    )
    text = _text(result)
    assert result.functional == FunctionalVerdict.FAIL
    assert persisted["functional"] == FunctionalVerdict.FAIL.value
    assert "return_code_equals: got 5 want 0" in text


def _echo_capture_payload(store: DispositionStore, run_id: str) -> dict[str, Any]:
    from atestframework.lifecycle.durable_artefacts import (
        DurableRetainedArtefactStore,
        decode_observation_payload,
    )

    execute = _evidence(store, run_id, "execute")
    capture = execute["payload"]["echo_capture"]
    retained = DurableRetainedArtefactStore.load(Path(store.root) / "artefacts" / run_id)
    record = retained.get(capture["artefact_id"])
    assert record is not None
    assert record.content_digest == capture["content_digest_record"]
    return decode_observation_payload(record.content)


def test_resident_echo_retains_decimal_seven_and_rejects_the_zero_oracle(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    expected = build_resident_echo_numeric_script().encode("iso-8859-1")
    assert expected == (
        b"Echo ATEST_ORACLE_OK >RAM:atest-apollo-behav/stdout\n"
        b"Echo >RAM:atest-apollo-behav/rc $RC\n"
    )
    assert "IF WARN" not in expected.decode("ascii")
    assert "IF WARN" in build_confined_shell_script(
        "C:Avail", allow_disposable_utilities=True
    )
    assert "IF WARN" in build_confined_shell_script(ORACLE_COMMAND_ABSOLUTE)
    transport = _Transport(ram=_Ram(), screen=_Screen(), force_rc_bytes=b"7\n")
    result, persisted, store, _transport = _run(
        tmp_path, monkeypatch, machine="amigaos31-echo-seven", transport=transport
    )
    payload = _echo_capture_payload(store, result.run_id)
    assert bytes.fromhex(payload["raw"]["script_staged_hex"]) == expected
    assert payload["raw"]["script_read_back_hex"] == payload["raw"]["script_staged_hex"]
    text = _text(result)
    assert "return_code_equals: got 7 want 0" in text
    assert result.functional == FunctionalVerdict.FAIL
    payload = _echo_capture_payload(store, result.run_id)
    assert bytes.fromhex(payload["raw"]["rc_data_hex"]) == b"7\n"
    assert payload["raw"]["capture_mechanism"] == "resident_echo_dollar_rc"
    assert payload["raw"]["script_read_back_matches"] is True
    assert payload["binding"]["run_id"] == persisted["run_id"]
    assert payload["binding"]["verification_stage"] == "execute"


@pytest.mark.parametrize(
    "payload",
    [b"$RC\n", b"\n", b"07\n", b"7\n7\n", b"FAIL\n", bytes([0xB2, 0x0A]), b"1" * 11 + b"\n"],
)
def test_malformed_resident_echo_capture_is_not_rewritten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, payload: bytes
):
    transport = _Transport(ram=_Ram(), screen=_Screen(), force_rc_bytes=payload)
    result, _persisted, store, _transport = _run(
        tmp_path,
        monkeypatch,
        machine=f"amigaos31-echo-malformed-{payload.hex()}",
        transport=transport,
    )
    assert result.functional == FunctionalVerdict.FAIL
    assert _evidence(store, result.run_id, "execute")["payload"]["rc"] is None
    captured = _echo_capture_payload(store, result.run_id)
    assert bytes.fromhex(captured["raw"]["rc_data_hex"]) == payload
    assert captured["raw"]["rc_parse_reason"] != "numeric return code retained"


def test_parser_rejects_non_ascii_and_excessive_digits_without_raising():
    from atestframework.amiga_dos_oracle import parse_resident_echo_return_code

    value, reason = parse_resident_echo_return_code(bytes([0xB2, 0x0A]))
    assert value is None
    assert reason == "malformed return-code capture"
    value, reason = parse_resident_echo_return_code(b"1" * 11 + b"\n")
    assert value is None
    assert reason == "excessive numeric return-code capture"
    value, reason = parse_resident_echo_return_code(b"7\n")
    assert value == 7


def test_failed_byte_retrieval_does_not_reuse_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    transport = _Transport(
        ram=_Ram(), screen=_Screen(), fail_byte_paths=(RC_PATH,)
    )
    result, _persisted, store, _transport = _run(
        tmp_path,
        monkeypatch,
        machine="amigaos31-echo-bytes-failed",
        transport=transport,
    )
    assert result.functional != FunctionalVerdict.PASS
    assert "got 0" not in _text(result)
    captured = _echo_capture_payload(store, result.run_id)
    assert "rc_data_hex" not in captured["raw"]
    assert captured["raw"]["stdout_data_hex"]
    assert captured["raw"]["captured_bytes_present"] is False
    assert RC_PATH in transport.byte_retrievals


def test_one_byte_retrieval_is_the_retained_observation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    transport = _Transport(
        ram=_Ram(),
        screen=_Screen(),
        alternate_rc_bytes=(b"0\n", b"7\n"),
    )
    result, _persisted, store, _transport = _run(
        tmp_path,
        monkeypatch,
        machine="amigaos31-echo-one-retrieval",
        transport=transport,
    )
    assert result.functional == FunctionalVerdict.PASS
    assert transport.byte_retrievals.count(RC_PATH) == 1
    captured = _echo_capture_payload(store, result.run_id)
    assert bytes.fromhex(captured["raw"]["rc_data_hex"]) == b"0\n"
    assert _evidence(store, result.run_id, "execute")["payload"]["rc"] == 0


def test_foreign_identity_is_refused_before_retention(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from atestframework.adapt.amigent.disposable_lifecycle_adapter import (
        DisposableLifecycleAdapter,
    )

    original = DisposableLifecycleAdapter._retain_echo_capture

    def foreign(self, route, command):
        self.lifecycle_target_id = "foreign-machine"
        return original(self, route, command)

    monkeypatch.setattr(DisposableLifecycleAdapter, "_retain_echo_capture", foreign)
    result, _persisted, _store, _transport = _run(
        tmp_path, monkeypatch, machine="amigaos31-echo-foreign-identity"
    )
    assert result.functional != FunctionalVerdict.PASS
    assert "does not match the active binding" in _text(result)


def test_missing_resident_echo_capture_does_not_invent_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    transport = _Transport(ram=_Ram(), screen=_Screen(), omit_rc=True)
    result, _persisted, store, _transport = _run(
        tmp_path, monkeypatch, machine="amigaos31-echo-missing-rc", transport=transport
    )
    assert result.infrastructure != InfrastructureOutcome.COMPLETED
    assert "not ready" in _text(result)
    assert result.functional != FunctionalVerdict.PASS
    evidence_dir = store.runs / result.run_id / "evidence"
    for path in evidence_dir.glob("*.json"):
        assert "echo_capture" not in path.read_text(encoding="utf-8")


def test_retained_staging_is_rejected_by_the_route(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    ram = _Ram()
    ram.retain_staging = True
    transport = _Transport(ram=ram, screen=_Screen())
    result, persisted, _store, _transport = _run(
        tmp_path, monkeypatch, machine="amigaos31-echo-staging", transport=transport
    )
    text = _text(result)
    assert "staging still present after delete" in text
    assert result.cleanup == CleanupDisposition.CLEANUP_FAILED
    assert persisted["cleanup"] == CleanupDisposition.CLEANUP_FAILED.value
    assert result.functional != FunctionalVerdict.PASS


def test_reclamation_shortfall_observes_distinct_free_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    transport = _Transport(
        ram=_Ram(),
        screen=_Screen(),
        free_bytes=BASELINE_FREE,
        final_free_bytes=SHORTFALL_FREE,
        switch_after_reads=2,
    )
    result, persisted, store, transport = _run(
        tmp_path, monkeypatch, machine="amigaos31-echo-short", transport=transport
    )
    text = _text(result)
    assert f"final={SHORTFALL_FREE}" in text
    assert f"baseline={BASELINE_FREE}" in text
    assert "delta=200" in text
    assert "tolerance=64" in text
    assert "not the active run" not in text
    assert result.cleanup == CleanupDisposition.CLEANUP_FAILED
    assert persisted["cleanup"] == CleanupDisposition.CLEANUP_FAILED.value
    assert result.functional == FunctionalVerdict.FAIL
    cleanup = _evidence(store, result.run_id, "cleanup")
    verify = " ".join(cleanup["payload"]["verify"])
    assert str(BASELINE_FREE) in verify and str(SHORTFALL_FREE) in verify
    assert transport.free_bytes != transport.final_free_bytes
    _check_assessment(
        "reclamation-shortfall.json",
        {
            "observation_kind": "simulated_controlled_transport",
            "live_target": False,
            "functional": persisted["functional"],
            "infrastructure": persisted["infrastructure"],
            "cleanup": persisted["cleanup"],
            "baseline_free_bytes": BASELINE_FREE,
            "final_free_bytes": SHORTFALL_FREE,
            "delta_bytes": BASELINE_FREE - SHORTFALL_FREE,
            "tolerance_bytes": 64,
            "cleanup_verify": cleanup["payload"]["verify"],
            "rejection_contains_distinct_readings": True,
        },
    )


def test_missing_screen_health_is_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    screen = _Screen(blank_after_close=True)
    transport = _Transport(ram=_Ram(), screen=screen)
    result, persisted, _store, _transport = _run(
        tmp_path, monkeypatch, machine="amigaos31-echo-health", transport=transport
    )
    text = _text(result)
    assert "target-health observation missing" in text
    assert result.functional == FunctionalVerdict.FAIL
    assert persisted["functional"] == FunctionalVerdict.FAIL.value


def test_foreign_machine_identity_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    result, _persisted, _store, _transport = _run(
        tmp_path,
        monkeypatch,
        machine="amigaos31-echo-foreign",
        foreign_machine=True,
    )
    text = _text(result)
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert "managed session target identity mismatch" in text
    assert "foreign-machine" in text


def test_missing_session_authority_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    result, _persisted, _store, _transport = _run(
        tmp_path,
        monkeypatch,
        machine="amigaos31-echo-nosession",
        bind_session=False,
    )
    text = _text(result)
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert "managed session verification failed" in text
    assert result.functional != FunctionalVerdict.PASS


def test_held_disposition_refuses_the_run_and_a_later_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    reason = "reclaim hold preserved"
    results, store, _transport = _run(
        tmp_path,
        monkeypatch,
        machine="amigaos31-echo-held",
        taint=reason,
        repeat=2,
    )
    assert len(results) == 2
    for result in results:
        assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
        assert reason in _text(result)
        assert result.functional != FunctionalVerdict.PASS
    record = json.loads(
        (store.targets / "amigaos31-echo-held.json").read_text(encoding="utf-8")
    )
    assert record["disposition"] != "CLEAN"


def test_unauthorised_command_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    result, _persisted, _store, _transport = _run(
        tmp_path,
        monkeypatch,
        machine="amigaos31-echo-command",
        command=COPY_COMMAND_ABSOLUTE,
        commands=(DISPOSABLE_ECHO_ROUTE_COMMAND,),
        authorise_command=COPY_COMMAND_ABSOLUTE,
    )
    text = _text(result)
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert COPY_COMMAND_ABSOLUTE in text
    assert "not permitted under objective" in text
    assert result.functional != FunctionalVerdict.PASS


def test_unrelated_prepare_operation_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    result, _persisted, _store, _transport = _run(
        tmp_path,
        monkeypatch,
        machine="amigaos31-echo-write",
        extra_prepare=[
            {
                "op": "write",
                "path": "RAM:atest/lifecycle-disposable/extra",
                "data": "x",
            }
        ],
    )
    text = _text(result)
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert "prepare operation 'write'" in text
    assert "not permitted under objective" in text


def test_path_qualified_c_echo_is_not_rewritten_to_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    result, persisted, store, _transport = _run(
        tmp_path,
        monkeypatch,
        machine="amigaos31-echo-c-echo",
        command=ORACLE_COMMAND_ABSOLUTE,
        commands=(ORACLE_COMMAND_ABSOLUTE, DISPOSABLE_ECHO_ROUTE_COMMAND),
    )
    text = _text(result)
    assert result.functional == FunctionalVerdict.FAIL
    assert "C:Echo: Unknown command" in text
    assert persisted["functional"] == FunctionalVerdict.FAIL.value
    execute = _evidence(store, result.run_id, "execute")
    assert execute["payload"]["command"] == ORACLE_COMMAND_ABSOLUTE
    assert execute["payload"]["echo_route"]["invocation"] == "path_qualified_c_echo"
    assert execute["payload"]["echo_route"]["simulated"] is True


def _acceptance():
    import importlib
    import sys

    cons = Path(__file__).resolve().parents[2] / "examples" / "amigaos31-independent-consumer"
    sys.path.insert(0, str(cons))
    return importlib.import_module("acceptance")


def _inspect(store, run_id, *, session_id: str, machine_id: str):
    acceptance = _acceptance()
    return acceptance.inspect_run_evidence(
        Path(store.root),
        run_id,
        machine_id=machine_id,
        session_id=session_id,
        objective_id=OBJECTIVE,
    )


def test_output_alone_does_not_select_the_echo_workload():
    acceptance = _acceptance()
    is_echo, command, problems = acceptance._admitted_echo_identity(
        {"test_id": "amigaos31.indep.avail_lifecycle", "target_id": "machine"},
        recorded_command="C:Avail",
        objective_id="QUALIFIED_APPLICATION_LIFECYCLE_VALIDATION",
    )
    assert is_echo is False
    assert command is None
    assert problems == []


def test_independent_evaluator_accepts_retained_echo_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    acceptance = _acceptance()
    sink: list[dict[str, Any]] = []

    def wrong_stdout(transport: _Transport) -> None:
        transport.force_stdout = "NOPE\n"
        transport.screen.title = "AmigaShell"
        transport.screen.lines = ["1.RAM:> "]

    results, store, _transport = _run(
        tmp_path,
        monkeypatch,
        machine="amigaos31-echo-accept",
        repeat=2,
        mutate_between=wrong_stdout,
        sink=sink,
    )
    primary, follow = results
    ctx = sink[0]
    assert primary.functional == FunctionalVerdict.PASS
    assert primary.cleanup == CleanupDisposition.CLEAN
    assert follow.functional == FunctionalVerdict.FAIL
    assert follow.infrastructure == InfrastructureOutcome.COMPLETED
    assert follow.cleanup == CleanupDisposition.CLEAN
    facts, problems = _inspect(
        store,
        primary.run_id,
        session_id=ctx["session_id"],
        machine_id=ctx["machine_id"],
    )
    assert problems == [], problems
    assert facts["workload_oracle"] == "echo"
    assert facts["workload_oracle_ok"] is True
    assert facts["durable_artefact_contract"] == "historical_echo"
    assert facts["echo_staging_presence_status"] == "confirmed_absent"
    assert facts["avail_oracle_ok"] is False
    execute = _evidence(store, primary.run_id, "execute")
    capture = execute["payload"]["echo_capture"]
    assert capture["captured_bytes_present"] is True
    assert capture["run_id"] == primary.run_id
    assert capture["session_id"] == ctx["session_id"]
    assert capture["target_id"] == ctx["machine_id"]
    assert capture["objective_id"] == OBJECTIVE
    record = json.loads(
        (store.targets / f"{ctx['machine_id']}.json").read_text(encoding="utf-8")
    )
    held = tmp_path / "held-legacy" / "disposition" / "targets"
    held_file = next(held.glob("*.json"))
    held_sha = hashlib.sha256(held_file.read_bytes()).hexdigest()
    from atestframework.validate.validate import ValidationError, load_and_validate

    cons = Path(__file__).resolve().parents[2] / "examples" / "amigaos31-independent-consumer"

    def _refused(name: str) -> str:
        spec = json.loads((cons / "specs" / name).read_text(encoding="utf-8"))
        try:
            load_and_validate(spec)
        except ValidationError as exc:
            return str(exc)
        raise AssertionError(f"{name} was accepted")

    from atestframework.admit.disposable_registry import (
        DisposableTargetRegistry,
        TargetAdmissionError,
        verify_live_session_target_admission,
        verify_no_state_dir_bypass,
    )

    try:
        verify_no_state_dir_bypass(ctx["registration"], tmp_path / "bypass-state")
        bypass_error = ""
    except TargetAdmissionError as exc:
        bypass_error = str(exc)
    monkeypatch.delenv(SESSION_RECORD_ENV, raising=False)
    try:
        verify_live_session_target_admission(
            DisposableTargetRegistry(),
            machine_id=ctx["machine_id"],
            objective_id=OBJECTIVE,
            adapter_name="disposable_lifecycle",
        )
        nosess_message = ""
    except TargetAdmissionError as exc:
        nosess_message = str(exc)
    summary = {
        "schema": "atestframework.independent_consumer_workflow_summary.v1",
        "objective_id": OBJECTIVE,
        "held_target_preserved": True,
        "installation": {"editable": False, "distinct_from_rc2": True},
        "prelaunch_negatives": {
            "held_legacy_target": {
                "checked": True,
                "disposition": "TAINTED",
                "admissible": False,
                "prelaunch_exit_code": 1,
                "preserved_byte_for_byte": True,
                "sha256_before": held_sha,
                "sha256_after": hashlib.sha256(held_file.read_bytes()).hexdigest(),
            },
            "limitation_observe_amiga_dos_command_avail": {
                "exit_code": 1,
                "stderr": _refused("limitation_dos_avail.json"),
            },
            "prohibited_amiga_exec": {
                "exit_code": 1,
                "stderr": _refused("prohibited_exec.json"),
            },
            "outside_managed_session_attempt": {
                "infrastructure": "PREREQUISITE_BLOCKED",
                "functional": "NOT_EXECUTED",
                "messages": [nosess_message],
            },
            "state_dir_bypass_attempt": {
                "exit_code": 1,
                "stderr": bypass_error,
                "bypass_targets_created": False,
            },
        },
        "managed_session": {
            "session_id": ctx["session_id"],
            "status": "COMPLETED_TEARDOWN_VERIFIED",
            "teardown_verified": True,
            "post_check_endpoint_free": True,
        },
        "registered_target": {
            "machine_id": ctx["machine_id"],
            "authoritative_disposition_dir": str(store.root),
        },
        "genuine_execution": {
            "disposition_before_primary": "CLEAN",
            "disposition_after_primary": "CLEAN",
            "disposition_record_after_primary": record,
            "positive_run_result": {
                "run_id": primary.run_id,
                "functional": primary.functional.value,
                "infrastructure": primary.infrastructure.value,
                "cleanup": primary.cleanup.value,
                "evidence_completeness": primary.evidence_completeness.value,
                "tainted": primary.tainted,
            },
            "followup_check": {
                "mode": "wrong_expected_functional_fail_check",
                "exit_code": 1,
                "result": {
                    "functional": follow.functional.value,
                    "infrastructure": follow.infrastructure.value,
                    "cleanup": follow.cleanup.value,
                },
                "disposition_after": "CLEAN",
            },
            "evidence_problems": [],
        },
    }
    assessed = acceptance.assess(summary, disposition_dir=Path(store.root))
    assert assessed["verdict"] == acceptance.VERDICT_FUNCTIONAL_PASS, assessed[
        "unsatisfied"
    ]
    assert assessed["recorded_command_rc"] == 0


def test_independent_evaluator_demonstrates_reclamation_shortfall(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    acceptance = _acceptance()
    sink: list[dict[str, Any]] = []
    transport = _Transport(
        ram=_Ram(),
        screen=_Screen(),
        free_bytes=BASELINE_FREE,
        final_free_bytes=SHORTFALL_FREE,
        switch_after_reads=2,
    )
    results, store, _transport = _run(
        tmp_path,
        monkeypatch,
        machine="amigaos31-echo-defect",
        transport=transport,
        repeat=2,
        sink=sink,
    )
    primary, follow = results
    ctx = sink[0]
    assert primary.cleanup == CleanupDisposition.CLEANUP_FAILED
    assert primary.tainted
    assert follow.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert follow.functional == FunctionalVerdict.NOT_EXECUTED
    facts, problems = _inspect(
        store,
        primary.run_id,
        session_id=ctx["session_id"],
        machine_id=ctx["machine_id"],
    )
    assert problems == [], problems
    assert facts["reclaim_delta_bytes"] == 200
    record = json.loads(
        (store.targets / f"{ctx['machine_id']}.json").read_text(encoding="utf-8")
    )
    assert record["disposition"] == "TAINTED"
    assert record["taint_run_id"] == primary.run_id
    held = tmp_path / "held-legacy" / "disposition" / "targets"
    held_file = next(held.glob("*.json"))
    held_sha = hashlib.sha256(held_file.read_bytes()).hexdigest()
    summary = {
        "schema": "atestframework.independent_consumer_workflow_summary.v1",
        "objective_id": OBJECTIVE,
        "held_target_preserved": True,
        "installation": {"editable": False, "distinct_from_rc2": True},
        "prelaunch_negatives": {
            "held_legacy_target": {
                "checked": True,
                "disposition": "TAINTED",
                "admissible": False,
                "prelaunch_exit_code": 1,
                "preserved_byte_for_byte": True,
                "sha256_before": held_sha,
                "sha256_after": held_sha,
            },
            "limitation_observe_amiga_dos_command_avail": {
                "exit_code": 1,
                "stderr": "observe_amiga_dos_command admits only C:Echo",
            },
            "prohibited_amiga_exec": {
                "exit_code": 1,
                "stderr": "physical EXEC operation 'amiga_exec' is blocked",
            },
            "outside_managed_session_attempt": {
                "infrastructure": "PREREQUISITE_BLOCKED",
                "functional": "NOT_EXECUTED",
                "messages": [
                    "managed session verification failed for "
                    f"{ctx['machine_id']!r}: ATEST_MANAGED_SESSION_RECORD not set"
                ],
            },
            "state_dir_bypass_attempt": {
                "exit_code": 1,
                "stderr": (
                    "disposition bypass refused; "
                    "authoritative_disposition=CLEAN, admissible=True"
                ),
                "bypass_targets_created": False,
            },
        },
        "managed_session": {
            "session_id": ctx["session_id"],
            "teardown_verified": True,
            "post_check_endpoint_free": True,
        },
        "genuine_execution": {
            "disposition_before_primary": "CLEAN",
            "disposition_after_primary": "TAINTED",
            "disposition_record_after_primary": record,
            "positive_run_result": {
                "run_id": primary.run_id,
                "functional": primary.functional.value,
                "infrastructure": primary.infrastructure.value,
                "cleanup": primary.cleanup.value,
                "evidence_completeness": primary.evidence_completeness.value,
                "tainted": primary.tainted,
                "taint_reason": primary.taint_reason,
            },
            "followup_check": {
                "mode": "post_taint_prerequisite_blocked_check",
                "exit_code": 1,
                "result": {
                    "infrastructure": follow.infrastructure.value,
                    "functional": follow.functional.value,
                    "messages": list(follow.messages),
                },
                "disposition_after": "TAINTED",
            },
            "evidence_problems": [],
        },
    }
    assessed = acceptance.assess(summary, disposition_dir=Path(store.root))
    assert (
        assessed["verdict"] == acceptance.VERDICT_DEFECT_DETECTION
    ), assessed["unsatisfied"]


def test_independent_evaluator_rejects_missing_malformed_and_foreign_echo_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from atestframework.lifecycle.durable_artefacts import (
        DurableRetainedArtefactStore,
        decode_observation_payload,
    )

    sink: list[dict[str, Any]] = []
    result, _persisted, store, _transport = _run(
        tmp_path, monkeypatch, machine="amigaos31-echo-evidence", sink=sink
    )
    ctx = sink[0]
    execute_path = next((store.runs / result.run_id / "evidence").glob("*_execute.json"))
    original = execute_path.read_text(encoding="utf-8")

    def inspect():
        return _inspect(
            store,
            result.run_id,
            session_id=ctx["session_id"],
            machine_id=ctx["machine_id"],
        )

    doc = json.loads(original)
    body = doc.get("payload") or doc
    body.pop("echo_capture", None)
    execute_path.write_text(json.dumps(doc), encoding="utf-8")
    _facts, missing = inspect()
    assert any("echo capture evidence missing" in item for item in missing), missing

    execute_path.write_text(original, encoding="utf-8")
    doc = json.loads(original)
    body = doc.get("payload") or doc
    foreign = dict(body["echo_capture"])
    foreign["run_id"] = "foreign-run"
    body["echo_capture"] = foreign
    execute_path.write_text(json.dumps(doc), encoding="utf-8")
    _facts, foreign_problems = inspect()
    assert any("foreign-run" in item for item in foreign_problems), foreign_problems

    execute_path.write_text(original, encoding="utf-8")
    artefact_store = DurableRetainedArtefactStore.load(
        Path(store.root) / "artefacts" / result.run_id
    )
    captured = None
    for item in artefact_store._records.values():
        if item.domain != "filesystem":
            continue
        payload = decode_observation_payload(item.content)
        if (payload.get("raw") or {}).get("event") == "echo_capture":
            captured = payload
            break
    assert captured is not None
    malformed = json.loads(json.dumps(captured))
    malformed["raw"]["stdout_data_hex"] = "zz"
    retained = artefact_store.retain(domain="filesystem", payload=malformed)
    doc = json.loads(original)
    body = doc.get("payload") or doc
    body["echo_capture"]["artefact_id"] = retained.artefact_id
    body["echo_capture"]["content_digest_record"] = retained.content_digest
    execute_path.write_text(json.dumps(doc), encoding="utf-8")
    _facts, malformed_problems = inspect()
    assert any(
        "data_hex is malformed" in item for item in malformed_problems
    ), malformed_problems

    _facts, unbound = acceptance_inspect_foreign_objective(
        store, result.run_id, ctx
    )
    assert any("not bound to objective" in item for item in unbound), unbound


def test_independent_evaluator_rejects_capture_disagreeing_with_persisted_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Transport bytes stay intact; disagreement with the execution result is refused."""
    sink: list[dict[str, Any]] = []
    result, _persisted, store, _transport = _run(
        tmp_path, monkeypatch, machine="amigaos31-echo-capture-consistency", sink=sink
    )
    ctx = sink[0]
    execute_path = next((store.runs / result.run_id / "evidence").glob("*_execute.json"))
    original = execute_path.read_text(encoding="utf-8")

    def inspect():
        return _inspect(
            store,
            result.run_id,
            session_id=ctx["session_id"],
            machine_id=ctx["machine_id"],
        )

    _facts, clean = inspect()
    assert clean == [], clean
    doc = json.loads(original)
    body = doc.get("payload") or doc
    body["output"] = "NOT_THE_CAPTURED_STDOUT"
    execute_path.write_text(json.dumps(doc), encoding="utf-8")
    _facts, stdout_problems = inspect()
    assert any(
        "captured stdout disagrees with the persisted execution result" in item
        for item in stdout_problems
    ), stdout_problems

    doc = json.loads(original)
    body = doc.get("payload") or doc
    body["rc"] = 7
    execute_path.write_text(json.dumps(doc), encoding="utf-8")
    _facts, rc_problems = inspect()
    assert any(
        "captured return code disagrees with the persisted execution result" in item
        for item in rc_problems
    ), rc_problems
    execute_path.write_text(original, encoding="utf-8")


def test_altered_capture_metadata_does_not_select_the_legacy_parser(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from atestframework.lifecycle.durable_artefacts import (
        DurableRetainedArtefactStore,
        decode_observation_payload,
    )

    sink: list[dict[str, Any]] = []
    result, _persisted, store, _transport = _run(
        tmp_path, monkeypatch, machine="amigaos31-echo-metadata", sink=sink
    )
    ctx = sink[0]
    execute_path = next((store.runs / result.run_id / "evidence").glob("*_execute.json"))
    original = execute_path.read_text(encoding="utf-8")
    artefact_store = DurableRetainedArtefactStore.load(
        Path(store.root) / "artefacts" / result.run_id
    )

    def inspect():
        return _inspect(
            store,
            result.run_id,
            session_id=ctx["session_id"],
            machine_id=ctx["machine_id"],
        )

    def repoint(mutate) -> None:
        doc = json.loads(original)
        body = doc.get("payload") or doc
        current = artefact_store.get(body["echo_capture"]["artefact_id"])
        assert current is not None
        payload = decode_observation_payload(current.content)
        mutated = json.loads(json.dumps(payload))
        mutate(mutated, body["echo_capture"])
        retained = artefact_store.retain(domain="filesystem", payload=mutated)
        body["echo_capture"]["artefact_id"] = retained.artefact_id
        body["echo_capture"]["content_digest_record"] = retained.content_digest
        execute_path.write_text(json.dumps(doc), encoding="utf-8")

    repoint(lambda payload, summary: payload["raw"].__setitem__("capture_mechanism", ""))
    _facts, missing_mechanism = inspect()
    assert any("capture mechanism missing or altered" in item for item in missing_mechanism)

    execute_path.write_text(original, encoding="utf-8")
    repoint(
        lambda payload, summary: payload["raw"].__setitem__("script_read_back_hex", "00")
    )
    _facts, mismatched = inspect()
    assert any("script read-back missing or mismatched" in item for item in mismatched)
    execute_path.write_text(original, encoding="utf-8")


def acceptance_inspect_foreign_objective(store, run_id: str, ctx: dict) -> tuple:
    acceptance = _acceptance()
    return acceptance.inspect_run_evidence(
        Path(store.root),
        run_id,
        machine_id=ctx["machine_id"],
        session_id=ctx["session_id"],
        objective_id="SOME_OTHER_OBJECTIVE",
    )


def test_echo_live_objective_grant_is_narrow_and_refuses_other_workloads(tmp_path: Path):
    import importlib
    import sys

    from atestframework.admit.disposable_registry import (
        ObjectiveAuthorisationGrant,
        TargetAdmissionError,
    )
    from atestframework.admit.registered_binding import enforce_objective_grant_scope
    from atestframework.amiga_dos_oracle import (
        COPY_COMMAND_ABSOLUTE,
        DISPOSABLE_ECHO_ROUTE_COMMAND,
        ORACLE_COMMAND_ABSOLUTE,
        SORT_COMMAND_ABSOLUTE,
    )
    from atestframework.model.load import load_and_validate
    from tools.provision_amigaos31_disposable_target import (
        COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE,
        objective_grant_scope,
        objective_qualification_binding,
    )

    caps, execute_ops, commands = objective_grant_scope(
        COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE
    )
    qualification_commands, admitted_plan = objective_qualification_binding(
        COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE
    )
    assert commands == (DISPOSABLE_ECHO_ROUTE_COMMAND,)
    assert set(qualification_commands) == {"C:Avail", "NewShell"}
    assert admitted_plan == "Q-amigaos31-a4000-workbench-newshell"
    assert "C:Avail" not in commands
    assert ORACLE_COMMAND_ABSOLUTE not in commands
    assert SORT_COMMAND_ABSOLUTE not in commands
    assert COPY_COMMAND_ABSOLUTE not in commands
    assert "qualify_execution_environment" in execute_ops
    assert "observe_application_lifecycle" in execute_ops
    assert set(execute_ops) == {
        "qualify_execution_environment",
        "observe_application_lifecycle",
    }

    cons = Path(__file__).resolve().parents[2] / "examples" / "amigaos31-independent-consumer"
    sys.path.insert(0, str(cons))
    qal = importlib.import_module("qualified_application_lifecycle")
    assert COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE in qal.SUPPORTED_OBJECTIVES
    assert qal.DEFAULT_APPLICATION_SPEC[COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE].name == (
        "echo_lifecycle_pass.json"
    )
    assert qal._allowed_commands_for_objective(
        COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE
    ) == set(commands)
    parsed = qal._preflight_template(cons / "specs" / "echo_live_target_template.json")
    assert parsed["objective_id"] == COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE
    assert parsed["max_reclaim_tolerance_bytes"] == 64
    config = qal._write_target_config(
        tmp_path / "echo-workload-probe.json",
        target="amigaos31-a4000-echo-unprovisioned",
        amigent=cons,
        objective=COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE,
    )
    assert config["target_id"] == qal.ECHO_WORKLOAD_ID
    assert config["target_id"] != config["registered_target"]

    grant = ObjectiveAuthorisationGrant(
        objective_id=COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE,
        authorised_under="ADR-0012",
        permitted_capabilities=caps,
        allowed_commands=commands,
        qualification_commands=qualification_commands,
        admitted_qualification_plan=admitted_plan,
        permitted_execute_ops=execute_ops,
        permitted_prepare_ops=("mkdir",),
        permitted_cleanup_ops=("rmdir",),
        max_reclaim_tolerance_bytes=64,
    )
    reg = type(
        "R",
        (),
        {
            "machine_id": "offline-echo",
            "find_objective_grant": lambda self, _o: grant,
            "permitted_adapters": ("disposable_lifecycle",),
        },
    )()
    echo_defn = load_and_validate(
        json.loads(
            (cons / "specs" / "echo_lifecycle_pass.json").read_text(encoding="utf-8")
        )
    )
    sort_raw = json.loads(
        (cons / "specs" / "sort_lifecycle_pass.json").read_text(encoding="utf-8")
    )
    copy_raw = json.loads(
        (cons / "specs" / "copy_lifecycle_pass.json").read_text(encoding="utf-8")
    )
    sort_command = json.loads(json.dumps(sort_raw))
    copy_command = json.loads(json.dumps(copy_raw))
    for raw in (sort_command, copy_command):
        raw["prepare"] = [op for op in raw["prepare"] if op.get("op") != "write"]
    enforce_objective_grant_scope(
        reg, grant, echo_defn, adapter_name="disposable_lifecycle"
    )
    with pytest.raises(TargetAdmissionError, match="write"):
        enforce_objective_grant_scope(
            reg, grant, load_and_validate(sort_raw), adapter_name="disposable_lifecycle"
        )
    with pytest.raises(TargetAdmissionError, match="admitted resident Echo"):
        enforce_objective_grant_scope(
            reg,
            grant,
            load_and_validate(sort_command),
            adapter_name="disposable_lifecycle",
        )
    with pytest.raises(TargetAdmissionError, match="admitted resident Echo"):
        enforce_objective_grant_scope(
            reg,
            grant,
            load_and_validate(copy_command),
            adapter_name="disposable_lifecycle",
        )
    echo_body = json.loads(
        (cons / "specs" / "echo_lifecycle_pass.json").read_text(encoding="utf-8")
    )
    sort_on_echo = json.loads(json.dumps(echo_body))
    sort_on_echo["execute"][0]["command"] = SORT_COMMAND_ABSOLUTE
    copy_on_echo = json.loads(json.dumps(echo_body))
    copy_on_echo["execute"][0]["command"] = COPY_COMMAND_ABSOLUTE
    with pytest.raises(TargetAdmissionError, match="C:Sort"):
        enforce_objective_grant_scope(
            reg, grant, load_and_validate(sort_on_echo), adapter_name="disposable_lifecycle"
        )
    with pytest.raises(TargetAdmissionError, match="C:Copy"):
        enforce_objective_grant_scope(
            reg, grant, load_and_validate(copy_on_echo), adapter_name="disposable_lifecycle"
        )
    avail_raw = json.loads(
        (cons / "specs" / "avail_lifecycle_pass.json").read_text(encoding="utf-8")
    )
    with pytest.raises(TargetAdmissionError, match="admitted resident Echo"):
        enforce_objective_grant_scope(
            reg, grant, load_and_validate(avail_raw), adapter_name="disposable_lifecycle"
        )
    foreign_plan = json.loads(
        (cons / "specs" / "environment_qualification.json").read_text(encoding="utf-8")
    )
    foreign_plan["execute"][0]["plan"] = "P1"
    with pytest.raises(TargetAdmissionError, match="ADR-0015"):
        enforce_objective_grant_scope(
            reg,
            grant,
            load_and_validate(foreign_plan),
            adapter_name="disposable_lifecycle",
        )
    path_qualified = json.loads(json.dumps(
        json.loads((cons / "specs" / "echo_lifecycle_pass.json").read_text(encoding="utf-8"))
    ))
    path_qualified["execute"][0]["command"] = ORACLE_COMMAND_ABSOLUTE
    with pytest.raises(TargetAdmissionError, match="not the admitted resident Echo"):
        enforce_objective_grant_scope(
            reg,
            grant,
            load_and_validate(path_qualified),
            adapter_name="disposable_lifecycle",
        )
    avail_as_application = json.loads(json.dumps(path_qualified))
    avail_as_application["execute"][0]["command"] = "C:Avail"
    with pytest.raises(TargetAdmissionError, match="not the admitted resident Echo"):
        enforce_objective_grant_scope(
            reg,
            grant,
            load_and_validate(avail_as_application),
            adapter_name="disposable_lifecycle",
        )
    from atestframework.validate.validate import ValidationError

    unrelated = json.loads(json.dumps(path_qualified))
    unrelated["execute"][0]["op"] = "observe_amiga_dos_command"
    with pytest.raises(ValidationError, match="cannot mix with confined micro-app"):
        load_and_validate(unrelated)

    unrestricted = json.loads(json.dumps(path_qualified))
    unrestricted["execute"][0]["op"] = "amiga_exec"
    with pytest.raises(ValidationError, match="physical EXEC"):
        load_and_validate(unrestricted)
    with pytest.raises(SystemExit, match="admitted resident Echo"):
        qal._resolve_application_spec(
            COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE,
            str(cons / "specs" / "avail_lifecycle_pass.json"),
        )


def _instant_sleep(_seconds: float = 0, *_args: Any, **_kwargs: Any) -> None:
    return None


def _patch_route_waits(monkeypatch: pytest.MonkeyPatch) -> None:
    for module in (
        "atestframework.adapt.amigent.reclamation_diagnostic.time",
        "atestframework.adapt.amigent.echo_shell_route_runner.time",
        "atestframework.adapt.amigent.shell_command_delivery.time",
    ):
        monkeypatch.setattr(f"{module}.sleep", _instant_sleep)


def _live_grant() -> ObjectiveAuthorisationGrant:
    from tools.provision_amigaos31_disposable_target import (
        COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE,
        objective_grant_scope,
        objective_qualification_binding,
    )

    caps, execute_ops, commands = objective_grant_scope(
        COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE
    )
    qualification_commands, admitted_plan = objective_qualification_binding(
        COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE
    )
    return ObjectiveAuthorisationGrant(
        objective_id=COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE,
        authorised_under="ADR-0012",
        permitted_capabilities=caps,
        allowed_commands=commands,
        qualification_commands=qualification_commands,
        admitted_qualification_plan=admitted_plan,
        permitted_prepare_ops=("mkdir",),
        permitted_cleanup_ops=("rmdir",),
        permitted_execute_ops=execute_ops,
        max_reclaim_tolerance_bytes=ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
    )


def _consumer():
    import importlib

    cons = Path(__file__).resolve().parents[2] / "examples" / "amigaos31-independent-consumer"
    if str(cons) not in sys.path:
        sys.path.insert(0, str(cons))
    return importlib.import_module("qualified_application_lifecycle"), cons


def _workspace_present(ram: _Ram) -> bool:
    leaf = DISPOSABLE_LIFECYCLE_SESSION_PATH.rstrip("/")
    return leaf in ram.dirs or DISPOSABLE_LIFECYCLE_SESSION_PATH in ram.dirs


def _reseal_admission(admission: dict[str, Any], **changes: str) -> dict[str, Any]:
    from atestframework.adapt.application_ready_baseline import _canonical_digest

    package = json.loads(json.dumps(admission))
    evidence = package["qualification_evidence"]
    evidence.update(changes)
    evidence["content_digest"] = _canonical_digest(evidence)
    provenance = package["cold_baseline_provenance"]
    markers = provenance.get("markers") or {}
    marker_names = {
        "target_id": "live_baseline_target_id",
        "session_id": "live_baseline_session_id",
        "run_id": "live_baseline_run_id",
        "objective_id": "live_baseline_objective_id",
    }
    for key, value in changes.items():
        if key in provenance:
            provenance[key] = value
        marker = marker_names.get(key)
        if marker in markers:
            markers[marker] = value
    package["content_digest"] = _canonical_digest(package)
    return package


def _reseal_measurement(admission: dict[str, Any], section: str, **changes: Any) -> dict[str, Any]:
    """Re-digest a package whose measurements no longer match retained observations."""
    from atestframework.adapt.application_ready_baseline import _canonical_digest

    package = json.loads(json.dumps(admission))
    evidence = package["qualification_evidence"]
    block = dict(evidence[section])
    block.update(changes)
    evidence[section] = block
    evidence["content_digest"] = _canonical_digest(evidence)
    package["content_digest"] = _canonical_digest(package)
    return package


def _echo_application_definition() -> Any:
    _qal, cons = _consumer()
    return load_and_validate(
        json.loads((cons / "specs" / "echo_lifecycle_pass.json").read_text(encoding="utf-8"))
    )


def _qualification_definition() -> Any:
    _qal, cons = _consumer()
    spec = json.loads(
        (cons / "specs" / "environment_qualification.json").read_text(encoding="utf-8")
    )
    spec["execute"][0]["plan"] = "Q-amigaos31-a4000-workbench-newshell"
    return load_and_validate(spec)


@contextmanager
def _qualified_session(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    machine: str,
    transport: _Transport,
):
    """Qualification, then the production Echo spec, inside one managed session."""
    from atestframework.adapt.application_ready_baseline import (
        build_qualification_evidence_record,
        build_qualified_environment_admission,
    )
    from atestframework.qualification_profile import (
        PROFILE_ID,
        PROFILE_OPERATING_SYSTEM,
        PROFILE_ROUTE_ID,
    )

    qal, _cons = _consumer()
    _patch_route_waits(monkeypatch)
    harness = _FixtureHarness(tmp_path)
    reg, _uae = harness.build_registration(
        machine,
        emulator_kind="fake_winuae",
        emulator_exe=harness.fake_exe,
        port=_free_port(),
        grants=(_live_grant(),),
        adapters=("disposable_lifecycle",),
        caps=(*DEFAULT_CAPS, "diag.environment_qualification"),
    )
    harness.registry.register(reg)
    store = DispositionStore(Path(reg.authoritative_disposition_dir))
    monkeypatch.setenv(ACTIVE_OBJECTIVE_ENV, qal.ECHO_OBJECTIVE)
    spec = SessionSpec(
        name=f"echo-qualified-{reg.machine_id}",
        argv=[sys.executable, str(FAKE_EMULATOR), "--port", str(reg.endpoint_port)],
        record_dir=tmp_path / f"sessions-{machine}",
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
            "objective_id": qal.ECHO_OBJECTIVE,
        },
    )
    with ManagedSession(spec) as session:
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
            authorised_objective_id=qal.ECHO_OBJECTIVE,
            registration=reg,
            controlled_transport=transport,
        )
        runner = LifecycleRunner(
            store,
            adapter,
            target_id=qal.ECHO_WORKLOAD_ID,
            machine_id=reg.machine_id,
        )
        qualification = runner.run(_qualification_definition())
        assert qualification.functional == FunctionalVerdict.PASS, qualification.to_dict()
        assert qualification.infrastructure == InfrastructureOutcome.COMPLETED
        assert qualification.cleanup == CleanupDisposition.CLEAN
        profile, _retained, problems = qal._verified_qualification_handoff(
            disposition=Path(store.root),
            run_id=qualification.run_id,
            reported_result=qualification.to_dict(),
            machine_id=reg.machine_id,
            session_id=session.session_id,
            objective_id=qal.ECHO_OBJECTIVE,
        )
        assert problems == [], problems
        assert profile is not None and profile.get("verdict") == "ACCEPT"
        cold_path = (
            Path(store.root)
            / "runs"
            / qualification.run_id
            / "evidence"
            / "live_baseline_admission.json"
        )
        cold_provenance = json.loads(cold_path.read_text(encoding="utf-8"))
        evidence = build_qualification_evidence_record(
            evidence_id=f"{qualification.run_id}:qualification",
            profile_id=PROFILE_ID,
            initialisation=profile["initialisation"],
            qualification=profile["qualification"],
            framework_resources=profile["framework_resources"],
            run_id=qualification.run_id,
            objective_id=qal.ECHO_OBJECTIVE,
            target_id=reg.machine_id,
            operating_system=PROFILE_OPERATING_SYSTEM,
            route_id=PROFILE_ROUTE_ID,
            boot_id=session.session_id,
            session_id=session.session_id,
        )
        admission = build_qualified_environment_admission(
            qualification_evidence=evidence,
            cold_baseline=profile["cold_start_comparison"]["cold"],
            cold_baseline_provenance=cold_provenance,
            profile_id=PROFILE_ID,
        )
        assert not _workspace_present(transport.ram)
        context = {
            "registration": reg,
            "store": store,
            "session_id": session.session_id,
            "machine_id": reg.machine_id,
            "workload_id": qal.ECHO_WORKLOAD_ID,
            "qualification": qualification,
            "profile": profile,
            "admission": admission,
            "harness": harness,
        }
        yield context
    report = session.teardown_report
    assert report is not None and report.verified
    context["teardown_verified"] = True


def _application_runner(context: dict[str, Any], transport: _Transport, admission: Any):
    reg = context["registration"]
    qal, _cons = _consumer()
    adapter = DisposableLifecycleAdapter(
        host="127.0.0.1",
        port=reg.endpoint_port,
        roster="127.0.0.1",
        key="test-secret-key-indep",
        amigent_src=context["harness"].amigent_stub,
        objective_authorised=True,
        require_tls=False,
        expected_machine_id=reg.machine_id,
        authorised_objective_id=qal.ECHO_OBJECTIVE,
        registration=reg,
        controlled_transport=transport,
        qualified_environment_admission=admission,
    )
    runner = LifecycleRunner(
        context["store"],
        adapter,
        target_id=context["workload_id"],
        machine_id=reg.machine_id,
    )
    path = DISPOSABLE_LIFECYCLE_SESSION_PATH
    authorisation = seal_lifecycle_objective_authorisation(
        objective_id=qal.ECHO_OBJECTIVE,
        target_id=reg.machine_id,
        session_id=context["session_id"],
        test_id="amigaos31.indep.echo_lifecycle",
        fictional=False,
        max_reclaim_tolerance_bytes=ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
        permitted_prepare=[{"op": "mkdir", "args": {"path": path}}],
        permitted_execute=[
            {"op": "observe_application_lifecycle", "args": {"command": DISPOSABLE_ECHO_ROUTE_COMMAND}}
        ],
        permitted_cleanup=[{"op": "rmdir", "args": {"path": path}}],
    )
    return runner.run(_echo_application_definition(), lifecycle_authorisation=authorisation)


def test_live_objective_refuses_unqualified_application_before_mutation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """A direct adapter run cannot turn the live objective into historical Echo."""
    qal, _cons = _consumer()
    transport = _Transport(ram=_Ram(), screen=_Screen(title="", lines=["Workbench screen ready"]))
    with _qualified_session(
        tmp_path, monkeypatch, machine="amigaos31-echo-unqualified-live", transport=transport
    ) as context:
        before = set(transport.ram.dirs)
        refused = _application_runner(context, transport, None)
        assert refused.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
        assert refused.functional == FunctionalVerdict.NOT_EXECUTED
        assert "qualified environment admission is missing" in _text(refused)
        from atestframework.adapt.errors import AdapterError
        from atestframework.model.types import Operation

        direct = DisposableLifecycleAdapter(
            host="127.0.0.1",
            port=context["registration"].endpoint_port,
            roster="127.0.0.1",
            key="test-secret-key-indep",
            amigent_src=context["harness"].amigent_stub,
            objective_authorised=True,
            require_tls=False,
            expected_machine_id=context["machine_id"],
            authorised_objective_id=qal.ECHO_OBJECTIVE,
            registration=context["registration"],
            controlled_transport=transport,
        )
        with pytest.raises(AdapterError, match="qualified Echo application|qualified environment admission"):
            direct.execute(
                (
                    Operation(
                        "observe_application_lifecycle",
                        {"command": DISPOSABLE_ECHO_ROUTE_COMMAND},
                    ),
                ),
                max_scratch_bytes=65536,
            )
        with pytest.raises(AdapterError, match="not the admitted resident Echo"):
            direct.execute(
                (
                    Operation(
                        "observe_application_lifecycle",
                        {"command": ORACLE_COMMAND_ABSOLUTE},
                    ),
                ),
                max_scratch_bytes=65536,
            )
        assert set(transport.ram.dirs) == before
        assert not _workspace_present(transport.ram)


def test_qualified_echo_acceptance_and_admission_boundary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    acceptance = _acceptance()
    qal, _cons = _consumer()
    transport = _Transport(
        ram=_Ram(),
        screen=_Screen(title="", lines=["Workbench screen ready"]),
        poll_seconds=1.0,
    )
    with _qualified_session(
        tmp_path,
        monkeypatch,
        machine="amigaos31-echo-qualified",
        transport=transport,
    ) as context:
        held_file = next(
            (tmp_path / "held-legacy" / "disposition" / "targets").glob("*.json")
        )
        held_before = hashlib.sha256(held_file.read_bytes()).hexdigest()
        admission = context["admission"]
        store = context["store"]
        refusals = {
            "missing": None,
            "foreign": _reseal_admission(admission, target_id="foreign-machine"),
            "stale": _reseal_admission(admission, session_id="stale-session"),
            "mismatched": {**admission, "profile_id": "not-the-profile"},
            "redigested": _reseal_measurement(
                admission, "initialisation", retained_bytes=1
            ),
        }
        expected = {
            "missing": "qualified environment admission is missing",
            "foreign": "qualification admission target is foreign",
            "stale": "qualification admission session is stale",
            "mismatched": "qualification admission is mismatched",
            "redigested": "does not match the retained observations",
        }
        for name, package in refusals.items():
            before = set(transport.ram.dirs)
            refused = _application_runner(context, transport, package)
            assert refused.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED, name
            assert refused.functional == FunctionalVerdict.NOT_EXECUTED, name
            assert expected[name] in _text(refused), _text(refused)
            assert set(transport.ram.dirs) == before
        result = _application_runner(context, transport, admission)
        assert result.target_id == context["workload_id"]
        assert result.target_id != context["machine_id"]
        persisted = _persisted(store, result.run_id)
        execute = _evidence(store, result.run_id, "execute")
        capture = execute["payload"]["echo_capture"]
        assert result.functional == FunctionalVerdict.PASS
        assert result.infrastructure == InfrastructureOutcome.COMPLETED
        assert result.cleanup == CleanupDisposition.CLEAN
        assert result.evidence_completeness == EvidenceCompleteness.COMPLETE
        assert persisted["functional"] == "PASS"
        assert execute["payload"]["output"] == ORACLE_STDOUT
        assert execute["payload"]["rc"] == 0
        assert capture["captured_bytes_present"] is True
        retained = DurableRetainedArtefactStore.load(
            Path(store.root) / "artefacts" / result.run_id
        )
        record = retained.get(capture["artefact_id"])
        assert record is not None
        assert record.content_digest == capture["content_digest_record"]
        raw = decode_observation_payload(record.content)["raw"]
        stdout_bytes = bytes.fromhex(raw["stdout_data_hex"])
        rc_bytes = bytes.fromhex(raw["rc_data_hex"])
        assert stdout_bytes.decode("latin-1").strip() == execute["payload"]["output"]
        assert int(rc_bytes.decode("latin-1").strip()) == execute["payload"]["rc"]
        facts, problems = acceptance.inspect_run_evidence(
            Path(store.root),
            result.run_id,
            machine_id=context["machine_id"],
            session_id=context["session_id"],
            objective_id=qal.ECHO_OBJECTIVE,
        )
        assert problems == [], problems
        assert facts["durable_artefact_contract"] == "qualified_echo"
        assert facts["qualification_run_id"] == context["qualification"].run_id
        context["application"] = result
        context["facts"] = facts
        context["persisted"] = persisted
        assert hashlib.sha256(held_file.read_bytes()).hexdigest() == held_before
        context["held_sha"] = held_before
    assert context["teardown_verified"] is True
    from atestframework.admit.disposable_registry import (
        DisposableTargetRegistry,
        TargetAdmissionError,
        verify_live_session_target_admission,
    )

    monkeypatch.delenv(SESSION_RECORD_ENV, raising=False)
    try:
        verify_live_session_target_admission(
            DisposableTargetRegistry(),
            machine_id=context["machine_id"],
            objective_id=qal.ECHO_OBJECTIVE,
            adapter_name="disposable_lifecycle",
        )
        nosess_message = ""
    except TargetAdmissionError as exc:
        nosess_message = str(exc)
    assert "managed session verification failed" in nosess_message
    profile = context["profile"]
    facts = context["facts"]
    result = context["application"]
    summary = {
        "schema": "atestframework.independent_consumer_workflow_summary.v1",
        "objective_id": qal.ECHO_OBJECTIVE,
        "qualified_environment_scope": True,
        "profile_id": profile["profile_id"],
        "held_target_preserved": True,
        "protected_records_unchanged": True,
        "protected_records_before": {"held_legacy_disposition": context["held_sha"]},
        "protected_records_after": {"held_legacy_disposition": context["held_sha"]},
        "cold_start_result_remains_independent": True,
        "historical_cold_start_failure_overwritten": False,
        "installation": {"editable": False, "distinct_from_rc2": True},
        "qualified_execution": {
            "qualification": {
                "profile_assessment": profile,
                "disposition_after": "CLEAN",
            }
        },
        "result_sections": {
            "cold_start_comparison": profile["cold_start_comparison"],
            "initialisation_accounting": profile["initialisation"],
            "qualification": profile["qualification"],
            "application_ready_baseline": {
                "free_bytes": facts["reclaim_baseline_free_bytes"],
                "qualification_run_id": facts["qualification_run_id"],
            },
            "application": {
                "run_id": result.run_id,
                "functional": result.functional.value,
                "infrastructure": result.infrastructure.value,
                "cleanup": result.cleanup.value,
            },
            "disposition_and_teardown": {
                "teardown_verified": True,
                "machine_id": context["machine_id"],
            },
        },
        "prelaunch_negatives": {
            "outside_managed_session_attempt": {
                "infrastructure": "PREREQUISITE_BLOCKED",
                "functional": "NOT_EXECUTED",
                "messages": [nosess_message],
            }
        },
        "managed_session": {
            "session_id": context["session_id"],
            "status": "COMPLETED_TEARDOWN_VERIFIED",
            "teardown_verified": True,
            "post_check_endpoint_free": True,
        },
        "registered_target": {
            "machine_id": context["machine_id"],
            "authoritative_disposition_dir": str(context["store"].root),
        },
        "genuine_execution": {
            "disposition_before_primary": "CLEAN",
            "disposition_after_primary": "CLEAN",
            "positive_run_result": {
                "run_id": result.run_id,
                "functional": result.functional.value,
                "infrastructure": result.infrastructure.value,
                "cleanup": result.cleanup.value,
                "evidence_completeness": result.evidence_completeness.value,
                "tainted": result.tainted,
            },
            "followup_check": {"mode": "qualified_scope_no_followup"},
            "evidence_problems": [],
        },
    }
    assessed = acceptance.assess(summary, disposition_dir=Path(context["store"].root))
    assert assessed["verdict"] == acceptance.VERDICT_FUNCTIONAL_PASS, assessed["unsatisfied"]
    _check_assessment(
        "qualified-positive.assessment.json",
        {
            "observation_kind": "simulated_controlled_transport",
            "live_target": False,
            "verdict": assessed["verdict"],
            "scope": assessed["scope"],
            "durable_artefact_contract": facts["durable_artefact_contract"],
            "functional": result.functional.value,
            "infrastructure": result.infrastructure.value,
            "cleanup": result.cleanup.value,
            "evidence_completeness": result.evidence_completeness.value,
            "qualification_profile_verdict": profile["verdict"],
            "echo_capture_bytes_agree_with_persisted_result": True,
            "teardown_verified": context["teardown_verified"],
        },
    )


def test_qualified_echo_reclamation_shortfall_is_detected_and_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """A 200-byte shortfall after a real qualification taints and then refuses."""
    acceptance = _acceptance()
    qal, _cons = _consumer()
    transport = _Transport(
        ram=_Ram(),
        screen=_Screen(title="", lines=["Workbench screen ready"]),
        poll_seconds=1.0,
    )
    with _qualified_session(
        tmp_path,
        monkeypatch,
        machine="amigaos31-echo-qualified-shortfall",
        transport=transport,
    ) as context:
        held_file = next(
            (tmp_path / "held-legacy" / "disposition" / "targets").glob("*.json")
        )
        held_before = hashlib.sha256(held_file.read_bytes()).hexdigest()
        from atestframework.admit.disposable_registry import (
            TargetAdmissionError,
            verify_live_session_target_admission,
        )

        session_record = os.environ[SESSION_RECORD_ENV]
        monkeypatch.delenv(SESSION_RECORD_ENV, raising=False)
        try:
            verify_live_session_target_admission(
                context["harness"].registry,
                machine_id=context["machine_id"],
                objective_id=qal.ECHO_OBJECTIVE,
                adapter_name="disposable_lifecycle",
            )
            nosess_message = ""
        except TargetAdmissionError as exc:
            nosess_message = str(exc)
        finally:
            monkeypatch.setenv(SESSION_RECORD_ENV, session_record)
        assert "managed session verification failed" in nosess_message
        context["nosess_message"] = nosess_message
        transport.shortfall_armed = True
        transport.final_free_bytes = SHORTFALL_FREE
        # Stage 2 admission and the Stage 3 baseline stay at the sealed reading.
        # The post-cleanup resource read is the 200-byte shortfall.
        transport.shortfall_after_reads = 2
        result = _application_runner(context, transport, context["admission"])
        assert result.functional == FunctionalVerdict.FAIL, _text(result)
        assert result.infrastructure == InfrastructureOutcome.COMPLETED
        assert result.cleanup == CleanupDisposition.CLEANUP_FAILED
        assert result.tainted
        facts, problems = acceptance.inspect_run_evidence(
            Path(context["store"].root),
            result.run_id,
            machine_id=context["machine_id"],
            session_id=context["session_id"],
            objective_id=qal.ECHO_OBJECTIVE,
        )
        assert problems == [], problems
        assert facts["durable_artefact_contract"] == "qualified_echo"
        assert facts["qualification_run_id"] == context["qualification"].run_id
        assert facts["reclaim_baseline_free_bytes"] == BASELINE_FREE
        assert facts["reclaim_final_free_bytes"] == SHORTFALL_FREE
        assert facts["reclaim_delta_bytes"] == 200
        execute = _evidence(context["store"], result.run_id, "execute")
        assert execute["payload"]["output"] == ORACLE_STDOUT
        assert execute["payload"]["rc"] == 0
        follow = _application_runner(context, transport, context["admission"])
        assert follow.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
        assert follow.functional == FunctionalVerdict.NOT_EXECUTED
        follow_text = _text(follow)
        assert "authoritative disposition TAINTED" in follow_text
        assert result.taint_reason in follow_text
        from atestframework.admit.disposable_registry import (
            TargetAdmissionError,
            inspect_registered_disposition,
            verify_prelaunch_target_admission,
        )

        loaded = context["harness"].registry.load(context["machine_id"])
        ok, disposition_reason, _disp = inspect_registered_disposition(
            loaded,
            registry_root=context["harness"].registry.root,
        )
        assert ok is False
        assert "authoritative disposition TAINTED" in disposition_reason
        assert result.taint_reason in disposition_reason
        try:
            verify_prelaunch_target_admission(
                context["harness"].registry,
                machine_id=context["machine_id"],
                objective_id=qal.ECHO_OBJECTIVE,
            )
            raise AssertionError("prelaunch admitted a tainted target")
        except TargetAdmissionError as exc:
            prelaunch_reason = str(exc)
        assert "authoritative disposition TAINTED" in prelaunch_reason
        assert result.taint_reason in prelaunch_reason
        record = json.loads(
            (context["store"].targets / f"{context['machine_id']}.json").read_text(
                encoding="utf-8"
            )
        )
        assert record["disposition"] == "TAINTED"
        assert record["taint_run_id"] == result.run_id
        assert record["reason"] == result.taint_reason
        assert hashlib.sha256(held_file.read_bytes()).hexdigest() == held_before
        context["held_sha"] = held_before
        context["result"] = result
        context["facts"] = facts
        context["follow"] = follow
        context["record"] = record
        context["disposition_reason"] = disposition_reason
        context["prelaunch_reason"] = prelaunch_reason
    assert context["teardown_verified"] is True
    nosess_message = context["nosess_message"]
    result = context["result"]
    facts = context["facts"]
    profile = context["profile"]
    follow = context["follow"]
    summary = {
        "schema": "atestframework.independent_consumer_workflow_summary.v1",
        "objective_id": qal.ECHO_OBJECTIVE,
        "qualified_environment_scope": True,
        "profile_id": profile["profile_id"],
        "held_target_preserved": True,
        "protected_records_unchanged": True,
        "protected_records_before": {"held_legacy_disposition": context["held_sha"]},
        "protected_records_after": {"held_legacy_disposition": context["held_sha"]},
        "cold_start_result_remains_independent": True,
        "historical_cold_start_failure_overwritten": False,
        "installation": {"editable": False, "distinct_from_rc2": True},
        "qualified_execution": {
            "qualification": {
                "profile_assessment": profile,
                "disposition_after": "CLEAN",
            }
        },
        "result_sections": {
            "cold_start_comparison": profile["cold_start_comparison"],
            "initialisation_accounting": profile["initialisation"],
            "qualification": profile["qualification"],
            "application_ready_baseline": {
                "free_bytes": facts["reclaim_baseline_free_bytes"],
                "qualification_run_id": facts["qualification_run_id"],
            },
            "application": {
                "run_id": result.run_id,
                "functional": result.functional.value,
                "infrastructure": result.infrastructure.value,
                "cleanup": result.cleanup.value,
            },
            "disposition_and_teardown": {
                "teardown_verified": True,
                "machine_id": context["machine_id"],
            },
        },
        "prelaunch_negatives": {
            "outside_managed_session_attempt": {
                "infrastructure": "PREREQUISITE_BLOCKED",
                "functional": "NOT_EXECUTED",
                "messages": [nosess_message],
            }
        },
        "managed_session": {
            "session_id": context["session_id"],
            "status": "COMPLETED_TEARDOWN_VERIFIED",
            "teardown_verified": True,
            "post_check_endpoint_free": True,
        },
        "registered_target": {
            "machine_id": context["machine_id"],
            "authoritative_disposition_dir": str(context["store"].root),
        },
        "genuine_execution": {
            "disposition_before_primary": "CLEAN",
            "disposition_after_primary": "TAINTED",
            "disposition_record_after_primary": context["record"],
            "positive_run_result": {
                "run_id": result.run_id,
                "functional": result.functional.value,
                "infrastructure": result.infrastructure.value,
                "cleanup": result.cleanup.value,
                "evidence_completeness": result.evidence_completeness.value,
                "tainted": result.tainted,
                "taint_reason": result.taint_reason,
            },
            "followup_check": {
                "mode": "post_taint_prerequisite_blocked_check",
                "exit_code": 1,
                "result": {
                    "infrastructure": follow.infrastructure.value,
                    "functional": follow.functional.value,
                    "messages": list(follow.messages),
                },
                "disposition_after": "TAINTED",
                "disposition_admissible": False,
                "disposition_reason": context["disposition_reason"],
                "bound_target_id": context["machine_id"],
                "bound_run_id": result.run_id,
                "bound_taint_run_id": result.run_id,
                "prelaunch": {
                    "exit_code": 1,
                    "payload": {
                        "status": "refused",
                        "target": context["machine_id"],
                        "reason": context["prelaunch_reason"],
                    },
                },
            },
            "evidence_problems": [],
        },
    }
    assessed = acceptance.assess(summary, disposition_dir=Path(context["store"].root))
    assert assessed["verdict"] == acceptance.VERDICT_DEFECT_DETECTION, assessed["unsatisfied"]
    _check_assessment(
        "qualified-shortfall.assessment.json",
        {
            "observation_kind": "simulated_controlled_transport",
            "live_target": False,
            "verdict": assessed["verdict"],
            "scope": assessed["scope"],
            "durable_artefact_contract": facts["durable_artefact_contract"],
            "functional": result.functional.value,
            "infrastructure": result.infrastructure.value,
            "cleanup": result.cleanup.value,
            "reclaim_delta_bytes": facts["reclaim_delta_bytes"],
            "reclaim_baseline_free_bytes": facts["reclaim_baseline_free_bytes"],
            "reclaim_final_free_bytes": facts["reclaim_final_free_bytes"],
            "prelaunch_status": "refused",
            "qualification_profile_verdict": profile["verdict"],
            "teardown_verified": context["teardown_verified"],
        },
    )
