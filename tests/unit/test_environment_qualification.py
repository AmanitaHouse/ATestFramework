"""Offline regressions for ``qualify_execution_environment``.

Covers the pre-registered plans and their grant scope, validation and the
admission gate, the requester sequences (A, B) against a fake Workbench, the
requester UI guard, the stability and localisation summary, the adapter's
scope binding and plan execution, and the Shell route's qualification modes.
"""

from __future__ import annotations

import functools
import json
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any

import pytest

import test_reclamation_diagnostic as rd
from atestframework.adapt.amigent import disposable_lifecycle_adapter as dla
from atestframework.adapt.amigent import echo_shell_route_runner as route_mod
from atestframework.adapt.amigent.echo_shell_route_admission import (
    INVOKE_EXECUTE,
    RC_PATH,
    SCRIPT_PATH,
    STAGING_DIR,
    STDOUT_PATH,
)
from atestframework.adapt.amigent.echo_shell_route_runner import (
    EchoShellRouteHalt,
    run_echo_shell_route,
)
from atestframework.adapt.amigent.environment_qualification import (
    PLANS,
    QualificationHalt,
    RequesterUI,
    evaluate_stability,
    guarded_requester_ui,
    parse_plan,
    plan_commands,
    require_admitted_plan,
    run_requester_cancel,
    run_requester_command,
    summarise_qualification,
)
from atestframework.adapt.amigent.reclamation_diagnostic import ReclamationDiagnosticRecorder
from atestframework.adapt.errors import AdapterError
from atestframework.admit.disposable_registry import ObjectiveAuthorisationGrant
from atestframework.admit.gates import _verified_environment_qualification_ownership
from atestframework.extensions.registry import operation_capability
from atestframework.model.types import Operation
from atestframework.validate.validate import ValidationError, load_and_validate


def _provisioning_tool() -> Any:
    import importlib.util

    path = rd.REPO / "tools" / "provision_amigaos31_disposable_target.py"
    spec = importlib.util.spec_from_file_location("_provision_tool", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


ENVIRONMENT_QUALIFICATION_COMMANDS = _provisioning_tool().ENVIRONMENT_QUALIFICATION_COMMANDS

QUAL_SPEC = rd.REPO / "examples" / "amigaos31-independent-consumer" / "specs" / (
    "environment_qualification.json"
)
GRANTED = ("C:Echo ATEST_ORACLE_OK", "C:Avail", *ENVIRONMENT_QUALIFICATION_COMMANDS)


# --------------------------------------------------------------------------
# Plans and grant scope
# --------------------------------------------------------------------------


def test_every_plan_parses_and_is_covered_by_the_provisioned_grant():
    for plan in PLANS:
        steps = parse_plan(plan)
        assert steps
        assert require_admitted_plan(plan, GRANTED) == steps


def test_plan_p1_types_only_the_admitted_texts():
    qualified = "Q-amigaos31-a4000-workbench-newshell"
    assert PLANS[qualified] == ("I:newshell", "C:newshell:5")
    assert [s.kind for s in parse_plan(qualified)] == ["I", "C"]
    assert [s.cycles for s in parse_plan(qualified)] == [1, 5]
    assert set(plan_commands(qualified)) == {"NewShell", "C:Avail"}
    assert set(plan_commands("P1")) == {"C:Avail >NIL:", "NewShell", "C:Avail", "C:Resident"}
    assert set(plan_commands("P2-newcli")) == {"C:Avail >NIL:", "NewCLI", "C:Avail"}
    assert "NewShell FROM NIL:" in plan_commands("P2-newshell-from-nil")
    assert set(plan_commands("P3-requester-command")) == {"C:Avail >NIL:", "NewShell", "C:Avail"}
    assert [s.kind for s in parse_plan("P3-requester-command")] == ["B", "C"]
    assert [s.kind for s in parse_plan("P3-requester-command-resident")] == ["B", "C", "R"]
    assert set(plan_commands("P3-requester-command-resident")) == {
        "C:Avail >NIL:", "NewShell", "C:Avail", "C:Resident"}


@pytest.mark.parametrize("plan", ["P9", "", "p1", None, 1])
def test_unregistered_plans_are_refused(plan):
    with pytest.raises(ValueError):
        require_admitted_plan(plan, GRANTED)


def test_plan_needing_an_ungranted_command_is_refused():
    with pytest.raises(ValueError, match="ungranted"):
        require_admitted_plan("P1", ("C:Avail", "NewShell", "C:Avail >NIL:"))


def test_grant_never_includes_exec_or_arbitrary_commands():
    assert not any("exec" in c.lower() for c in ENVIRONMENT_QUALIFICATION_COMMANDS)
    assert set(ENVIRONMENT_QUALIFICATION_COMMANDS) == {
        "C:Avail >NIL:", "C:Resident", "NewShell", "NewCLI", "NewShell FROM NIL:",
    }


@pytest.mark.parametrize(
    "objective_id",
    [
        "QUALIFIED_APPLICATION_LIFECYCLE_ACCEPTANCE",
        "QUALIFIED_APPLICATION_LIFECYCLE_VALIDATION",
        "APOLLOEXPLORER_QUALIFIED_LIFECYCLE_ACCEPTANCE",
        "APOLLOEXPLORER_RESOURCE_RECLAMATION_CORRECTION",
    ],
)
def test_qualified_objective_grants_qualification_and_application_only_to_that_scope(
    objective_id,
):
    tool = _provisioning_tool()
    capabilities, execute_ops, commands = tool.objective_grant_scope(objective_id)
    assert "diag.environment_qualification" in capabilities
    assert set(execute_ops) == {
        "qualify_execution_environment",
        "observe_application_lifecycle",
    }
    assert {"C:Avail", "NewShell"}.issubset(commands)
    _, execute_ops_with_unrelated_flag, _ = tool.objective_grant_scope(
        objective_id,
        permit_reclamation_diagnosis=True,
    )
    assert set(execute_ops_with_unrelated_flag) == {
        "qualify_execution_environment",
        "observe_application_lifecycle",
    }

    capabilities, execute_ops, commands = tool.objective_grant_scope("OTHER_OBJECTIVE")
    assert "diag.environment_qualification" not in capabilities
    assert execute_ops == ("observe_application_lifecycle",)
    assert "NewShell" not in commands


def test_apolloexplorer_objective_permits_ae_application_lifecycle_adapter():
    tool = _provisioning_tool()
    for objective_id in (
        "APOLLOEXPLORER_QUALIFIED_LIFECYCLE_ACCEPTANCE",
        "APOLLOEXPLORER_RESOURCE_RECLAMATION_CORRECTION",
    ):
        assert tool.permitted_adapters_for_objective(objective_id) == (
            "disposable_lifecycle",
            "confined_echo_shell",
            "ae_application_lifecycle",
        )
    assert tool.permitted_adapters_for_objective(
        "QUALIFIED_APPLICATION_LIFECYCLE_VALIDATION"
    ) == ("disposable_lifecycle", "confined_echo_shell")


# --------------------------------------------------------------------------
# Validation and admission gate
# --------------------------------------------------------------------------


def _spec() -> dict[str, Any]:
    return json.loads(QUAL_SPEC.read_text(encoding="utf-8"))


def test_spec_validates_and_requires_its_own_capability():
    defn = load_and_validate(_spec())
    assert defn.execute[0].op == "qualify_execution_environment"
    assert defn.execute[0].args == {"plan": "P1"}
    assert defn.prepare == ()
    assert [op.op for op in defn.cleanup] == ["rmdir"]
    assert [item.kind for item in defn.cleanup_verify] == ["path_absent"]
    assert operation_capability("qualify_execution_environment") == (
        "diag.environment_qualification"
    )
    application_spec = json.loads(
        (QUAL_SPEC.parent / "avail_lifecycle_pass.json").read_text(
            encoding="utf-8"
        )
    )
    assert application_spec["prepare"] == [
        {"op": "mkdir", "path": dla.DISPOSABLE_LIFECYCLE_SESSION_PATH}
    ]


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda s: s["execute"][0].update(plan="P9"), "not pre-registered"),
        (lambda s: s["execute"][0].pop("plan"), "plan"),
        (lambda s: s["execute"][0].update(command="C:Avail"), "unknown args"),
        (lambda s: s["execute"].append({"op": "qualify_execution_environment", "plan": "P1"}),
         "only execute operation"),
        (lambda s: s["required_capabilities"].append("lifecycle.application"), "lifecycle"),
    ],
)
def test_validation_refusals(mutate, message):
    spec = _spec()
    mutate(spec)
    with pytest.raises(ValidationError, match=message):
        load_and_validate(spec)


