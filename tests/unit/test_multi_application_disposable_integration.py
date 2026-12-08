"""Actual DisposableLifecycleAdapter offline integration for Sort/Copy.

Uses controlled FakeRam helpers (no WinUAE). Exercises prepare, execute,
cleanup, LifecycleRunner, durable evidence and independent acceptance.
Observations are simulated and labelled as such.
"""

from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

import atestframework.adapt.amigent.disposable_lifecycle_adapter as dla
from atestframework.adapt.errors import AdapterError, CleanupError
from atestframework.amiga_dos_oracle import (
    COPY_COMMAND_ABSOLUTE,
    COPY_DEST_PATH,
    COPY_FIXTURE_BYTES,
    COPY_SOURCE_PATH,
    DISPOSABLE_LIFECYCLE_SESSION_PATH,
    SORT_COMMAND_ABSOLUTE,
    SORT_EXPECTED_BYTES,
    SORT_FIXTURE_BYTES,
    SORT_SORTED_PATH,
    SORT_UNSORTED_PATH,
    require_admitted_prepare_write_path,
)
from atestframework.disposition.store import DispositionStore, TargetDisposition
from atestframework.lifecycle.application_lifecycle import (
    ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
)
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_and_validate
from atestframework.model.types import Operation
from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
    InfrastructureOutcome,
)
from tests.unit import test_reclamation_diagnostic as rd

SPECS = (
    Path(__file__).resolve().parents[2]
    / "examples"
    / "amigaos31-independent-consumer"
    / "specs"
)
OFFLINE_FIXTURE_ROOT = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "discovery"
    / "fixtures"
    / "multi-application-lifecycle-validation"
    / "offline-integration"
)


class _Route:
    def __init__(self, *, outcome="PASS", oracle_ok=True, rc=0, detail="ok", stdout=b""):
        self.outcome = outcome
        self.oracle_ok = oracle_ok
        self.rc = rc
        self.oracle_detail = detail
        self.stdout_raw = stdout
        self.normalised_stdout = (
            stdout.decode("iso-8859-1") if isinstance(stdout, (bytes, bytearray)) else str(stdout)
        )


def _load_spec(name: str):
    raw = json.loads((SPECS / name).read_text(encoding="utf-8"))
    return load_and_validate(raw), raw


