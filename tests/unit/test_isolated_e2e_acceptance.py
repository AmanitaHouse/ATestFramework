"""R50: focused acceptance checks for isolated framework e2e helpers."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
E2E_PATH = ROOT / "tools" / "isolated_amigent_integration" / "run_framework_e2e.py"
FIXTURE_DIR = ROOT / "docs" / "discovery" / "fixtures" / "isolated-amigent-integration-inc4"


@pytest.fixture(scope="module")
def e2e():
    spec = importlib.util.spec_from_file_location("run_framework_e2e_under_test", E2E_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_opcode_constants_match_pinned_amigent_channel(e2e) -> None:
    assert e2e.OP_CMD_CHANNEL == 20
    assert e2e.OP_EXEC == 21
    assert e2e.OP_SYSINFO == 30
    assert e2e.OP_VOLUMES == 31
    assert e2e.OP_COMPRESS == 34
    assert e2e.OP_NOTE == 37
    assert e2e.PERMITTED_BASELINE_OPS == {20, 30, 31, 34}


def test_opcode_ok_rejects_exec_and_note(e2e) -> None:
    assert e2e._opcode_ok({20: 1, 30: 2, 31: 1, 34: 1}) is True
    assert e2e._opcode_ok({20: 1, 21: 1}) is False
    assert e2e._opcode_ok({20: 1, 37: 1}) is False
    assert e2e._opcode_ok({20: 1, 24: 1}) is False  # DIR outside baseline


def test_committed_success_fixture_stays_within_permitted_opcodes(e2e) -> None:
    payload = json.loads((FIXTURE_DIR / "scenario_success.json").read_text(encoding="utf-8"))
    counts = {int(k): v for k, v in payload["fake_opcode_counts"].items()}
    assert e2e._opcode_ok(counts) is True
    assert payload["provenance_tier"] == "simulated_verification"
    assert payload["ctl_knocks"] == 0
    assert payload["ok"] is True


def test_committed_summary_requires_all_scenarios_ok() -> None:
    summary = json.loads((FIXTURE_DIR / "summary.json").read_text(encoding="utf-8"))
    assert summary["boundary_ok"] is True
    assert summary["physical_contact"] is False
    assert summary["record_accepted_only_if_all_checks_true"] is True
    for name, row in summary["scenarios"].items():
        assert row["ok"] is True, name
    assert summary["scenarios"]["connection_failure"]["classification_kind"] == "not_attempted"
    assert summary["scenarios"]["interrupt"]["classification_kind"] == "conflicting_markers"
    assert summary["scenarios"]["nested_markers"]["classification_kind"] == "conflicting_markers"
    assert "af_vsock_residual" in summary


def test_hold_agreement_not_auto_true_from_refuse_alone(e2e) -> None:
    # refuse=True must not short-circuit agreement when session is not held.
    assert (
        e2e._hold_agreement(
            session_held=False,
            refuse_further=True,
            classification_detail="AMIGENT_TESTING_ERR=not_attempted x",
        )
        is False
    )
    assert (
        e2e._hold_agreement(
            session_held=True,
            refuse_further=True,
            classification_detail="AMIGENT_TESTING_ERR=not_attempted x",
        )
        is True
    )


def test_provider_terminated_requires_poll_exit(e2e) -> None:
    class _T:
        def __init__(self, code):
            self._code = code

        def poll(self):
            return self._code

    class _E:
        def __init__(self, code):
            self.transport = _T(code)

    assert e2e._provider_terminated(_E(0)) is True
    assert e2e._provider_terminated(_E(1)) is True
    assert e2e._provider_terminated(_E(None)) is False
    assert e2e._provider_terminated(object()) is False
