"""Offline regressions for AMIGAOS31_RECLAMATION_DIAGNOSIS.

Covers the read-only diagnostic observations against a simulated Amiga memory
image, the ``diagnose_reclamation`` validation and admission scope, the
diagnostic route checkpoints, and the ``RAM:atest`` workspace-parent
ownership correction in the disposable lifecycle adapter.
"""

from __future__ import annotations

import functools
import json
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from atestframework.adapt.amigent import disposable_lifecycle_adapter as dla
from atestframework.adapt.amigent.reclamation_diagnostic import (
    EXEC_MEMLIST,
    EXEC_PORTLIST,
    REPLY_BUFFER_BYTES,
    REPLY_BUFFER_SIZE_FIELD,
    ReclamationDiagnosticRecorder,
    capture_retained_contents,
    diff_free_maps,
    diff_observations,
    dos_base_from_loaded,
    memory_timeline,
    read_dos_state,
    read_free_map,
    read_ports,
)
from atestframework.adapt.errors import AdapterError, CleanupError
from atestframework.admit.disposable_registry import (
    ObjectiveAuthorisationGrant,
    TargetAdmissionError,
)
from atestframework.admit.gates import _verified_reclamation_diagnostic_ownership
from atestframework.extensions.registry import operation_capability
from atestframework.lifecycle.application_lifecycle import (
    ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
)
from atestframework.model.types import Operation
from atestframework.results.types import CleanupDisposition
from atestframework.validate.validate import ValidationError, load_and_validate

REPO = Path(__file__).resolve().parents[2]
DIAG_SPEC = (
    REPO / "examples" / "amigaos31-independent-consumer" / "specs" / "reclamation_diagnosis.json"
)


# --------------------------------------------------------------------------
# Simulated big-endian Amiga memory
# --------------------------------------------------------------------------


class FakeMemory:
    def __init__(self, size: int = 0x10000) -> None:
        self.mem = bytearray(size)
        self.refused: set[int] = set()
        self.reads: list[tuple[int, int]] = []

    def u32(self, addr: int, value: int) -> None:
        self.mem[addr : addr + 4] = (value & 0xFFFFFFFF).to_bytes(4, "big")

    def u16(self, addr: int, value: int) -> None:
        self.mem[addr : addr + 2] = value.to_bytes(2, "big")

    def cstr(self, addr: int, text: str) -> None:
        raw = text.encode("iso-8859-1") + b"\x00"
        self.mem[addr : addr + len(raw)] = raw

    def peek(self, addr: int, size: int) -> bytes:
        self.reads.append((addr, size))
        if addr in self.refused:
            raise RuntimeError("only RAM exec manages and the Kickstart ROM, at most 64 KB")
        return bytes(self.mem[addr : addr + size])


EXECBASE = 0x1000
HEADER = 0x2000
LOWER, UPPER = 0x3000, 0x9000


def _memory_with_free_list(
    chunks: list[tuple[int, int]], *, mh_free: int | None = None, signature_at: int | None = None
) -> FakeMemory:
    m = FakeMemory()
    m.u32(4, EXECBASE)
    memlist = EXECBASE + EXEC_MEMLIST
    m.u32(memlist, HEADER)  # lh_Head
    m.u32(memlist + 4, 0)  # lh_Tail
    m.u32(HEADER, memlist + 4)  # ln_Succ -> tail sentinel
    m.u32(HEADER + 10, 0x2100)
    m.cstr(0x2100, "expansion memory")
    m.u16(HEADER + 14, 0x0005)
    m.u32(HEADER + 16, chunks[0][0] if chunks else 0)
    m.u32(HEADER + 20, LOWER)
    m.u32(HEADER + 24, UPPER)
    m.u32(HEADER + 28, sum(s for _, s in chunks) if mh_free is None else mh_free)
    for i, (addr, size) in enumerate(chunks):
        nxt = chunks[i + 1][0] if i + 1 < len(chunks) else 0
        m.u32(addr, nxt)
        m.u32(addr + 4, size)
    if signature_at is not None:
        m.u32(signature_at, REPLY_BUFFER_SIZE_FIELD)
    return m


# Original chunk 0x4000 (12288 bytes); the PEEK reply buffer took its front.
CARVED = [(0x3000, 0x40), (0x4000 + REPLY_BUFFER_BYTES, 0x3000 - REPLY_BUFFER_BYTES)]


def test_free_map_walk_identifies_and_corrects_reply_buffer_host():
    m = _memory_with_free_list(CARVED, signature_at=0x4000)
    fm = read_free_map(m.peek)
    assert fm["available"] and fm["consistent"] and fm["attempts"] == 1
    assert fm["reply_buffer_host"]["status"] == "identified"
    assert fm["reply_buffer_host"]["restored_chunk"] == "00004000"
    assert fm["observed_free_total"] == 0x40 + 0x3000 - REPLY_BUFFER_BYTES
    assert fm["corrected_free_total"] == 0x40 + 0x3000
    assert fm["headers"][0]["chunks"][1] == [0x4000, 0x3000]
    assert fm["headers"][0]["name"] == "expansion memory"
    assert fm["largest_chunk"] == 0x3000


def test_free_map_without_signature_is_recorded_not_corrected():
    m = _memory_with_free_list(CARVED)
    fm = read_free_map(m.peek)
    assert fm["available"]
    assert fm["reply_buffer_host"]["status"] == "not_identified"
    assert fm["corrected_free_total"] == fm["observed_free_total"]


def test_free_map_inconsistent_header_is_retried_then_unavailable():
    m = _memory_with_free_list(CARVED, mh_free=1)
    fm = read_free_map(m.peek)
    assert fm["available"] is False
    assert fm["attempts"] == 3
    assert all("disagreed" in e for e in fm["attempt_errors"])