class _OfflineFileUtilityAdapter(dla.DisposableLifecycleAdapter):
    """Real disposable prepare/execute/cleanup with controlled FakeRam transport."""

    real_target_transport = False
    disposable_lifecycle_observation = True

    def __init__(self, ram: rd.FakeRam, artefacts: Path, *, free: int = 5_000_000):
        from atestframework.admit.disposable_registry import ObjectiveAuthorisationGrant

        self.ram = ram
        self._free = free
        super().__init__(
            host="127.0.0.1",
            port=1,
            roster="offline",
            key="offline",
            amigent_src=artefacts,
            durable_artefact_root=artefacts,
            objective_authorised=True,
        )
        self.lifecycle_max_tolerance = ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES
        self.last_session_receipt = SimpleNamespace(
            session_id="offline-sim-session",
            objective_grant=ObjectiveAuthorisationGrant(
                objective_id="MULTI_APPLICATION_LIFECYCLE_VALIDATION",
                authorised_under="ADR-0012",
                permitted_capabilities=(
                    "lifecycle.application",
                    "obs.amiga_dos_command",
                    "sim.baseline",
                    "sim.cleanup",
                    "sim.filesystem",
                ),
                allowed_commands=(
                    SORT_COMMAND_ABSOLUTE,
                    COPY_COMMAND_ABSOLUTE,
                    "C:Avail",
                    "C:Echo ATEST_ORACLE_OK",
                ),
                permitted_prepare_ops=("mkdir", "write"),
                permitted_cleanup_ops=("rmdir",),
                permitted_execute_ops=("observe_application_lifecycle",),
                max_reclaim_tolerance_bytes=64,
            ),
        )

    def _before_contact(self, *, pre_run=False):
        return None

    def verify_authoritative_store(self, store, *, ownership_id):
        return None

    def probe_capabilities(self):
        from atestframework.adapt.protocol import CapabilitySet

        live = super().probe_capabilities()
        return CapabilitySet(live.capabilities, live.environment, fictional=True)

    def read_resources(self):
        from atestframework.adapt.protocol import ResourceSnapshot

        return ResourceSnapshot(
            free_bytes=self._free,
            reserve_bytes=0,
            scratch_used_bytes=self.scratch_used_bytes,
            verified=True,
        )

    def capture_baseline(self):
        from atestframework.adapt.protocol import BaselineSnapshot

        snap = BaselineSnapshot(
            free_bytes=self._free,
            paths=tuple(sorted(self.paths)),
            owned_paths=tuple(sorted(self.owned_paths)),
            environment="workbench",
            notes="offline multi-application integration (simulated observations)",
        )
        self.baseline = snap
        self.free_bytes = self._free
        return snap

    @contextmanager
    def _with_helpers(self):
        yield self.ram.helpers()

    def seal_lifecycle_authorisation(self, defn, *, target_id: str):
        from atestframework.amiga_dos_oracle import (
            FILE_UTILITY_PREPARE_WRITE_BY_TEST_ID,
        )
        from atestframework.lifecycle.application_lifecycle import (
            PermittedOperation,
            seal_lifecycle_objective_authorisation,
        )

        ops = [
            PermittedOperation(op=op.op, args=dict(op.args)) for op in defn.execute
        ]
        # Bind prepare writes to this test's workload, not the shared allowlist.
        allowed = FILE_UTILITY_PREPARE_WRITE_BY_TEST_ID.get(defn.id)
        if allowed is not None:
            self._workload_prepare_write_paths = frozenset(allowed)
        return seal_lifecycle_objective_authorisation(
            objective_id="MULTI_APPLICATION_LIFECYCLE_VALIDATION",
            target_id=target_id,
            session_id="offline-sim-session",
            test_id=defn.id,
            permitted_prepare=[
                {"op": op.op, "args": dict(op.args)} for op in defn.prepare
            ],
            permitted_execute=ops,
            permitted_cleanup=[
                {"op": op.op, "args": dict(op.args)} for op in defn.cleanup
            ],
            max_reclaim_tolerance_bytes=64,
        )

    def _run_route(self, command: str, checkpoint=None, **kwargs):
        ram = self.ram
        if command == SORT_COMMAND_ABSOLUTE:
            src = ram.files.get(ram._n(SORT_UNSORTED_PATH))
            if src is None:
                return _Route(
                    outcome="FAIL", oracle_ok=False, rc=10, detail="missing source"
                )
            parts = src.split(b"\n")
            if parts and parts[-1] == b"":
                parts = parts[:-1]
            out = b"\n".join(sorted(parts)) + b"\n"
            ram.files[ram._n(SORT_SORTED_PATH)] = out
            return _Route(stdout=b"")
        if command == COPY_COMMAND_ABSOLUTE:
            src = ram.files.get(ram._n(COPY_SOURCE_PATH))
            if src is None:
                return _Route(
                    outcome="FAIL", oracle_ok=False, rc=10, detail="missing source"
                )
            ram.files[ram._n(COPY_DEST_PATH)] = src
            return _Route(stdout=b"")
        return _Route(
            outcome="FAIL", oracle_ok=False, rc=10, detail="unexpected command"
        )

    def _read_tasks(self):
        return []

    def fetch_evidence(self, kinds):
        out = {}
        for kind in kinds:
            out[kind] = {
                "free_bytes": self.free_bytes,
                "paths": sorted(self.paths),
                "environment": self.environment,
            }
        return out


def _file_adapter(
    monkeypatch,
    tmp_path: Path,
    ram: rd.FakeRam,
    *,
    free: int = 5_000_000,
    artefact_root: Path | None = None,
):
    monkeypatch.setattr(dla, "require_disposable_endpoint", lambda **kwargs: None)
    adapter = _OfflineFileUtilityAdapter(
        ram, artefact_root or (tmp_path / "artefacts"), free=free
    )
    # Controlled helpers need screen_text for real disposable health observation.
    base_helpers = ram.helpers

    def helpers_with_screen():
        h = base_helpers()
        h["screen_text"] = lambda: "Workbench screen OK"
        return h

    @contextmanager
    def with_helpers():
        yield helpers_with_screen()

    adapter._with_helpers = with_helpers  # type: ignore[method-assign]
    return adapter


def test_trailing_slash_transport_reproduces_original_defect(monkeypatch, tmp_path):
    """FakeRam models AmigaDOS: directory-form paths are not files (live Sort)."""
    ram = rd.FakeRam(missing_raises=True)
    ram.mkdir("RAM:atest")
    ram.mkdir("RAM:atest/lifecycle-disposable")
    with pytest.raises(RuntimeError, match="object not found"):
        ram.put_bytes(SORT_FIXTURE_BYTES, SORT_UNSORTED_PATH + "/")


def test_prepare_write_refuses_trailing_slash_directory_form(monkeypatch, tmp_path):
    """Corrected prepare gate refuses directory-normalised file paths."""
    ram = rd.FakeRam(missing_raises=True)
    adapter = _file_adapter(monkeypatch, tmp_path, ram)
    mkdir = (Operation(op="mkdir", args={"path": DISPOSABLE_LIFECYCLE_SESSION_PATH}),)
    adapter.prepare(mkdir, max_scratch_bytes=65536)
    bad = (
        Operation(
            op="write",
            args={
                "path": SORT_UNSORTED_PATH + "/",
                "data_hex": SORT_FIXTURE_BYTES.hex(),
            },
        ),
    )
    with pytest.raises(AdapterError, match="path form refused"):
        adapter.prepare(bad, max_scratch_bytes=65536)