def test_refused_outside_execute():
    spec = _spec()
    spec["cleanup"].append({"op": "qualify_execution_environment", "plan": "P1"})
    with pytest.raises(ValidationError):
        load_and_validate(spec)


class _GateAdapter:
    environment_qualification_contract = True
    disposable_lifecycle_observation = True

    def __init__(self, binding: Any, allowed: bool = True) -> None:
        self.registered_loopback_binding = binding
        self._allowed = allowed

    def physical_contact_allowed(self) -> bool:
        return self._allowed


def test_gate_admits_only_genuine_bound_disposable_qualification(monkeypatch):
    import atestframework.admit.registered_binding as rb

    monkeypatch.setattr(rb, "is_genuine_binding", lambda b: b == "genuine")
    defn = load_and_validate(_spec())
    gate = _verified_environment_qualification_ownership
    assert gate(defn, _GateAdapter("genuine")) is True
    assert gate(defn, _GateAdapter("forged")) is False
    assert gate(defn, _GateAdapter("genuine", False)) is False
    assert gate(defn, None) is False
    plain = _GateAdapter("genuine")
    plain.environment_qualification_contract = False
    assert gate(defn, plain) is False
    forged_plan = SimpleNamespace(
        execute=(Operation(op="qualify_execution_environment", args={"plan": "P9"}),),
        prepare=(), cleanup=(), required_capabilities=(),
    )
    monkeypatch.setattr(
        "atestframework.lifecycle.application_lifecycle.lifecycle_required", lambda d: False
    )
    assert gate(forged_plan, _GateAdapter("genuine")) is False


def _scope(plan: Any, commands: tuple[str, ...] = GRANTED) -> None:
    from atestframework.admit.registered_binding import enforce_objective_grant_scope

    spec = _spec()
    defn = load_and_validate(spec)
    if plan != "P1":
        defn = SimpleNamespace(
            prepare=defn.prepare, cleanup=defn.cleanup,
            required_capabilities=defn.required_capabilities,
            execute=(Operation(op="qualify_execution_environment", args={"plan": plan}),),
        )
    registration = SimpleNamespace(permitted_adapters=("disposable_lifecycle",),
                                   machine_id="amigaos31-a4000-indep-x")
    grant = _receipt(allowed_commands=commands,
                     permitted_capabilities=tuple(spec["required_capabilities"])).objective_grant
    enforce_objective_grant_scope(registration, grant, defn, adapter_name="disposable_lifecycle")


def test_host_grant_scope_admits_a_plan_whose_commands_are_granted():
    _scope("P1")
    _scope("P2-newcli")


@pytest.mark.parametrize(
    "plan, commands, message",
    [
        ("P1", ("C:Avail", "NewShell", "C:Avail >NIL:"), "C:Resident"),
        ("P2-newcli", ("C:Avail", "C:Avail >NIL:", "NewShell"), "NewCLI"),
        ("P9", GRANTED, "not pre-registered"),
        (None, GRANTED, "not pre-registered"),
    ],
)
def test_host_grant_scope_refuses_ungranted_or_unregistered_plans(plan, commands, message):
    from atestframework.admit.disposable_registry import TargetAdmissionError

    with pytest.raises(TargetAdmissionError, match=message):
        _scope(plan, commands)


# --------------------------------------------------------------------------
# Requester sequences against a fake Workbench
# --------------------------------------------------------------------------


class FakeWorkbench:
    REQ = 7

    def __init__(self, *, output_window: bool = False, cancel_labels=("_Cancel",),
                 extra_windows: int = 0, sticky: bool = False, echo_text: bool = True) -> None:
        self.windows: list[dict[str, Any]] = [
            {"kind": "window", "id": 1, "title": "Workbench", "x": 0, "y": 0, "w": 640, "h": 200}
        ]
        self.gadgets: list[dict[str, Any]] = []
        self.text = "NewShell"
        self.output_window = output_window
        self.cancel_labels = cancel_labels
        self.extra_windows = extra_windows
        self.sticky = sticky
        self.echo_text = echo_text
        self.calls: list[tuple] = []
        self.t = 0.0

    def ui_tree(self) -> list[dict[str, Any]]:
        return [*self.windows, *self.gadgets]

    def menu_select(self, path: str) -> None:
        self.calls.append(("menu", path))
        self.windows.append({"kind": "window", "id": self.REQ, "title": "Execute a File",
                             "x": 100, "y": 50, "w": 300, "h": 60})
        for i in range(self.extra_windows):
            self.windows.append({"kind": "window", "id": 20 + i, "title": "x",
                                 "x": 0, "y": 0, "w": 10, "h": 10})
        self.gadgets = [
            {"kind": "gadget", "window": self.REQ, "id": 100 + i, "label": label,
             "x": 300, "y": 90 + 12 * i, "w": 60, "h": 10}
            for i, label in enumerate(self.cancel_labels)
        ] + [{"kind": "gadget", "window": self.REQ, "id": 99, "label": "_Ok",
              "x": 110, "y": 90, "w": 60, "h": 10}]

    def _close(self, wid: Any) -> None:
        self.windows = [w for w in self.windows if w["id"] != wid]
        self.gadgets = [g for g in self.gadgets if g["window"] != wid]

    def click(self, x: int, y: int, button: str, double: bool) -> None:
        self.calls.append(("click", x, y, button))
        for g in list(self.gadgets):
            if g["x"] <= x < g["x"] + g["w"] and g["y"] <= y < g["y"] + g["h"]:
                if g["label"].replace("_", "").lower() == "cancel" and not self.sticky:
                    self._close(g["window"])
                return
        for w in list(self.windows):
            if w["id"] == 30 and (x, y) == (w["x"] + 8, w["y"] + 5):
                self._close(30)

    def type_text(self, text: str) -> None:
        self.calls.append(("type", text))
        self.text += text

    def key(self, combo: str) -> None:
        self.calls.append(("key", combo))
        if combo == "backspace":
            self.text = self.text[:-1]
        elif combo == "return" and not self.sticky:
            self._close(self.REQ)
            if self.output_window:
                self.windows.append({"kind": "window", "id": 30, "title": "Output Window",
                                     "x": 0, "y": 20, "w": 640, "h": 100})

    def screen_text(self) -> str:
        return f"window 'Execute a File'\n  {self.text}\n" if self.echo_text else ""

    def sleep(self, seconds: float) -> None:
        self.t += max(seconds, 0.25)

    def clock(self) -> float:
        return self.t

    def ui(self) -> RequesterUI:
        ui = guarded_requester_ui(
            ui_tree=self.ui_tree, menu_select=self.menu_select, type_text=self.type_text,
            key=self.key, click=self.click, screen_text=self.screen_text,
        )
        ui.sleep = self.sleep
        ui.clock = self.clock
        return ui


def test_sequence_a_cancels_through_the_cancel_gadget_only():
    wb = FakeWorkbench()
    marks: list[str] = []
    ev = run_requester_cancel(wb.ui(), marks.append)
    assert ev.outcome == "PASS", ev.reason
    assert marks == ["requester_open", "after_cancel"]
    assert [c for c in wb.calls if c[0] == "type"] == []
    assert [c for c in wb.calls if c[0] == "key"] == []
    assert ("click", 330, 95, "left") in wb.calls
    assert [w["id"] for w in wb.windows] == [1]


@pytest.mark.parametrize(
    "kwargs, reason",
    [
        ({"extra_windows": 1}, "not uniquely identified (2 new windows)"),
        ({"cancel_labels": ()}, "Cancel gadget not uniquely identified (0 found)"),
        ({"cancel_labels": ("Cancel", "_Cancel")}, "(2 found)"),
        ({"sticky": True}, "still open after Cancel"),
    ],
)
def test_sequence_a_halts_when_the_requester_is_not_unambiguous(kwargs, reason):
    wb = FakeWorkbench(**kwargs)
    ev = run_requester_cancel(wb.ui(), lambda m: None)
    assert ev.outcome == "UNCERTAIN-HALT"
    assert reason in ev.reason


def test_sequence_b_runs_the_admitted_command_without_an_output_window():
    wb = FakeWorkbench()
    marks: list[str] = []
    ev = run_requester_command(wb.ui(), marks.append)
    assert ev.outcome == "PASS", ev.reason
    assert marks == ["requester_open", "command_typed", "after_command", "after_close"]
    assert [c for c in wb.calls if c[0] == "type"] == [("type", "C:Avail >NIL:")]
    assert wb.text == "C:Avail >NIL:"
    assert not any(e["event"] == "click_close_gadget" for e in ev.events)


