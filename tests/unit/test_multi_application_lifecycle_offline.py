"""Offline gates for MULTI_APPLICATION_LIFECYCLE_VALIDATION (Sort/Copy)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from atestframework.adapt.simulated import (
    LIFECYCLE_SCENARIO_CLEANUP_FAIL,
    LIFECYCLE_SCENARIO_EXCESSIVE_TOLERANCE,
    SimulatedAdapter,
)
from atestframework.amiga_dos_oracle import (
    ADMITTED_DISPOSABLE_LIFECYCLE_COMMANDS,
    COPY_COMMAND_ABSOLUTE,
    COPY_DEST_PATH,
    COPY_FIXTURE_BYTES,
    DISPOSABLE_LIFECYCLE_SESSION_PATH,
    SORT_COMMAND_ABSOLUTE,
    SORT_EXPECTED_BYTES,
    SORT_FIXTURE_BYTES,
    SORT_SORTED_PATH,
    evaluate_file_utility_capture,
    require_admitted_disposable_lifecycle_command,
)
from atestframework.disposition.store import DispositionStore
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_and_validate
from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
    InfrastructureOutcome,
)
from atestframework.validate.validate import ValidationError, validate_test_definition

SPECS = (
    Path(__file__).resolve().parents[2]
    / "examples"
    / "amigaos31-independent-consumer"
    / "specs"
)


def _load_spec(name: str):
    raw = json.loads((SPECS / name).read_text(encoding="utf-8"))
    return load_and_validate(raw), raw


def test_sort_and_copy_commands_are_admitted_exactly():
    assert SORT_COMMAND_ABSOLUTE in ADMITTED_DISPOSABLE_LIFECYCLE_COMMANDS
    assert COPY_COMMAND_ABSOLUTE in ADMITTED_DISPOSABLE_LIFECYCLE_COMMANDS
    require_admitted_disposable_lifecycle_command(SORT_COMMAND_ABSOLUTE)
    require_admitted_disposable_lifecycle_command(COPY_COMMAND_ABSOLUTE)
    with pytest.raises(ValueError, match="not in admitted"):
        require_admitted_disposable_lifecycle_command("C:Sort")
    with pytest.raises(ValueError, match="not in admitted"):
        require_admitted_disposable_lifecycle_command(
            "C:Copy FROM RAM:tmp/a TO RAM:tmp/b"
        )


def test_file_utility_route_requires_rc_zero():
    ok, detail = evaluate_file_utility_capture(b"", 0)
    assert ok and "rc==0" in detail
    bad, reason = evaluate_file_utility_capture(b"", 10)
    assert not bad and "rc" in reason


def test_specs_validate_and_pin_session_paths():
    for name in (
        "sort_lifecycle_pass.json",
        "copy_lifecycle_pass.json",
        "sort_lifecycle_wrong_expected.json",
    ):
        defn, raw = _load_spec(name)
        validate_test_definition(defn, raw=raw)
        assert defn.prepare[0].args["path"] == DISPOSABLE_LIFECYCLE_SESSION_PATH
        assert all(
            str(op.args["path"]).startswith(DISPOSABLE_LIFECYCLE_SESSION_PATH)
            for op in defn.prepare
            if op.op == "write"
        )


def test_write_requires_exactly_one_of_data_or_data_hex():
    defn, raw = _load_spec("sort_lifecycle_pass.json")
    raw = json.loads(json.dumps(raw))
    raw["prepare"][1]["data"] = "also"
    with pytest.raises(ValidationError, match="exactly one of data or data_hex"):
        validate_test_definition(load_and_validate(raw), raw=raw)


def test_simulated_sort_lifecycle_pass(tmp_path: Path):
    defn, _ = _load_spec("sort_lifecycle_pass.json")
    adapter = SimulatedAdapter(environment="workbench")
    runner = LifecycleRunner(
        DispositionStore(tmp_path / "sort-pass"),
        adapter,
        target_id="sim-sort",
        machine_id="sim-sort",
    )
    result = runner.run(defn)
    assert result.functional == FunctionalVerdict.PASS, result.messages
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    assert result.cleanup == CleanupDisposition.CLEAN
    assert adapter.last_file_bytes.get(SORT_SORTED_PATH) == SORT_EXPECTED_BYTES


def test_simulated_copy_lifecycle_pass(tmp_path: Path):
    defn, _ = _load_spec("copy_lifecycle_pass.json")
    adapter = SimulatedAdapter(environment="workbench")
    runner = LifecycleRunner(
        DispositionStore(tmp_path / "copy-pass"),
        adapter,
        target_id="sim-copy",
        machine_id="sim-copy",
    )
    result = runner.run(defn)
    assert result.functional == FunctionalVerdict.PASS, result.messages
    assert adapter.last_file_bytes.get(COPY_DEST_PATH) == COPY_FIXTURE_BYTES


def test_incorrect_sort_oracle_fails_functionally(tmp_path: Path):
    defn, _ = _load_spec("sort_lifecycle_wrong_expected.json")
    adapter = SimulatedAdapter(environment="workbench")
    runner = LifecycleRunner(
        DispositionStore(tmp_path / "sort-wrong"),
        adapter,
        target_id="sim-sort-wrong",
        machine_id="sim-sort-wrong",
    )
    result = runner.run(defn)
    assert result.functional == FunctionalVerdict.FAIL
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    details = " ".join(
        f"{s.name}:{s.detail}" for s in result.stages if getattr(s, "detail", "")
    )
    assert "file_bytes_equals" in details


def test_failed_cleanup_scenario(tmp_path: Path):
    defn, raw = _load_spec("sort_lifecycle_pass.json")
    raw = json.loads(json.dumps(raw))
    raw["execute"][0]["scenario"] = LIFECYCLE_SCENARIO_CLEANUP_FAIL
    defn = load_and_validate(raw)
    adapter = SimulatedAdapter(
        environment="workbench",
        lifecycle_scenario=LIFECYCLE_SCENARIO_CLEANUP_FAIL,
    )
    runner = LifecycleRunner(
        DispositionStore(tmp_path / "sort-cleanup"),
        adapter,
        target_id="sim-sort-cleanup",
        machine_id="sim-sort-cleanup",
    )
    result = runner.run(defn)
    assert result.functional == FunctionalVerdict.FAIL
    assert result.tainted


def test_excess_reclamation_scenario(tmp_path: Path):
    defn, raw = _load_spec("copy_lifecycle_pass.json")
    raw = json.loads(json.dumps(raw))
    raw["execute"][0]["scenario"] = LIFECYCLE_SCENARIO_EXCESSIVE_TOLERANCE
    defn = load_and_validate(raw)
    adapter = SimulatedAdapter(
        environment="workbench",
        lifecycle_scenario=LIFECYCLE_SCENARIO_EXCESSIVE_TOLERANCE,
        lifecycle_auth_max_tolerance=0,
    )
    runner = LifecycleRunner(
        DispositionStore(tmp_path / "copy-reclaim"),
        adapter,
        target_id="sim-copy-reclaim",
        machine_id="sim-copy-reclaim",
    )
    result = runner.run(defn)
    assert result.functional == FunctionalVerdict.FAIL


def test_admission_refusal_of_unlisted_command():
    defn, raw = _load_spec("sort_lifecycle_pass.json")
    raw = json.loads(json.dumps(raw))
    raw["execute"][0]["command"] = "C:List"
    with pytest.raises(ValidationError):
        # Command may validate at schema level; enforce allowlist separately.
        validated = load_and_validate(raw)
        require_admitted_disposable_lifecycle_command(
            str(validated.execute[0].args["command"])
        )
    with pytest.raises(ValueError, match="not in admitted"):
        require_admitted_disposable_lifecycle_command("C:List")


def test_fixture_oracles_match_plan_constants():
    assert SORT_FIXTURE_BYTES == b"delta\nalpha\ncharlie\nbravo\n"
    assert SORT_EXPECTED_BYTES == b"alpha\nbravo\ncharlie\ndelta\n"
    assert COPY_FIXTURE_BYTES == bytes(range(32))


def test_prepare_write_file_paths_are_not_directory_normalised():
    from atestframework.adapt.amigent.disposable_lifecycle_adapter import (
        _norm,
        _norm_file,
    )

    file_path = "RAM:atest/lifecycle-disposable/unsorted.txt"
    assert _norm(file_path).endswith("/")
    assert _norm_file(file_path) == file_path
    assert not _norm_file(file_path).endswith("/")


def test_successor_objective_r2_is_admitted_offline():
    import importlib
    import sys

    from tools.provision_amigaos31_disposable_target import (
        MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R2,
        objective_grant_scope,
    )

    caps, execute_ops, commands = objective_grant_scope(
        MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R2
    )
    assert "lifecycle.application" in caps
    assert "observe_application_lifecycle" in execute_ops
    assert SORT_COMMAND_ABSOLUTE in commands
    assert COPY_COMMAND_ABSOLUTE in commands

    cons = Path(__file__).resolve().parents[2] / "examples" / "amigaos31-independent-consumer"
    sys.path.insert(0, str(cons))
    qal = importlib.import_module("qualified_application_lifecycle")
    assert MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R2 in qal.SUPPORTED_OBJECTIVES
    assert (
        qal.DEFAULT_APPLICATION_SPEC[MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R2].name
        == "sort_lifecycle_pass.json"
    )


def test_successor_objective_r3_copy_is_admitted_offline_without_sort():
    import importlib
    import sys

    from tools.provision_amigaos31_disposable_target import (
        MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R3_COPY,
        objective_grant_scope,
    )

    caps, execute_ops, commands = objective_grant_scope(
        MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R3_COPY
    )
    assert "lifecycle.application" in caps
    assert "observe_application_lifecycle" in execute_ops
    assert COPY_COMMAND_ABSOLUTE in commands
    assert SORT_COMMAND_ABSOLUTE not in commands
    assert not any(str(c).startswith("C:Sort") for c in commands)

    cons = Path(__file__).resolve().parents[2] / "examples" / "amigaos31-independent-consumer"
    sys.path.insert(0, str(cons))
    qal = importlib.import_module("qualified_application_lifecycle")
    assert MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R3_COPY in qal.SUPPORTED_OBJECTIVES
    assert (
        qal.DEFAULT_APPLICATION_SPEC[MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R3_COPY].name
        == "copy_lifecycle_pass.json"
    )
    assert qal._allowed_commands_for_objective(
        MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R3_COPY
    ) == qal.MULTI_R3_COPY_ALLOWED_COMMANDS
    assert SORT_COMMAND_ABSOLUTE not in qal.MULTI_R3_COPY_ALLOWED_COMMANDS
    template = json.loads(
        (cons / "specs" / "multi_r3_copy_live_target_template.json").read_text(
            encoding="utf-8"
        )
    )
    assert template["objective_id"] == MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R3_COPY
    assert set(template["allowed_commands"]) == set(qal.MULTI_R3_COPY_ALLOWED_COMMANDS)
    assert template["max_reclaim_tolerance_bytes"] == 64
    parsed = qal._preflight_template(
        cons / "specs" / "multi_r3_copy_live_target_template.json"
    )
    assert parsed["objective_id"] == MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R3_COPY

    from types import SimpleNamespace

    from atestframework.admit.disposable_registry import (
        ObjectiveAuthorisationGrant,
        TargetAdmissionError,
    )
    from atestframework.admit.registered_binding import enforce_objective_grant_scope

    # Provisioner must admit prepare write for the Copy fixture under R3_COPY.
    from tools.provision_amigaos31_disposable_target import (
        MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R3_COPY as _R3,
    )

    assert _R3 == MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R3_COPY
    grant = ObjectiveAuthorisationGrant(
        objective_id=MULTI_APPLICATION_LIFECYCLE_OBJECTIVE_R3_COPY,
        authorised_under="ADR-0012",
        permitted_capabilities=caps,
        allowed_commands=commands,
        permitted_execute_ops=execute_ops,
        permitted_prepare_ops=("mkdir", "write"),
        permitted_cleanup_ops=("rmdir",),
        max_reclaim_tolerance_bytes=64,
    )
    reg = SimpleNamespace(
        machine_id="offline-r3-copy",
        objective_grants=(grant,),
        find_objective_grant=lambda _o: grant,
        permitted_adapters=("disposable_lifecycle",),
    )
    copy_defn = load_and_validate(
        json.loads(
            (cons / "specs" / "copy_lifecycle_pass.json").read_text(encoding="utf-8")
        )
    )
    sort_defn = load_and_validate(
        json.loads(
            (cons / "specs" / "sort_lifecycle_pass.json").read_text(encoding="utf-8")
        )
    )
    enforce_objective_grant_scope(
        reg, grant, copy_defn, adapter_name="disposable_lifecycle"
    )
    with pytest.raises(TargetAdmissionError, match="C:Sort"):
        enforce_objective_grant_scope(
            reg, grant, sort_defn, adapter_name="disposable_lifecycle"
        )