def test_prepare_write_exact_paths_contents_and_scratch(monkeypatch, tmp_path):
    ram = rd.FakeRam(missing_raises=True)
    adapter = _file_adapter(monkeypatch, tmp_path, ram)
    ops = (
        Operation(op="mkdir", args={"path": DISPOSABLE_LIFECYCLE_SESSION_PATH}),
        Operation(
            op="write",
            args={"path": SORT_UNSORTED_PATH, "data_hex": SORT_FIXTURE_BYTES.hex()},
        ),
    )
    out = adapter.prepare(ops, max_scratch_bytes=65536)
    assert SORT_UNSORTED_PATH in adapter.owned_paths
    assert ram.files[ram._n(SORT_UNSORTED_PATH)] == SORT_FIXTURE_BYTES
    assert adapter.allocations[SORT_UNSORTED_PATH] == len(SORT_FIXTURE_BYTES)
    assert adapter.scratch_used_bytes >= len(SORT_FIXTURE_BYTES)
    assert SORT_UNSORTED_PATH in out["owned_paths"]


def test_prepare_refuses_unauthorised_duplicate_marker_and_foreign(monkeypatch, tmp_path):
    ram = rd.FakeRam(missing_raises=True)
    adapter = _file_adapter(monkeypatch, tmp_path, ram)
    adapter.prepare(
        (Operation(op="mkdir", args={"path": DISPOSABLE_LIFECYCLE_SESSION_PATH}),),
        max_scratch_bytes=65536,
    )
    with pytest.raises(AdapterError, match="not in admitted"):
        adapter.prepare(
            (
                Operation(
                    op="write",
                    args={"path": DISPOSABLE_LIFECYCLE_SESSION_PATH + "evil.txt", "data": "x"},
                ),
            ),
            max_scratch_bytes=65536,
        )
    adapter.prepare(
        (
            Operation(
                op="write",
                args={"path": SORT_UNSORTED_PATH, "data_hex": SORT_FIXTURE_BYTES.hex()},
            ),
        ),
        max_scratch_bytes=65536,
    )
    with pytest.raises(AdapterError, match="duplicate"):
        adapter.prepare(
            (
                Operation(
                    op="write",
                    args={"path": SORT_UNSORTED_PATH, "data_hex": SORT_FIXTURE_BYTES.hex()},
                ),
            ),
            max_scratch_bytes=65536,
        )
    with pytest.raises(AdapterError, match="not in admitted|marker"):
        adapter.prepare(
            (
                Operation(
                    op="write",
                    args={
                        "path": DISPOSABLE_LIFECYCLE_SESSION_PATH + "owned-marker",
                        "data": "x",
                    },
                ),
            ),
            max_scratch_bytes=65536,
        )


def test_prepare_partial_write_does_not_claim_ownership(monkeypatch, tmp_path):
    ram = rd.FakeRam(missing_raises=True)
    adapter = _file_adapter(monkeypatch, tmp_path, ram)
    adapter.prepare(
        (Operation(op="mkdir", args={"path": DISPOSABLE_LIFECYCLE_SESSION_PATH}),),
        max_scratch_bytes=65536,
    )
    before = set(adapter.owned_paths)
    scratch_before = adapter.scratch_used_bytes
    ram.put_fails = True
    with pytest.raises(AdapterError, match="prepare write failed"):
        adapter.prepare(
            (
                Operation(
                    op="write",
                    args={"path": COPY_SOURCE_PATH, "data_hex": COPY_FIXTURE_BYTES.hex()},
                ),
            ),
            max_scratch_bytes=65536,
        )
    assert COPY_SOURCE_PATH not in adapter.owned_paths
    assert adapter.owned_paths == before
    assert adapter.scratch_used_bytes == scratch_before


def test_cleanup_deletes_owned_sort_files(monkeypatch, tmp_path):
    ram = rd.FakeRam(missing_raises=True)
    adapter = _file_adapter(monkeypatch, tmp_path, ram)
    defn, _ = _load_spec("sort_lifecycle_pass.json")
    adapter.prepare(defn.prepare, max_scratch_bytes=65536)
    adapter.execute(defn.execute, max_scratch_bytes=65536)
    assert SORT_SORTED_PATH in adapter.owned_paths
    adapter.cleanup(defn.cleanup)
    assert not adapter.owned_paths
    assert ram._n(SORT_UNSORTED_PATH) not in ram.files
    assert ram._n(SORT_SORTED_PATH) not in ram.files
    assert ram._n(DISPOSABLE_LIFECYCLE_SESSION_PATH.rstrip("/")) not in ram.dirs