def test_sequence_b_closes_only_a_window_that_appeared_during_the_step():
    wb = FakeWorkbench(output_window=True)
    ev = run_requester_command(wb.ui(), lambda m: None)
    assert ev.outcome == "PASS", ev.reason
    closes = [e for e in ev.events if e["event"] == "click_close_gadget"]
    assert [c["window"] for c in closes] == [30]
    assert [w["id"] for w in wb.windows] == [1]


def test_sequence_b_halts_when_the_command_is_not_observed():
    wb = FakeWorkbench(echo_text=False)
    ev = run_requester_command(wb.ui(), lambda m: None)
    assert ev.outcome == "UNCERTAIN-HALT" and "not observed" in ev.reason
    assert ("key", "return") not in wb.calls


def test_sequence_b_halts_when_the_requester_stays_open():
    wb = FakeWorkbench(sticky=True)
    ev = run_requester_command(wb.ui(), lambda m: None)
    assert ev.outcome == "UNCERTAIN-HALT" and "still open after Return" in ev.reason


@pytest.mark.parametrize(
    "call",
    [
        lambda ui: ui.menu_select("Workbench/Quit"),
        lambda ui: ui.type_text("EXEC"),
        lambda ui: ui.type_text("NewShell"),
        lambda ui: ui.key("ctrl+c"),
        lambda ui: ui.click(1, 1, "right", False),
        lambda ui: ui.click(1, 1, "left", True),
    ],
)
def test_requester_guard_refuses_anything_outside_the_sequences(call):
    wb = FakeWorkbench()
    with pytest.raises(QualificationHalt) as exc:
        call(wb.ui())
    assert exc.value.outcome == "ADMISSION_REFUSED"
    assert wb.calls == []


# --------------------------------------------------------------------------
# Stability and localisation (diagnostic only)
# --------------------------------------------------------------------------


def _mem(total: int, chip: int = 1_000_000) -> dict[str, int]:
    return {"total_free": total, "chip_free": chip, "fast_free": total - chip}


def test_stability_stable_series():
    result = evaluate_stability(_mem(5_000_000), [_mem(5_000_000)] * 5)
    assert result["verdict"] == "STABLE"
    assert "not show legitimacy" in result["statement"]


def test_stability_detects_a_per_cycle_loss():
    ends = [_mem(5_000_000)] * 2 + [_mem(4_999_900)] + [_mem(4_999_900)] * 2
    result = evaluate_stability(_mem(5_000_000), ends)
    assert result["verdict"] == "UNSTABLE"
    assert any("cycle 3 total_free -100" in f for f in result["failures"])


def test_stability_detects_systematic_drift_within_per_cycle_limits():
    ends = [_mem(5_000_000 - 10 * i) for i in range(1, 6)]
    result = evaluate_stability(_mem(5_000_000), ends)
    assert result["verdict"] == "UNSTABLE"
    assert any("drift" in f for f in result["failures"])


def test_stability_is_incomplete_without_every_reading():
    assert evaluate_stability(_mem(5_000_000), [_mem(5_000_000), None])["verdict"] == (
        "INCOMPLETE"
    )


def test_stability_can_require_five_complete_cycles_without_changing_the_default():
    assert evaluate_stability(
        _mem(5_000_000), [_mem(5_000_000)] * 4
    )["verdict"] == "STABLE"
    required = evaluate_stability(
        _mem(5_000_000), [_mem(5_000_000)] * 4, min_cycles=5
    )
    assert required["verdict"] == "INCOMPLETE"
    assert "fewer than 5" in required["reason"]


def _obs(total: int) -> dict[str, Any]:
    return {"memory_before": {"memory": _mem(total)}}


def test_summary_localises_the_first_loss_and_separates_the_initialisation_cycle():
    observations = {
        "E1": _obs(5_000_000), "A": _obs(5_000_000), "B": _obs(5_000_000),
        "C1": _obs(4_998_640), "C2": _obs(4_998_640), "C3": _obs(4_998_640),
        "C4": _obs(4_998_640), "C5": _obs(4_998_640),
    }
    units = [
        {"label": "Q1A", "step": "A", "step_index": 1, "before": "E1", "after": "A",
         "outcome": "PASS"},
        {"label": "Q2B", "step": "B", "step_index": 2, "before": "A", "after": "B",
         "outcome": "PASS"},
    ]
    previous = "B"
    for k in range(1, 6):
        units.append({"label": f"Q3C{k}", "step": "C:newshell:5", "step_index": 3,
                      "before": previous, "after": f"C{k}", "outcome": "PASS"})
        previous = f"C{k}"
    summary = summarise_qualification(units, observations)
    assert summary["first_loss"]["label"] == "Q3C1"
    assert summary["first_loss"]["delta"]["total_free"] == -1360
    stability = summary["stability"]["3"]
    assert stability["all_cycles"]["verdict"] == "UNSTABLE"
    assert stability["after_initialisation_cycle"]["verdict"] == "STABLE"
    assert stability["cycles_completed"] == 5
    assert "not legitimacy" in summary["statement"]


def test_summary_uses_all_five_c_cycles_after_an_explicit_i_step():
    observations = {
        "E1": _obs(5_000_000),
        "I": _obs(4_998_640),
        **{f"C{k}": _obs(4_998_640) for k in range(1, 6)},
    }
    units = [
        {
            "label": "Q1I",
            "step": "I:newshell",
            "step_index": 1,
            "before": "E1",
            "after": "I",
            "outcome": "PASS",
        }
    ]
    previous = "I"
    for k in range(1, 6):
        units.append(
            {
                "label": f"Q2C{k}",
                "step": "C:newshell:5",
                "step_index": 2,
                "before": previous,
                "after": f"C{k}",
                "outcome": "PASS",
            }
        )
        previous = f"C{k}"
    summary = summarise_qualification(units, observations)
    stability = summary["stability"]["2"]
    assert stability["initialisation_unit"] == "Q1I"
    assert len(stability["post_initialisation"]["cycles"]) == 5
    assert stability["post_initialisation"]["verdict"] == "STABLE"
    assert stability["after_initialisation_cycle"] == stability["post_initialisation"]


# --------------------------------------------------------------------------
# Adapter scope binding and plan execution
# --------------------------------------------------------------------------


def _receipt(**grant_kw) -> Any:
    kw = dict(
        objective_id="AMIGAOS31_EXECUTION_ENVIRONMENT_QUALIFICATION",
        authorised_under="ADR-0012",
        permitted_capabilities=("diag.environment_qualification",),
        allowed_commands=GRANTED,
        permitted_execute_ops=("qualify_execution_environment",),
        max_reclaim_tolerance_bytes=64,
    )
    kw.update(grant_kw)
    return SimpleNamespace(objective_grant=ObjectiveAuthorisationGrant(**kw), session_id="sess-q")


def _ops(plan: str = "P1") -> tuple[Operation, ...]:
    return (Operation(op="qualify_execution_environment", args={"plan": plan}),)


def test_scope_binds_plan_and_grant_tolerance(monkeypatch, tmp_path):
    a = rd._adapter(monkeypatch, tmp_path, rd.FakeRam())
    a.last_session_receipt = _receipt()
    a._bind_qualification_scope(_ops())
    assert a.qualification_plan == "P1"
    assert a.reclamation_diagnostic_active
    assert a.lifecycle_max_tolerance == 64
    assert a.diagnostic_schema == "atestframework.environment_qualification.v1"


@pytest.mark.parametrize(
    "receipt, ops, message",
    [
        (None, _ops(), "ManagedSession"),
        (_receipt(permitted_execute_ops=("diagnose_reclamation",)), _ops(), "not permitted"),
        (_receipt(allowed_commands=("C:Avail", "NewShell")), _ops(), "ungranted"),
        (_receipt(), _ops("P9"), "not pre-registered"),
        (_receipt(), _ops() * 2, "only execute op"),
    ],
)
def test_scope_refusals(monkeypatch, tmp_path, receipt, ops, message):
    from atestframework.admit.disposable_registry import TargetAdmissionError

    a = rd._adapter(monkeypatch, tmp_path, rd.FakeRam())
    a.last_session_receipt = receipt
    with pytest.raises(TargetAdmissionError, match=message):
        a._bind_qualification_scope(ops)
    assert a.qualification_plan is None


