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


def _run_lifecycle(
    tmp_path: Path,
    monkeypatch,
    spec_name: str,
    *,
    reclaim_delta: int = 0,
    target_id: str = "offline-sim-target",
    machine_id: str | None = None,
    registration: object | None = None,
):
    from atestframework.adapt.protocol import ResourceSnapshot

    store = DispositionStore(tmp_path / "disp")
    ownership = machine_id if machine_id is not None else target_id
    # Match live consumer layout: artefacts live under the disposition root.
    ram = rd.FakeRam(missing_raises=True)
    adapter = _file_adapter(
        monkeypatch,
        tmp_path,
        ram,
        free=5_000_000,
        artefact_root=Path(store.root) / "artefacts",
    )
    if registration is not None:
        adapter.registration = registration
        adapter.expected_machine_id = getattr(registration, "machine_id", ownership)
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
        target_id=target_id,
        machine_id=ownership,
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


OBJECTIVE_ID = "MULTI_APPLICATION_LIFECYCLE_VALIDATION"
OFFLINE_TARGET = "offline-sim-target"
OFFLINE_SESSION = "offline-sim-session"
QUAL_RUN_ID = "offline-qualification-run"
PROFILE_ID = "amigaos31-a4000-disposable-workbench-newshell-avail"


def _attach_simulated_qualified_packaging(
    store,
    *,
    run_id: str,
    free_bytes: int = 5_000_000,
    machine_id: str = OFFLINE_TARGET,
) -> dict:
    """Attach retained qualification + sealed application-ready evidence (simulated).

    Observations are labelled controlled offline integration evidence. They are
    never represented as genuine live measurements, but they satisfy the
    qualified_file_utility durable contract the successor acceptance path uses.
    """
    from atestframework.adapt.application_ready_baseline import (
        APPLICATION_READY_ADMISSION_FILENAME,
        APPLICATION_READY_ADMISSION_SCHEMA,
        APPLICATION_READY_BASELINE_DOMAIN,
        build_application_ready_record,
        build_qualification_evidence_record,
        build_qualified_environment_admission,
    )
    from atestframework.adapt.live_baseline import (
        LIVE_BASELINE_ADMISSION_FILENAME,
        LIVE_BASELINE_ADMISSION_SCHEMA,
        LIVE_BASELINE_DOMAIN,
        LIVE_PROVENANCE_SOURCE,
        LIVE_PROVENANCE_TIER,
        build_live_baseline_artefact,
    )
    from atestframework.lifecycle.durable_artefacts import DurableRetainedArtefactStore
    from atestframework.qualification_profile import (
        PROFILE_OPERATING_SYSTEM,
        PROFILE_ROUTE_ID,
    )

    disp = Path(store.root)
    session_id = OFFLINE_SESSION
    objective_id = OBJECTIVE_ID
    target_id = machine_id
    chip_free = min(2_000_000, free_bytes // 2)
    cold = {
        "total_free": free_bytes + 1_000,
        "chip_free": chip_free + 500,
        "fast_free": free_bytes + 1_000 - (chip_free + 500),
    }
    ready = {
        "total_free": free_bytes,
        "chip_free": chip_free,
        "fast_free": free_bytes - chip_free,
    }
    cold_comparison = {
        "verdict": "REJECT",
        "independent": True,
        "cold": cold,
        "final": ready,
        "observation_class": "simulated_offline_integration",
    }
    accepted = {"verdict": "ACCEPT"}
    qualification = build_qualification_evidence_record(
        evidence_id=f"{QUAL_RUN_ID}:qualification",
        profile_id=PROFILE_ID,
        initialisation=accepted,
        qualification=accepted,
        framework_resources=accepted,
        run_id=QUAL_RUN_ID,
        objective_id=objective_id,
        target_id=target_id,
        operating_system=PROFILE_OPERATING_SYSTEM,
        route_id=PROFILE_ROUTE_ID,
        boot_id=session_id,
        session_id=session_id,
    )
    qualification_run_dir = disp / "runs" / QUAL_RUN_ID
    (qualification_run_dir / "evidence").mkdir(parents=True, exist_ok=True)
    (qualification_run_dir / "result.json").write_text(
        json.dumps(
            {
                "run_id": QUAL_RUN_ID,
                "functional": "PASS",
                "infrastructure": "COMPLETED",
                "cleanup": "CLEAN",
                "tainted": False,
                "evidence_completeness": "COMPLETE",
                "messages": [],
                "stages": [
                    {"stage": stage, "status": "completed", "detail": ""}
                    for stage in range(1, 10)
                ],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (qualification_run_dir / "marker.json").write_text(
        json.dumps(
            {
                "run_id": QUAL_RUN_ID,
                "target_id": target_id,
                "status": "complete",
                "observation_class": "simulated_offline_integration",
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (qualification_run_dir / "evidence" / "03_baseline.json").write_text(
        json.dumps(
            {
                "payload": {
                    "free_bytes": cold["total_free"],
                    "paths": [],
                    "owned_paths": [],
                    "environment": "workbench",
                    "fictional": False,
                    "notes": (
                        "controlled offline qualification baseline "
                        "(simulated; not a genuine live measurement)"
                    ),
                    "observation_class": "simulated_offline_integration",
                }
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    qualification_store = DurableRetainedArtefactStore(
        root=disp / "artefacts" / QUAL_RUN_ID
    )
    observed_at = "2026-12-08T00:00:00Z"
    qual_live_record = qualification_store.retain(
        domain=LIVE_BASELINE_DOMAIN,
        payload=build_live_baseline_artefact(
            run_id=QUAL_RUN_ID,
            session_id=session_id,
            target_id=target_id,
            objective_id=objective_id,
            observer="sysinfo.total_free",
            observed_at=observed_at,
            free_bytes=cold["total_free"],
            sysinfo={
                "total_free": str(cold["total_free"]),
                "chip_free": str(cold["chip_free"]),
                "fast_free": str(cold["fast_free"]),
            },
        ),
    )
    qual_live = {
        "live_current_run_observation": True,
        "live_baseline_provenance_tier": LIVE_PROVENANCE_TIER,
        "live_baseline_provenance_source": LIVE_PROVENANCE_SOURCE,
        "live_baseline_run_id": QUAL_RUN_ID,
        "live_baseline_session_id": session_id,
        "live_baseline_target_id": target_id,
        "live_baseline_observer": "sysinfo.total_free",
        "live_baseline_observed_at_utc": observed_at,
        "live_baseline_artefact_id": qual_live_record.artefact_id,
        "live_baseline_content_digest": qual_live_record.content_digest,
    }
    qual_baseline_path = qualification_run_dir / "evidence" / "03_baseline.json"
    qual_baseline = json.loads(qual_baseline_path.read_text(encoding="utf-8"))
    qual_baseline["payload"].update(qual_live)
    qual_baseline_path.write_text(
        json.dumps(qual_baseline, indent=2) + "\n", encoding="utf-8"
    )
    cold_provenance = {
        "schema": LIVE_BASELINE_ADMISSION_SCHEMA,
        "run_id": QUAL_RUN_ID,
        "target_id": target_id,
        "session_id": session_id,
        "objective_id": objective_id,
        "free_bytes": cold["total_free"],
        "markers": dict(qual_live),
        "observation_class": "simulated_offline_integration",
    }
    (
        qualification_run_dir / "evidence" / LIVE_BASELINE_ADMISSION_FILENAME
    ).write_text(json.dumps(cold_provenance, indent=2) + "\n", encoding="utf-8")
    qualification_store.retain(
        domain="reclamation_diagnostic",
        payload={
            "binding": {
                "run_id": QUAL_RUN_ID,
                "objective_id": objective_id,
                "target_id": target_id,
                "session_id": session_id,
                "verification_stage": "cleanup",
            },
            "raw": {
                "qualification": {
                    "profile_assessment": {
                        "profile_id": PROFILE_ID,
                        "verdict": "ACCEPT",
                        "initialisation": accepted,
                        "qualification": accepted,
                        "framework_resources": accepted,
                        "cold_start_comparison": cold_comparison,
                    }
                },
                "observation_class": "simulated_offline_integration",
            },
            "semantic": {"diagnostic_only": True, "acceptance_result": False},
        },
    )
    qualified_admission = build_qualified_environment_admission(
        qualification_evidence=qualification,
        cold_baseline=cold,
        cold_baseline_provenance=cold_provenance,
        profile_id=PROFILE_ID,
    )

    # Application run: add current-format live baseline, then application-ready.
    app_store = DurableRetainedArtefactStore.load(disp / "artefacts" / run_id)
    app_live_record = app_store.retain(
        domain=LIVE_BASELINE_DOMAIN,
        payload=build_live_baseline_artefact(
            run_id=run_id,
            session_id=session_id,
            target_id=target_id,
            objective_id=objective_id,
            observer="sysinfo.total_free",
            observed_at=observed_at,
            free_bytes=ready["total_free"],
            sysinfo={
                "total_free": str(ready["total_free"]),
                "chip_free": str(ready["chip_free"]),
                "fast_free": str(ready["fast_free"]),
            },
        ),
    )
    app_live = {
        "live_current_run_observation": True,
        "live_baseline_provenance_tier": LIVE_PROVENANCE_TIER,
        "live_baseline_provenance_source": LIVE_PROVENANCE_SOURCE,
        "live_baseline_run_id": run_id,
        "live_baseline_session_id": session_id,
        "live_baseline_target_id": target_id,
        "live_baseline_observer": "sysinfo.total_free",
        "live_baseline_observed_at_utc": observed_at,
        "live_baseline_artefact_id": app_live_record.artefact_id,
        "live_baseline_content_digest": app_live_record.content_digest,
    }
    app_run_dir = disp / "runs" / run_id
    app_baseline_path = app_run_dir / "evidence" / "03_baseline.json"
    app_baseline = json.loads(app_baseline_path.read_text(encoding="utf-8"))
    payload = app_baseline.get("payload") or app_baseline
    payload = dict(payload)
    payload["free_bytes"] = ready["total_free"]
    payload["fictional"] = False
    payload["notes"] = (
        "controlled offline application Stage 3 baseline "
        "(simulated; not a genuine live measurement)"
    )
    payload["observation_class"] = "simulated_offline_integration"
    payload.update(app_live)
    if "payload" in app_baseline:
        app_baseline["payload"] = payload
    else:
        app_baseline = payload
    app_baseline_path.write_text(
        json.dumps(app_baseline, indent=2) + "\n", encoding="utf-8"
    )
    live_admission = {
        "schema": LIVE_BASELINE_ADMISSION_SCHEMA,
        "run_id": run_id,
        "target_id": target_id,
        "session_id": session_id,
        "objective_id": objective_id,
        "free_bytes": ready["total_free"],
        "markers": dict(app_live),
        "observation_class": "simulated_offline_integration",
    }
    (app_run_dir / "evidence" / LIVE_BASELINE_ADMISSION_FILENAME).write_text(
        json.dumps(live_admission, indent=2) + "\n", encoding="utf-8"
    )
    record = build_application_ready_record(
        ready,
        profile_id=PROFILE_ID,
        qualification_evidence=qualification,
        cold_baseline=cold,
        observed_at=observed_at,
        run_id=QUAL_RUN_ID,
        objective_id=objective_id,
        target_id=target_id,
        operating_system=PROFILE_OPERATING_SYSTEM,
        route_id=PROFILE_ROUTE_ID,
        boot_id=session_id,
        session_id=session_id,
    )
    retained = app_store.retain(
        domain=APPLICATION_READY_BASELINE_DOMAIN,
        payload={
            "binding": {
                "run_id": run_id,
                "qualification_run_id": QUAL_RUN_ID,
                "objective_id": objective_id,
                "target_id": target_id,
                "session_id": session_id,
                "verification_stage": "baseline",
            },
            "raw": {
                "record": record,
                "qualification_evidence": qualification,
                "qualified_environment_admission": qualified_admission,
                "qualified_environment_admission_digest": qualified_admission[
                    "content_digest"
                ],
                "observation_class": "simulated_offline_integration",
            },
            "semantic": {
                "fresh_live_reading": True,
                "profile_id": PROFILE_ID,
                "application_ready_free_bytes": ready["total_free"],
            },
        },
    )
    sealed = {
        "schema": APPLICATION_READY_ADMISSION_SCHEMA,
        "application_run_id": run_id,
        "record": record,
        "artefact": {
            "artefact_id": retained.artefact_id,
            "content_digest": retained.content_digest,
        },
        "live_baseline_admission": live_admission,
        "qualified_environment_admission": qualified_admission,
        "observation_class": "simulated_offline_integration",
    }
    (app_run_dir / "evidence" / APPLICATION_READY_ADMISSION_FILENAME).write_text(
        json.dumps(sealed, indent=2) + "\n", encoding="utf-8"
    )
    profile = {
        "profile_id": PROFILE_ID,
        "verdict": "ACCEPT",
        "initialisation": {"verdict": "ACCEPT"},
        "qualification": {"verdict": "ACCEPT"},
        "framework_resources": {"verdict": "ACCEPT"},
        "cold_start_comparison": cold_comparison,
    }
    return {
        "profile": profile,
        "sealed": sealed,
        "cold_comparison": cold_comparison,
        "ready": ready,
    }


def _simulated_assess_summary(
    *,
    run_id: str,
    result,
    store,
    followup=None,
    disposition_after="CLEAN",
    qualified_packaging: dict | None = None,
    machine_id: str = OFFLINE_TARGET,
):
    """Consumer summary wrapper around runner-produced disposition (simulated)."""
    record = store.load_target(machine_id)
    disp = (
        record.disposition.value
        if hasattr(record.disposition, "value")
        else str(record.disposition)
    )
    taint_run = getattr(record, "taint_run_id", None) or getattr(
        record, "tainted_by_run_id", None
    )
    reason = getattr(record, "reason", "") or ""
    summary = {
        "schema": "atestframework.independent_consumer_workflow_summary.v1",
        "objective_id": OBJECTIVE_ID,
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
                    f"managed session verification failed for {machine_id!r}: "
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
            "session_id": OFFLINE_SESSION,
            "status": "COMPLETED_TEARDOWN_VERIFIED",
            "teardown_verified": True,
            "post_check_endpoint_free": True,
        },
        "registered_target": {
            "machine_id": machine_id,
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
                "taint_reason": getattr(result, "taint_reason", None) or reason,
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
    if qualified_packaging is not None:
        profile = qualified_packaging["profile"]
        sealed = qualified_packaging["sealed"]
        summary.update(
            qualified_environment_scope=True,
            profile_id=PROFILE_ID,
            protected_records_unchanged=True,
            protected_records_before={"held-cold-failure": "sha256"},
            protected_records_after={"held-cold-failure": "sha256"},
            held_target_preserved=True,
            cold_start_result_remains_independent=True,
            historical_cold_start_failure_overwritten=False,
            qualified_execution={
                "qualification": {
                    "profile_assessment": profile,
                    "disposition_after": "CLEAN",
                },
                "application": {"result": {"run_id": run_id}},
            },
            result_sections={
                "cold_start_comparison": profile["cold_start_comparison"],
                "initialisation_accounting": profile["initialisation"],
                "qualification": profile["qualification"],
                "application_ready_baseline": sealed,
                "application": {
                    "functional": result.functional.value,
                    "run_id": run_id,
                },
                "disposition_and_teardown": {
                    "disposition": disposition_after,
                    "teardown_verified": True,
                },
            },
        )
        if followup is None and disposition_after == "CLEAN":
            summary["genuine_execution"]["followup_check"] = {
                "mode": "qualified_scope_no_followup"
            }
    return summary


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

    def _inspect(store, run_id):
        return acceptance.inspect_run_evidence(
            Path(store.root),
            run_id,
            machine_id=OFFLINE_TARGET,
            session_id=OFFLINE_SESSION,
            objective_id=OBJECTIVE_ID,
        )

    # Sort FUNCTIONAL_PASS on the qualified-environment successor path
    result, _, _, store = _run_lifecycle(
        tmp_path / "sort", monkeypatch, "sort_lifecycle_pass.json"
    )
    assert result.functional == FunctionalVerdict.PASS
    packaging = _attach_simulated_qualified_packaging(store, run_id=result.run_id)
    facts, problems = _inspect(store, result.run_id)
    assert problems == [], problems
    assert facts.get("workload_oracle") == "file_utility"
    assert facts.get("workload_oracle_ok") is True
    assert facts.get("durable_artefact_contract") == "qualified_file_utility"
    assert facts.get("avail_oracle_ok") is False
    summary = _simulated_assess_summary(
        run_id=result.run_id,
        result=result,
        store=store,
        qualified_packaging=packaging,
    )
    assessed = acceptance.assess(summary, disposition_dir=Path(store.root))
    (out_root / "sort_functional_pass.assessment.json").write_text(
        json.dumps(assessed, indent=2) + "\n", encoding="utf-8"
    )
    (out_root / "sort_functional_pass.problems.json").write_text(
        json.dumps(
            {
                "problems": problems,
                "facts_oracle": facts.get("workload_oracle_detail"),
                "contract": facts.get("durable_artefact_contract"),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    assert assessed["verdict"] == acceptance.VERDICT_FUNCTIONAL_PASS, assessed[
        "unsatisfied"
    ]
    assert assessed["scope"] == "qualified_environment"
    assert assessed.get("evidence_problems") in (None, [])
    assert problems == []

    # Copy FUNCTIONAL_PASS
    copy_result, _, _, copy_store = _run_lifecycle(
        tmp_path / "copy", monkeypatch, "copy_lifecycle_pass.json"
    )
    assert copy_result.functional == FunctionalVerdict.PASS
    copy_packaging = _attach_simulated_qualified_packaging(
        copy_store, run_id=copy_result.run_id
    )
    copy_facts, copy_problems = _inspect(copy_store, copy_result.run_id)
    assert copy_problems == [], copy_problems
    assert copy_facts.get("durable_artefact_contract") == "qualified_file_utility"
    copy_summary = _simulated_assess_summary(
        run_id=copy_result.run_id,
        result=copy_result,
        store=copy_store,
        qualified_packaging=copy_packaging,
    )
    copy_assessed = acceptance.assess(
        copy_summary, disposition_dir=Path(copy_store.root)
    )
    (out_root / "copy_functional_pass.assessment.json").write_text(
        json.dumps(copy_assessed, indent=2) + "\n", encoding="utf-8"
    )
    assert copy_assessed["verdict"] == acceptance.VERDICT_FUNCTIONAL_PASS
    assert copy_assessed["scope"] == "qualified_environment"
    assert copy_problems == []

    # Incorrect destination → REJECTED
    bad_result, _, _, bad_store = _run_lifecycle(
        tmp_path / "wrong", monkeypatch, "sort_lifecycle_wrong_expected.json"
    )
    assert bad_result.functional == FunctionalVerdict.FAIL
    bad_facts, bad_problems = _inspect(bad_store, bad_result.run_id)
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
    exec_path = next(
        p
        for p in forged_root.rglob("05_execute.json")
        if result.run_id in str(p)
    )
    doc = json.loads(exec_path.read_text(encoding="utf-8"))
    body = doc.get("payload") or doc
    dest = dict(body.get("destination_file") or {})
    dest["content_digest"] = "0" * 64
    dest["artefact_id"] = "art-filesystem-missing"
    body["destination_file"] = dest
    exec_path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    forged_facts, forged_problems = _inspect(store, result.run_id)
    assert forged_problems
    (out_root / "forged_digest.problems.json").write_text(
        json.dumps(forged_problems, indent=2) + "\n", encoding="utf-8"
    )

    # Authentic reclamation-only TAINTED → DEFECT_DETECTION_DEMONSTRATED
    reclaim_result, _, _, reclaim_store = _run_lifecycle(
        tmp_path / "reclaim", monkeypatch, "sort_lifecycle_pass.json", reclaim_delta=200
    )
    assert reclaim_result.tainted
    reclaim_record = reclaim_store.load_target(OFFLINE_TARGET)
    assert reclaim_record.disposition == TargetDisposition.TAINTED
    reclaim_packaging = _attach_simulated_qualified_packaging(
        reclaim_store, run_id=reclaim_result.run_id
    )
    reclaim_facts, reclaim_problems = _inspect(reclaim_store, reclaim_result.run_id)
    assert reclaim_problems == [], reclaim_problems
    assert reclaim_facts.get("durable_artefact_contract") == "qualified_file_utility"
    taint_reason = reclaim_record.reason or ""
    disposition_reason = (
        f"target {OFFLINE_TARGET} blocked by authoritative disposition "
        f"TAINTED: {taint_reason}"
    )
    prelaunch_reason = f"pre-launch admission refused for {OFFLINE_TARGET!r}: {disposition_reason}"
    reclaim_summary = _simulated_assess_summary(
        run_id=reclaim_result.run_id,
        result=reclaim_result,
        store=reclaim_store,
        disposition_after="TAINTED",
        qualified_packaging=reclaim_packaging,
        followup={
            "mode": "post_taint_prerequisite_blocked_check",
            "exit_code": 1,
            "result": {
                "infrastructure": "PREREQUISITE_BLOCKED",
                "functional": "NOT_EXECUTED",
                "messages": [disposition_reason, prelaunch_reason],
            },
            "disposition_after": "TAINTED",
            "disposition_admissible": False,
            "disposition_reason": disposition_reason,
            "bound_run_id": reclaim_result.run_id,
            "bound_taint_run_id": reclaim_record.taint_run_id,
            "bound_target_id": OFFLINE_TARGET,
            "prelaunch": {
                "exit_code": 1,
                "payload": {
                    "status": "refused",
                    "target": OFFLINE_TARGET,
                    "reason": prelaunch_reason,
                },
                "refused": True,
            },
        },
    )
    reclaim_assessed = acceptance.assess(
        reclaim_summary, disposition_dir=Path(reclaim_store.root)
    )
    (out_root / "reclaim_taint.assessment.json").write_text(
        json.dumps(reclaim_assessed, indent=2) + "\n", encoding="utf-8"
    )
    assert (
        reclaim_assessed["verdict"] == acceptance.VERDICT_DEFECT_DETECTION
    ), reclaim_assessed["unsatisfied"]
    assert reclaim_assessed["scope"] == "qualified_environment"
    assert reclaim_problems == []


def test_file_utility_destination_requires_exact_identity_binding(monkeypatch, tmp_path):
    """Missing or foreign destination identity fields fail closed under file-utility."""
    acceptance = _acceptance_module()
    result, _, _, store = _run_lifecycle(
        tmp_path / "bind", monkeypatch, "sort_lifecycle_pass.json"
    )
    exec_path = next(Path(store.root).rglob("05_execute.json"))
    doc = json.loads(exec_path.read_text(encoding="utf-8"))
    body = doc.get("payload") or doc
    original = dict(body.get("destination_file") or {})

    missing = dict(original)
    missing.pop("content_digest_record", None)
    body["destination_file"] = missing
    exec_path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    _, problems = acceptance.inspect_run_evidence(
        Path(store.root),
        result.run_id,
        machine_id=OFFLINE_TARGET,
        session_id=OFFLINE_SESSION,
        objective_id=OBJECTIVE_ID,
    )
    assert any("content_digest_record missing" in p for p in problems), problems

    foreign = dict(original)
    foreign["run_id"] = "foreign-run"
    body["destination_file"] = foreign
    exec_path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    _, foreign_problems = acceptance.inspect_run_evidence(
        Path(store.root),
        result.run_id,
        machine_id=OFFLINE_TARGET,
        session_id=OFFLINE_SESSION,
        objective_id=OBJECTIVE_ID,
    )
    assert any("run_id" in p and "foreign" not in p.lower() for p in foreign_problems) or any(
        "run_id" in p for p in foreign_problems
    ), foreign_problems

    no_fallback = dict(original)
    no_fallback["content_digest_record"] = ""
    body["destination_file"] = no_fallback
    exec_path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    _, empty_problems = acceptance.inspect_run_evidence(
        Path(store.root),
        result.run_id,
        machine_id=OFFLINE_TARGET,
        session_id=OFFLINE_SESSION,
        objective_id=OBJECTIVE_ID,
    )
    assert any("content_digest_record missing" in p for p in empty_problems), empty_problems


def test_qualified_followup_uses_real_host_side_prelaunch_refusal(tmp_path, monkeypatch):
    """TAINTED follow-up must exercise actual verify-prelaunch against offline records."""
    import importlib
    import os
    import sys

    from atestframework.admit import host_authority
    from atestframework.admit.disposable_registry import (
        ACTIVE_OBJECTIVE_ENV,
        TARGET_REGISTRY_ENV,
        DisposableTargetRegistry,
        ObjectiveAuthorisationGrant,
    )
    from atestframework.amiga_dos_oracle import (
        AVAIL_COMMAND_ABSOLUTE,
        COPY_COMMAND_ABSOLUTE,
        ORACLE_COMMAND_ABSOLUTE,
        SORT_COMMAND_ABSOLUTE,
    )
    from tests.unit.test_independent_disposable_admission import (
        DEFAULT_CAPS,
        _FixtureHarness,
        _free_port,
    )

    # Mirror the host-authority isolation used by disposable-admission unit tests.
    anchor = tmp_path / "host-authority" / host_authority.AUTHORITY_FILENAME
    monkeypatch.setattr(host_authority, "authority_file_path", lambda: anchor)
    monkeypatch.setattr(host_authority, "_interpreter_package_family", lambda: None)
    monkeypatch.setattr(
        host_authority, "_package_private_root", lambda: tmp_path / "isolated-packages"
    )
    monkeypatch.setattr(host_authority, "_running_under_wsl", lambda: False)
    monkeypatch.delenv(TARGET_REGISTRY_ENV, raising=False)
    monkeypatch.delenv(ACTIVE_OBJECTIVE_ENV, raising=False)

    cons = Path(__file__).resolve().parents[2] / "examples" / "amigaos31-independent-consumer"
    sys.path.insert(0, str(cons))
    qal = importlib.import_module("qualified_application_lifecycle")

    clean = qal._qualified_followup_check(
        registry=type("R", (), {"root": Path(".")})(),
        registration=type("T", (), {"machine_id": "t"})(),
        objective_id=OBJECTIVE_ID,
        application={"disposition_after": "CLEAN", "result": {"run_id": "r1"}},
        env={},
    )
    assert clean == {"mode": "qualified_scope_no_followup"}

    harness = _FixtureHarness(tmp_path)
    monkeypatch.setenv(TARGET_REGISTRY_ENV, str(harness.registry_dir))
    port = _free_port()
    run_id = "run-taint-offline-prelaunch"
    taint_reason = (
        "application lifecycle evidence failed: free memory not restored to baseline "
        "(baseline=5000000, final=4999800)"
    )
    multi_caps = tuple(
        dict.fromkeys(
            DEFAULT_CAPS
            + (
                "diag.environment_qualification",
                "lifecycle.application",
                "obs.amiga_dos_command",
                "sim.baseline",
                "sim.cleanup",
                "sim.filesystem",
            )
        )
    )
    grants = (
        ObjectiveAuthorisationGrant(
            objective_id="MULTI_APPLICATION_LIFECYCLE_VALIDATION_R2",
            authorised_under="ADR-0012",
            permitted_capabilities=multi_caps,
            allowed_commands=(
                ORACLE_COMMAND_ABSOLUTE,
                AVAIL_COMMAND_ABSOLUTE,
                SORT_COMMAND_ABSOLUTE,
                COPY_COMMAND_ABSOLUTE,
                "C:Avail >NIL:",
                "C:Resident",
                "NewShell",
                "NewCLI",
                "NewShell FROM NIL:",
            ),
            permitted_execute_ops=(
                "qualify_execution_environment",
                "observe_application_lifecycle",
            ),
            permitted_prepare_ops=("mkdir", "write"),
            permitted_cleanup_ops=("rmdir",),
            max_reclaim_tolerance_bytes=64,
        ),
    )
    reg, _ = harness.build_registration(
        "amigaos31-a4000-r2-preflight",
        port=port,
        grants=grants,
        caps=multi_caps,
    )
    harness.registry.register(reg)
    store = DispositionStore(Path(reg.authoritative_disposition_dir))
    store.mark_tainted(reg.machine_id, reason=taint_reason, run_id=run_id)
    registry = DisposableTargetRegistry(harness.registry_dir)
    registration = registry.load(reg.machine_id)
    env = dict(os.environ)
    env[TARGET_REGISTRY_ENV] = str(harness.registry_dir)

    followup = qal._qualified_followup_check(
        registry=registry,
        registration=registration,
        objective_id="MULTI_APPLICATION_LIFECYCLE_VALIDATION_R2",
        application={
            "disposition_after": "TAINTED",
            "result": {"run_id": run_id},
            "disposition_record_after": {
                "disposition": "TAINTED",
                "taint_run_id": run_id,
                "reason": taint_reason,
            },
        },
        env=env,
    )
    assert followup["mode"] == "post_taint_prerequisite_blocked_check"
    assert followup["exit_code"] not in (None, 0)
    assert followup["disposition_after"] == "TAINTED"
    assert followup["disposition_admissible"] is False
    assert followup["bound_target_id"] == reg.machine_id
    assert followup["bound_run_id"] == run_id
    assert followup["bound_taint_run_id"] == run_id
    assert followup["result"]["infrastructure"] == "PREREQUISITE_BLOCKED"
    assert followup["prelaunch"]["payload"]["status"] == "refused"
    assert followup["prelaunch"]["refused"] is True
    msgs = " ".join(followup["result"]["messages"])
    assert "authoritative disposition TAINTED" in msgs
    assert taint_reason in msgs
    assert reg.machine_id in msgs
    # Hold must remain unchanged by the host-side check.
    after = store.load_target(reg.machine_id)
    assert after.disposition == TargetDisposition.TAINTED
    assert after.taint_run_id == run_id


def test_qualified_defect_detection_rejects_non_refusal_prelaunch_responses(
    monkeypatch, tmp_path
):
    """Successful, malformed or unrelated admission responses cannot satisfy DEFECT."""
    acceptance = _acceptance_module()
    reclaim_result, _, _, reclaim_store = _run_lifecycle(
        tmp_path / "reclaim-neg",
        monkeypatch,
        "sort_lifecycle_pass.json",
        reclaim_delta=200,
    )
    packaging = _attach_simulated_qualified_packaging(
        reclaim_store, run_id=reclaim_result.run_id
    )
    record = reclaim_store.load_target(OFFLINE_TARGET)
    taint_reason = record.reason or ""
    disposition_reason = (
        f"target {OFFLINE_TARGET} blocked by authoritative disposition "
        f"TAINTED: {taint_reason}"
    )

    def assess_with(followup_mutator):
        followup = {
            "mode": "post_taint_prerequisite_blocked_check",
            "exit_code": 1,
            "result": {
                "infrastructure": "PREREQUISITE_BLOCKED",
                "functional": "NOT_EXECUTED",
                "messages": [disposition_reason],
            },
            "disposition_after": "TAINTED",
            "disposition_admissible": False,
            "disposition_reason": disposition_reason,
            "bound_run_id": reclaim_result.run_id,
            "bound_taint_run_id": record.taint_run_id,
            "bound_target_id": OFFLINE_TARGET,
            "prelaunch": {
                "exit_code": 1,
                "payload": {
                    "status": "refused",
                    "target": OFFLINE_TARGET,
                    "reason": (
                        f"pre-launch admission refused for {OFFLINE_TARGET!r}: "
                        f"{disposition_reason}"
                    ),
                },
            },
        }
        followup_mutator(followup)
        summary = _simulated_assess_summary(
            run_id=reclaim_result.run_id,
            result=reclaim_result,
            store=reclaim_store,
            disposition_after="TAINTED",
            qualified_packaging=packaging,
            followup=followup,
        )
        return acceptance.assess(summary, disposition_dir=Path(reclaim_store.root))

    good = assess_with(lambda f: None)
    assert good["verdict"] == acceptance.VERDICT_DEFECT_DETECTION, good["unsatisfied"]

    def set_success(f):
        f["exit_code"] = 0
        f["prelaunch"]["exit_code"] = 0
        f["prelaunch"]["payload"] = {
            "status": "admissible",
            "machine_id": OFFLINE_TARGET,
        }
        f["result"]["infrastructure"] = "ADMISSION_CHECK_INCOMPLETE"

    bad_success = assess_with(set_success)
    assert bad_success["verdict"] == acceptance.VERDICT_REJECTED
    assert "post_taint_followup_refused_before_contact" in bad_success["unsatisfied"]

    def set_malformed(f):
        f["prelaunch"]["payload"] = {"status": "refused"}  # missing reason/target

    bad_malformed = assess_with(set_malformed)
    assert bad_malformed["verdict"] == acceptance.VERDICT_REJECTED
    assert "post_taint_followup_refused_before_contact" in bad_malformed["unsatisfied"]

    def set_unrelated(f):
        f["prelaunch"]["payload"] = {
            "status": "refused",
            "target": OFFLINE_TARGET,
            "reason": "pre-launch admission refused: endpoint already occupied",
        }
        f["result"]["messages"] = [disposition_reason, "endpoint already occupied"]

    bad_unrelated = assess_with(set_unrelated)
    assert bad_unrelated["verdict"] == acceptance.VERDICT_REJECTED
    assert "post_taint_followup_refused_before_contact" in bad_unrelated["unsatisfied"]

    def set_foreign_run(f):
        f["bound_run_id"] = "other-run"
        f["bound_taint_run_id"] = "other-run"

    bad_bind = assess_with(set_foreign_run)
    assert bad_bind["verdict"] == acceptance.VERDICT_REJECTED
    assert "post_taint_followup_refused_before_contact" in bad_bind["unsatisfied"]


def test_registered_bind_requires_exact_machine_identity(monkeypatch, tmp_path):
    """Registered adapters refuse logical workload ids; no consumer-* remapping."""
    from atestframework.admit.disposable_registry import TargetAdmissionError

    ram = rd.FakeRam(missing_raises=True)
    adapter = _file_adapter(monkeypatch, tmp_path, ram)
    machine = "amigaos31-a4000-r2-sort"
    adapter.expected_machine_id = machine
    adapter.registration = SimpleNamespace(machine_id=machine)
    with pytest.raises(TargetAdmissionError, match="does not match"):
        adapter.bind_lifecycle_run_context(
            run_id="run-1",
            objective_id=OBJECTIVE_ID,
            target_id="consumer-amigaos31-qualified-avail-workload",
            session_id=OFFLINE_SESSION,
            max_reclaim_tolerance_bytes=64,
        )
    adapter.bind_lifecycle_run_context(
        run_id="run-1",
        objective_id=OBJECTIVE_ID,
        target_id=machine,
        session_id=OFFLINE_SESSION,
        max_reclaim_tolerance_bytes=64,
    )
    assert adapter.lifecycle_target_id == machine


def test_original_logical_seal_rejected_against_registered_ownership(
    monkeypatch, tmp_path
):
    """Sealing lifecycle auth with the logical workload id fails admission."""
    from atestframework.lifecycle.application_lifecycle import (
        seal_lifecycle_objective_authorisation,
    )

    logical = "consumer-amigaos31-qualified-avail-workload"
    machine = "offline-sim-registered-machine"
    store = DispositionStore(tmp_path / "disp")
    ram = rd.FakeRam(missing_raises=True)
    adapter = _file_adapter(
        monkeypatch,
        tmp_path,
        ram,
        artefact_root=Path(store.root) / "artefacts",
    )
    adapter.registration = SimpleNamespace(machine_id=machine)
    adapter.expected_machine_id = machine
    defn, _ = _load_spec("sort_lifecycle_pass.json")
    bad_auth = seal_lifecycle_objective_authorisation(
        objective_id=OBJECTIVE_ID,
        target_id=logical,
        session_id=OFFLINE_SESSION,
        test_id=defn.id,
        permitted_prepare=[
            {"op": op.op, "args": dict(op.args)} for op in defn.prepare
        ],
        permitted_execute=[
            {"op": op.op, "args": dict(op.args)} for op in defn.execute
        ],
        permitted_cleanup=[
            {"op": op.op, "args": dict(op.args)} for op in defn.cleanup
        ],
        max_reclaim_tolerance_bytes=64,
        fictional=True,
    )
    runner = LifecycleRunner(
        store, adapter, target_id=logical, machine_id=machine
    )
    result = runner.run(defn, lifecycle_authorisation=bad_auth)
    assert result.infrastructure in (
        InfrastructureOutcome.SETUP_FAILED,
        InfrastructureOutcome.PREREQUISITE_BLOCKED,
    )
    assert any("ownership_id" in m for m in result.messages), result.messages


def test_qualified_consumer_distinct_identity_acceptance_gate(monkeypatch, tmp_path):
    """Qualified consumer shape: distinct logical workload vs registered machine.

    Exercises LifecycleRunner, disposable adapter, retained artefacts, framework
    lifecycle validation and independent acceptance together. Identities must
    remain distinct — never collapsed to satisfy the gate.
    """
    acceptance = _acceptance_module()
    logical = "consumer-amigaos31-qualified-avail-workload"
    machine = "offline-sim-registered-machine"
    registration = SimpleNamespace(machine_id=machine)
    out_root = (
        Path(__file__).resolve().parents[2]
        / "docs"
        / "discovery"
        / "fixtures"
        / "multi-application-lifecycle-validation"
        / "offline-integration"
        / "distinct-identity-gate"
    )
    out_root.mkdir(parents=True, exist_ok=True)

    def _inspect(store, run_id, *, machine_id=machine):
        return acceptance.inspect_run_evidence(
            Path(store.root),
            run_id,
            machine_id=machine_id,
            session_id=OFFLINE_SESSION,
            objective_id=OBJECTIVE_ID,
        )

    # Sort FUNCTIONAL_PASS with distinct identities
    sort_result, sort_adapter, _, sort_store = _run_lifecycle(
        tmp_path / "sort",
        monkeypatch,
        "sort_lifecycle_pass.json",
        target_id=logical,
        machine_id=machine,
        registration=registration,
    )
    assert sort_result.functional == FunctionalVerdict.PASS, sort_result.messages
    assert sort_result.target_id == logical
    assert sort_adapter.lifecycle_target_id == machine
    assert sort_store.load_target(machine).disposition == TargetDisposition.CLEAN
    packaging = _attach_simulated_qualified_packaging(
        sort_store, run_id=sort_result.run_id, machine_id=machine
    )
    facts, problems = _inspect(sort_store, sort_result.run_id)
    assert problems == [], problems
    assert facts.get("workload_oracle_ok") is True
    sort_summary = _simulated_assess_summary(
        run_id=sort_result.run_id,
        result=sort_result,
        store=sort_store,
        qualified_packaging=packaging,
        machine_id=machine,
    )
    sort_summary["genuine_execution"]["target"] = {
        "machine_id": machine,
        "session_id": OFFLINE_SESSION,
        "logical_target_id": logical,
    }
    sort_assessed = acceptance.assess(
        sort_summary, disposition_dir=Path(sort_store.root)
    )
    (out_root / "sort_functional_pass.assessment.json").write_text(
        json.dumps(sort_assessed, indent=2) + "\n", encoding="utf-8"
    )
    assert sort_assessed["verdict"] == acceptance.VERDICT_FUNCTIONAL_PASS, sort_assessed[
        "unsatisfied"
    ]

    # Copy FUNCTIONAL_PASS with the same distinct-identity contract
    copy_result, copy_adapter, _, copy_store = _run_lifecycle(
        tmp_path / "copy",
        monkeypatch,
        "copy_lifecycle_pass.json",
        target_id=logical,
        machine_id=machine,
        registration=registration,
    )
    assert copy_result.functional == FunctionalVerdict.PASS, copy_result.messages
    assert copy_adapter.lifecycle_target_id == machine
    copy_packaging = _attach_simulated_qualified_packaging(
        copy_store, run_id=copy_result.run_id, machine_id=machine
    )
    copy_facts, copy_problems = _inspect(copy_store, copy_result.run_id)
    assert copy_problems == [], copy_problems
    copy_summary = _simulated_assess_summary(
        run_id=copy_result.run_id,
        result=copy_result,
        store=copy_store,
        qualified_packaging=copy_packaging,
        machine_id=machine,
    )
    copy_summary["genuine_execution"]["target"] = {
        "machine_id": machine,
        "session_id": OFFLINE_SESSION,
        "logical_target_id": logical,
    }
    copy_assessed = acceptance.assess(
        copy_summary, disposition_dir=Path(copy_store.root)
    )
    (out_root / "copy_functional_pass.assessment.json").write_text(
        json.dumps(copy_assessed, indent=2) + "\n", encoding="utf-8"
    )
    assert copy_assessed["verdict"] == acceptance.VERDICT_FUNCTIONAL_PASS

    # Reclamation-only DEFECT_DETECTION_DEMONSTRATED
    reclaim_result, _, _, reclaim_store = _run_lifecycle(
        tmp_path / "reclaim",
        monkeypatch,
        "sort_lifecycle_pass.json",
        reclaim_delta=200,
        target_id=logical,
        machine_id=machine,
        registration=registration,
    )
    assert reclaim_result.tainted
    reclaim_record = reclaim_store.load_target(machine)
    assert reclaim_record.disposition == TargetDisposition.TAINTED
    reclaim_packaging = _attach_simulated_qualified_packaging(
        reclaim_store, run_id=reclaim_result.run_id, machine_id=machine
    )
    reclaim_facts, reclaim_problems = _inspect(reclaim_store, reclaim_result.run_id)
    assert reclaim_problems == [], reclaim_problems
    taint_reason = reclaim_record.reason or ""
    disposition_reason = (
        f"target {machine} blocked by authoritative disposition "
        f"TAINTED: {taint_reason}"
    )
    prelaunch_reason = (
        f"pre-launch admission refused for {machine!r}: {disposition_reason}"
    )
    reclaim_summary = _simulated_assess_summary(
        run_id=reclaim_result.run_id,
        result=reclaim_result,
        store=reclaim_store,
        disposition_after="TAINTED",
        qualified_packaging=reclaim_packaging,
        machine_id=machine,
        followup={
            "mode": "post_taint_prerequisite_blocked_check",
            "exit_code": 1,
            "result": {
                "infrastructure": "PREREQUISITE_BLOCKED",
                "functional": "NOT_EXECUTED",
                "messages": [disposition_reason, prelaunch_reason],
            },
            "disposition_after": "TAINTED",
            "disposition_admissible": False,
            "disposition_reason": disposition_reason,
            "bound_run_id": reclaim_result.run_id,
            "bound_taint_run_id": reclaim_record.taint_run_id,
            "bound_target_id": machine,
            "prelaunch": {
                "exit_code": 1,
                "payload": {
                    "status": "refused",
                    "target": machine,
                    "reason": prelaunch_reason,
                },
                "refused": True,
            },
        },
    )
    reclaim_summary["genuine_execution"]["target"] = {
        "machine_id": machine,
        "session_id": OFFLINE_SESSION,
        "logical_target_id": logical,
    }
    reclaim_assessed = acceptance.assess(
        reclaim_summary, disposition_dir=Path(reclaim_store.root)
    )
    (out_root / "reclaim_taint.assessment.json").write_text(
        json.dumps(reclaim_assessed, indent=2) + "\n", encoding="utf-8"
    )
    assert (
        reclaim_assessed["verdict"] == acceptance.VERDICT_DEFECT_DETECTION
    ), reclaim_assessed["unsatisfied"]

    # Foreign registered machine identity → REJECTED
    foreign_machine = "foreign-registered-machine"
    foreign_facts, foreign_problems = _inspect(
        sort_store, sort_result.run_id, machine_id=foreign_machine
    )
    assert foreign_problems, "foreign machine must produce evidence problems"
    foreign_summary = json.loads(json.dumps(sort_summary))
    foreign_summary["registered_target"] = {
        **dict(foreign_summary.get("registered_target") or {}),
        "machine_id": foreign_machine,
    }
    foreign_summary["genuine_execution"]["target"] = {
        "machine_id": foreign_machine,
        "session_id": OFFLINE_SESSION,
        "logical_target_id": logical,
    }
    foreign_assessed = acceptance.assess(
        foreign_summary, disposition_dir=Path(sort_store.root)
    )
    (out_root / "foreign_machine.assessment.json").write_text(
        json.dumps(
            {
                "assessment": foreign_assessed,
                "problems": foreign_problems,
                "facts_oracle": foreign_facts.get("workload_oracle_detail"),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    assert foreign_assessed["verdict"] == acceptance.VERDICT_REJECTED
    assert logical != machine, "gate must keep logical and machine identities distinct"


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