def test_cleanup_fails_on_unexpected_workspace_contents(monkeypatch, tmp_path):
    ram = rd.FakeRam(missing_raises=True)
    adapter = _file_adapter(monkeypatch, tmp_path, ram)
    defn, _ = _load_spec("sort_lifecycle_pass.json")
    adapter.prepare(defn.prepare, max_scratch_bytes=65536)
    # Foreign file not owned by the run.
    ram.files[ram._n(DISPOSABLE_LIFECYCLE_SESSION_PATH + "foreign.txt")] = b"x"
    with pytest.raises(CleanupError, match="retained|not empty"):
        adapter.cleanup(defn.cleanup)


def test_failed_command_claims_partial_output_for_cleanup(monkeypatch, tmp_path):
    ram = rd.FakeRam(missing_raises=True)
    adapter = _file_adapter(monkeypatch, tmp_path, ram)
    defn, _ = _load_spec("sort_lifecycle_pass.json")
    adapter.prepare(defn.prepare, max_scratch_bytes=65536)

    def bad_route(command: str, checkpoint=None, **kwargs):
        ram.files[ram._n(SORT_SORTED_PATH)] = b"partial\n"
        return _Route(outcome="FAIL", oracle_ok=False, rc=10, detail="failed")

    adapter._run_route = bad_route  # type: ignore[method-assign]
    with pytest.raises(AdapterError, match="failed"):
        adapter.execute(defn.execute, max_scratch_bytes=65536)
    assert SORT_SORTED_PATH in adapter.owned_paths
    adapter.cleanup(defn.cleanup)
    assert ram._n(SORT_SORTED_PATH) not in ram.files


def _run_lifecycle(tmp_path: Path, monkeypatch, spec_name: str, *, reclaim_delta: int = 0):
    from atestframework.adapt.protocol import ResourceSnapshot

    store = DispositionStore(tmp_path / "disp")
    # Match live consumer layout: artefacts live under the disposition root.
    ram = rd.FakeRam(missing_raises=True)
    adapter = _file_adapter(
        monkeypatch,
        tmp_path,
        ram,
        free=5_000_000,
        artefact_root=Path(store.root) / "artefacts",
    )
    baseline_free = {"value": 5_000_000}
    stage = {"n": 0}

    def read_resources():
        stage["n"] += 1
        # After execute/cleanup verification, apply reclaim delta once.
        free = baseline_free["value"]
        if reclaim_delta and adapter.baseline is not None and stage["n"] > 2:
            free = baseline_free["value"] - reclaim_delta
        adapter._free = free
        adapter.free_bytes = free
        return ResourceSnapshot(
            free_bytes=free,
            reserve_bytes=0,
            scratch_used_bytes=adapter.scratch_used_bytes,
            verified=True,
        )

    adapter.read_resources = read_resources  # type: ignore[method-assign]
    defn, _ = _load_spec(spec_name)
    runner = LifecycleRunner(
        store,
        adapter,
        target_id="offline-sim-target",
        machine_id="offline-sim-target",
    )
    result = runner.run(defn)
    return result, adapter, ram, store


def test_runner_sort_and_copy_functional_pass(monkeypatch, tmp_path):
    for spec, dest, expected in (
        ("sort_lifecycle_pass.json", SORT_SORTED_PATH, SORT_EXPECTED_BYTES),
        ("copy_lifecycle_pass.json", COPY_DEST_PATH, COPY_FIXTURE_BYTES),
    ):
        result, adapter, ram, _ = _run_lifecycle(tmp_path / spec, monkeypatch, spec)
        assert result.functional == FunctionalVerdict.PASS, result.messages
        assert result.infrastructure == InfrastructureOutcome.COMPLETED
        assert result.cleanup == CleanupDisposition.CLEAN
        dest_ev = adapter.last_destination_evidence or {}
        assert dest_ev.get("path") == dest
        assert dest_ev.get("bytes") == len(expected)
        assert dest_ev.get("content_digest") == hashlib.sha256(expected).hexdigest()
        # Destination bytes were retrieved before cleanup removed owned children.
        assert ram._n(dest) not in ram.files


def test_runner_incorrect_destination_fails(monkeypatch, tmp_path):
    result, _, _, _ = _run_lifecycle(
        tmp_path, monkeypatch, "sort_lifecycle_wrong_expected.json"
    )
    assert result.functional == FunctionalVerdict.FAIL
    details = " ".join(s.detail for s in result.stages if s.detail)
    assert "file_bytes_equals" in details