def _qualifying_adapter(monkeypatch, tmp_path, *, free: int = 5_000_000,
                        channel_free: int = 5_000_000):
    class CompleteResourceRecorder(ReclamationDiagnosticRecorder):
        def full(self, label):
            record = super().full(label)
            record.setdefault("ports", [])
            record.setdefault(
                "dos",
                {"cli_tables": [], "task_array": {"slots": 4, "used": 1}},
            )
            return record

    a = rd._adapter(monkeypatch, tmp_path, rd.FakeRam(), free=free)
    a.last_session_receipt = _receipt()
    a._bind_qualification_scope(_ops())
    monkeypatch.setattr(dla, "bound_run_id", lambda binding: "run-qual")
    monkeypatch.setattr(
        dla, "ReclamationDiagnosticRecorder",
        functools.partial(CompleteResourceRecorder, sleep=lambda s: None),
    )
    a._open_diag_channel = lambda: rd.FakeChannel(free=channel_free)  # type: ignore[method-assign]
    return a


def test_plan_p1_runs_each_step_in_order_with_admitted_parameters(monkeypatch, tmp_path):
    a = _qualifying_adapter(monkeypatch, tmp_path)
    calls: list[tuple] = []

    def fake_requester(kind: str, label: str) -> dict[str, Any]:
        calls.append(("requester", kind, label))
        return {"outcome": "PASS", "reason": "", "events": []}

    def fake_route(command, checkpoint=None, *, shell_open_command=None,
                   diagnostic_command=False):
        calls.append(("route", command, shell_open_command, diagnostic_command))
        checkpoint("R0_screen_link_open")
        return SimpleNamespace(outcome="PASS", reason="", rc=10 if diagnostic_command else 0,
                               oracle_ok=not diagnostic_command, oracle_detail="", steps=[],
                               stdout_raw="", normalised_stdout="")

    a._run_requester_step = fake_requester  # type: ignore[method-assign]
    a._run_route = fake_route  # type: ignore[method-assign]
    a.prepare(rd.PREP, max_scratch_bytes=65536)
    exe = a.execute(_ops(), max_scratch_bytes=65536)
    assert calls == [
        ("requester", "A", "Q1A"),
        ("requester", "B", "Q2B"),
        *[("route", "C:Avail", None, False)] * 5,
        ("route", "C:Resident", None, True),
    ]
    labels = [u["label"] for u in a.qualification_units]
    assert labels == ["Q1A", "Q2B", "Q3C1", "Q3C2", "Q3C3", "Q3C4", "Q3C5", "Q4R"]
    assert a.qualification_units[-1]["rc"] == 10
    assert all(u["after"] in a.diagnostic.observations for u in a.qualification_units)
    summary = a.qualification_summary
    assert summary["halted"] is None and summary["first_loss"] is None
    assert summary["stability"]["3"]["all_cycles"]["verdict"] == "STABLE"
    assert exe["environment_qualification"]["diagnostic_only"] is True
    out = a.cleanup(rd.CLEAN)
    comparisons = a.diagnostic.observations["K5_comparisons"]["comparisons"]
    assert "unit:Q3C1" in comparisons and "qualification_cleanup" in comparisons
    root = tmp_path / "artefacts" / "run-qual"
    bodies = [json.loads((root / f"{x['artefact_id']}.bin").read_bytes())
              for x in out["reclamation_diagnostic"]["artefacts"]]
    assert all(b["raw"]["schema"] == "atestframework.environment_qualification.v1"
               for b in bodies)
    assert bodies[1]["raw"]["qualification"]["plan"] == "P1"
    assert all(b["semantic"]["acceptance_result"] is False for b in bodies)


def test_alternative_route_plans_pass_their_shell_opening_command(monkeypatch, tmp_path):
    for plan, expected in (("P2-newcli", "NewCLI"),
                           ("P2-newshell-from-nil", "NewShell FROM NIL:")):
        a = _qualifying_adapter(monkeypatch, tmp_path / plan)
        a._bind_qualification_scope(_ops(plan))
        seen: list[Any] = []
        a._run_requester_step = lambda kind, label: {  # type: ignore[method-assign]
            "outcome": "PASS", "reason": "", "events": []}

        def fake_route(command, checkpoint=None, *, shell_open_command=None,
                       diagnostic_command=False):
            seen.append(shell_open_command)
            return SimpleNamespace(outcome="PASS", reason="", rc=0, oracle_ok=True,
                                   oracle_detail="", steps=[], stdout_raw="")

        a._run_route = fake_route  # type: ignore[method-assign]
        a.prepare(rd.PREP, max_scratch_bytes=65536)
        a.execute(_ops(plan), max_scratch_bytes=65536)
        assert seen == [expected] * 5


def test_qualified_plan_runs_one_initialisation_then_five_qualification_cycles(
    monkeypatch, tmp_path
):
    plan = "Q-amigaos31-a4000-workbench-newshell"
    a = _qualifying_adapter(monkeypatch, tmp_path)
    a._bind_qualification_scope(_ops(plan))
    seen: list[str] = []

    def fake_route(command, checkpoint=None, **kw):
        seen.append(command)
        return SimpleNamespace(
            outcome="PASS",
            reason="",
            rc=0,
            oracle_ok=True,
            oracle_detail="",
            steps=[],
            stdout_raw="",
        )

    a._run_route = fake_route  # type: ignore[method-assign]
    a.prepare(rd.PREP, max_scratch_bytes=65536)
    a.execute(_ops(plan), max_scratch_bytes=65536)
    assert seen == ["C:Avail"] * 6
    assert [u["label"] for u in a.qualification_units] == [
        "Q1I",
        "Q2C1",
        "Q2C2",
        "Q2C3",
        "Q2C4",
        "Q2C5",
    ]
    assert a.qualification_units[0]["initialisation"] is True
    assert a.qualification_summary["stability"]["2"]["cycles_completed"] == 5
    assert len(
        a.qualification_summary["stability"]["2"]["post_initialisation"]["cycles"]
    ) == 5


def test_qualified_plan_stops_before_cycles_when_initialisation_is_rejected(
    monkeypatch, tmp_path
):
    plan = "Q-amigaos31-a4000-workbench-newshell"
    a = _qualifying_adapter(monkeypatch, tmp_path)
    a._bind_qualification_scope(_ops(plan))
    current_free = {"value": 5_000_000}
    a._open_diag_channel = lambda: rd.FakeChannel(  # type: ignore[method-assign]
        free=current_free["value"]
    )
    seen: list[str] = []

    def fake_route(command, checkpoint=None, **kw):
        seen.append(command)
        current_free["value"] -= 1_000
        return SimpleNamespace(
            outcome="PASS",
            reason="",
            rc=0,
            oracle_ok=True,
            oracle_detail="",
            steps=[],
            stdout_raw="",
        )

    a._run_route = fake_route  # type: ignore[method-assign]
    a.prepare(rd.PREP, max_scratch_bytes=65536)
    with pytest.raises(dla.AdapterError, match="initialisation profile rejected"):
        a.execute(_ops(plan), max_scratch_bytes=65536)
    assert seen == ["C:Avail"]
    assert [unit["label"] for unit in a.qualification_units] == ["Q1I"]
    assert a.qualification_summary["halted"].startswith("Q1I:")


def test_profile_aware_qualification_cleanup_accepts_signature_without_tainting(
    monkeypatch, tmp_path
):
    a = _qualifying_adapter(monkeypatch, tmp_path)
    a._bind_qualification_scope(_ops("Q-amigaos31-a4000-workbench-newshell"))
    cold = {"total_free": 5_000_000, "chip_free": 2_000_000, "fast_free": 3_000_000}
    ready = {"total_free": 4_998_640, "chip_free": 1_998_960, "fast_free": 2_999_680}

    def full(label, memory):
        return {
            "label": label,
            "memory_before": {"memory": dict(memory)},
            "inventory": [],
            "tasks": [],
            "ports": [],
            "dos": {"cli_tables": [], "task_array": {"slots": 4, "used": 1}},
        }

    observations = {
        "P0_after_baseline": full("P0_after_baseline", cold),
        "P5_after_prepare": full("P5_after_prepare", cold),
        "E1_observation_only": full("E1_observation_only", cold),
        "Q1I_after": full("Q1I_after", ready),
        **{
            f"Q2C{index}_after": full(f"Q2C{index}_after", ready)
            for index in range(1, 6)
        },
        "K4_final_observation": full("K4_final_observation", ready),
    }
    a.qualification_units = [
        {
            "label": "Q1I",
            "outcome": "PASS",
            "before": "E1_observation_only",
            "after": "Q1I_after",
        },
        *[
            {
                "label": f"Q2C{index}",
                "outcome": "PASS",
                "before": "Q1I_after" if index == 1 else f"Q2C{index - 1}_after",
                "after": f"Q2C{index}_after",
            }
            for index in range(1, 6)
        ],
    ]
    assessment = a._assess_qualified_profile(
        SimpleNamespace(observations=observations)
    )
    a.qualification_profile_assessment = assessment
    a.free_bytes = ready["total_free"]
    ok, details = a.verify_cleanup(SimpleNamespace(free_bytes=cold["total_free"]))
    assert assessment["verdict"] == "ACCEPT"
    assert assessment["cold_start_comparison"]["verdict"] == "REJECT"
    assert assessment["initialisation"]["retained"] == {
        "total_free": 1360,
        "chip_free": 1040,
        "fast_free": 320,
    }
    assert ok and details == []


