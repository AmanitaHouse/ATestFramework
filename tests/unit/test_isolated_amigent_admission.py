"""Increment 4: isolated AmiGent admission + classification consistency."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from atestframework.adapt.amigent.adapter import RestrictedAmiGentDiscovery
from atestframework.adapt.amigent.binding import TargetBinding
from atestframework.adapt.amigent.failures import (
    FrameworkFailureKind,
    classify_provider_failure,
)
from atestframework.adapt.mcp.exchange import McpErrorKind
from atestframework.adapt.mcp.failure_contract import tool_error_requires_terminal_hold
from atestframework.adapt.mcp.isolated_amigent import (
    AuthorisedIsolatedAmiGentExchange,
    PINNED_CANDIDATE_REVISION,
    build_isolated_amigent_env,
    expected_isolated_command,
    is_authorised_isolated_amigent_exchange,
    open_isolated_amigent_stdio_exchange,
    validate_candidate_identity,
    validate_isolation_evidence,
    validate_isolated_amigent_launch,
)
from atestframework.adapt.mcp.stdio import StdioProcessTransport
from atestframework.disposition.store import DispositionStore


PIN = PINNED_CANDIDATE_REVISION


def _identity(tmp: Path) -> dict:
    pkg = tmp / "src" / "amigent" / "__init__.py"
    pkg.parent.mkdir(parents=True)
    pkg.write_text("__version__='1.5.0'\n", encoding="utf-8")
    py = tmp / "venv" / "bin" / "python"
    py.parent.mkdir(parents=True)
    py.write_text("#!/bin/sh\n", encoding="utf-8")
    return {
        "source_revision": PIN,
        "source_status": "clean",
        "has_amiga_baseline": True,
        "testing_contains_baseline": True,
        "intersection_tools": ["amiga_baseline"],
        "executable": str(py.resolve()),
        "candidate_python": str(py.resolve()),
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
    }


def test_isolation_evidence_requires_enforced_block() -> None:
    with pytest.raises(PermissionError, match="enforced_non_loopback_block"):
        validate_isolation_evidence(
            {
                "enforced_non_loopback_block": False,
                "gate_result": "pass",
            }
        )
    with pytest.raises(PermissionError, match="confirmation_flag_only"):
        validate_isolation_evidence(
            {
                "enforced_non_loopback_block": True,
                "confirmation_flag_only": True,
            }
        )
    validate_isolation_evidence(_isolation())


def test_candidate_identity_requires_pin(tmp_path: Path) -> None:
    identity = _identity(tmp_path)
    validate_candidate_identity(identity)
    bad = dict(identity, source_revision="deadbeef")
    with pytest.raises(PermissionError, match="source_revision"):
        validate_candidate_identity(bad)


def test_forged_isolated_exchange_refused(tmp_path: Path) -> None:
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
    identity = _identity(tmp_path)
    isolation = _isolation()
    env = build_isolated_amigent_env(
        identity=identity,
        xdg_config_home=tmp_path / "xdg",
        screen_port=9,
        ctl_port=10,
        key="verify-only",
        extra={"AMIGENT_TESTING": "0", "PYTHONPATH": "/evil"},
    )
    assert env["AMIGENT_TESTING"] == "1"
    assert "/evil" not in env["PYTHONPATH"]
    validate_isolated_amigent_launch(
        expected_isolated_command(identity),
        env,
        identity=identity,
        isolation=isolation,
    )
    bad_env = dict(env, AMIGENT_HOST="192.168.1.50")
    with pytest.raises(PermissionError, match="loopback"):
        validate_isolated_amigent_launch(
            expected_isolated_command(identity),
            bad_env,
            identity=identity,
            isolation=isolation,
        )


def test_open_isolated_requires_records(tmp_path: Path) -> None:
    identity = _identity(tmp_path)
    isolation = _isolation()
    id_path = tmp_path / "identity.json"
    iso_path = tmp_path / "isolation.json"
    id_path.write_text(json.dumps(identity), encoding="utf-8")
    iso_path.write_text(json.dumps(isolation), encoding="utf-8")
    # Do not start — candidate binary is a stub.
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
    assert exchange.authorised_isolated_amigent


def test_conflicting_marker_beyond_brief_limit_not_dropped() -> None:
    """Later conflicting marker past the 500-char diagnostic limit must classify."""
    padding = "x" * 480
    # uncertain early, unsupported after the brief window.
    message = (
        "AMIGENT_TESTING_ERR=uncertain_completion early-loss "
        + padding
        + " trailing AMIGENT_TESTING_ERR=unsupported after-limit"
    )
    assert len(message) > 500
    brief = message[:500] + "…[detail truncated]"
    # Truncation alone would keep only uncertain → wrong kind.
    truncated_cls = classify_provider_failure(
        brief, error_kind=McpErrorKind.TOOL_ERROR
    )
    assert truncated_cls.kind is FrameworkFailureKind.UNCERTAIN_COMPLETION
    full_cls = classify_provider_failure(message, error_kind=McpErrorKind.TOOL_ERROR)
    assert full_cls.kind is FrameworkFailureKind.CONFLICTING_MARKERS
    assert full_cls.refuse_further_ordinary_ops
    assert tool_error_requires_terminal_hold(message) is True
    assert tool_error_requires_terminal_hold(brief) is True  # uncertain still holds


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
        ("AMIGENT_TESTING_ERR=uncertain_completion and AMIGENT_TESTING_ERR=held", True, FrameworkFailureKind.CONFLICTING_MARKERS),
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
    """Adapter must not classify a pre-truncated diagnostic string."""
    from atestframework.adapt.amigent.adapter import RestrictedAdapterError
    from atestframework.adapt.mcp.simulated import SimulatedMcpExchange, SimulatedScenario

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
    exchange = SimulatedMcpExchange(scenario)
    adapter = RestrictedAmiGentDiscovery(
        exchange=exchange,
        store=store,
        binding=TargetBinding(
            framework_target_id="sim-box",
            machine_selector="SimBox",
            expected_roster_id="amiga-sim",
        ),
    )
    with pytest.raises(RestrictedAdapterError) as raised:
        adapter.discover_baseline()
    err = raised.value
    assert err.classification is not None
    assert err.classification.kind is FrameworkFailureKind.CONFLICTING_MARKERS
    # Durable reason is briefed but kind preserved.
    assert len(err.classification.detail) <= 520
