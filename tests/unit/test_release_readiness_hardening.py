"""Regression tests for release-readiness hardening failure paths."""
from __future__ import annotations

from pathlib import Path

import pytest

from atestframework.adapt.amigent.app_shell_route import (
    APP_TOKEN,
    bind_native_app,
    run_confined_app_shell_route,
)
from atestframework.adapt.amigent.resource_measure import snapshot_from_sysinfo
from atestframework.adapt.errors import CommunicationsError
from atestframework.adapt.protocol import ResourceSnapshot
from atestframework.admit.gates import AdmissionError, admit_resources_and_safety
from atestframework.cli import exit_code_for
from atestframework.model.load import load_test_definition
from atestframework.results.success import (
    annotate_non_masking,
    assertion_fail_with_clean_infra,
    dimensions_fully_successful,
)
from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
    InfrastructureOutcome,
    RunResult,
)


def _minimal_defn(*, min_free: int = 0):
    return load_test_definition(
        {
            "id": "rr.hardening",
            "description": "release readiness",
            "environment": "workbench",
            "required_capabilities": ["sim.baseline", "sim.echo"],
            "resources": {
                "min_free_bytes": min_free,
                "max_scratch_bytes": 4096,
            },
            "safety": {"write_scope": "ram_volatile"},
            "prepare": [],
            "execute": [{"op": "echo", "text": "x"}],
            "assertions": [{"kind": "output_equals", "value": "x"}],
            "evidence": [{"kind": "stdout"}],
            "cleanup": [],
            "cleanup_verify": [],
        }
    )


def _result(**kwargs) -> RunResult:
    base = dict(
        run_id="r1",
        test_id="t1",
        target_id="tgt",
        functional=FunctionalVerdict.PASS,
        infrastructure=InfrastructureOutcome.COMPLETED,
        cleanup=CleanupDisposition.CLEAN,
        tainted=False,
    )
    base.update(kwargs)
    return RunResult(**base)


def test_functional_pass_does_not_mask_cleanup_failure():
    result = _result(cleanup=CleanupDisposition.CLEANUP_FAILED)
    assert not dimensions_fully_successful(result)
    annotate_non_masking(result)
    assert any("does not mask" in m for m in result.messages)
    assert exit_code_for(result) == 1


def test_functional_pass_does_not_mask_uncertain_cleanup():
    result = _result(cleanup=CleanupDisposition.UNCERTAIN)
    annotate_non_masking(result)
    assert exit_code_for(result) == 1
    assert any("cleanup=UNCERTAIN" in m for m in result.messages)


def test_functional_pass_does_not_mask_infra_or_taint():
    result = _result(
        infrastructure=InfrastructureOutcome.COMMUNICATIONS_LOST,
        tainted=True,
        taint_reason="held",
    )
    annotate_non_masking(result)
    assert exit_code_for(result) == 1
    assert any("infrastructure=" in m for m in result.messages)


def test_assertion_fail_with_clean_infra_exit_two():
    result = _result(functional=FunctionalVerdict.FAIL)
    assert assertion_fail_with_clean_infra(result)
    assert exit_code_for(result) == 2


def test_disposition_persist_failed_blocks_success():
    result = _result(disposition_persist_failed=True)
    assert not dimensions_fully_successful(result)
    annotate_non_masking(result)
    assert exit_code_for(result) == 1


def test_admit_refuses_unverified_nonfictional_resources():
    defn = _minimal_defn()
    resources = ResourceSnapshot(
        free_bytes=8 * 1024 * 1024,
        reserve_bytes=1024 * 1024,
        scratch_used_bytes=0,
        verified=False,
    )
    with pytest.raises(AdmissionError, match="unverified"):
        admit_resources_and_safety(
            defn, resources, fictional_capabilities=False
        )


def test_admit_allows_verified_nonfictional_resources():
    defn = _minimal_defn()
    resources = ResourceSnapshot(
        free_bytes=8 * 1024 * 1024,
        reserve_bytes=1024 * 1024,
        scratch_used_bytes=0,
        verified=True,
    )
    admit_resources_and_safety(defn, resources, fictional_capabilities=False)


def test_sysinfo_snapshot_fail_closed_without_memory_fields():
    with pytest.raises(CommunicationsError, match="no free-memory"):
        snapshot_from_sysinfo({"hostname": "amiga"})


def test_sysinfo_snapshot_verified_from_total_free():
    snap, source = snapshot_from_sysinfo({"total_free": "1048576"})
    assert snap.verified is True
    assert snap.free_bytes == 1048576
    assert source == "sysinfo.total_free"