def test_free_map_refused_memheader_is_unsupported_not_retried():
    m = _memory_with_free_list(CARVED)
    m.refused.add(HEADER)
    fm = read_free_map(m.peek)
    assert fm["available"] is False and fm["unsupported"] is True
    assert fm["attempts"] == 1
    assert "only RAM exec manages" in fm["attempt_errors"][0]


def test_free_map_rejects_misaligned_chunk():
    m = _memory_with_free_list([(0x3004, 0x40)])
    fm = read_free_map(m.peek)
    assert fm["available"] is False
    assert "invalid MemChunk" in fm["attempt_errors"][0]


def test_free_map_diff_reports_retained_and_released_ranges():
    before = {"available": True, "corrected_free_total": 0x140,
              "headers": [{"chunks": [[0x3000, 0x100], [0x5000, 0x40]]}]}
    after = {"available": True, "corrected_free_total": 0x140,
             "headers": [{"chunks": [[0x3000, 0x80], [0x5000, 0x40], [0x6000, 0x80]]}]}
    d = diff_free_maps(before, after)
    assert d["retained"] == [["00003080", 0x80]]
    assert d["released"] == [["00006000", 0x80]]
    assert d["net_allocated_bytes"] == 0
    assert diff_free_maps({"available": False}, after) == {"available": False}


def test_read_ports_walks_exec_portlist():
    m = FakeMemory()
    m.u32(4, EXECBASE)
    plist = EXECBASE + EXEC_PORTLIST
    m.u32(plist, 0x2200)
    m.u32(plist + 4, 0)
    m.u32(0x2200, 0x2300)
    m.u32(0x2200 + 10, 0x2400)
    m.u32(0x2200 + 16, 0x7000)
    m.cstr(0x2400, "AMIGENT")
    m.u32(0x2300, plist + 4)
    m.u32(0x2300 + 10, 0)
    ports = read_ports(m.peek)
    assert [p["name"] for p in ports] == ["AMIGENT", None]
    assert ports[0]["sig_task"] == "00007000"


def test_exec_list_cycle_is_refused():
    m = FakeMemory()
    m.u32(4, EXECBASE)
    plist = EXECBASE + EXEC_PORTLIST
    m.u32(plist, 0x2200)
    m.u32(0x2200, 0x2300)
    m.u32(0x2300, 0x2200)
    with pytest.raises(Exception, match="cycle"):
        read_ports(m.peek)


def test_read_dos_state_residents_and_cli_tables():
    m = FakeMemory()
    dos, root, tarr, info = 0x6000, 0x6100, 0x6200, 0x6300
    m.u32(dos + 34, root)
    m.u32(root + 0, tarr >> 2)
    m.u32(root + 24, info >> 2)
    m.u32(root + 32, 0x6400)  # rn_CliList head
    m.u32(root + 36, 0)  # tail
    m.u32(0x6400, root + 36)
    m.u32(0x6400 + 8, 1)
    m.u32(0x6400 + 12, 0x6500)
    m.u32(0x6500, 3)
    m.u32(0x6504, 0x1111)
    m.u32(tarr, 4)
    m.u32(tarr + 4, 0x2222)
    m.u32(tarr + 12, 0x3333)
    m.u32(info, 0x6600 >> 2)
    m.u32(0x6600, 0)
    m.u32(0x6604, 0xFFFFFFFF)
    m.u32(0x6608, 0x6700 >> 2)
    m.mem[0x660C] = 5
    m.mem[0x660D:0x6612] = b"Avail"
    state = read_dos_state(m.peek, dos)
    assert state["residents"] == [
        {"address": "00006600", "name": "Avail", "use_count": -1, "seglist": "00006700"}
    ]
    assert state["task_array"] == {"address": "00006200", "slots": 4, "used": 2}
    assert state["cli_tables"][0]["slots"] == 3 and state["cli_tables"][0]["used"] == 1
    assert state["dos_info"] == {
        "address": "00006300",
        "res_list": "00006600",
        "dev_info": "00000000",
        "shell_segment": "00000000",
    }
    assert state["dos_list"] == []


def test_read_dos_state_records_dos_info_and_device_list():
    m = FakeMemory()
    dos, root, info = 0x6000, 0x6100, 0x6300
    m.u32(dos + 34, root)
    m.u32(root + 24, info >> 2)
    m.u32(root + 48, 0x7F00 >> 2)  # rn_ShellSegment
    m.u32(info, 0)  # empty resident list
    m.u32(info + 4, 0x6800 >> 2)  # di_DevInfo
    for node, nxt, kind, name_at, name in (
        (0x6800, 0x6900, 0, 0x6A00, "DH0"),
        (0x6900, 0, 2, 0x6A10, "System"),
    ):
        m.u32(node, nxt >> 2)
        m.u32(node + 4, kind)
        m.u32(node + 40, name_at >> 2)
        m.mem[name_at] = len(name)
        m.mem[name_at + 1 : name_at + 1 + len(name)] = name.encode()
    state = read_dos_state(m.peek, dos)
    assert state["residents"] == []
    assert state["dos_info"]["res_list"] == "00000000"
    assert state["dos_info"]["dev_info"] == "00006800"
    assert state["dos_info"]["shell_segment"] == "00007f00"
    assert [(e["type"], e["name"]) for e in state["dos_list"]] == [(0, "DH0"), (2, "System")]


def test_read_dos_state_device_list_failure_keeps_other_reads():
    m = FakeMemory()
    dos, root, info = 0x6000, 0x6100, 0x6300
    m.u32(dos + 34, root)
    m.u32(root + 24, info >> 2)
    m.u32(info + 4, 0x6800 >> 2)
    m.u32(0x6800, 0x6800 >> 2)  # cycles onto itself
    state = read_dos_state(m.peek, dos)
    assert "cycles" in state["dos_list"]["error"]
    assert state["residents"] == []


