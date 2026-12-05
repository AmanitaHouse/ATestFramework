"""Formal AmigaDOS Echo behavioural oracle — Simulated / FakeAmiga host cases."""

from __future__ import annotations

from pathlib import Path

import pytest

from atestframework.adapt.simulated import SimulatedAdapter, SimulatedFault
from atestframework.amiga_dos_oracle import (
    ORACLE_COMMAND,
    ORACLE_COMMAND_ABSOLUTE,
    ORACLE_STDOUT,
    evaluate_oracle_capture,
)
from atestframework.disposition.store import DispositionStore
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_test_definition, load_test_file
from atestframework.results.types import FunctionalVerdict, InfrastructureOutcome
from atestframework.validate import ValidationError

ROOT = Path(__file__).resolve().parents[2]
FORMAL = ROOT / "examples" / "tests" / "amiga_dos_echo_oracle_formal.json"


def _formal(**overrides):
    base = {
        "id": "t.amiga_dos_echo",
        "description": "fakeamiga echo behavioural",
        "environment": "workbench",
        "required_capabilities": ["obs.amiga_dos_command", "sim.baseline"],
        "resources": {"min_free_bytes": 0, "max_scratch_bytes": 4096},
        "safety": {"write_scope": "ram_volatile"},
        "prepare": [],
        "execute": [
            {"op": "observe_amiga_dos_command", "command": ORACLE_COMMAND_ABSOLUTE}
        ],
        "assertions": [
            {"kind": "output_equals", "value": ORACLE_STDOUT},
            {"kind": "return_code_equals", "value": 0},
        ],
        "evidence": [{"kind": "stdout"}, {"kind": "baseline"}],
        "cleanup": [],
        "cleanup_verify": [],
    }
    base.update(overrides)
    return load_test_definition(base)


def test_formal_example_passes_simulated(store: DispositionStore):
    defn = load_test_file(FORMAL)
    result = LifecycleRunner(
        store, SimulatedAdapter(environment="workbench"), target_id="sim-target"
    ).run(defn)
    assert result.functional == FunctionalVerdict.PASS
    assert result.infrastructure == InfrastructureOutcome.COMPLETED


def test_fakeamiga_transcript_must_fail(store: DispositionStore):
    adapter = SimulatedAdapter(environment="workbench")
    adapter.inject(SimulatedFault.ECHO_TRANSCRIPT)
    result = LifecycleRunner(store, adapter, target_id="sim-target").run(_formal())
    assert result.functional == FunctionalVerdict.FAIL
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    # Transcript must not satisfy oracle helper either.
    assert evaluate_oracle_capture(ORACLE_COMMAND, 0)[0] is False


def test_fakeamiga_bad_rc_must_fail(store: DispositionStore):
    adapter = SimulatedAdapter(environment="workbench")
    adapter.inject(SimulatedFault.ECHO_BAD_RC)
    result = LifecycleRunner(store, adapter, target_id="sim-target").run(_formal())
    assert result.functional == FunctionalVerdict.FAIL
    assert result.infrastructure == InfrastructureOutcome.COMPLETED


def test_refuses_non_absolute_command():
    with pytest.raises(ValidationError):
        _formal(
            execute=[{"op": "observe_amiga_dos_command", "command": ORACLE_COMMAND}]
        )


def test_refuses_wrong_stdout_assertion():
    with pytest.raises(ValidationError):
        _formal(
            assertions=[
                {"kind": "output_equals", "value": "WRONG"},
                {"kind": "return_code_equals", "value": 0},
            ]
        )


def test_echo_shell_admission_refuses_exec():
    from atestframework.adapt.amigent.echo_shell_route_admission import (
        assess_echo_shell_route_op,
    )

    d = assess_echo_shell_route_op(
        "I1_type_execute_no_return",
        "amiga_exec",
        {"command": ORACLE_COMMAND_ABSOLUTE},
    )
    assert d.admitted is False