def test_qualified_profile_rejects_resource_retained_by_initialisation(
    monkeypatch, tmp_path
):
    a = _qualifying_adapter(monkeypatch, tmp_path)
    a._bind_qualification_scope(_ops("Q-amigaos31-a4000-workbench-newshell"))
    cold = {"total_free": 5_000_000, "chip_free": 2_000_000, "fast_free": 3_000_000}
    ready = {"total_free": 4_998_640, "chip_free": 1_998_960, "fast_free": 2_999_680}

    def full(label, memory, *, tasks=None):
        return {
            "label": label,
            "memory_before": {"memory": memory},
            "inventory": [],
            "tasks": list(tasks or []),
            "ports": [],
            "dos": {"cli_tables": [], "task_array": []},
        }

    observations = {
        "P0_after_baseline": full("P0_after_baseline", cold),
        "P5_after_prepare": full("P5_after_prepare", cold),
        "E1_observation_only": full("E1_observation_only", cold),
        "Q1I_after": full(
            "Q1I_after", ready, tasks=["retained framework initialisation task"]
        ),
        **{
            f"Q2C{index}_after": full(
                f"Q2C{index}_after",
                ready,
                tasks=["retained framework initialisation task"],
            )
            for index in range(1, 6)
        },
        "K4_final_observation": full(
            "K4_final_observation",
            ready,
            tasks=["retained framework initialisation task"],
        ),
    }
    a.qualification_units = [
        {
            "label": "Q1I",
            "outcome": "PASS",
            "before": "E1_observation_only",
            "after": "Q1I_after",
        },
        *[
            {
                "label": f"Q2C{index}",
                "outcome": "PASS",
                "before": "Q1I_after" if index == 1 else f"Q2C{index - 1}_after",
                "after": f"Q2C{index}_after",
            }
            for index in range(1, 6)
        ],
    ]
    assessment = a._assess_qualified_profile(
        SimpleNamespace(observations=observations)
    )
    assert assessment["verdict"] == "REJECT"
    assert assessment["framework_resources"]["verdict"] == "REJECT"
    assert any(
        "cycle 1 retained framework_tasks" in failure
        for failure in assessment["framework_resources"]["failures"]
    )


def test_profile_aware_qualification_cleanup_rejects_accumulating_resources(
    monkeypatch, tmp_path
):
    a = _qualifying_adapter(monkeypatch, tmp_path)
    a._bind_qualification_scope(_ops("Q-amigaos31-a4000-workbench-newshell"))
    cold = {"total_free": 5_000_000, "chip_free": 2_000_000, "fast_free": 3_000_000}
    ready = {"total_free": 4_998_640, "chip_free": 1_998_960, "fast_free": 2_999_680}

    def full(label):
        return {
            "label": label,
            "memory_before": {"memory": dict(ready)},
            "inventory": [],
            "tasks": [],
            "ports": [],
            "dos": {"cli_tables": [], "task_array": {"slots": 4, "used": 1}},
        }

    observations = {
        "P0_after_baseline": {
            **full("P0_after_baseline"),
            "memory_before": {"memory": cold},
        },
        "P5_after_prepare": {
            **full("P5_after_prepare"),
            "memory_before": {"memory": cold},
        },
        "E1_observation_only": {
            **full("E1_observation_only"),
            "memory_before": {"memory": cold},
        },
        "Q1I_after": full("Q1I_after"),
        **{f"Q2C{i}_after": full(f"Q2C{i}_after") for i in range(1, 6)},
        "K4_final_observation": full("K4_final_observation"),
    }
    observations["Q2C3_after"]["tasks"] = ["retained framework task"]
    a.qualification_units = [
        {
            "label": "Q1I",
            "outcome": "PASS",
            "before": "E1_observation_only",
            "after": "Q1I_after",
        },
        *[
            {
                "label": f"Q2C{i}",
                "outcome": "PASS",
                "before": "Q1I_after" if i == 1 else f"Q2C{i - 1}_after",
                "after": f"Q2C{i}_after",
            }
            for i in range(1, 6)
        ],
    ]
    assessment = a._assess_qualified_profile(
        SimpleNamespace(observations=observations)
    )
    a.qualification_profile_assessment = assessment
    a.free_bytes = ready["total_free"]
    ok, details = a.verify_cleanup(SimpleNamespace(free_bytes=cold["total_free"]))
    assert assessment["verdict"] == "REJECT"
    assert assessment["framework_resources"]["verdict"] == "REJECT"
    assert not ok
    assert "did not pass" in details[0]


def test_application_cleanup_reclaims_against_application_ready_not_cold(
    monkeypatch, tmp_path
):
    a = rd._adapter(monkeypatch, tmp_path, rd.FakeRam())
    a.lifecycle_max_tolerance = 64
    a.free_bytes = 4_998_576
    cold = SimpleNamespace(free_bytes=5_000_000)
    cold_ok, _ = a.verify_cleanup(cold)
    ready_ok, details = a.verify_cleanup(
        cold,
        reclaim_baseline_free_bytes=4_998_640,
    )
    assert cold_ok is False
    assert ready_ok is True
    assert details == []


def test_a_halted_step_stops_the_plan_after_retaining_its_evidence(monkeypatch, tmp_path):
    a = _qualifying_adapter(monkeypatch, tmp_path)
    routes: list[str] = []
    a._run_requester_step = lambda kind, label: {  # type: ignore[method-assign]
        "outcome": "PASS", "reason": "", "events": []}

    def fake_route(command, checkpoint=None, **kw):
        routes.append(command)
        return SimpleNamespace(outcome="CLEANUP-FAIL", reason="shell remained", rc=0,
                               oracle_ok=True, oracle_detail="", steps=[], stdout_raw="")

    a._run_route = fake_route  # type: ignore[method-assign]
    a.prepare(rd.PREP, max_scratch_bytes=65536)
    with pytest.raises(AdapterError, match="halted: Q3C1"):
        a.execute(_ops(), max_scratch_bytes=65536)
    assert routes == ["C:Avail"]
    assert a.qualification_summary["halted"].startswith("Q3C1")
    assert [x["stage"] for x in a.diagnostic_artefacts] == ["prepare", "execute"]


def test_memory_safety_margin_stops_the_plan(monkeypatch, tmp_path):
    a = _qualifying_adapter(monkeypatch, tmp_path, free=5_000_000, channel_free=3_000_000)
    a._run_requester_step = lambda kind, label: {  # type: ignore[method-assign]
        "outcome": "PASS", "reason": "", "events": []}
    a.prepare(rd.PREP, max_scratch_bytes=65536)
    with pytest.raises(AdapterError, match="safety margin"):
        a.execute(_ops(), max_scratch_bytes=65536)
    assert [u["label"] for u in a.qualification_units] == ["Q1A"]


def test_execute_refuses_a_plan_other_than_the_admitted_one(monkeypatch, tmp_path):
    a = _qualifying_adapter(monkeypatch, tmp_path)
    a.prepare(rd.PREP, max_scratch_bytes=65536)
    with pytest.raises(AdapterError, match="differs"):
        a.execute(_ops("P2-route-first"), max_scratch_bytes=65536)


def test_probe_advertises_the_qualification_capability():
    import inspect

    assert "QUALIFICATION_CAPABILITY" in inspect.getsource(
        dla.DisposableLifecycleAdapter.probe_capabilities
    )


class _MemoryRam(rd.FakeRam):
    """RAM filesystem whose directory operations consume and release Fast RAM."""

    def __init__(self, model):
        # Model genuine AmiGent missing-directory errors rather than empty lists.
        super().__init__(missing_raises=True)
        self.model = model

    def mkdir(self, path: str) -> None:
        super().mkdir(path)
        amount = 120 if self._n(path) == "ram:atest" else 248
        self.model.fast -= amount

    def put_bytes(self, data: bytes, path: str) -> None:
        super().put_bytes(data, path)
        self.model.fast -= 24

    def delete(self, path: str) -> None:
        normalised = self._n(path)
        was_file = normalised in self.files
        was_dir = normalised in self.dirs
        super().delete(path)
        if was_file:
            self.model.fast += 24
        elif was_dir:
            self.model.fast += 120 if normalised == "ram:atest" else 248