def test_dos_base_from_loaded_lines():
    lines = ["L\texec.library\t40\t10\t5\t07800810\t0\t0\t", "L\tdos.library\t40\t3\t9\t07801234\t0"]
    assert dos_base_from_loaded(lines) == 0x07801234
    assert dos_base_from_loaded(["L\tgraphics.library\t40\t1\t1\t1000\t0"]) is None


def test_retained_contents_redacts_secret_and_bounds_capture():
    m = FakeMemory()
    m.mem[0x3000:0x3010] = b"KEY=hunter22pass"
    blocks = capture_retained_contents(
        m.peek, [["00003000", 16], ["00004000", 4096]], secrets=(b"hunter22",)
    )
    assert blocks[0]["redacted"] is True and "hunter22" not in blocks[0]["text"]
    assert blocks[1]["captured"] == 256


def test_diff_observations_reports_sections():
    before = {
        "label": "A",
        "memory_before": {"memory": {"chip_free": 100, "fast_free": 1000, "total_free": 1100,
                                     "chip_largest": 50, "fast_largest": 900}},
        "inventory": [{"name": "T", "type": "DIR"}],
        "tasks": ["T\t0001\tShell Process\t\tprocess\t0\twait"],
        "loaded": ["L\tdos.library\t40\t3\t9\t07801234\t0"],
        "ports": [{"address": "00002200", "name": "AMIGENT", "sig_task": "0"}],
        "dos": {"residents": [], "cli_tables": [], "task_array": {}},
        "volumes": [{"name": "Ram Disk", "used": 1}],
    }
    after = json.loads(json.dumps(before))
    after["label"] = "B"
    after["memory_before"]["memory"]["fast_free"] = 1000 - 1480
    after["inventory"].append({"name": "atest", "type": "DIR"})
    after["loaded"] = ["L\tdos.library\t40\t3\t10\t07801234\t0"]
    after["dos"]["residents"] = [{"address": "00006600", "name": "Avail"}]
    d = diff_observations(before, after)
    assert d["memory_delta"]["fast_free"] == -1480
    assert d["inventory"]["added"] == [{"name": "atest", "type": "DIR"}]
    assert len(d["loaded"]["changed"]) == 1
    assert d["residents"]["added"][0]["name"] == "Avail"
    assert d["tasks"] == {"added": [], "removed": [], "changed": []}


def test_memory_timeline_deltas():
    samples = [
        {"seq": 1, "label": "a", "kind": "light", "memory": {"total_free": 1000}},
        {"seq": 2, "label": "b", "kind": "light", "error": "boom"},
        {"seq": 3, "label": "c", "kind": "light", "memory": {"total_free": 940}},
    ]
    rows = memory_timeline(samples, 1000)
    assert [r["delta_from_baseline"] for r in rows] == [0, None, -60]
    assert rows[2]["delta_from_previous"] == -60
    assert rows[1]["error"] == "boom"


# --------------------------------------------------------------------------
# Recorder
# --------------------------------------------------------------------------


class FakeChannel:
    def __init__(self, free: int = 5_000_000, refuse_peek: bool = True) -> None:
        self.free = free
        self.refuse_peek = refuse_peek
        self.closed = False

    def sysinfo(self) -> dict[str, str]:
        return {"chip_free": "1000", "fast_free": str(self.free), "total_free": str(self.free + 1000),
                "chip_largest": "900", "fast_largest": "800", "ports": "AMIGENT|ConClip.rendezvous",
                "tasks": "ramlib|amigentd channel", "text": "1", "debug": "1"}

    def tree(self, path: str) -> list[dict[str, Any]]:
        return [{"type": "DIR", "name": "T", "size": 0}]

    def volumes(self) -> list[dict[str, Any]]:
        return [{"name": "Ram Disk", "used": 2}]

    def tasks(self) -> list[str]:
        return ["T\t0001\tamigentd channel\t\tprocess\t0\trun"]

    def loaded(self) -> list[str]:
        return ["L\tdos.library\t40\t3\t9\t07801234\t0"]

    def peek(self, addr: int, size: int) -> bytes:
        if self.refuse_peek:
            raise RuntimeError("refused")
        return b"\x00" * size

    def close(self) -> None:
        self.closed = True


def test_recorder_records_fresh_samples_and_errors():
    channels: list[FakeChannel] = []

    def open_channel() -> FakeChannel:
        ch = FakeChannel()
        channels.append(ch)
        return ch

    rec = ReclamationDiagnosticRecorder(open_channel=open_channel, sleep=lambda s: None)
    rec.series("S", 3, 5.0)
    full = rec.full("F")
    assert len(channels) == 4 and all(c.closed for c in channels)
    assert [s["label"] for s in rec.samples] == ["S#1", "S#2", "S#3", "F"]
    assert all(s["fresh"] for s in rec.samples)
    assert rec.samples[0]["flags"] == {"text": "1", "debug": "1"}
    assert rec.samples[0]["memory"]["total_free"] == 5_001_000
    assert "ports" in full["errors"] and "dos" in full["errors"]
    assert full["free_map"]["available"] is False

    def broken() -> Any:
        raise ConnectionError("down")

    rec2 = ReclamationDiagnosticRecorder(open_channel=broken)
    assert "ConnectionError" in rec2.light("L")["error"]
    assert "ConnectionError" in rec2.full("X")["error"]
    assert rec2.samples[-1]["error"]


# --------------------------------------------------------------------------
# Validation, registry and admission scope
# --------------------------------------------------------------------------


def _spec() -> dict[str, Any]:
    return json.loads(DIAG_SPEC.read_text(encoding="utf-8"))


