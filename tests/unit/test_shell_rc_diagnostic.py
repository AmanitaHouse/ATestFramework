"""Offline checks for the native Shell $RC diagnostic binding.

Parser, grant and scope checks do not boot AmigaDOS. The runner-to-channel
path is in ``test_shell_rc_channel.py``. Neither establishes native Shell
semantics.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from atestframework.adapt.amigent.echo_shell_route_admission import ORACLE_SCRIPT
from atestframework.adapt.amigent.shell_rc_diagnostic import (
    ADMITTED_CAPABILITIES,
    ADMITTED_COMMANDS,
    BOUND_SCRIPTS,
    DIAGNOSTIC_OP,
    OBJECTIVE_ID,
    PREPARATION_AUTHORITY,
    PROPOSED_TARGET_ID,
    SEQUENCE_ID,
    SHELL_RC_DIAGNOSTIC_LIVE_CHANNEL_ENABLED,
    STAGING_DIR,
    account_cold_baseline,
    parse_shell_rc_capture,
    proposed_shell_rc_grant,
    require_shell_rc_binding,
    require_shell_rc_grant,
    shell_rc_executable_grant,
    shell_rc_nonfictional_ownership,
)
from atestframework.admit.disposable_registry import (
    ObjectiveAuthorisationGrant,
    TargetAdmissionError,
)
from atestframework.extensions.registry import operation_capability
from atestframework.lifecycle.application_lifecycle import (
    ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
)
from atestframework.qualification_plans import (
    ADR0015_QUALIFICATION_PLAN,
    PLANS,
)
from atestframework.validate.validate import ValidationError, load_and_validate
from tools.provision_amigaos31_disposable_target import (
    grant_active_for_objective,
    objective_grant_scope,
)

import pytest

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


def test_bound_scripts_use_c_execute_and_resident_echo():
    joined = "\n".join(BOUND_SCRIPTS.values())
    assert "C:Echo" not in joined
    assert "ATEST_ORACLE_OK" not in joined
    assert "ATEST_SHELL_RC_0" in BOUND_SCRIPTS[f"{STAGING_DIR}/case0.script"]
    assert BOUND_SCRIPTS[f"{STAGING_DIR}/quit7.script"] == "Quit 7\n"
    assert BOUND_SCRIPTS[f"{STAGING_DIR}/quit20.script"] == "Quit 20\n"
    assert "C:Execute " in BOUND_SCRIPTS[f"{STAGING_DIR}/case7.script"]
    assert "C:Execute " in BOUND_SCRIPTS[f"{STAGING_DIR}/case20.script"]
    assert "\nExecute " not in joined
    assert all(command.startswith("C:Execute ") for command in ADMITTED_COMMANDS)
    assert all("FailAt" not in command for command in ADMITTED_COMMANDS)
    assert all("Quit" not in command for command in ADMITTED_COMMANDS)
    assert ADMITTED_COMMANDS == (
        f"C:Execute {STAGING_DIR}/case0.script",
        f"C:Execute {STAGING_DIR}/case7.script",
        f"C:Execute {STAGING_DIR}/case20.script",
    )
    assert "$RC" in BOUND_SCRIPTS[f"{STAGING_DIR}/case0.script"]
    assert "IF WARN" in ORACLE_SCRIPT
    assert "$RC" not in ORACLE_SCRIPT
    assert PLANS[ADR0015_QUALIFICATION_PLAN] == ("I:newshell", "C:newshell:5")
    assert ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES == 64
    assert SHELL_RC_DIAGNOSTIC_LIVE_CHANNEL_ENABLED is False
    proposed_shell_rc_grant().validate()
    shell_rc_executable_grant().validate()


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
    assert summary["shell_rc"] == 0


def test_parser_preserves_seven_and_rejects_bad_captures():
    assert parse_shell_rc_capture("7\n", expected=7)["value"] == 7
    unexpected = parse_shell_rc_capture("10\n", expected=7)
    assert unexpected["value"] == 10
    assert unexpected["status"] == "rejected"
    assert "cause not inferred" in unexpected["reason"]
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


def test_cold_baseline_does_not_subtract_the_initialisation_signature():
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
    signature = account_cold_baseline(
        cold_stage3_free_bytes=5_000_000,
        execute_free_bytes=5_000_000,
        cleanup_free_bytes=5_000_000 - 1360,
    )
    assert within["classification"] == "WITHIN_TOLERANCE"
    assert within["tolerance_bytes"] == 64
    assert within["initialisation_signature_bytes_subtracted"] == 0
    assert outside["classification"] == "RECLAMATION_REJECTED"
    assert outside["delta_bytes"] == -65
    assert signature["delta_bytes"] == -1360
    assert signature["initialisation_signature_bytes_subtracted"] == 0
    assert signature["classification"] == "RECLAMATION_REJECTED"


def test_inactive_grant_is_not_executable_admission():
    with pytest.raises(TargetAdmissionError, match="not executable admission"):
        require_shell_rc_grant(proposed_shell_rc_grant())
    require_shell_rc_grant(shell_rc_executable_grant())
    assert proposed_shell_rc_grant().active is False
    assert shell_rc_executable_grant().active is True
    with pytest.raises(TargetAdmissionError, match="not permitted under objective"):
        require_shell_rc_grant(
            ObjectiveAuthorisationGrant(
                objective_id="COMMON_ECHO_DISPOSABLE_LIVE_VALIDATION",
                authorised_under="ADR-0012",
                permitted_capabilities=("lifecycle.application",),
                permitted_execute_ops=("diagnose_shell_return_code",),
                active=True,
            )
        )
    with pytest.raises(TargetAdmissionError, match="managed session"):
        require_shell_rc_binding(
            machine_id=PROPOSED_TARGET_ID,
            session_id="sess-shell-rc-1",
            managed_session=False,
            binding_genuine=True,
        )


def test_provisioner_keeps_the_live_objective_inactive_and_exact():
    capabilities, execute_ops, commands = objective_grant_scope(OBJECTIVE_ID)
    assert capabilities == ADMITTED_CAPABILITIES
    assert execute_ops == (DIAGNOSTIC_OP,)
    assert commands == ADMITTED_COMMANDS
    assert grant_active_for_objective(OBJECTIVE_ID) is False
    assert grant_active_for_objective(OBJECTIVE_ID, "other-machine") is False
    assert grant_active_for_objective(OBJECTIVE_ID, PROPOSED_TARGET_ID) is False
    from atestframework.adapt.amigent.shell_rc_diagnostic import (
        INTERACTIVE_OBJECTIVE_ID,
        INTERACTIVE_TARGET_ID,
    )

    assert grant_active_for_objective(INTERACTIVE_OBJECTIVE_ID) is False
    assert grant_active_for_objective(INTERACTIVE_OBJECTIVE_ID, "other-machine") is False
    assert grant_active_for_objective(INTERACTIVE_OBJECTIVE_ID, INTERACTIVE_TARGET_ID) is False
    from atestframework.adapt.amigent.shell_rc_diagnostic import INTERACTIVE_COMMANDS

    _interactive_caps, interactive_ops, interactive_commands = objective_grant_scope(
        INTERACTIVE_OBJECTIVE_ID
    )
    assert interactive_ops == (DIAGNOSTIC_OP,)
    assert interactive_commands == INTERACTIVE_COMMANDS
    assert interactive_commands == (
        "C:Execute RAM:atest-shell-rc/quit7.script",
        "Echo >RAM:atest-shell-rc/case7.rc $RC",
    )
    assert grant_active_for_objective("OTHER_OBJECTIVE") is True
    _caps, other_ops, other_commands = objective_grant_scope("OTHER_OBJECTIVE")
    assert DIAGNOSTIC_OP not in other_ops
    assert all(not command.startswith("C:Execute ") for command in other_commands)
    _echo_caps, echo_ops, _echo_commands = objective_grant_scope(
        "COMMON_ECHO_DISPOSABLE_LIVE_VALIDATION"
    )
    assert DIAGNOSTIC_OP not in echo_ops


def test_spec_admits_only_the_locked_sequence():
    defn = load_and_validate(json.loads(SPEC.read_text(encoding="utf-8")))
    assert defn.execute[0].op == "diagnose_shell_return_code"
    assert defn.execute[0].args == {"sequence": SEQUENCE_ID}
    assert operation_capability("diagnose_shell_return_code") == "diag.shell_return_code"
    assert defn.assertions[0].kind == "output_contains"
    assert defn.assertions[0].args["value"] == "SHELL_RC_NUMERIC_OBSERVED"
    assert all(item.kind != "always_fail" for item in defn.assertions)
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    spec["execute"][0]["sequence"] = "other"
    with pytest.raises(ValidationError, match="admits only"):
        load_and_validate(spec)
    spec = json.loads(SPEC.read_text(encoding="utf-8"))
    spec["execute"].append({"op": "diagnose_reclamation", "command": "C:Avail"})
    with pytest.raises(ValidationError, match="only execute"):
        load_and_validate(spec)


def test_workflow_executes_the_outside_session_probe_before_launch():
    import importlib.util

    script = (
        REPO
        / "examples"
        / "amigaos31-independent-consumer"
        / "diagnose_shell_return_code.py"
    )
    spec = importlib.util.spec_from_file_location("diagnose_shell_return_code", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    report = module.prepare_execution(wheel=None)
    assert report["launch_permitted"] is False
    assert report["live_channel_enabled"] is False
    assert SHELL_RC_DIAGNOSTIC_LIVE_CHANNEL_ENABLED is False
    assert "installed-package wheel was not supplied" in report["preflight_problems"]
    with pytest.raises(SystemExit) as exc_info:
        module.main([])
    assert exc_info.value.code == 2

    calls = {"probe": 0, "launch": 0}
    blocked = module.evaluate_launch_gate(
        wheel=REPO / "unused-wheel.whl",
        target=PROPOSED_TARGET_ID,
        objective=OBJECTIVE_ID,
        probe=lambda: calls.__setitem__("probe", calls["probe"] + 1) or {},
        launch=lambda: calls.__setitem__("launch", calls["launch"] + 1),
        winuae_count=0,
        verify=lambda _wheel: ({"version": "0.1.0rc4.dev0"}, []),
    )
    assert calls == {"probe": 0, "launch": 0}
    assert blocked["launched"] is False
    assert "not authorised" in blocked["blocker"]
    module.live_execution_permitted = lambda: True

    def probe() -> dict:
        calls["probe"] += 1
        return {"refused_at_session_gate_before_contact": False}

    def launch() -> None:
        calls["launch"] += 1

    refused = module.evaluate_launch_gate(
        wheel=REPO / "unused-wheel.whl",
        target=PROPOSED_TARGET_ID,
        objective=OBJECTIVE_ID,
        probe=probe,
        launch=launch,
        winuae_count=0,
        verify=lambda _wheel: ({"version": "0.1.0rc4.dev0"}, []),
    )
    assert calls["probe"] == 1
    assert calls["launch"] == 0
    assert refused["launched"] is False
    assert "session-admission" in refused["blocker"]

    def admitting_probe() -> dict:
        calls["probe"] += 1
        return {"refused_at_session_gate_before_contact": True}

    admitted = module.evaluate_launch_gate(
        wheel=REPO / "unused-wheel.whl",
        target=PROPOSED_TARGET_ID,
        objective=OBJECTIVE_ID,
        probe=admitting_probe,
        launch=launch,
        winuae_count=0,
        verify=lambda _wheel: ({"version": "0.1.0rc4.dev0"}, []),
    )
    assert calls["probe"] == 2
    assert calls["launch"] == 1
    assert admitted["launched"] is True

    occupied = module.evaluate_launch_gate(
        wheel=REPO / "unused-wheel.whl",
        target=PROPOSED_TARGET_ID,
        objective=OBJECTIVE_ID,
        probe=admitting_probe,
        launch=launch,
        winuae_count=1,
        verify=lambda _wheel: ({"version": "0.1.0rc4.dev0"}, []),
    )
    assert occupied["launched"] is False
    assert calls["launch"] == 1


def test_ownership_requires_a_genuine_binding():
    defn = load_and_validate(json.loads(SPEC.read_text(encoding="utf-8")))

    class Adapter:
        shell_rc_diagnostic_contract = True
        disposable_lifecycle_observation = True
        registered_loopback_binding = None

        def physical_contact_allowed(self) -> bool:
            return True

    assert shell_rc_nonfictional_ownership(defn, Adapter()) is False
    assert PREPARATION_AUTHORITY.startswith("NATIVE_SHELL_RETURN_CODE")