class _MemoryModel:
    def __init__(
        self,
        route_changes=None,
        *,
        resource_on_route: int | None = None,
        incomplete_label: str | None = None,
    ):
        self.chip = 2_027_528
        self.fast = 7_528_872
        self.route_changes = list(
            route_changes
            or [(-1_040, -320), *((0, 0),) * 5]
        )
        self.route_calls = 0
        self.resource_on_route = resource_on_route
        self.incomplete_label = incomplete_label
        self.tasks: list[str] = []
        self.ram = _MemoryRam(self)

    def memory(self) -> dict[str, int]:
        return {
            "chip_free": self.chip,
            "fast_free": self.fast,
            "total_free": self.chip + self.fast,
            "chip_largest": self.chip,
            "fast_largest": self.fast,
        }

    def run_route(self) -> None:
        index = self.route_calls
        self.route_calls += 1
        chip, fast = (
            self.route_changes[index]
            if index < len(self.route_changes)
            else (0, 0)
        )
        self.chip += chip
        self.fast += fast
        if self.resource_on_route == self.route_calls:
            self.tasks.append("T\t0001\tretained framework task\t\tprocess")


class _MemoryRecorder:
    def __init__(self, model):
        self.model = model
        self.observations: dict[str, dict[str, Any]] = {}
        self.samples: list[dict[str, Any]] = []
        self.seq = 0

    def _memory(self):
        return dict(self.model.memory())

    def light(self, label):
        self.seq += 1
        row = {
            "seq": self.seq,
            "label": label,
            "kind": "light",
            "fresh": True,
            "memory": self._memory(),
        }
        self.samples.append(row)
        return row

    def series(self, label, count, interval):
        return [self.light(f"{label}#{index}") for index in range(1, count + 1)]

    def full(self, label):
        self.seq += 1
        inventory = [
            {"name": name, "type": "DIR", "size": 0}
            for name in sorted(self.model.ram.dirs)
        ] + [
            {"name": name, "type": "FILE", "size": len(data)}
            for name, data in sorted(self.model.ram.files.items())
        ]
        record = {
            "seq": self.seq,
            "label": label,
            "kind": "full",
            "fresh": True,
            "memory_before": {"memory": self._memory()},
            "memory_after": {"memory": self._memory()},
            "inventory": inventory,
            "tasks": list(self.model.tasks),
            "ports": [],
            "dos": {
                "residents": [],
                "cli_tables": [],
                "task_array": {"slots": 4, "used": 1},
            },
            "errors": {},
        }
        if label == self.model.incomplete_label:
            record.pop("ports")
        self.observations[label] = record
        self.samples.append(
            {
                "seq": self.seq,
                "label": label,
                "kind": "full",
                "fresh": True,
                "memory": self._memory(),
            }
        )
        return record

    def retained_contents(self, diff):
        return []