def test_diagnostic_spec_validates_and_requires_diag_capability():
    defn = load_and_validate(_spec())
    assert defn.execute[0].op == "diagnose_reclamation"
    assert operation_capability("diagnose_reclamation") == "diag.reclamation"


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda s: s["execute"][0].update(command="C:Echo ATEST_ORACLE_OK"), "admits only"),
        (lambda s: s["execute"][0].pop("command"), "command"),
        (lambda s: s["execute"][0].update(extra="x"), "unknown args"),
        (lambda s: s["execute"].append({"op": "diagnose_reclamation", "command": "C:Avail"}),
         "only execute operation"),
        (lambda s: s["required_capabilities"].append("lifecycle.application"),
         "lifecycle"),
    ],
)
def test_diagnostic_validation_refusals(mutate, message):
    spec = _spec()
    mutate(spec)
    with pytest.raises(ValidationError, match=message):
        load_and_validate(spec)


def test_diagnostic_refused_outside_execute():
    spec = _spec()
    spec["cleanup"].append({"op": "diagnose_reclamation", "command": "C:Avail"})
    with pytest.raises(ValidationError):
        load_and_validate(spec)


class _GateAdapter:
    reclamation_diagnostic_contract = True
    disposable_lifecycle_observation = True

    def __init__(self, binding: Any, allowed: bool = True) -> None:
        self.registered_loopback_binding = binding
        self._allowed = allowed

    def physical_contact_allowed(self) -> bool:
        return self._allowed


def test_gate_admits_only_genuine_bound_disposable_diagnostic(monkeypatch):
    import atestframework.admit.registered_binding as rb

    monkeypatch.setattr(rb, "is_genuine_binding", lambda b: b == "genuine")
    defn = load_and_validate(_spec())
    assert _verified_reclamation_diagnostic_ownership(defn, _GateAdapter("genuine")) is True
    assert _verified_reclamation_diagnostic_ownership(defn, _GateAdapter("forged")) is False
    assert _verified_reclamation_diagnostic_ownership(defn, _GateAdapter("genuine", False)) is False
    assert _verified_reclamation_diagnostic_ownership(defn, None) is False
    plain = _GateAdapter("genuine")
    plain.reclamation_diagnostic_contract = False
    assert _verified_reclamation_diagnostic_ownership(defn, plain) is False


def test_harness_probe_requires_the_session_gate_refusal(monkeypatch):
    import subprocess
    import sys

    monkeypatch.syspath_prepend(str(DIAG_SPEC.parents[1]))
    sys.modules.pop("diagnose_reclamation", None)
    import diagnose_reclamation as harness

    def proc(messages: list[str]) -> subprocess.CompletedProcess[str]:
        out = {"run_id": "blocked-x", "infrastructure": "PREREQUISITE_BLOCKED",
               "functional": "NOT_EXECUTED", "messages": messages}
        return subprocess.CompletedProcess([], 1, json.dumps(out), "")

    gate = harness.probe_reached_session_gate(
        proc(["registered disposable admission refused: managed session verification failed: x"])
    )
    masked = harness.probe_reached_session_gate(
        proc(["missing objective authorisation for target 'amigaos31-a4000-indep-7'"])
    )
    assert gate["refused_at_session_gate_before_contact"] is True
    assert masked["refused_at_session_gate_before_contact"] is False


# --------------------------------------------------------------------------
# Route checkpoints
# --------------------------------------------------------------------------


def test_route_checkpoints_are_observational_and_failures_noted(monkeypatch):
    import test_shell_task_termination_capability as base

    monkeypatch.setenv("AMIGENT_TESTING", "1")
    labels: list[str] = []

    def checkpoint(label: str) -> None:
        labels.append(label)
        if label == "I0_cd":
            raise RuntimeError("sample failed")

    captured: dict[str, Any] = {}
    real = base.run_echo_shell_route

    def wrapped(**kwargs):
        kwargs["checkpoint"] = checkpoint
        captured["ev"] = real(**kwargs)
        return captured["ev"]

    monkeypatch.setattr(base, "run_echo_shell_route", wrapped)
    base.test_redirected_execute_with_delayed_completion_passes_without_false_lost_return()
    ev = captured["ev"]
    assert ev.outcome == "PASS"
    for expected in ("S1_staging_dir", "S2_script", "U0_shell_ready", "I0_cd",
                     "O3_results_read", "R1_shell_terminated", "C2_listed"):
        assert expected in labels
    assert any(l.startswith("C1_deleted:") for l in labels)
    assert any(s["step"] == "diagnostic_checkpoint" and "I0_cd failed" in s["detail"]
               for s in ev.steps)


# --------------------------------------------------------------------------
# Adapter: workspace parent ownership and diagnostic scope
# --------------------------------------------------------------------------


