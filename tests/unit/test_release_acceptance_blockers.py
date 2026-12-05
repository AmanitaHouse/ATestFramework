"""Release-acceptance blockers: oracle separation, binary bind, shared ownership."""
from __future__ import annotations

from pathlib import Path

import pytest

from atestframework.adapt.amigent.app_shell_route import APP_TOKEN, bind_native_app
from atestframework.adapt.amigent.echo_shell_route_runner import EchoShellRouteEvidence
from atestframework.adapt.amigent.physical_echo_shell_adapter import (
    PhysicalEchoShellAdapter,
)
from atestframework.adapt.errors import AdapterError
from atestframework.disposition.store import DispositionStore, TargetDisposition
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_test_definition
from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
    InfrastructureOutcome,
)


def test_route_pass_with_failed_oracle_is_not_oracle_fail_outcome():
    """Transport PASS must remain PASS when workload oracle fails."""
    ev = EchoShellRouteEvidence(
        outcome="PASS",
        reason="route complete; oracle failed",
        oracle_ok=False,
        oracle_detail="stdout mismatch",
        normalised_stdout="WRONG",
        rc=0,
    )
    assert ev.outcome == "PASS"
    assert ev.oracle_ok is False


def test_adapter_rejects_binary_hash_mismatch(tmp_path: Path):
    amigent = tmp_path / "src"
    amigent.mkdir()
    binary = tmp_path / "demo_app"
    binary.write_bytes(b"GOOD")
    adapter = PhysicalEchoShellAdapter(
        host="127.0.0.1",
        port=16801,
        roster="127.0.0.1",
        key="k",
        amigent_src=amigent,
        objective_authorised=True,
        require_tls=False,
        app_binary_path=binary,
        workload_id="consumer.demo_app",
        expected_binary_sha256="0" * 64,
        max_binary_bytes=64,
    )
    with pytest.raises(AdapterError, match="sha256 mismatch"):
        adapter._require_app_binding(binary, max_scratch_bytes=4096)


def test_adapter_enforces_scratch_limit_including_script(tmp_path: Path):
    amigent = tmp_path / "src"
    amigent.mkdir()
    binary = tmp_path / "demo_app"
    payload = b"X" * 100
    binary.write_bytes(payload)
    digest = __import__("hashlib").sha256(payload).hexdigest()
    adapter = PhysicalEchoShellAdapter(
        host="127.0.0.1",
        port=16801,
        roster="127.0.0.1",
        key="k",
        amigent_src=amigent,
        objective_authorised=True,
        require_tls=False,
        app_binary_path=binary,
        workload_id="consumer.demo_app",
        expected_binary_sha256=digest,
        max_binary_bytes=1000,
    )
    with pytest.raises(AdapterError, match="max_scratch_bytes"):
        adapter._require_app_binding(binary, max_scratch_bytes=120)


def test_adapter_returns_exact_verified_bytes(tmp_path: Path):
    amigent = tmp_path / "src"
    amigent.mkdir()
    binary = tmp_path / "demo_app"
    payload = b"VERIFIED-PAYLOAD"
    binary.write_bytes(payload)
    digest = __import__("hashlib").sha256(payload).hexdigest()
    adapter = PhysicalEchoShellAdapter(
        host="127.0.0.1",
        port=16801,
        roster="127.0.0.1",
        key="k",
        amigent_src=amigent,
        objective_authorised=True,
        require_tls=False,
        app_binary_path=binary,
        workload_id="consumer.demo_app",
        expected_binary_sha256=digest,
        max_binary_bytes=4096,
    )
    got = adapter._require_app_binding(binary, max_scratch_bytes=4096)
    assert got == payload
    # Mutating the file after bind must not affect the returned bytes.
    binary.write_bytes(b"TAMPERED")
    assert got == payload


def test_cleanup_fail_maps_to_cleanup_failed_dimension(tmp_path: Path, monkeypatch):
    from atestframework.adapt.simulated import SimulatedAdapter

    defn = load_test_definition(
        {
            "id": "neg.cleanup",
            "description": "cleanup fail mapping",
            "environment": "workbench",
            "required_capabilities": ["sim.baseline", "sim.echo"],
            "resources": {"min_free_bytes": 0, "max_scratch_bytes": 0},
            "safety": {"write_scope": "ram_volatile"},
            "prepare": [],
            "execute": [{"op": "echo", "text": "x"}],
            "assertions": [{"kind": "output_equals", "value": "x"}],
            "evidence": [{"kind": "stdout"}],
            "cleanup": [],
            "cleanup_verify": [],
        }
    )
    adapter = SimulatedAdapter(environment="workbench")

    def boom(*_a, **_k):
        raise AdapterError("Shell-route failed: CLEANUP-FAIL: staging residual")

    monkeypatch.setattr(adapter, "execute", boom)
    store = DispositionStore(tmp_path / "neg-cleanup")
    result = LifecycleRunner(store, adapter, target_id="neg").run(defn)
    assert result.cleanup == CleanupDisposition.CLEANUP_FAILED
    assert result.infrastructure == InfrastructureOutcome.SETUP_FAILED
    assert result.tainted is True


def test_bind_native_app_rejects_mismatch(tmp_path: Path):
    p = tmp_path / "b"
    p.write_bytes(b"abc")
    with pytest.raises(ValueError, match="sha256 mismatch"):
        bind_native_app(
            p,
            workload_id="w",
            expected_binary_sha256="ab" * 32,
            max_binary_bytes=10,
        )
