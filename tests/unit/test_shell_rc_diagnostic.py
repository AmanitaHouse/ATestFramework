"""Offline preparation for native Shell $RC capture.

Controlled fixtures show how the framework admits the three cases and
classifies supplied observations. They do not establish native Shell semantics
and they are not a live diagnostic result.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from atestframework.adapt.amigent import disposable_lifecycle_adapter as dla
from atestframework.adapt.amigent.echo_shell_route_admission import ORACLE_SCRIPT
from atestframework.adapt.amigent.shell_rc_diagnostic import (
    ADMITTED_COMMANDS,
    BOUND_SCRIPTS,
    HISTORICAL_INITIALISATION_SIGNATURE_BYTES,
    OBJECTIVE_ID,
    PREPARATION_AUTHORITY,
    PROPOSED_TARGET_ID,
    SEQUENCE_ID,
    SHELL_RC_DIAGNOSTIC_CONTACT_ENABLED,
    STAGING_DIR,
    TAINTED_ECHO_TARGET_ID,
    ControlledShellRcFixture,
    ShellRcCaseObservation,
    ShellRcResourceObservation,
    account_cold_baseline,
    parse_shell_rc_capture,
    proposed_shell_rc_grant,
    require_shell_rc_grant,
    run_controlled_shell_rc_diagnostic,
    shell_rc_nonfictional_ownership,
    shell_rc_ownership_shape,
)
from atestframework.adapt.errors import AdapterError
from atestframework.admit.disposable_registry import (
    ObjectiveAuthorisationGrant,
    TargetAdmissionError,
)
from atestframework.extensions.registry import operation_capability
from atestframework.lifecycle.application_lifecycle import (
    ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
)
from atestframework.model.types import Operation
from atestframework.qualification_plans import (
    ADR0015_QUALIFICATION_PLAN,
    PLANS,
)
from atestframework.validate.validate import ValidationError, load_and_validate
from tests.unit import test_reclamation_diagnostic as rd

REPO = Path(__file__).resolve().parents[2]
SPEC = (
    REPO
    / "examples"
    / "amigaos31-independent-consumer"
    / "specs"
    / "shell_rc_diagnostic.json"
)
HISTORICAL = (
    REPO
    / "docs"
    / "discovery"
    / "fixtures"
    / "phase3-apolloos-native-coverage"
    / "physical_closeout_summary.json"
)
SHELL_OPS = (
    Operation(op="diagnose_shell_return_code", args={"sequence": SEQUENCE_ID}),
)


def _cases(
    rc: dict[str, str | None] | None = None,
    *,
    stdout: str | None = "ATEST_SHELL_RC_0\n",
    mechanism: str = "shell_rc_file",
) -> tuple[ShellRcCaseObservation, ...]:
    values = {"0": "0\n", "7": "7\n", "20": "20\n"}
    if rc:
        values.update(rc)
    return (
        ShellRcCaseObservation("0", values["0"], stdout, mechanism),
        ShellRcCaseObservation("7", values["7"], None, mechanism),
        ShellRcCaseObservation("20", values["20"], None, mechanism),
    )


def _fixture(**overrides: Any) -> ControlledShellRcFixture:
    payload: dict[str, Any] = {
        "objective_id": OBJECTIVE_ID,
        "session_id": "sess-shell-rc-1",
        "machine_id": PROPOSED_TARGET_ID,
        "cases": _cases(),
        "resources": ShellRcResourceObservation(5_000_000, 4_990_000, 5_000_000),
        "captures_absent_before": True,
        "staging_absent_after_cleanup": True,
        "teardown_verified": True,
    }
    payload.update(overrides)
    return ControlledShellRcFixture(**payload)


def _run(fixture: ControlledShellRcFixture | None = None, **grant_kw: Any) -> dict[str, Any]:
    grant = proposed_shell_rc_grant()
    if grant_kw:
        data = grant.to_dict()
        data.update(grant_kw)
        grant = ObjectiveAuthorisationGrant.from_dict(data)
    current = fixture or _fixture()
    return run_controlled_shell_rc_diagnostic(
        grant,
        current,
        machine_id=current.machine_id,
        session_id=current.session_id,
        binding_genuine=True,
    )


def test_bound_scripts_use_resident_echo_and_nested_quit():
    joined = "\n".join(BOUND_SCRIPTS.values())
    assert "C:Echo" not in joined
    assert "ATEST_ORACLE_OK" not in joined
    assert "ATEST_SHELL_RC_0" in BOUND_SCRIPTS[f"{STAGING_DIR}/case0.script"]
    assert BOUND_SCRIPTS[f"{STAGING_DIR}/quit7.script"] == "Quit 7\n"
    assert BOUND_SCRIPTS[f"{STAGING_DIR}/quit20.script"] == "Quit 20\n"
    assert BOUND_SCRIPTS[f"{STAGING_DIR}/case7.script"].startswith("FailAt 21\n")
    assert BOUND_SCRIPTS[f"{STAGING_DIR}/case20.script"].startswith("FailAt 21\n")
    assert all("FailAt" not in command for command in ADMITTED_COMMANDS)
    assert all("Quit" not in command for command in ADMITTED_COMMANDS)
    assert ADMITTED_COMMANDS == (
        f"Execute {STAGING_DIR}/case0.script",
        f"Execute {STAGING_DIR}/case7.script",
        f"Execute {STAGING_DIR}/case20.script",
    )
    assert "$RC" in BOUND_SCRIPTS[f"{STAGING_DIR}/case0.script"]
    assert "IF WARN" in ORACLE_SCRIPT
    assert "$RC" not in ORACLE_SCRIPT
    assert PLANS[ADR0015_QUALIFICATION_PLAN] == ("I:newshell", "C:newshell:5")
    assert ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES == 64
    assert SHELL_RC_DIAGNOSTIC_CONTACT_ENABLED is False
    proposed_shell_rc_grant().validate()


def test_historical_apolloos_capture_records_zero_only():
    summary = json.loads(HISTORICAL.read_text(encoding="utf-8"))
    assert summary["process_rc"] == 0
    assert summary["shell_rc"] == 0
    assert summary["suite_rc"] == 0
    assert summary["framework"]["shell_rc_captured"] is True
    source = (
        REPO / "src" / "atestframework" / "adapt" / "amigent" / "native_coverage_shell_route.py"
    ).read_text(encoding="utf-8")
    assert 'shell_rc_cmd = f"Echo >{STAGING}/shell.rc $RC"' in source
    assert "C:NewShell" in source
    assert summary["shell_rc"] == 0  # this route does not establish a non-zero code


def test_parser_preserves_seven_and_rejects_bad_captures():
    assert parse_shell_rc_capture("7\n", expected=7)["value"] == 7
    unexpected = parse_shell_rc_capture("10\n", expected=7)
    assert unexpected["value"] == 10
    assert unexpected["status"] == "rejected"
    assert "cause not inferred" in unexpected["reason"]
    assert unexpected["value"] not in {0, 5, 20}
    assert parse_shell_rc_capture("20\n", expected=7)["value"] == 20
    assert parse_shell_rc_capture(None, expected=0)["reason"] == "capture file missing"
    assert parse_shell_rc_capture("", expected=0)["reason"] == "empty rc capture"
    assert parse_shell_rc_capture("$RC\n", expected=0)["reason"] == (
        "literal $RC was not expanded"
    )
    assert parse_shell_rc_capture("007\n", expected=7)["reason"] == "malformed rc capture"
    assert parse_shell_rc_capture("7\n8\n", expected=7)["reason"] == "malformed rc capture"
    assert parse_shell_rc_capture("WARN\n", expected=0)["reason"] == (
        "classified severity token is not a numeric return code"
    )
    classified = parse_shell_rc_capture("0\n", expected=0, mechanism="if_warn")
    assert classified["status"] == "rejected"
    assert classified["value"] is None


def test_controlled_fixture_is_not_a_live_result():
    result = _run()
    assert result["live_execution"] is False
    assert result["native_shell_semantics"] is False
    assert result["observation_source"] == "controlled_fixture"
    assert result["contact_enabled"] is False
    assert result["transmitted"] is False
    assert result["application_qualification"] is False
    assert result["authoritative_disposition"] == "CONTROLLED_OBSERVATION_ONLY"
    assert [case["rc"]["value"] for case in result["cases"]] == [0, 7, 20]
    assert result["cases"][1]["rc"]["value"] == 7
    assert result["owned_paths_after_cleanup"] == []
    assert result["staged_scripts"][f"{STAGING_DIR}/quit7.script"] == "Quit 7\n"
    assert result["managed_session_teardown_required"] is True


def test_reclamation_failure_keeps_the_numeric_observation():
    cold = 5_000_000
    result = _run(
        _fixture(
            resources=ShellRcResourceObservation(
                cold,
                cold - 400,
                cold - HISTORICAL_INITIALISATION_SIGNATURE_BYTES,
            )
        )
    )
    assert result["outcomes"]["numeric"] == "OBSERVED"
    assert result["outcomes"]["reclamation"] == "RECLAMATION_REJECTED"
    assert result["resources"]["delta_bytes"] == -HISTORICAL_INITIALISATION_SIGNATURE_BYTES
    assert result["resources"]["initialisation_signature_bytes_subtracted"] == 0
    assert result["authoritative_disposition"] == "NUMERIC_OBSERVED_RECLAMATION_REJECTED"
    assert "1360" in result["resources"]["reason"] or result["resources"]["delta_bytes"] == -1360


def test_tolerance_boundary_is_unchanged():
    within = account_cold_baseline(
        cold_stage3_free_bytes=1000,
        execute_free_bytes=1000,
        cleanup_free_bytes=1000 - 64,
    )
    outside = account_cold_baseline(
        cold_stage3_free_bytes=1000,
        execute_free_bytes=1000,
        cleanup_free_bytes=1000 - 65,
    )
    assert within["classification"] == "WITHIN_TOLERANCE"
    assert within["tolerance_bytes"] == 64
    assert outside["classification"] == "RECLAMATION_REJECTED"
    assert outside["delta_bytes"] == -65


def test_specific_capture_and_cleanup_rejections():
    missing = _run(_fixture(cases=_cases({"7": None})))
    assert missing["cases"][1]["rc"]["reason"] == "capture file missing"
    assert missing["authoritative_disposition"] == "NUMERIC_REJECTED"
    present = _run(_fixture(captures_absent_before=False))
    assert present["authoritative_disposition"] == "ACQUISITION_REFUSED"
    assert present["cases"][1]["rc"]["value"] is None
    teardown = _run(_fixture(teardown_verified=False))
    assert teardown["outcomes"]["numeric"] == "OBSERVED"
    assert teardown["authoritative_disposition"] == "TEARDOWN_UNVERIFIED"
    retained = _run(_fixture(staging_absent_after_cleanup=False))
    assert retained["authoritative_disposition"] == "STAGING_RETAINED"
    oracle = _run(_fixture(cases=_cases(stdout="ATEST_ORACLE_OK\n")))
    assert oracle["cases"][0]["stdout"]["value"] == "ATEST_ORACLE_OK"
    assert "cause not inferred" in oracle["cases"][0]["stdout"]["reason"]


def test_refusals_outside_the_admitted_objective():
    with pytest.raises(TargetAdmissionError, match="not permitted under objective"):
        require_shell_rc_grant(
            ObjectiveAuthorisationGrant(
                objective_id="COMMON_ECHO_DISPOSABLE_LIVE_VALIDATION",
                authorised_under="ADR-0012",
                permitted_capabilities=("lifecycle.application",),
                permitted_execute_ops=("diagnose_shell_return_code",),
                active=False,
            )
        )
    with pytest.raises(TargetAdmissionError, match="live grant is not authorised"):
        _run(**{"active": True})
    with pytest.raises(TargetAdmissionError, match="TAINTED"):
        run_controlled_shell_rc_diagnostic(
            proposed_shell_rc_grant(),
            _fixture(machine_id=TAINTED_ECHO_TARGET_ID),
            machine_id=TAINTED_ECHO_TARGET_ID,
            session_id="sess-shell-rc-1",
            binding_genuine=True,
        )
    with pytest.raises(TargetAdmissionError, match="genuine registered-target binding"):
        run_controlled_shell_rc_diagnostic(
            proposed_shell_rc_grant(),
            _fixture(),
            machine_id=PROPOSED_TARGET_ID,
            session_id="sess-shell-rc-1",
            binding_genuine=False,
        )
    with pytest.raises(TargetAdmissionError, match="managed session"):
        from atestframework.adapt.amigent.shell_rc_diagnostic import require_shell_rc_binding

        require_shell_rc_binding(
            machine_id=PROPOSED_TARGET_ID,
            session_id="sess-shell-rc-1",
            managed_session=False,
            binding_genuine=True,
        )


def test_spec_admits_only_the_locked_sequence():
    defn = load_and_validate(json.loads(SPEC.read_text(encoding="utf-8")))
    assert defn.execute[0].op == "diagnose_shell_return_code"
    assert defn.execute[0].args == {"sequence": SEQUENCE_ID}
    assert operation_capability("diagnose_shell_return_code") == "diag.shell_return_code"
    assert defn.assertions[0].kind == "always_fail"
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    spec["execute"][0]["sequence"] = "other"
    with pytest.raises(ValidationError, match="admits only"):
        load_and_validate(spec)
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    spec["execute"].append({"op": "diagnose_reclamation", "command": "C:Avail"})
    with pytest.raises(ValidationError, match="only execute"):
        load_and_validate(spec)


def test_contact_gate_stays_closed(monkeypatch):
    import atestframework.adapt.amigent.shell_rc_diagnostic as diag
    import atestframework.admit.registered_binding as rb

    defn = load_and_validate(json.loads(SPEC.read_text(encoding="utf-8")))

    class Adapter:
        shell_rc_diagnostic_contract = True
        disposable_lifecycle_observation = True
        registered_loopback_binding = "genuine"

        def physical_contact_allowed(self) -> bool:
            return True

    monkeypatch.setattr(rb, "is_genuine_binding", lambda binding: binding == "genuine")
    assert shell_rc_ownership_shape(defn, Adapter()) is True
    assert shell_rc_nonfictional_ownership(defn, Adapter()) is False
    monkeypatch.setattr(diag, "SHELL_RC_DIAGNOSTIC_CONTACT_ENABLED", True)
    assert shell_rc_nonfictional_ownership(defn, Adapter()) is True
    monkeypatch.setattr(diag, "SHELL_RC_DIAGNOSTIC_CONTACT_ENABLED", False)


def _receipt():
    return SimpleNamespace(
        objective_grant=proposed_shell_rc_grant(),
        session_id="sess-shell-rc-1",
    )


def test_adapter_refuses_contact_and_runs_only_a_controlled_fixture(monkeypatch, tmp_path):
    monkeypatch.setattr(dla, "is_genuine_binding", lambda binding: True)
    adapter = rd._adapter(monkeypatch, tmp_path, rd.FakeRam())
    adapter.expected_machine_id = PROPOSED_TARGET_ID
    adapter.registered_loopback_binding = SimpleNamespace(
        machine_id=PROPOSED_TARGET_ID,
        objective_id=OBJECTIVE_ID,
        session_id="sess-shell-rc-1",
    )
    adapter.last_session_receipt = _receipt()

    def refused_channel():
        raise AssertionError("channel contact")

    adapter._open_diag_channel = refused_channel  # type: ignore[method-assign]
    with pytest.raises(AdapterError, match="not admitted"):
        adapter.execute(SHELL_OPS, max_scratch_bytes=65536)
    adapter._bind_shell_rc_scope(SHELL_OPS)
    assert adapter.shell_rc_diagnostic_active
    assert adapter.lifecycle_max_tolerance == 64
    with pytest.raises(AdapterError, match="contact is not authorised"):
        adapter.execute(SHELL_OPS, max_scratch_bytes=65536)
    adapter.controlled_shell_rc_fixture = _fixture()
    executed = adapter.execute(SHELL_OPS, max_scratch_bytes=65536)
    assert executed["rc"] is None
    assert executed["shell_rc_diagnostic"]["live_execution"] is False
    assert executed["shell_rc_diagnostic"]["authoritative_disposition"] == (
        "CONTROLLED_OBSERVATION_ONLY"
    )
    monkeypatch.setattr(
        "atestframework.adapt.amigent.shell_rc_diagnostic.SHELL_RC_DIAGNOSTIC_CONTACT_ENABLED",
        True,
    )
    adapter.controlled_shell_rc_fixture = None
    with pytest.raises(AdapterError, match="contact is not authorised"):
        adapter.execute(SHELL_OPS, max_scratch_bytes=65536)


def test_adapter_scope_refuses_the_wrong_session(monkeypatch, tmp_path):
    monkeypatch.setattr(dla, "is_genuine_binding", lambda binding: True)
    adapter = rd._adapter(monkeypatch, tmp_path, rd.FakeRam())
    adapter.expected_machine_id = PROPOSED_TARGET_ID
    adapter.registered_loopback_binding = SimpleNamespace(
        machine_id=PROPOSED_TARGET_ID,
        session_id="other-session",
    )
    adapter.last_session_receipt = _receipt()
    with pytest.raises(TargetAdmissionError, match="managed session"):
        adapter._bind_shell_rc_scope(SHELL_OPS)
    assert adapter.shell_rc_diagnostic_active is False
    assert PREPARATION_AUTHORITY.startswith("NATIVE_SHELL_RETURN_CODE")