class FakeRam:
    def __init__(
        self,
        existing: set[str] | None = None,
        *,
        list_fails: bool = False,
        missing_raises: bool = False,
    ) -> None:
        self.dirs: set[str] = {d.lower() for d in (existing or set())}
        self.files: dict[str, bytes] = {}
        self.list_fails = list_fails
        self.list_fails_for: set[str] = set()
        self.missing_raises = missing_raises
        self.malformed_listing = False
        # path -> True: fails after creating; False: fails without effect.
        self.mkdir_fails: dict[str, bool] = {}
        self.put_fails_leaving: str | None = None
        self.put_fails = False
        self.mutations: list[str] = []
        self.deleted: list[str] = []
        self.listed: list[str] = []

    @staticmethod
    def _n(path: str) -> str:
        return path.rstrip("/").lower()

    def list_dir(self, path: str) -> list[dict[str, str]]:
        p = self._n(path)
        self.listed.append(p)
        if self.list_fails or p in self.list_fails_for:
            raise ConnectionError("list failed")
        # Volume roots remain listable; genuine AmiGent raises for missing dirs.
        if self.missing_raises and not p.endswith(":") and p not in self.dirs:
            raise RuntimeError(f"{path}: object not found")
        prefix = p + ("" if p.endswith(":") else "/")
        names = {
            e[len(prefix):].split("/", 1)[0]
            for e in (*self.dirs, *self.files)
            if e.startswith(prefix) and e != p
        }
        out = [
            {"name": n, "type": "DIR" if prefix + n in self.dirs else "FILE"}
            for n in sorted(names)
        ]
        if self.malformed_listing:
            out.append({"type": "DIR"})
        return out

    def mkdir(self, path: str) -> None:
        p = self._n(path)
        self.mutations.append(f"mkdir {p}")
        if p in self.mkdir_fails:
            if self.mkdir_fails[p]:
                self.dirs.add(p)
            raise ConnectionError("mkdir reply lost")
        if p in self.dirs or p in self.files:
            raise RuntimeError("object exists")
        self.dirs.add(p)

    def put_bytes(self, data: bytes, path: str) -> None:
        # Model AmigaDOS: directory-form paths (trailing slash) are not files.
        if path.endswith("/"):
            raise RuntimeError(f"{path}: object not found")
        p = self._n(path)
        self.mutations.append(f"put {p}")
        if self.put_fails:
            if self.put_fails_leaving:
                self.files[self._n(self.put_fails_leaving)] = b"tmp"
            raise ConnectionError("write failed")
        if p in self.dirs:
            raise RuntimeError("object exists")
        self.files[p] = data

    def get_bytes(self, path: str) -> bytes:
        if path.endswith("/"):
            raise RuntimeError(f"{path}: object not found")
        p = self._n(path)
        if p not in self.files:
            raise RuntimeError(f"{path}: object not found")
        return self.files[p]

    def read_text(self, path: str) -> str:
        return self.get_bytes(path).decode("iso-8859-1", errors="replace")

    def delete(self, path: str) -> None:
        p = self._n(path)
        if any(e.startswith(p + "/") for e in (*self.dirs, *self.files)):
            raise RuntimeError("directory not empty")
        if self.missing_raises and p not in self.dirs and p not in self.files:
            raise RuntimeError(f"{path}: object not found")
        self.deleted.append(p)
        self.dirs.discard(p)
        self.files.pop(p, None)

    def helpers(self) -> dict[str, Any]:
        return {
            "list_dir": self.list_dir,
            "mkdir": self.mkdir,
            "put_bytes": self.put_bytes,
            "delete": self.delete,
            "get_bytes": self.get_bytes,
            "read_text": self.read_text,
        }


def _adapter(monkeypatch, tmp_path: Path, ram: FakeRam, *, free: int = 5_000_000):
    monkeypatch.setattr(dla, "require_disposable_endpoint", lambda **k: None)
    a = dla.DisposableLifecycleAdapter(
        host="127.0.0.1", port=16808, roster="r", key="k", amigent_src=tmp_path,
        durable_artefact_root=tmp_path / "artefacts",
    )

    @contextmanager
    def with_helpers():
        yield ram.helpers()

    a._with_helpers = with_helpers  # type: ignore[method-assign]
    a._before_contact = lambda **k: None  # type: ignore[method-assign]

    def read_resources():
        a.free_bytes = free
        return SimpleNamespace(free_bytes=free)

    a.read_resources = read_resources  # type: ignore[method-assign]
    a.free_bytes = free
    a.baseline = SimpleNamespace(free_bytes=free)
    return a


PREP = (Operation(op="mkdir", args={"path": dla.DISPOSABLE_LIFECYCLE_SESSION_PATH}),)
CLEAN = (Operation(op="rmdir", args={"path": dla.DISPOSABLE_LIFECYCLE_SESSION_PATH}),)


def test_nested_absence_uses_parent_listing_and_models_missing_directory_errors():
    ram = FakeRam(missing_raises=True)
    assert dla._nested_directory_present(ram.list_dir, "RAM:atest/lifecycle-disposable/") is False
    assert "ram:" in ram.listed
    assert "ram:atest" not in ram.listed
    with pytest.raises(RuntimeError, match="object not found"):
        ram.list_dir("RAM:atest")

    ram = FakeRam({"ram:atest"}, missing_raises=True)
    assert dla._nested_directory_present(ram.list_dir, "RAM:atest/lifecycle-disposable/") is False
    assert "ram:atest" in ram.listed

    ram = FakeRam({"ram:atest", "ram:atest/lifecycle-disposable"}, missing_raises=True)
    assert dla._nested_directory_present(ram.list_dir, "RAM:atest/lifecycle-disposable/") is True

    ram = FakeRam(missing_raises=True)
    ram.list_fails_for.add("ram:")
    with pytest.raises(dla._OwnershipUnavailable, match="listing RAM: failed"):
        dla._nested_directory_present(ram.list_dir, "RAM:atest/lifecycle-disposable/")


def test_parent_created_after_absence_is_owned_and_removed(monkeypatch, tmp_path):
    ram = FakeRam()
    a = _adapter(monkeypatch, tmp_path, ram)
    out = a.prepare(PREP, max_scratch_bytes=65536)
    assert a.owned_workspace_parent == "RAM:atest"
    assert out["workspace_parent"]["events"][0]["outcome"] == "created_owned"
    res = a.cleanup(CLEAN)
    assert "ram:atest" in ram.deleted and "ram:atest" not in ram.dirs
    assert a.owned_workspace_parent is None
    assert res["workspace_parent"]["events"][-1]["outcome"] == "removed"
    ok, details = a.verify_cleanup(SimpleNamespace(free_bytes=5_000_000))
    assert ok, details