class _OfflineQualificationAdapter(dla.DisposableLifecycleAdapter):
    """Real qualification adapter logic with target-free injected observations."""

    real_target_transport = False

    def __init__(self, model, artefacts):
        self.model = model
        super().__init__(
            host="127.0.0.1",
            port=1,
            roster="offline",
            key="offline",
            amigent_src=artefacts,
            durable_artefact_root=artefacts,
            objective_authorised=True,
        )
        self.last_session_receipt = _receipt(
            objective_id="QUALIFIED_APPLICATION_LIFECYCLE_VALIDATION"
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

        self.free_bytes = self.model.chip + self.model.fast
        return ResourceSnapshot(
            free_bytes=self.free_bytes,
            reserve_bytes=0,
            scratch_used_bytes=self.scratch_used_bytes,
            verified=True,
        )

    def capture_baseline(self):
        from atestframework.adapt.protocol import BaselineSnapshot

        self.read_resources()
        self.cold_stage3_memory = {
            key: value
            for key, value in self.model.memory().items()
            if key in {"total_free", "chip_free", "fast_free"}
        }
        self.baseline = BaselineSnapshot(
            free_bytes=self.free_bytes,
            paths=(),
            owned_paths=(),
            environment="workbench",
            notes="offline qualification integration",
        )
        return self.baseline

    @contextmanager
    def _with_helpers(self):
        yield self.model.ram.helpers()

    def _diagnostic_recorder(self):
        if self.diagnostic is None:
            self.lifecycle_run_id = "offline-qualification-integration"
            self._use_run_artefact_store(self.lifecycle_run_id)
            self.diagnostic = _MemoryRecorder(self.model)
        return self.diagnostic

    def _run_route(self, command, checkpoint=None, **kwargs):
        self.model.run_route()
        return SimpleNamespace(
            outcome="PASS",
            reason="",
            rc=0,
            oracle_ok=True,
            oracle_detail="",
            steps=[],
            stdout_raw="",
            normalised_stdout="",
        )

    def fetch_evidence(self, kinds):
        return {
            kind: {
                "free_bytes": self.free_bytes,
                "paths": sorted(self.paths),
                "environment": self.environment,
            }
            for kind in kinds
        }


def _run_offline_qualification_integration(
    monkeypatch,
    tmp_path,
    *,
    model=None,
    with_workspace=False,
):
    from atestframework.disposition.store import DispositionStore
    from atestframework.lifecycle.runner import LifecycleRunner

    monkeypatch.setattr(dla, "require_disposable_endpoint", lambda **kwargs: None)
    spec = _spec()
    spec["execute"][0]["plan"] = "Q-amigaos31-a4000-workbench-newshell"
    if with_workspace:
        spec["prepare"] = [
            {"op": "mkdir", "path": dla.DISPOSABLE_LIFECYCLE_SESSION_PATH}
        ]
    defn = load_and_validate(spec)
    adapter = _OfflineQualificationAdapter(
        model or _MemoryModel(), tmp_path / "artefacts"
    )
    result = LifecycleRunner(
        DispositionStore(tmp_path / "state"),
        adapter,
        target_id="offline-qualified",
    ).run(defn, raw=spec)
    return result, adapter


@pytest.mark.parametrize("with_workspace", [False, True])
def test_real_spec_adapter_runner_accepts_equivalent_initialisation_boundary(
    monkeypatch, tmp_path, with_workspace
):
    from atestframework.results.types import (
        CleanupDisposition,
        FunctionalVerdict,
        InfrastructureOutcome,
    )

    result, adapter = _run_offline_qualification_integration(
        monkeypatch,
        tmp_path,
        with_workspace=with_workspace,
    )
    assert result.functional == FunctionalVerdict.PASS, result.to_dict()
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    assert result.cleanup == CleanupDisposition.CLEAN
    assert adapter.model.route_calls == 6
    assert [unit["label"] for unit in adapter.qualification_units] == [
        "Q1I",
        "Q2C1",
        "Q2C2",
        "Q2C3",
        "Q2C4",
        "Q2C5",
    ]
    profile = adapter.qualification_profile_assessment
    assert profile["initialisation"]["retained"] == {
        "total_free": 1_360,
        "chip_free": 1_040,
        "fast_free": 320,
    }
    assert profile["cold_start_comparison"]["delta"] == {
        "total_free": -1_360,
        "chip_free": -1_040,
        "fast_free": -320,
    }
    cleanup = profile["post_qualification_cleanup"]
    assert cleanup["verdict"] == "ACCEPT"
    if with_workspace:
        assert cleanup["prepare_footprint"] == {
            "total_free": -392,
            "chip_free": 0,
            "fast_free": -392,
        }
        assert cleanup["actual_delta"] == {
            "total_free": 392,
            "chip_free": 0,
            "fast_free": 392,
        }
        assert cleanup["residual_delta"] == {
            "total_free": 0,
            "chip_free": 0,
            "fast_free": 0,
        }


def test_real_spec_adapter_runner_rejects_init_before_any_qualification_cycle(
    monkeypatch, tmp_path
):
    model = _MemoryModel(route_changes=[(-700, -300), *((0, 0),) * 5])
    result, adapter = _run_offline_qualification_integration(
        monkeypatch, tmp_path, model=model
    )
    assert result.functional.value == "NOT_EXECUTED"
    assert result.infrastructure.value == "SETUP_FAILED"
    assert model.route_calls == 1
    assert [unit["label"] for unit in adapter.qualification_units] == ["Q1I"]


def test_real_spec_adapter_runner_rejects_init_resource_before_cycles(
    monkeypatch, tmp_path
):
    model = _MemoryModel(resource_on_route=1)
    result, adapter = _run_offline_qualification_integration(
        monkeypatch, tmp_path, model=model
    )
    assert result.infrastructure.value == "SETUP_FAILED"
    assert model.route_calls == 1
    assert [unit["label"] for unit in adapter.qualification_units] == ["Q1I"]
    assert "initialisation framework resource assessment rejected" in (
        adapter.qualification_summary["halted"]
    )


def test_empty_prepare_cleanup_still_refuses_residual_workspace(
    monkeypatch, tmp_path
):
    model = _MemoryModel()
    model.ram.dirs.update(
        {"ram:atest", "ram:atest/lifecycle-disposable"}
    )
    result, adapter = _run_offline_qualification_integration(
        monkeypatch, tmp_path, model=model
    )
    assert model.route_calls == 6
    assert result.cleanup.value == "CLEANUP_FAILED"
    assert result.tainted is True
    assert dla.DISPOSABLE_LIFECYCLE_SESSION_PATH in adapter.paths


def test_empty_prepare_cleanup_confirms_absence_without_listing_missing_parent(
    monkeypatch, tmp_path
):
    """Genuine missing ``RAM:atest`` must not be listed; child absence via ``RAM:``."""
    model = _MemoryModel()
    assert not model.ram.dirs
    result, adapter = _run_offline_qualification_integration(
        monkeypatch, tmp_path, model=model
    )
    assert result.cleanup.value == "CLEAN"
    assert result.tainted is False
    assert "ram:atest" not in model.ram.listed
    assert "ram:" in model.ram.listed
    assert dla.DISPOSABLE_LIFECYCLE_SESSION_PATH not in adapter.owned_paths


def test_empty_prepare_cleanup_refuses_when_ram_listing_fails(monkeypatch, tmp_path):
    model = _MemoryModel()
    model.ram.list_fails_for.add("ram:")
    result, adapter = _run_offline_qualification_integration(
        monkeypatch, tmp_path, model=model
    )
    assert result.cleanup.value == "CLEANUP_FAILED"
    assert result.tainted is True
    assert "cannot verify absent unowned qualification workspace" in (
        result.taint_reason or ""
    )
    assert model.ram.deleted == []


def test_qualification_to_application_handoff_with_empty_prepare(
    monkeypatch, tmp_path
):
    """After empty-prepare qualification, application prepare may create the workspace."""
    from atestframework.model.types import Operation

    result, adapter = _run_offline_qualification_integration(
        monkeypatch, tmp_path
    )
    assert result.cleanup.value == "CLEAN"
    assert not adapter.owned_paths
    assert "ram:atest" not in adapter.model.ram.dirs
    adapter.prepare(
        (Operation(op="mkdir", args={"path": dla.DISPOSABLE_LIFECYCLE_SESSION_PATH}),),
        max_scratch_bytes=65536,
    )
    assert dla.DISPOSABLE_LIFECYCLE_SESSION_PATH in adapter.owned_paths
    assert {"ram:atest", "ram:atest/lifecycle-disposable"} <= adapter.model.ram.dirs
    cleanup = adapter.cleanup(
        (Operation(op="rmdir", args={"path": dla.DISPOSABLE_LIFECYCLE_SESSION_PATH}),)
    )
    assert dla.DISPOSABLE_LIFECYCLE_SESSION_PATH not in adapter.owned_paths
    assert "ram:atest" not in adapter.model.ram.dirs
    assert cleanup["owned_paths"] == []


def test_failed_qualification_halts_before_application_workspace(
    monkeypatch, tmp_path
):
    model = _MemoryModel(route_changes=[(-700, -300), *((0, 0),) * 5])
    result, adapter = _run_offline_qualification_integration(
        monkeypatch, tmp_path, model=model
    )
    assert result.infrastructure.value == "SETUP_FAILED"
    assert model.route_calls == 1
    assert not adapter.owned_paths
    assert "ram:atest" not in model.ram.dirs
    assert "ram:atest/lifecycle-disposable" not in model.ram.dirs


@pytest.mark.parametrize(
    "model, expected_calls, failure",
    [
        (
            _MemoryModel(
                route_changes=[(-1_040, -320), (0, 0), (0, -65), *((0, 0),) * 3]
            ),
            3,
            "cycle stability rejected",
        ),
        (
            _MemoryModel(
                route_changes=[
                    (-1_040, -320),
                    (0, -40),
                    (0, 10),
                    (0, -40),
                    (0, 0),
                    (0, 0),
                ]
            ),
            4,
            "cumulative",
        ),
        (
            _MemoryModel(resource_on_route=2),
            2,
            "framework resource assessment rejected",
        ),
        (
            _MemoryModel(incomplete_label="Q2C1_after"),
            2,
            "framework resource assessment rejected",
        ),
    ],
)
def test_real_spec_adapter_runner_halts_on_first_mandatory_cycle_failure(
    monkeypatch, tmp_path, model, expected_calls, failure
):
    result, adapter = _run_offline_qualification_integration(
        monkeypatch, tmp_path, model=model
    )
    assert result.infrastructure.value == "SETUP_FAILED"
    assert model.route_calls == expected_calls
    assert len(adapter.qualification_units) == expected_calls
    assert failure in adapter.qualification_summary["halted"]
    retained_cycle_stages = [
        ref["stage"]
        for ref in adapter.diagnostic_artefacts
        if str(ref["stage"]).startswith("execute:Q2C")
    ]
    assert retained_cycle_stages


# --------------------------------------------------------------------------
# Shell route qualification modes
# --------------------------------------------------------------------------


@pytest.fixture
def _route_env(monkeypatch):
    monkeypatch.setenv("AMIGENT_TESTING", "1")


def _route_kwargs() -> dict[str, Any]:
    noop = lambda *a, **k: None  # noqa: E731
    return dict(list_dir=lambda p: [], mkdir=noop, put_bytes=noop, delete=noop,
                ui_tree=lambda: [], screen_text=lambda: "", type_text=noop, key=noop,
                read_text=lambda p: "", click=noop, tasks=lambda: [])


@pytest.mark.parametrize("command", ["C:Avail", "C:Resident PURGE", "EXEC", "C:Echo x"])
def test_diagnostic_route_refuses_any_command_but_c_resident(_route_env, command):
    with pytest.raises(EchoShellRouteHalt) as exc:
        run_echo_shell_route(command=command, diagnostic_command=True, **_route_kwargs())
    assert exc.value.outcome == "ADMISSION_REFUSED"


@pytest.mark.parametrize("shell", ["NewShell WINDOW CON:", "Run", "EXEC", "C:NewShell"])
def test_route_refuses_an_unadmitted_shell_opening_command(_route_env, shell):
    with pytest.raises(EchoShellRouteHalt) as exc:
        run_echo_shell_route(command="C:Avail", shell_open_command=shell,
                             allow_disposable_utilities=True, **_route_kwargs())
    assert exc.value.outcome == "ADMISSION_REFUSED"


class _FakeAmiga:
    """Workbench with no Shell until the requester opens one; Resident unknown."""

    def __init__(self) -> None:
        self.requester = False
        self.req_text = "NewShell"
        self.shell = False
        self.opened_with: str | None = None
        self.lines: list[str] = []
        self.files: dict[str, str] = {}
        self.typed: list[str] = []
        self.tasks_rows: list[str] = []
        self.returns = 0

    def menu_select(self, path: str) -> str:
        assert path == "Workbench/Execute command..."
        self.requester = True
        return path

    def ui_tree(self) -> list[dict[str, Any]]:
        if self.shell:
            return [{"kind": "window", "title": "AmigaShell", "active": True,
                     "x": 0, "y": 11, "w": 640, "h": 100}]
        return [{"kind": "window", "title": "Workbench", "x": 0, "y": 0, "w": 640, "h": 200}]

    def screen_text(self) -> str:
        if self.requester:
            return f"window 'Execute a File'\n  {self.req_text}\n"
        if not self.shell:
            return "window 'Workbench' 1 (0,0 640x200) active\n  (25,108) System\n"
        return "window 'AmigaShell' 2 (0,11 640x100) active\n" + "\n".join(self.lines) + "\n"

    def type_text(self, text: str) -> None:
        self.typed.append(text)
        if self.requester:
            self.req_text += text
        else:
            head = self.lines[-1].split(">", 1)[0] + "> "
            self.lines[-1] = head + text

    def key(self, combo: str) -> None:
        if self.requester:
            if combo == "backspace":
                self.req_text = self.req_text[:-1]
            elif combo == "return":
                self.requester = False
                self.shell = True
                self.opened_with = self.req_text
                self.lines = ["  (4,30) 2.Workbench:> "]
                self.tasks_rows = ["T\t078d1da8\tShell Process\t\tprocess\t0\twait"]
            return
        if combo != "return":
            return
        self.returns += 1
        cmd = self.lines[-1].split(">", 1)[1].strip()
        if cmd == "cd RAM:":
            self.lines.append("  (4,38) 2.Ram Disk:> ")
        elif cmd == INVOKE_EXECUTE:
            self.lines.append("  (4,46) C:Resident: object not found")
            self.files[RC_PATH] = "10\n"
            self.lines.append("  (4,54) 2.Ram Disk:> ")
        elif cmd == "EndShell":
            self.shell = False
            self.tasks_rows = []

    def list_dir(self, path: str) -> list[dict[str, str]]:
        if path.rstrip("/") == STAGING_DIR.rstrip("/"):
            return [{"name": k.rsplit("/", 1)[-1]} for k in self.files]
        return []

    def put_bytes(self, data: bytes, path: str) -> None:
        self.files[path] = data.decode("iso-8859-1")

    def delete(self, path: str) -> None:
        self.files.pop(path, None)


def test_c_resident_route_records_a_failing_command_and_cleans_up(_route_env, monkeypatch):
    monkeypatch.setattr(route_mod, "time", SimpleNamespace(
        sleep=lambda s: None, monotonic=route_mod.time.monotonic))
    amiga = _FakeAmiga()
    marks: list[str] = []
    ev = run_echo_shell_route(
        command="C:Resident", list_dir=amiga.list_dir, mkdir=lambda p: None,
        put_bytes=amiga.put_bytes, delete=amiga.delete, ui_tree=amiga.ui_tree,
        screen_text=amiga.screen_text, type_text=amiga.type_text, key=amiga.key,
        read_text=lambda p: amiga.files[p], menu_select=amiga.menu_select,
        click=lambda *a, **k: None, tasks=lambda: list(amiga.tasks_rows),
        require_shell_task_termination=True, poll_seconds=5.0,
        allow_disposable_utilities=True, checkpoint=marks.append,
        diagnostic_command=True,
    )
    assert ev.outcome == "PASS", (ev.reason, ev.steps)
    assert ev.rc == 10 and ev.stdout_raw == ""
    assert amiga.opened_with == "NewShell"
    assert amiga.files == {}
    for expected in ("U0_requester_open", "U0_command_typed", "U0_shell_window"):
        assert expected in marks
    assert any(s["step"] == "O4_screen_after_results" and "object not found" in s["detail"]
               for s in ev.steps)
    script = [t for t in amiga.typed if t.startswith("C:Execute")]
    assert script == [INVOKE_EXECUTE]
    assert SCRIPT_PATH not in amiga.files and STDOUT_PATH not in amiga.files


def test_newcli_route_opens_its_shell_with_the_admitted_command(_route_env, monkeypatch):
    monkeypatch.setattr(route_mod, "time", SimpleNamespace(
        sleep=lambda s: None, monotonic=route_mod.time.monotonic))
    amiga = _FakeAmiga()
    amiga.req_text = ""
    ev = run_echo_shell_route(
        command="C:Resident", list_dir=amiga.list_dir, mkdir=lambda p: None,
        put_bytes=amiga.put_bytes, delete=amiga.delete, ui_tree=amiga.ui_tree,
        screen_text=amiga.screen_text, type_text=amiga.type_text, key=amiga.key,
        read_text=lambda p: amiga.files[p], menu_select=amiga.menu_select,
        click=lambda *a, **k: None, tasks=lambda: list(amiga.tasks_rows),
        require_shell_task_termination=True, poll_seconds=5.0,
        allow_disposable_utilities=True, shell_open_command="NewCLI",
        diagnostic_command=True,
    )
    assert ev.outcome == "PASS", (ev.reason, ev.steps)
    assert amiga.opened_with == "NewCLI"


def test_disposable_factory_refuses_amigent_root_without_package(tmp_path):
    from atestframework.adapt.builtins import _factory_disposable_lifecycle
    from atestframework.target_config import TargetConfigError

    key = tmp_path / "key"
    key.write_text("k", encoding="utf-8")
    checkout = tmp_path / "amigent"
    (checkout / "src" / "amigent").mkdir(parents=True)
    (checkout / "src" / "amigent" / "__init__.py").write_text("", encoding="utf-8")
    options = {"host": "127.0.0.1", "port": 16801, "key_path": str(key)}

    with pytest.raises(TargetConfigError, match="AmiGent source root"):
        _factory_disposable_lifecycle({**options, "amigent_src": str(checkout)})
    try:
        _factory_disposable_lifecycle({**options, "amigent_src": str(checkout / "src")})
    except TargetConfigError as exc:
        assert "AmiGent source root" not in str(exc)


def _profile_memory(chip: int, fast: int) -> dict[str, int]:
    return {"chip_free": chip, "fast_free": fast, "total_free": chip + fast}


def _observation(chip: int, fast: int) -> dict[str, Any]:
    memory = {
        **_profile_memory(chip, fast),
        "chip_largest": 1,
        "fast_largest": 1,
    }
    return {"memory_before": {"memory": memory}}


def test_retained_echo_initialisation_boundary_remains_rejected():
    """Offline reproduction of run 0277f5b2 at the prescribed E1 to Q1I boundary."""
    from atestframework.qualification_profile import assess_initialisation

    result = assess_initialisation(
        _profile_memory(2_027_528, 7_528_808),
        _profile_memory(2_026_488, 7_528_576),
    )
    assert result["verdict"] == "REJECT"
    assert result["branch"] is None
    assert result["retained"] == {
        "chip_free": 1_040,
        "fast_free": 232,
        "total_free": 1_272,
    }
    assert result["zero_retention"] is False
    assert "neither the reference signature" in result["reason"]
    assert result["classification"].startswith("Owner unidentified")


def test_cleanup_diagnostic_names_the_missing_reading(monkeypatch, tmp_path):
    adapter = _qualifying_adapter(monkeypatch, tmp_path)
    adapter.qualification_units = []
    adapter.cold_stage3_memory = {
        **_profile_memory(2_027_528, 7_528_872),
        "chip_largest": 1,
        "fast_largest": 1,
    }
    echo_e1 = _observation(2_027_528, 7_528_808)
    echo_q1 = _observation(2_026_488, 7_528_576)
    echo_k4 = _observation(2_026_488, 7_528_552)
    signature_e1 = _observation(2_027_528, 7_528_872)
    signature_q1 = _observation(2_026_488, 7_528_552)

    def assess(observations: dict[str, Any]) -> dict[str, Any]:
        return adapter._assess_qualified_profile(SimpleNamespace(observations=observations))

    halted = assess(
        {
            "E1_observation_only": echo_e1,
            "Q1I_after": echo_q1,
            "K4_final_observation": echo_k4,
        }
    )
    halted_failures = halted["post_qualification_cleanup"]["failures"]
    assert halted["initialisation"]["verdict"] == "REJECT"
    assert halted["verdict"] == "REJECT"
    assert "final qualification-cycle comparison reading is absent" in halted_failures
    assert "fresh post-cleanup memory observation is missing" not in halted_failures

    cycles = {f"Q2C{index}_after": signature_q1 for index in range(1, 6)}
    missing_final = assess(
        {
            "E1_observation_only": signature_e1,
            "Q1I_after": signature_q1,
            **cycles,
        }
    )
    missing_final_failures = missing_final["post_qualification_cleanup"]["failures"]
    assert "fresh post-cleanup memory observation is missing" in missing_final_failures
    assert "final qualification-cycle comparison reading is absent" not in missing_final_failures
    assert missing_final["verdict"] == "REJECT"

    both = assess({"E1_observation_only": signature_e1, "Q1I_after": signature_q1})
    both_failures = both["post_qualification_cleanup"]["failures"]
    assert "fresh post-cleanup memory observation is missing" in both_failures
    assert "final qualification-cycle comparison reading is absent" in both_failures
    assert both["verdict"] == "REJECT"

    shortfall = assess(
        {
            "E1_observation_only": signature_e1,
            "Q1I_after": signature_q1,
            **cycles,
            "K4_final_observation": _observation(2_026_488, 7_528_552 - 200),
        }
    )
    shortfall_failures = shortfall["post_qualification_cleanup"]["failures"]
    assert any("exceeds 64" in item for item in shortfall_failures)
    assert "fresh post-cleanup memory observation is missing" not in shortfall_failures
    assert "final qualification-cycle comparison reading is absent" not in shortfall_failures
    assert shortfall["post_qualification_cleanup"]["verdict"] == "REJECT"
    assert shortfall["verdict"] == "REJECT"