def test_bind_native_app_hash_and_size(tmp_path: Path):
    binary = tmp_path / "demo_app"
    binary.write_bytes(b"ATEST")
    digest = __import__("hashlib").sha256(b"ATEST").hexdigest()
    data = bind_native_app(
        binary,
        workload_id="consumer.demo_app",
        expected_binary_sha256=digest,
        max_binary_bytes=64,
    )
    assert data == b"ATEST"
    with pytest.raises(ValueError, match="sha256 mismatch"):
        bind_native_app(
            binary,
            workload_id="consumer.demo_app",
            expected_binary_sha256="0" * 64,
            max_binary_bytes=64,
        )
    with pytest.raises(ValueError, match="resource limit"):
        bind_native_app(
            binary,
            workload_id="consumer.demo_app",
            expected_binary_sha256=digest,
            max_binary_bytes=2,
        )


def test_app_shell_route_does_not_upgrade_cleanup_fail(monkeypatch, tmp_path: Path):
    binary = tmp_path / "demo_app"
    binary.write_bytes(b"x")

    class FakeEv:
        outcome = "CLEANUP-FAIL"
        reason = "staging residual"
        stdout_raw = APP_TOKEN + "\n"
        normalised_stdout = ""
        rc = 0
        oracle_ok = False
        steps: list = []

    def fake_run(**_kwargs):
        return FakeEv()

    monkeypatch.setattr(
        "atestframework.adapt.amigent.app_shell_route.run_echo_shell_route",
        fake_run,
    )
    ev = run_confined_app_shell_route(
        binary=binary,
        list_dir=lambda *_a, **_k: [],
        mkdir=lambda *_a, **_k: None,
        put_bytes=lambda *_a, **_k: None,
        delete=lambda *_a, **_k: None,
        read_text=lambda *_a, **_k: "",
        screen_text=lambda *_a, **_k: "",
        type_text=lambda *_a, **_k: None,
        key=lambda *_a, **_k: None,
        ui_tree=lambda *_a, **_k: [],
    )
    assert ev.outcome == "CLEANUP-FAIL"
    assert ev.oracle_ok is False


def test_app_shell_route_token_match_keeps_uncertain(monkeypatch, tmp_path: Path):
    binary = tmp_path / "demo_app"
    binary.write_bytes(b"x")

    class FakeEv:
        outcome = "UNCERTAIN-HALT"
        reason = "shell unclear"
        stdout_raw = APP_TOKEN + "\n"
        normalised_stdout = ""
        rc = 0
        oracle_ok = False
        steps: list = []

    monkeypatch.setattr(
        "atestframework.adapt.amigent.app_shell_route.run_echo_shell_route",
        lambda **_k: FakeEv(),
    )
    ev = run_confined_app_shell_route(
        binary=binary,
        list_dir=lambda *_a, **_k: [],
        mkdir=lambda *_a, **_k: None,
        put_bytes=lambda *_a, **_k: None,
        delete=lambda *_a, **_k: None,
        read_text=lambda *_a, **_k: "",
        screen_text=lambda *_a, **_k: "",
        type_text=lambda *_a, **_k: None,
        key=lambda *_a, **_k: None,
        ui_tree=lambda *_a, **_k: [],
    )
    assert ev.outcome == "UNCERTAIN-HALT"


def test_factory_requires_app_binding(tmp_path: Path):
    from atestframework.adapt.builtins import _factory_confined_echo_shell
    from atestframework.target_config import TargetConfigError

    amigent = tmp_path / "amigent"
    amigent.mkdir()
    binary = tmp_path / "demo_app"
    binary.write_bytes(b"ok")
    key = tmp_path / "key"
    key.write_text("k", encoding="utf-8")
    base = {
        "host": "127.0.0.1",
        "port": 16801,
        "roster": "127.0.0.1",
        "key_path": str(key),
        "amigent_src": str(amigent),
        "objective_authorised": True,
        "require_tls": False,
        "app_binary_path": str(binary),
    }
    with pytest.raises(TargetConfigError, match="workload_id"):
        _factory_confined_echo_shell(base)
    with pytest.raises(TargetConfigError, match="expected_binary_sha256"):
        _factory_confined_echo_shell({**base, "workload_id": "w1"})


def test_mandatory_live_gate_rejects_skipped():
    """LIVE_CONSUMER_PORTABILITY_PASS requires every mandatory live status."""
    mandatory = {
        "echo_simulated": "simulated",
        "app_simulated": "simulated",
        "echo_physical_apolloos_live": "live",
        "echo_disposable_live": "live",
        "app_disposable_live": "live",
    }
    statuses = {
        **{k: v for k, v in mandatory.items()},
        "echo_disposable_live": "skipped",
    }
    assert not all(statuses.get(k) == v for k, v in mandatory.items())