def test_pre_existing_parent_is_never_claimed_or_removed(monkeypatch, tmp_path):
    ram = FakeRam({"ram:atest"})
    a = _adapter(monkeypatch, tmp_path, ram)
    a.prepare(PREP, max_scratch_bytes=65536)
    assert a.owned_workspace_parent is None
    assert a.workspace_parent_events[0]["outcome"] == "pre_existing_not_owned"
    a.cleanup(CLEAN)
    assert "ram:atest" in ram.dirs and "ram:atest" not in ram.deleted


def _runner_cleanup_after_prepare(a, tmp_path: Path, ram: FakeRam):
    """Stage 4 failure path: prepare raises, then the runner's own cleanup."""
    from atestframework.disposition.store import DispositionStore
    from atestframework.evidence.bundle import EvidenceBundle
    from atestframework.lifecycle.runner import LifecycleRunner
    from atestframework.results.types import RunResult

    defn = load_and_validate(_spec())
    with pytest.raises(AdapterError) as refused:
        a.prepare(defn.prepare, max_scratch_bytes=65536)
    store = DispositionStore(tmp_path / "disposition")
    runner = LifecycleRunner(store, a, target_id="indep-test")
    result = RunResult(run_id="run-1", test_id="reclamation-diagnosis", target_id="indep-test")
    runner._attempt_cleanup(
        result, EvidenceBundle(run_dir=tmp_path / "evidence"), defn,
        SimpleNamespace(free_bytes=5_000_000), mutated=True,
    )
    return str(refused.value), result


@pytest.mark.parametrize("fault", ["root_listing_fails", "malformed_listing", "parent_is_file"])
def test_unestablishable_parent_ownership_refuses_before_mutation(monkeypatch, tmp_path, fault):
    ram = FakeRam()
    if fault == "root_listing_fails":
        ram.list_fails_for.add("ram:")
    elif fault == "malformed_listing":
        ram.malformed_listing = True
    else:
        ram.files["ram:atest"] = b"foreign"
    a = _adapter(monkeypatch, tmp_path, ram)
    message, result = _runner_cleanup_after_prepare(a, tmp_path, ram)
    assert "refusing prepare before mutation" in message
    assert ram.mutations == []
    assert a.workspace_parent_events[0]["outcome"] == "refused_ownership_unavailable"
    assert a.owned_workspace_parent is None and not a.owned_paths
    assert a.workspace_leaf_events[-1]["outcome"] == "not_acquired_skipped"
    assert ram.deleted == []
    assert result.cleanup == CleanupDisposition.CLEAN and not result.tainted
    if fault == "parent_is_file":
        assert ram.files["ram:atest"] == b"foreign"


def test_pre_existing_parent_with_unlistable_contents_refuses_before_mutation(
    monkeypatch, tmp_path
):
    ram = FakeRam({"ram:atest"})
    ram.list_fails_for.add("ram:atest")
    a = _adapter(monkeypatch, tmp_path, ram)
    message, result = _runner_cleanup_after_prepare(a, tmp_path, ram)
    assert "refusing prepare before mutation" in message
    assert ram.mutations == [] and ram.deleted == []
    assert a.workspace_parent_events[0]["outcome"] == "pre_existing_not_owned"
    assert a.workspace_leaf_events[0]["outcome"] == "refused_ownership_unavailable"
    assert "ram:atest" in ram.dirs
    assert result.cleanup == CleanupDisposition.CLEAN and not result.tainted


def test_pre_existing_workspace_is_refused_and_preserved(monkeypatch, tmp_path):
    ram = FakeRam({"ram:atest", "ram:atest/lifecycle-disposable"})
    ram.files["ram:atest/lifecycle-disposable/owned-marker"] = b"someone else's"
    a = _adapter(monkeypatch, tmp_path, ram)
    message, result = _runner_cleanup_after_prepare(a, tmp_path, ram)
    assert "already exists and is not owned" in message
    assert ram.mutations == [] and ram.deleted == []
    assert a.workspace_leaf_events[0]["outcome"] == "refused_pre_existing"
    assert ram.files["ram:atest/lifecycle-disposable/owned-marker"] == b"someone else's"
    assert result.cleanup == CleanupDisposition.CLEAN and not result.tainted


def test_partial_prepare_after_leaf_tracks_leaf_and_cleans_both(monkeypatch, tmp_path):
    ram = FakeRam()
    ram.put_fails = True
    a = _adapter(monkeypatch, tmp_path, ram)
    message, result = _runner_cleanup_after_prepare(a, tmp_path, ram)
    assert "write failed" in message
    assert ram.mutations[:2] == ["mkdir ram:atest", "mkdir ram:atest/lifecycle-disposable"]
    assert [e["outcome"] for e in a.workspace_leaf_events][:1] == ["created_owned"]
    assert ram.deleted[-2:] == ["ram:atest/lifecycle-disposable", "ram:atest"]
    assert not ram.dirs and not a.owned_paths and a.owned_workspace_parent is None
    assert result.cleanup == CleanupDisposition.CLEAN and not result.tainted


def test_partial_prepare_with_pre_existing_parent_removes_only_owned_leaf(
    monkeypatch, tmp_path
):
    ram = FakeRam({"ram:atest"})
    ram.files["ram:atest/keep"] = b"pre-existing"
    ram.put_fails = True
    a = _adapter(monkeypatch, tmp_path, ram)
    _, result = _runner_cleanup_after_prepare(a, tmp_path, ram)
    assert a.workspace_leaf_events[0]["absence_basis"] == "observed_absent"
    assert "ram:atest/lifecycle-disposable" in ram.deleted
    assert "ram:atest" in ram.dirs and ram.files["ram:atest/keep"] == b"pre-existing"
    assert "ram:atest" not in ram.deleted
    assert result.cleanup == CleanupDisposition.CLEAN and not result.tainted


