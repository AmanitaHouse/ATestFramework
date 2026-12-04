"""Increment 4 / R47–R49: isolated AmiGent admission, isolation, provenance."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from atestframework.adapt.amigent.adapter import (
    RestrictedAdapterError,
    RestrictedAmiGentDiscovery,
)
from atestframework.adapt.amigent.binding import TargetBinding
from atestframework.adapt.amigent.compatibility import RuntimeCompatibilityAssertions
from atestframework.adapt.amigent.failures import (
    FrameworkFailureKind,
    classify_provider_failure,
)
from atestframework.adapt.mcp.exchange import McpErrorKind
from atestframework.adapt.mcp.failure_contract import tool_error_requires_terminal_hold
from atestframework.adapt.mcp.isolated_amigent import (
    AuthorisedIsolatedAmiGentExchange,
    EXPECTED_INTERSECTION_TOOLS,
    PINNED_CANDIDATE_REVISION,
    PINNED_CANDIDATE_SRC_DIGEST,  # noqa: F401 — re-exported constant under test
    PINNED_CANDIDATE_TREE,
    build_isolated_amigent_env,
    compute_src_content_digest,
    expected_isolated_command,
    is_authorised_isolated_amigent_exchange,
    open_isolated_amigent_stdio_exchange,
    require_live_candidate_digest,
    validate_candidate_identity,
    validate_isolation_evidence,
    validate_isolated_amigent_launch,
)
from atestframework.adapt.mcp.isolation_boundary import set_boundary_assessment_hook
from atestframework.adapt.mcp.simulated import SimulatedMcpExchange, SimulatedScenario
from atestframework.adapt.mcp.stdio import StdioProcessTransport
from atestframework.capability.classification import CapabilityTier
from atestframework.disposition.store import DispositionStore

PIN = PINNED_CANDIDATE_REVISION
FAKE_NS = "net:[4026539999]"


@pytest.fixture(autouse=True)
def _clear_boundary_hook():
    set_boundary_assessment_hook(None)
    yield
    set_boundary_assessment_hook(None)


def _live_ok(**extra) -> dict:
    data = {
        "ok": True,
        "net_ns": FAKE_NS,
        "windows_cmd_blocked": True,
        "windows_interop_evidence": "exec_format_error",
        "non_loopback_interfaces": [],
        "loopback_bind": True,
        "ipv4_external_connect": "OSError:101",
        "ipv6_external_connect": "OSError:97",
        "confirmation_flag_only": False,
        "af_vsock_residual": "documented",
    }
    data.update(extra)
    return data


def _identity(tmp: Path) -> dict:
    pkg = tmp / "src" / "amigent" / "__init__.py"
    pkg.parent.mkdir(parents=True)
    pkg.write_text("__version__='1.5.0'\n", encoding="utf-8")
    py = tmp / "venv" / "bin" / "python"
    py.parent.mkdir(parents=True)
    py.write_text("#!/bin/sh\n", encoding="utf-8")
    return {
        "source_revision": PIN,
        "source_tree": PINNED_CANDIDATE_TREE,
        "src_content_digest": PINNED_CANDIDATE_SRC_DIGEST,
        "source_status": "clean",
        "has_amiga_baseline": True,
        "testing_contains_baseline": True,
        "intersection_tools": sorted(EXPECTED_INTERSECTION_TOOLS),
        "executable": str(py),
        "candidate_python": str(py),
        "package_file": str(pkg.resolve()),
        "package_version": "1.5.0",
        "mcp_version": "1.30.0",
    }


def _isolation() -> dict:
    return {
        "enforced_non_loopback_block": True,
        "gate_result": "pass",
        "confirmation_flag_only": False,
        "mechanism": {"name": "linux_unprivileged_user_mount_net_namespaces"},
        "runtime_boundary_check": _live_ok(),
    }


def test_isolation_evidence_requires_runtime_boundary() -> None:
    with pytest.raises(PermissionError, match="enforced_non_loopback_block"):
        validate_isolation_evidence({"enforced_non_loopback_block": False})
    with pytest.raises(PermissionError, match="runtime_boundary_check"):
        validate_isolation_evidence(
            {
                "enforced_non_loopback_block": True,
                "gate_result": "pass",
                "confirmation_flag_only": False,
            }
        )
    with pytest.raises(PermissionError, match="windows_cmd_blocked"):
        validate_isolation_evidence(
            {
                "enforced_non_loopback_block": True,
                "gate_result": "pass",
                "runtime_boundary_check": _live_ok(windows_cmd_blocked=False),
            }
        )
    validate_isolation_evidence(_isolation())


def test_historical_isolation_refused_without_matching_live_ns(tmp_path: Path) -> None:
    set_boundary_assessment_hook(lambda: _live_ok(net_ns="net:[different]"))
    identity = _identity(tmp_path)
    isolation = _isolation()  # recorded FAKE_NS
    env = build_isolated_amigent_env(
        identity=identity,
        xdg_config_home=tmp_path / "xdg",
        screen_port=1,
        ctl_port=2,
        key="k",
    )
    with pytest.raises(PermissionError, match="net_ns|namespace|stale|mismatch"):
        validate_isolated_amigent_launch(
            expected_isolated_command(identity),
            env,
            identity=identity,
            isolation=isolation,
        )


def test_env_flag_alone_not_sufficient() -> None:
    from atestframework.adapt.mcp.isolation_boundary import assess_runtime_isolation_boundary

    set_boundary_assessment_hook(
        lambda: {
            "ok": False,
            "error": "boundary_checks_failed",
            "env_flag_ATEST_ALREADY_ISOLATED": "1",
            "windows_cmd_blocked": False,
            "net_ns": FAKE_NS,
            "confirmation_flag_only": False,
        }
    )
    live = assess_runtime_isolation_boundary()
    assert live["ok"] is False
    assert live.get("env_flag_ATEST_ALREADY_ISOLATED") == "1"


def test_timeout_not_accepted_as_windows_block_evidence() -> None:
    """Document contract: timeout evidence string must not yield ok boundary."""
    set_boundary_assessment_hook(
        lambda: _live_ok(
            ok=False,
            windows_cmd_blocked=False,
            windows_interop_evidence="timeout_is_not_proof_of_blocked_interop",
            error="boundary_checks_failed",
        )
    )
    from atestframework.adapt.mcp.isolation_boundary import require_current_isolation

    with pytest.raises(PermissionError, match="windows_cmd_blocked|boundary"):
        require_current_isolation()


def test_candidate_identity_requires_tree_and_digest(tmp_path: Path) -> None:
    identity = _identity(tmp_path)
    validate_candidate_identity(identity)
    with pytest.raises(PermissionError, match="source_revision"):
        validate_candidate_identity(dict(identity, source_revision="deadbeef"))
    with pytest.raises(PermissionError, match="source_tree"):
        validate_candidate_identity(dict(identity, source_tree="0" * 40))
    with pytest.raises(PermissionError, match="src_content_digest"):
        validate_candidate_identity(dict(identity, src_content_digest="0" * 64))
    with pytest.raises(PermissionError, match="intersection_tools"):
        validate_candidate_identity(
            dict(identity, intersection_tools=["amiga_baseline"])
        )


def test_factory_has_no_revision_override_parameter() -> None:
    import inspect

    from atestframework.adapt.mcp import isolated_amigent as mod

    params = inspect.signature(mod.open_isolated_amigent_stdio_exchange).parameters
    assert "expected_revision" not in params


def test_forged_isolated_exchange_refused(tmp_path: Path) -> None:
    set_boundary_assessment_hook(lambda: _live_ok())
    identity = _identity(tmp_path)
    transport = StdioProcessTransport(
        command=expected_isolated_command(identity),
        env=build_isolated_amigent_env(
            identity=identity,
            xdg_config_home=tmp_path / "xdg",
            screen_port=1,
            ctl_port=2,
            key="k",
        ),
    )
    with pytest.raises(PermissionError, match="open_isolated_amigent_stdio_exchange"):
        AuthorisedIsolatedAmiGentExchange(transport=transport, _seal=object())


def test_launch_validation_protects_env(tmp_path: Path) -> None:
    set_boundary_assessment_hook(lambda: _live_ok())
    identity = _identity(tmp_path)
    isolation = _isolation()
    xdg = tmp_path / "xdg"
    env = build_isolated_amigent_env(
        identity=identity,
        xdg_config_home=xdg,
        screen_port=9,
        ctl_port=10,
        key="verify-only",
        extra={
            "AMIGENT_TESTING": "0",
            "PYTHONPATH": "/evil",
            "PYTHONHOME": "/evil-home",
            "VIRTUAL_ENV": "/evil-venv",
            "AMIGENT_CONFIG": "/prod/config",
            "ATEST_ALLOW_PRODUCTION_ROSTER": "1",
            "AMIGENT_HOST": "8.8.8.8",
            "AMIGENT_KEY": "prod-key",
        },
    )
    assert env["AMIGENT_TESTING"] == "1"
    assert env["AMIGENT_HOST"] == "127.0.0.1"
    assert env["AMIGENT_KEY"] == "verify-only"
    assert "/evil" not in env["PYTHONPATH"]
    assert "PYTHONHOME" not in env
    assert "VIRTUAL_ENV" not in env
    assert "AMIGENT_CONFIG" not in env
    assert "ATEST_ALLOW_PRODUCTION_ROSTER" not in env
    validate_isolated_amigent_launch(
        expected_isolated_command(identity),
        env,
        identity=identity,
        isolation=isolation,
        expected_xdg_config_home=xdg,
    )


def test_incompatible_interpreter_environment_refused(tmp_path: Path) -> None:
    set_boundary_assessment_hook(lambda: _live_ok())
    identity = _identity(tmp_path)
    isolation = _isolation()
    env = build_isolated_amigent_env(
        identity=identity,
        xdg_config_home=tmp_path / "xdg",
        screen_port=1,
        ctl_port=2,
        key="k",
    )
    env["PYTHONPATH"] = str(tmp_path / "other-src") + os.pathsep + env["PYTHONPATH"]
    with pytest.raises(PermissionError, match="PYTHONPATH"):
        validate_isolated_amigent_launch(
            expected_isolated_command(identity),
            env,
            identity=identity,
            isolation=isolation,
        )
    env2 = build_isolated_amigent_env(
        identity=identity,
        xdg_config_home=tmp_path / "xdg",
        screen_port=1,
        ctl_port=2,
        key="k",
    )
    env2["PYTHONHOME"] = str(tmp_path / "wrong-python")
    with pytest.raises(PermissionError, match="PYTHONHOME|runtime|production"):
        validate_isolated_amigent_launch(
            expected_isolated_command(identity),
            env2,
            identity=identity,
            isolation=isolation,
        )
    other = tmp_path / "other-python"
    other.write_text("#!/bin/sh\n", encoding="utf-8")
    with pytest.raises(PermissionError, match="interpreter|command"):
        validate_isolated_amigent_launch(
            [str(other), "-m", "amigent.server"],
            build_isolated_amigent_env(
                identity=identity,
                xdg_config_home=tmp_path / "xdg",
                screen_port=1,
                ctl_port=2,
                key="k",
            ),
            identity=identity,
            isolation=isolation,
        )


def test_open_isolated_requires_live_boundary(tmp_path: Path) -> None:
    set_boundary_assessment_hook(lambda: _live_ok())
    identity = _identity(tmp_path)
    isolation = _isolation()
    id_path = tmp_path / "identity.json"
    iso_path = tmp_path / "isolation.json"
    id_path.write_text(json.dumps(identity), encoding="utf-8")
    iso_path.write_text(json.dumps(isolation), encoding="utf-8")
    # Stub tree digest ≠ pin; monkeypatch only for authorised construction tests.
    import atestframework.adapt.mcp.isolated_amigent as mod

    real_compute = mod.compute_src_content_digest
    mod.compute_src_content_digest = lambda _src: PINNED_CANDIDATE_SRC_DIGEST
    try:
        exchange = open_isolated_amigent_stdio_exchange(
            identity_path=id_path,
            isolation_path=iso_path,
            xdg_config_home=tmp_path / "xdg",
            screen_port=1,
            ctl_port=2,
            key="k",
            start=False,
        )
        assert is_authorised_isolated_amigent_exchange(exchange)
    finally:
        mod.compute_src_content_digest = real_compute


def test_missing_source_tree_refuses_admission(tmp_path: Path) -> None:
    set_boundary_assessment_hook(lambda: _live_ok())
    identity = _identity(tmp_path)
    isolation = _isolation()
    # Remove the package tree after recording identity.
    pkg = Path(identity["package_file"])
    for path in sorted(pkg.parent.parent.rglob("*"), reverse=True):
        if path.is_file():
            path.unlink()
        elif path.is_dir():
            path.rmdir()
    pkg.parent.parent.rmdir()
    id_path = tmp_path / "identity.json"
    iso_path = tmp_path / "isolation.json"
    id_path.write_text(json.dumps(identity), encoding="utf-8")
    iso_path.write_text(json.dumps(isolation), encoding="utf-8")
    with pytest.raises(PermissionError, match="missing|digest|src"):
        open_isolated_amigent_stdio_exchange(
            identity_path=id_path,
            isolation_path=iso_path,
            xdg_config_home=tmp_path / "xdg",
            screen_port=1,
            ctl_port=2,
            key="k",
            start=False,
        )


def test_changed_source_refuses_admission(tmp_path: Path) -> None:
    set_boundary_assessment_hook(lambda: _live_ok())
    identity = _identity(tmp_path)
    isolation = _isolation()
    # Live stub digest cannot match the fixed pin.
    assert compute_src_content_digest(tmp_path) != PINNED_CANDIDATE_SRC_DIGEST
    with pytest.raises(PermissionError, match="digest|pin|match"):
        require_live_candidate_digest(
            tmp_path, identity_digest=PINNED_CANDIDATE_SRC_DIGEST
        )
    id_path = tmp_path / "identity.json"
    iso_path = tmp_path / "isolation.json"
    id_path.write_text(json.dumps(identity), encoding="utf-8")
    iso_path.write_text(json.dumps(isolation), encoding="utf-8")
    with pytest.raises(PermissionError, match="digest|pin|match"):
        open_isolated_amigent_stdio_exchange(
            identity_path=id_path,
            isolation_path=iso_path,
            xdg_config_home=tmp_path / "xdg",
            screen_port=1,
            ctl_port=2,
            key="k",
            start=False,
        )


def test_unreadable_source_refuses_admission(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    set_boundary_assessment_hook(lambda: _live_ok())
    identity = _identity(tmp_path)
    isolation = _isolation()
    id_path = tmp_path / "identity.json"
    iso_path = tmp_path / "isolation.json"
    id_path.write_text(json.dumps(identity), encoding="utf-8")
    iso_path.write_text(json.dumps(isolation), encoding="utf-8")

    def _boom(self: Path) -> bytes:
        raise OSError("permission denied")

    monkeypatch.setattr(Path, "read_bytes", _boom)
    with pytest.raises(PermissionError, match="unreadable|digest|src"):
        open_isolated_amigent_stdio_exchange(
            identity_path=id_path,
            isolation_path=iso_path,
            xdg_config_home=tmp_path / "xdg",
            screen_port=1,
            ctl_port=2,
            key="k",
            start=False,
        )


def test_digest_none_suppression_removed(tmp_path: Path) -> None:
    """Inability to compute live digest must refuse — not assign digest=None."""
    set_boundary_assessment_hook(lambda: _live_ok())
    identity = _identity(tmp_path)
    isolation = _isolation()
    id_path = tmp_path / "identity.json"
    iso_path = tmp_path / "isolation.json"
    id_path.write_text(json.dumps(identity), encoding="utf-8")
    iso_path.write_text(json.dumps(isolation), encoding="utf-8")
    import atestframework.adapt.mcp.isolated_amigent as mod

    real = mod.compute_src_content_digest

    def _fail(_src: object) -> str:
        raise PermissionError("candidate src tree missing: synthetic")

    mod.compute_src_content_digest = _fail  # type: ignore[assignment]
    try:
        with pytest.raises(PermissionError, match="missing|digest|src"):
            open_isolated_amigent_stdio_exchange(
                identity_path=id_path,
                isolation_path=iso_path,
                xdg_config_home=tmp_path / "xdg",
                screen_port=1,
                ctl_port=2,
                key="k",
                start=False,
            )
    finally:
        mod.compute_src_content_digest = real


def test_conflicting_marker_beyond_brief_limit_not_dropped() -> None:
    padding = "x" * 480
    message = (
        "AMIGENT_TESTING_ERR=uncertain_completion early-loss "
        + padding
        + " trailing AMIGENT_TESTING_ERR=unsupported after-limit"
    )
    assert len(message) > 500
    brief = message[:500] + "…[detail truncated]"
    truncated_cls = classify_provider_failure(
        brief, error_kind=McpErrorKind.TOOL_ERROR
    )
    assert truncated_cls.kind is FrameworkFailureKind.UNCERTAIN_COMPLETION
    full_cls = classify_provider_failure(message, error_kind=McpErrorKind.TOOL_ERROR)
    assert full_cls.kind is FrameworkFailureKind.CONFLICTING_MARKERS
    assert full_cls.refuse_further_ordinary_ops
    assert tool_error_requires_terminal_hold(message) is True


def test_session_and_adapter_hold_agree_on_markers() -> None:
    cases = [
        ("AMIGENT_TESTING_ERR=uncertain_completion x", True, FrameworkFailureKind.UNCERTAIN_COMPLETION),
        ("AMIGENT_TESTING_ERR=not_attempted x", True, FrameworkFailureKind.NOT_ATTEMPTED),
        ("AMIGENT_TESTING_ERR=held x", True, FrameworkFailureKind.HELD),
        ("AMIGENT_TESTING_ERR=unsupported x", False, FrameworkFailureKind.UNSUPPORTED),
        (
            "AMIGENT_READ_ONLY: amiga_exec is not offered by this server",
            False,
            FrameworkFailureKind.ORDINARY_REFUSAL,
        ),
        (
            "AMIGENT_TESTING_ERR=uncertain_completion and AMIGENT_TESTING_ERR=held",
            True,
            FrameworkFailureKind.CONFLICTING_MARKERS,
        ),
        ("AMIGENT_TESTING_ERR=", True, FrameworkFailureKind.MALFORMED_MARKER),
        ("mystery failure", True, FrameworkFailureKind.UNKNOWN_AMBIGUOUS),
    ]
    for text, expect_hold, expect_kind in cases:
        hold = tool_error_requires_terminal_hold(text)
        cls = classify_provider_failure(text, error_kind=McpErrorKind.TOOL_ERROR)
        assert hold is expect_hold, text
        assert cls.refuse_further_ordinary_ops is expect_hold, text
        assert cls.kind is expect_kind, text


def test_adapter_classifies_full_text_before_brief(tmp_path: Path) -> None:
    padding = "y" * 480
    message = (
        "AMIGENT_TESTING_ERR=not_attempted before "
        + padding
        + " later AMIGENT_TESTING_ERR=uncertain_completion after"
    )
    store = DispositionStore(tmp_path / "disp")
    scenario = SimulatedScenario(
        baseline_error=message,
        require_machine_selector="SimBox",
    )
    adapter = RestrictedAmiGentDiscovery(
        exchange=SimulatedMcpExchange(scenario),
        store=store,
        binding=TargetBinding(
            framework_target_id="sim-box",
            machine_selector="SimBox",
            expected_roster_id="amiga-sim",
        ),
    )
    with pytest.raises(RestrictedAdapterError) as raised:
        adapter.discover_baseline()
    assert raised.value.classification is not None
    assert raised.value.classification.kind is FrameworkFailureKind.CONFLICTING_MARKERS
    assert len(raised.value.classification.detail) <= 520


def test_isolated_baseline_provenance_ignores_elevated_claim_tier(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R49: RuntimeCompatibilityAssertions cannot elevate FakeAmiga baseline."""
    set_boundary_assessment_hook(lambda: _live_ok())
    identity = _identity(tmp_path)
    isolation = _isolation()
    id_path = tmp_path / "identity.json"
    iso_path = tmp_path / "isolation.json"
    id_path.write_text(json.dumps(identity), encoding="utf-8")
    iso_path.write_text(json.dumps(isolation), encoding="utf-8")

    import atestframework.adapt.mcp.isolated_amigent as mod

    monkeypatch.setattr(mod, "compute_src_content_digest", lambda _s: PINNED_CANDIDATE_SRC_DIGEST)
    exchange = open_isolated_amigent_stdio_exchange(
        identity_path=id_path,
        isolation_path=iso_path,
        xdg_config_home=tmp_path / "xdg",
        screen_port=1,
        ctl_port=2,
        key="k",
        start=False,
    )
    adapter = RestrictedAmiGentDiscovery(
        exchange=exchange,
        store=DispositionStore(tmp_path / "disp"),
        binding=TargetBinding(
            framework_target_id="sim-box",
            machine_selector="SimBox",
            expected_roster_id="amiga-sim",
        ),
        runtime_assertions=RuntimeCompatibilityAssertions(
            testing_comms_behaviour=True,
            restricted_profile=True,
            claim_tier=CapabilityTier.OBSERVED,
        ),
    )
    assert adapter._provenance_tier() is CapabilityTier.SIMULATED_VERIFICATION

    adapter2 = RestrictedAmiGentDiscovery(
        exchange=exchange,
        store=DispositionStore(tmp_path / "disp2"),
        binding=TargetBinding(
            framework_target_id="sim-box",
            machine_selector="SimBox",
            expected_roster_id="amiga-sim",
        ),
        runtime_assertions=RuntimeCompatibilityAssertions(
            testing_comms_behaviour=True,
            restricted_profile=True,
            claim_tier=CapabilityTier.EXPOSED,
        ),
    )
    assert adapter2._provenance_tier() is CapabilityTier.SIMULATED_VERIFICATION