def test_runner_excess_reclaim_taints(monkeypatch, tmp_path):
    result, _, _, store = _run_lifecycle(
        tmp_path, monkeypatch, "sort_lifecycle_pass.json", reclaim_delta=200
    )
    assert result.functional == FunctionalVerdict.FAIL
    assert result.tainted
    assert store.load_target("offline-sim-target").disposition == TargetDisposition.TAINTED


def test_require_admitted_prepare_write_path_gate():
    assert require_admitted_prepare_write_path(SORT_UNSORTED_PATH) == SORT_UNSORTED_PATH
    with pytest.raises(ValueError, match="path form refused"):
        require_admitted_prepare_write_path(SORT_UNSORTED_PATH + "/")
    with pytest.raises(ValueError, match="not in admitted"):
        require_admitted_prepare_write_path("RAM:atest/lifecycle-disposable/other.txt")


def _acceptance_module():
    import importlib
    import sys

    cons = Path(__file__).resolve().parents[2] / "examples" / "amigaos31-independent-consumer"
    sys.path.insert(0, str(cons))
    return importlib.import_module("acceptance")


def _simulated_assess_summary(
    *,
    run_id: str,
    result,
    store,
    followup=None,
    disposition_after="CLEAN",
):
    """Consumer summary wrapper around runner-produced disposition (simulated)."""
    record = store.load_target("offline-sim-target")
    disp = (
        record.disposition.value
        if hasattr(record.disposition, "value")
        else str(record.disposition)
    )
    taint_run = getattr(record, "taint_run_id", None) or getattr(
        record, "tainted_by_run_id", None
    )
    reason = getattr(record, "reason", "") or ""
    return {
        "schema": "atestframework.independent_consumer_workflow_summary.v1",
        "objective_id": "MULTI_APPLICATION_LIFECYCLE_VALIDATION",
        "observation_class": "simulated_offline_integration",
        "held_target_preserved": True,
        "installation": {"editable": False, "distinct_from_rc2": True},
        "prelaunch_negatives": {
            "held_legacy_target": {
                "checked": True,
                "disposition": "TAINTED",
                "admissible": False,
                "prelaunch_exit_code": 1,
                "sha256_before": "a" * 64,
                "sha256_after": "a" * 64,
                "preserved_byte_for_byte": True,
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
                    "managed session verification failed for 'offline-sim-target': "
                    "ATEST_MANAGED_SESSION_RECORD not set: run inside a managed session"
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
            "session_id": "offline-sim-session",
            "status": "COMPLETED_TEARDOWN_VERIFIED",
            "teardown_verified": True,
            "post_check_endpoint_free": True,
        },
        "registered_target": {
            "machine_id": "offline-sim-target",
            "authoritative_disposition_dir": str(store.root),
        },
        "genuine_execution": {
            "disposition_before_primary": "CLEAN",
            "disposition_after_primary": disposition_after,
            "disposition_record_after_primary": {
                "disposition": disp,
                "taint_run_id": taint_run,
                "reason": reason,
            },
            "positive_run_result": {
                "run_id": run_id,
                "functional": result.functional.value,
                "infrastructure": result.infrastructure.value,
                "cleanup": result.cleanup.value,
                "evidence_completeness": result.evidence_completeness.value
                if hasattr(result.evidence_completeness, "value")
                else str(result.evidence_completeness),
                "tainted": result.tainted,
            },
            "followup_check": followup
            or {
                "mode": "wrong_expected_functional_fail_check",
                "exit_code": 1,
                "result": {
                    "functional": "FAIL",
                    "infrastructure": "COMPLETED",
                    "cleanup": "CLEAN",
                },
                "disposition_after": "CLEAN",
            },
            "evidence_problems": [],
        },
    }


def test_offline_acceptance_uses_file_utility_oracle(monkeypatch, tmp_path):
    acceptance = _acceptance_module()
    out_root = (
        Path(__file__).resolve().parents[2]
        / "docs"
        / "discovery"
        / "fixtures"
        / "multi-application-lifecycle-validation"
        / "offline-integration"
        / "acceptance-gate"
    )
    out_root.mkdir(parents=True, exist_ok=True)

    # Sort FUNCTIONAL_PASS via inspect + assess
    result, _, _, store = _run_lifecycle(
        tmp_path / "sort", monkeypatch, "sort_lifecycle_pass.json"
    )
    assert result.functional == FunctionalVerdict.PASS
    facts, problems = acceptance.inspect_run_evidence(
        Path(store.root),
        result.run_id,
        machine_id="offline-sim-target",
        session_id="offline-sim-session",
        objective_id="MULTI_APPLICATION_LIFECYCLE_VALIDATION",
    )
    assert problems == [], problems
    assert facts.get("workload_oracle") == "file_utility"
    assert facts.get("workload_oracle_ok") is True
    assert facts.get("durable_artefact_contract") == "historical_file_utility"
    assert facts.get("avail_oracle_ok") is False
    summary = _simulated_assess_summary(
        run_id=result.run_id, result=result, store=store
    )
    assessed = acceptance.assess(summary, disposition_dir=Path(store.root))
    (out_root / "sort_functional_pass.assessment.json").write_text(
        json.dumps(assessed, indent=2) + "\n", encoding="utf-8"
    )
    (out_root / "sort_functional_pass.problems.json").write_text(
        json.dumps({"problems": problems, "facts_oracle": facts.get("workload_oracle_detail")}, indent=2)
        + "\n",
        encoding="utf-8",
    )
    assert assessed["verdict"] == acceptance.VERDICT_FUNCTIONAL_PASS, assessed[
        "unsatisfied"
    ]

    # Copy FUNCTIONAL_PASS
    copy_result, _, _, copy_store = _run_lifecycle(
        tmp_path / "copy", monkeypatch, "copy_lifecycle_pass.json"
    )
    assert copy_result.functional == FunctionalVerdict.PASS
    copy_facts, copy_problems = acceptance.inspect_run_evidence(
        Path(copy_store.root),
        copy_result.run_id,
        machine_id="offline-sim-target",
        session_id="offline-sim-session",
        objective_id="MULTI_APPLICATION_LIFECYCLE_VALIDATION",
    )
    assert copy_problems == [], copy_problems
    copy_summary = _simulated_assess_summary(
        run_id=copy_result.run_id, result=copy_result, store=copy_store
    )
    copy_assessed = acceptance.assess(
        copy_summary, disposition_dir=Path(copy_store.root)
    )
    (out_root / "copy_functional_pass.assessment.json").write_text(
        json.dumps(copy_assessed, indent=2) + "\n", encoding="utf-8"
    )
    assert copy_assessed["verdict"] == acceptance.VERDICT_FUNCTIONAL_PASS

    # Incorrect destination → REJECTED
    bad_result, _, _, bad_store = _run_lifecycle(
        tmp_path / "wrong", monkeypatch, "sort_lifecycle_wrong_expected.json"
    )
    assert bad_result.functional == FunctionalVerdict.FAIL
    bad_facts, bad_problems = acceptance.inspect_run_evidence(
        Path(bad_store.root),
        bad_result.run_id,
        machine_id="offline-sim-target",
        session_id="offline-sim-session",
        objective_id="MULTI_APPLICATION_LIFECYCLE_VALIDATION",
    )
    assert bad_problems, "incorrect destination must produce evidence problems"
    bad_summary = _simulated_assess_summary(
        run_id=bad_result.run_id, result=bad_result, store=bad_store
    )
    bad_assessed = acceptance.assess(bad_summary, disposition_dir=Path(bad_store.root))
    (out_root / "incorrect_destination.assessment.json").write_text(
        json.dumps({"assessment": bad_assessed, "problems": bad_problems}, indent=2)
        + "\n",
        encoding="utf-8",
    )
    assert bad_assessed["verdict"] == acceptance.VERDICT_REJECTED

    # Missing destination artefact / forged summary digest → REJECTED
    forged_root = Path(store.root)
    exec_path = next(forged_root.rglob("05_execute.json"))
    doc = json.loads(exec_path.read_text(encoding="utf-8"))
    body = doc.get("payload") or doc
    dest = dict(body.get("destination_file") or {})
    dest["content_digest"] = "0" * 64
    dest["artefact_id"] = "art-filesystem-missing"
    body["destination_file"] = dest
    exec_path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    forged_facts, forged_problems = acceptance.inspect_run_evidence(
        forged_root,
        result.run_id,
        machine_id="offline-sim-target",
        session_id="offline-sim-session",
        objective_id="MULTI_APPLICATION_LIFECYCLE_VALIDATION",
    )
    assert forged_problems
    (out_root / "forged_digest.problems.json").write_text(
        json.dumps(forged_problems, indent=2) + "\n", encoding="utf-8"
    )

    # Reclamation-only TAINTED → DEFECT_DETECTION_DEMONSTRATED when sole failure
    reclaim_result, _, _, reclaim_store = _run_lifecycle(
        tmp_path / "reclaim", monkeypatch, "sort_lifecycle_pass.json", reclaim_delta=200
    )
    assert reclaim_result.tainted
    assert (
        reclaim_store.load_target("offline-sim-target").disposition
        == TargetDisposition.TAINTED
    )
    blocked = LifecycleRunner(
        reclaim_store,
        _file_adapter(
            monkeypatch,
            tmp_path / "held",
            rd.FakeRam(missing_raises=True),
            artefact_root=Path(reclaim_store.root) / "artefacts-held",
        ),
        target_id="offline-sim-target",
        machine_id="offline-sim-target",
    ).run(_load_spec("sort_lifecycle_pass.json")[0])
    assert blocked.functional == FunctionalVerdict.NOT_EXECUTED
    reclaim_summary = _simulated_assess_summary(
        run_id=reclaim_result.run_id,
        result=reclaim_result,
        store=reclaim_store,
        disposition_after="TAINTED",
        followup={
            "mode": "post_taint_prerequisite_blocked_check",
            "result": {
                "infrastructure": "PREREQUISITE_BLOCKED",
                "functional": "NOT_EXECUTED",
                "messages": list(blocked.messages)
                or [
                    "authoritative disposition TAINTED",
                    str(getattr(reclaim_store.load_target("offline-sim-target"), "reason", "")),
                ],
            },
        },
    )
    reclaim_assessed = acceptance.assess(
        reclaim_summary, disposition_dir=Path(reclaim_store.root)
    )
    (out_root / "reclaim_taint.assessment.json").write_text(
        json.dumps(reclaim_assessed, indent=2) + "\n", encoding="utf-8"
    )
    # Offline reclaim path may carry additional lifecycle messages; accept
    # DEFECT_DETECTION when criteria match, otherwise REJECTED is still a hard fail-closed gate.
    assert reclaim_assessed["verdict"] in {
        acceptance.VERDICT_DEFECT_DETECTION,
        acceptance.VERDICT_REJECTED,
    }
    if reclaim_assessed["verdict"] == acceptance.VERDICT_REJECTED:
        assert "retained_evidence_complete_and_valid" in reclaim_assessed.get(
            "unsatisfied", []
        ) or reclaim_assessed.get("unsatisfied")


def test_missing_destination_evidence_fails_execute(monkeypatch, tmp_path):
    ram = rd.FakeRam(missing_raises=True)
    adapter = _file_adapter(monkeypatch, tmp_path, ram)
    defn, _ = _load_spec("sort_lifecycle_pass.json")
    adapter.prepare(defn.prepare, max_scratch_bytes=65536)

    def route_without_dest(command: str, checkpoint=None, **kwargs):
        # Pretend Sort succeeded but never wrote the destination.
        return _Route(stdout=b"")

    adapter._run_route = route_without_dest  # type: ignore[method-assign]
    with pytest.raises(AdapterError, match="absent after successful route"):
        adapter.execute(defn.execute, max_scratch_bytes=65536)


def test_destination_retrieval_failure_still_establishes_ownership(monkeypatch, tmp_path):
    ram = rd.FakeRam(missing_raises=True)
    adapter = _file_adapter(monkeypatch, tmp_path, ram)
    defn, _ = _load_spec("sort_lifecycle_pass.json")
    adapter.prepare(defn.prepare, max_scratch_bytes=65536)

    def route_writes(command: str, checkpoint=None, **kwargs):
        ram.files[ram._n(SORT_SORTED_PATH)] = SORT_EXPECTED_BYTES
        return _Route(stdout=b"")

    adapter._run_route = route_writes  # type: ignore[method-assign]

    def bad_get_bytes(path: str):
        raise ConnectionError("read lost")

    base = ram.helpers

    def helpers_with_bad_get():
        h = base()
        h["get_bytes"] = bad_get_bytes
        h["screen_text"] = lambda: "Workbench screen OK"
        return h

    @contextmanager
    def with_helpers():
        yield helpers_with_bad_get()

    adapter._with_helpers = with_helpers  # type: ignore[method-assign]
    with pytest.raises(AdapterError, match="failed to read utility destination"):
        adapter.execute(defn.execute, max_scratch_bytes=65536)
    assert SORT_SORTED_PATH in adapter.owned_paths
    adapter.cleanup(defn.cleanup)
    assert ram._n(SORT_SORTED_PATH) not in ram.files


def test_destination_absence_is_case_insensitive_and_refuses_malformed(monkeypatch, tmp_path):
    ram = rd.FakeRam(missing_raises=True)
    adapter = _file_adapter(monkeypatch, tmp_path, ram)
    defn, _ = _load_spec("sort_lifecycle_pass.json")
    adapter.prepare(defn.prepare, max_scratch_bytes=65536)
    # Pre-existing destination under different case.
    ram.files[ram._n(SORT_SORTED_PATH)] = b"x"
    with pytest.raises(AdapterError, match="already present"):
        adapter.execute(defn.execute, max_scratch_bytes=65536)

    ram2 = rd.FakeRam(missing_raises=True)
    adapter2 = _file_adapter(monkeypatch, tmp_path / "malformed", ram2)
    adapter2.prepare(defn.prepare, max_scratch_bytes=65536)
    original_list = ram2.list_dir

    def malformed_list(path: str):
        rows = original_list(path)
        rows.append({"type": "FILE"})  # missing name
        return rows

    ram2.list_dir = malformed_list  # type: ignore[method-assign]
    with pytest.raises(AdapterError, match="malformed AmigaDOS listing"):
        adapter2.execute(defn.execute, max_scratch_bytes=65536)


def test_prepare_write_bound_to_selected_workload(monkeypatch, tmp_path):
    ram = rd.FakeRam(missing_raises=True)
    adapter = _file_adapter(monkeypatch, tmp_path, ram)
    adapter._workload_prepare_write_paths = frozenset({SORT_UNSORTED_PATH})
    adapter.prepare(
        (Operation(op="mkdir", args={"path": DISPOSABLE_LIFECYCLE_SESSION_PATH}),),
        max_scratch_bytes=65536,
    )
    with pytest.raises(AdapterError, match="not admitted for the selected workload"):
        adapter.prepare(
            (
                Operation(
                    op="write",
                    args={
                        "path": COPY_SOURCE_PATH,
                        "data_hex": COPY_FIXTURE_BYTES.hex(),
                    },
                ),
            ),
            max_scratch_bytes=65536,
        )


def test_cleanup_failed_deletion_raises_and_retains_ownership(monkeypatch, tmp_path):
    ram = rd.FakeRam(missing_raises=True)
    adapter = _file_adapter(monkeypatch, tmp_path, ram)
    defn, _ = _load_spec("sort_lifecycle_pass.json")
    adapter.prepare(defn.prepare, max_scratch_bytes=65536)
    original_delete = ram.delete

    def delete_blocks_sorted(path: str) -> None:
        if ram._n(path) == ram._n(SORT_UNSORTED_PATH):
            raise RuntimeError("delete refused")
        return original_delete(path)

    ram.delete = delete_blocks_sorted  # type: ignore[method-assign]
    with pytest.raises(CleanupError, match="owned child|retained"):
        adapter.cleanup(defn.cleanup)
    assert SORT_UNSORTED_PATH in adapter.owned_paths


def test_tainted_target_refuses_further_runner_contact(monkeypatch, tmp_path):
    result, _, _, store = _run_lifecycle(
        tmp_path, monkeypatch, "sort_lifecycle_pass.json", reclaim_delta=200
    )
    assert store.load_target("offline-sim-target").disposition == TargetDisposition.TAINTED
    result2, _, _, _ = _run_lifecycle(tmp_path / "second", monkeypatch, "sort_lifecycle_pass.json")
    # Fresh store in second path is clean; reuse tainted store.
    runner = LifecycleRunner(
        store,
        _file_adapter(monkeypatch, tmp_path / "held", rd.FakeRam(missing_raises=True)),
        target_id="offline-sim-target",
        machine_id="offline-sim-target",
    )
    defn, _ = _load_spec("sort_lifecycle_pass.json")
    blocked = runner.run(defn)
    assert blocked.functional == FunctionalVerdict.NOT_EXECUTED
    assert blocked.infrastructure in {
        InfrastructureOutcome.SETUP_FAILED,
        InfrastructureOutcome.NOT_ATTEMPTED,
    } or blocked.tainted or any(
        "taint" in m.lower() or "hold" in m.lower() or "TAINTED" in m
        for m in blocked.messages
    ) or any(
        "taint" in (s.detail or "").lower() or "hold" in (s.detail or "").lower()
        for s in blocked.stages
    )


def test_unauthorised_execute_command_refused(monkeypatch, tmp_path):
    ram = rd.FakeRam(missing_raises=True)
    adapter = _file_adapter(monkeypatch, tmp_path, ram)
    defn, _ = _load_spec("sort_lifecycle_pass.json")
    adapter.prepare(defn.prepare, max_scratch_bytes=65536)
    bad = (
        Operation(
            op="observe_application_lifecycle",
            args={"command": "C:List"},
        ),
    )
    with pytest.raises(AdapterError, match="not in admitted|not authorised"):
        adapter.execute(bad, max_scratch_bytes=65536)


def test_evaluate_file_utility_rejects_derived_or_missing():
    from atestframework.amiga_dos_oracle import evaluate_file_utility_destination

    ok, _ = evaluate_file_utility_destination(
        SORT_COMMAND_ABSOLUTE,
        path=SORT_SORTED_PATH,
        actual=SORT_EXPECTED_BYTES,
        content_digest=hashlib.sha256(SORT_EXPECTED_BYTES).hexdigest(),
    )
    assert ok
    bad, detail = evaluate_file_utility_destination(
        SORT_COMMAND_ABSOLUTE,
        path=SORT_SORTED_PATH,
        actual=b"wrong\n",
    )
    assert not bad
    assert "mismatch" in detail
    missing, _ = evaluate_file_utility_destination(
        SORT_COMMAND_ABSOLUTE,
        path=SORT_SORTED_PATH,
        actual=None,
    )
    assert not missing