def test_partial_prepare_failed_cleanup_retains_and_taints(monkeypatch, tmp_path):
    ram = FakeRam()
    ram.put_fails = True
    ram.put_fails_leaving = "ram:atest/lifecycle-disposable/amigentd-1.tmp"
    a = _adapter(monkeypatch, tmp_path, ram)
    _, result = _runner_cleanup_after_prepare(a, tmp_path, ram)
    assert "ram:atest/lifecycle-disposable/amigentd-1.tmp" in ram.files
    assert {"ram:atest", "ram:atest/lifecycle-disposable"} <= ram.dirs
    assert a.owned_paths == {dla.DISPOSABLE_LIFECYCLE_SESSION_PATH}
    assert a.owned_workspace_parent == "RAM:atest"
    assert [e["event"] for e in a.workspace_parent_events] == ["acquire"]
    assert result.cleanup == CleanupDisposition.CLEANUP_FAILED and result.tainted
    assert "retained" in result.taint_reason


@pytest.mark.parametrize("created", [False, True])
def test_leaf_creation_with_unknown_effect_is_never_removed_and_fails(
    monkeypatch, tmp_path, created
):
    ram = FakeRam()
    ram.mkdir_fails["ram:atest/lifecycle-disposable"] = created
    a = _adapter(monkeypatch, tmp_path, ram)
    message, result = _runner_cleanup_after_prepare(a, tmp_path, ram)
    assert "presence and ownership are unestablished" in message
    assert a.owned_workspace_parent in (None, "RAM:atest")
    assert "ram:atest/lifecycle-disposable" not in ram.deleted
    assert a.workspace_ownership_unestablished == ["RAM:atest/lifecycle-disposable"]
    if created:
        assert "ram:atest/lifecycle-disposable" in ram.dirs and "ram:atest" in ram.dirs
        assert a.workspace_parent_events[-1]["outcome"] == "retained_not_empty"
    else:
        assert ram.deleted == ["ram:atest"] and not ram.dirs
    assert result.cleanup == CleanupDisposition.CLEANUP_FAILED and result.tainted


def test_parent_creation_with_unknown_effect_is_never_removed_and_fails(
    monkeypatch, tmp_path
):
    ram = FakeRam()
    ram.mkdir_fails["ram:atest"] = True
    a = _adapter(monkeypatch, tmp_path, ram)
    _, result = _runner_cleanup_after_prepare(a, tmp_path, ram)
    assert a.workspace_parent_events[0]["outcome"] == "mkdir_failed_ownership_unestablished"
    assert a.owned_workspace_parent is None
    assert "ram:atest" in ram.dirs and ram.deleted == []
    assert ram.mutations == ["mkdir ram:atest"]
    assert result.cleanup == CleanupDisposition.CLEANUP_FAILED and result.tainted


def test_cleanup_still_refuses_undeclared_unowned_paths(monkeypatch, tmp_path):
    ram = FakeRam({"ram:other"})
    a = _adapter(monkeypatch, tmp_path, ram)
    a.prepare(PREP, max_scratch_bytes=65536)
    with pytest.raises(CleanupError, match="unowned path"):
        a.cleanup((Operation(op="rmdir", args={"path": "RAM:other/"}),))
    assert "ram:other" in ram.dirs


def test_non_empty_owned_parent_is_retained_and_fails_verification(monkeypatch, tmp_path):
    ram = FakeRam()
    a = _adapter(monkeypatch, tmp_path, ram)
    a.prepare(PREP, max_scratch_bytes=65536)
    ram.files["ram:atest/foreign"] = b"x"
    a.cleanup(CLEAN)
    assert "ram:atest" in ram.dirs
    assert a.workspace_parent_events[-1]["outcome"] == "retained_not_empty"
    assert a.workspace_parent_events[-1]["entries"] == ["foreign"]
    ok, details = a.verify_cleanup(SimpleNamespace(free_bytes=5_000_000))
    assert not ok and any("owned workspace parent remains" in d for d in details)


def test_parent_released_on_cleanup_refusal_path(monkeypatch, tmp_path):
    ram = FakeRam()
    a = _adapter(monkeypatch, tmp_path, ram)
    a.prepare(PREP, max_scratch_bytes=65536)
    bad = CLEAN + (Operation(op="delete", args={"path": "RAM:atest/x"}),)
    with pytest.raises(CleanupError):
        a.cleanup(bad)
    assert "ram:atest" not in ram.dirs
    assert a.workspace_parent_events[-1]["outcome"] == "removed"


def test_parent_retained_when_leaf_cleanup_fails(monkeypatch, tmp_path):
    ram = FakeRam()
    a = _adapter(monkeypatch, tmp_path, ram)
    a.prepare(PREP, max_scratch_bytes=65536)
    ram.files["ram:atest/lifecycle-disposable/stray"] = b"x"
    with pytest.raises(CleanupError, match="retained"):
        a.cleanup(CLEAN)
    assert ram.files["ram:atest/lifecycle-disposable/stray"] == b"x"
    assert "ram:atest" in ram.dirs
    assert a.owned_workspace_parent == "RAM:atest"
    ok, details = a.verify_cleanup(SimpleNamespace(free_bytes=5_000_000))
    assert not ok


def test_reclaim_tolerance_unchanged_by_parent_correction(monkeypatch, tmp_path):
    ram = FakeRam()
    a = _adapter(monkeypatch, tmp_path, ram, free=5_000_000)
    a.lifecycle_max_tolerance = 64
    a.prepare(PREP, max_scratch_bytes=65536)
    a.cleanup(CLEAN)
    ok, details = a.verify_cleanup(SimpleNamespace(free_bytes=5_000_000 + 1480))
    assert not ok and any("delta=1480" in d and "tolerance=64" in d for d in details)


def _receipt(**grant_kw) -> Any:
    kw = dict(
        objective_id="AMIGAOS31_RECLAMATION_DIAGNOSIS",
        authorised_under="ADR-0012",
        permitted_capabilities=("diag.reclamation",),
        allowed_commands=("C:Avail",),
        permitted_execute_ops=("diagnose_reclamation",),
        max_reclaim_tolerance_bytes=64,
    )
    kw.update(grant_kw)
    return SimpleNamespace(objective_grant=ObjectiveAuthorisationGrant(**kw), session_id="sess-1")


DIAG_OPS = (Operation(op="diagnose_reclamation", args={"command": "C:Avail"}),)


def test_diagnostic_scope_binds_grant_tolerance(monkeypatch, tmp_path):
    a = _adapter(monkeypatch, tmp_path, FakeRam())
    a.last_session_receipt = _receipt()
    a._bind_diagnostic_scope(DIAG_OPS)
    assert a.reclamation_diagnostic_active
    assert a.lifecycle_max_tolerance == 64 == ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES
    assert a.lifecycle_objective_id == "AMIGAOS31_RECLAMATION_DIAGNOSIS"


@pytest.mark.parametrize(
    "receipt, ops, message",
    [
        (None, DIAG_OPS, "ManagedSession"),
        (_receipt(permitted_execute_ops=("observe_application_lifecycle",)), DIAG_OPS,
         "not permitted"),
        (_receipt(allowed_commands=("C:Echo ATEST_ORACLE_OK",)), DIAG_OPS, "not permitted"),
        (_receipt(), DIAG_OPS * 2, "only execute op"),
    ],
)
def test_diagnostic_scope_refusals(monkeypatch, tmp_path, receipt, ops, message):
    a = _adapter(monkeypatch, tmp_path, FakeRam())
    a.last_session_receipt = receipt
    with pytest.raises(TargetAdmissionError, match=message):
        a._bind_diagnostic_scope(ops)
    assert not a.reclamation_diagnostic_active


def test_diagnostic_run_retains_evidence_before_reclaim_verdict(monkeypatch, tmp_path):
    ram = FakeRam()
    a = _adapter(monkeypatch, tmp_path, ram, free=5_000_000)
    a.last_session_receipt = _receipt()
    a._bind_diagnostic_scope(DIAG_OPS)
    monkeypatch.setattr(dla, "bound_run_id", lambda binding: "run-diag")
    monkeypatch.setattr(
        dla, "ReclamationDiagnosticRecorder",
        functools.partial(ReclamationDiagnosticRecorder, sleep=lambda s: None),
    )
    a._open_diag_channel = lambda: FakeChannel(free=4_998_520)  # type: ignore[method-assign]
    routes: list[str] = []

    def fake_route(command: str, checkpoint: Any = None):
        routes.append(command)
        checkpoint("R0_screen_link_open")
        return SimpleNamespace(outcome="PASS", reason="", rc=0, oracle_ok=True,
                               oracle_detail="", steps=[], normalised_stdout="Type  Available")

    a._run_route = fake_route  # type: ignore[method-assign]
    a.prepare(PREP, max_scratch_bytes=65536)
    exe = a.execute(DIAG_OPS, max_scratch_bytes=65536)
    assert routes == ["C:Avail", "C:Avail"]
    assert exe["reclamation_diagnostic"]["diagnostic_only"] is True
    out = a.cleanup(CLEAN)
    diag = out["reclamation_diagnostic"]
    assert [x["stage"] for x in diag["artefacts"]] == ["prepare", "execute", "cleanup"]
    labels = [r["label"] for r in diag["timeline"]]
    for expected in ("P0_after_baseline", "P1_settling#3", "P2_after_parent",
                     "E0_interference#1", "cold:R0_screen_link_open",
                     "warm:R0_screen_link_open", "K3_after_parent_release",
                     "K4_final_observation"):
        assert expected in labels
    root = tmp_path / "artefacts" / "run-diag"
    bodies = [
        json.loads((root / f"{x['artefact_id']}.bin").read_bytes()) for x in diag["artefacts"]
    ]
    assert all(b["semantic"] == {**b["semantic"], "diagnostic_only": True,
                                 "acceptance_result": False} for b in bodies)
    retained_labels = [label for b in bodies for label in b["semantic"]["observations"]]
    assert len(retained_labels) == len(set(retained_labels))
    assert "K5_comparisons" in retained_labels
    # The unchanged Stage 8 verdict still fails on an unexplained 1,480-byte shortfall.
    ok, details = a.verify_cleanup(SimpleNamespace(free_bytes=5_001_480))
    assert not ok


def test_diagnostic_incomplete_workload_is_refused_after_retention(monkeypatch, tmp_path):
    from atestframework.adapt.errors import AdapterError

    a = _adapter(monkeypatch, tmp_path, FakeRam())
    a.last_session_receipt = _receipt()
    a._bind_diagnostic_scope(DIAG_OPS)
    a.lifecycle_run_id = "run-diag"
    a.diagnostic = ReclamationDiagnosticRecorder(open_channel=FakeChannel, sleep=lambda s: None)
    a._run_route = lambda command, checkpoint=None: SimpleNamespace(  # type: ignore[method-assign]
        outcome="CLEANUP-FAIL", reason="shell remained", rc=0, oracle_ok=True,
        oracle_detail="", steps=[], normalised_stdout="")
    a.prepare(PREP, max_scratch_bytes=65536)
    with pytest.raises(AdapterError, match="incomplete"):
        a.execute(DIAG_OPS, max_scratch_bytes=65536)
    assert [x["stage"] for x in a.diagnostic_artefacts] == ["prepare", "execute"]
    assert len(a.diagnostic_routes) == 1
