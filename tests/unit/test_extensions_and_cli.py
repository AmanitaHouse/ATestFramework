"""Unit coverage for extension registration and CLI suite/adapter selection."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from atestframework.adapt.factory import create_adapter, list_adapters
from atestframework.cli import main as cli_main
from atestframework.disposition.store import DispositionStore
from atestframework.extensions.registry import (
    ExtensionError,
    clear_extensions,
    register_assertion,
    register_operation,
)
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_test_definition
from atestframework.results.types import FunctionalVerdict, InfrastructureOutcome
from atestframework.target_config import load_target_config
from atestframework.validate import ValidationError


@pytest.fixture(autouse=True)
def _clean_extensions():
    clear_extensions()
    yield
    clear_extensions()


def test_list_adapters_includes_simulated_and_isolated():
    assert "simulated" in list_adapters()
    assert "isolated_observation" in list_adapters()
    assert "disposable_amigaos_observation" in list_adapters()
    assert "confined_echo_shell" in list_adapters()


def test_register_custom_assertion_and_operation(tmp_path):
    def _validate(op, field):
        if "tag" not in op.args:
            raise ValueError(f"{field}: tag required")

    def _simulate(adapter, op, *, phase, max_scratch_bytes, cleanup_mode, outputs):
        adapter.last_output = f"TAG:{op.args['tag']}"
        adapter.last_rc = 0
        outputs.append(adapter.last_output)

    register_operation(
        "tag_echo",
        capability="consumer.tag_echo",
        validate=_validate,
        simulate=_simulate,
    )
    register_assertion(
        "output_startswith",
        evaluate=lambda spec, output, view, obs: (
            (True, "ok")
            if output.startswith(str(spec.args.get("value", "")))
            else (False, "prefix")
        ),
    )

    defn = load_test_definition(
        {
            "id": "ext.demo",
            "description": "extension demo",
            "environment": "cli_without_workbench",
            "required_capabilities": [
                "consumer.tag_echo",
                "sim.baseline",
            ],
            "resources": {"min_free_bytes": 0, "max_scratch_bytes": 0},
            "safety": {"write_scope": "none"},
            "prepare": [],
            "execute": [{"op": "tag_echo", "tag": "ABC"}],
            "assertions": [{"kind": "output_startswith", "value": "TAG:"}],
            "evidence": [{"kind": "stdout"}, {"kind": "baseline"}],
            "cleanup": [],
            "cleanup_verify": [],
        }
    )
    store = DispositionStore(tmp_path)
    result = LifecycleRunner(store, create_adapter("simulated"), target_id="t").run(defn)
    assert result.functional == FunctionalVerdict.PASS
    assert result.infrastructure == InfrastructureOutcome.COMPLETED


def test_cannot_override_builtin_assertion():
    with pytest.raises(ExtensionError):
        register_assertion(
            "output_equals",
            evaluate=lambda *a, **k: (True, "nope"),
        )


def test_unknown_assertion_still_rejected_without_registration():
    with pytest.raises(ValidationError, match="unknown assertion"):
        load_test_definition(
            {
                "id": "x",
                "description": "x",
                "environment": "cli_without_workbench",
                "required_capabilities": ["sim.echo", "sim.baseline"],
                "resources": {"min_free_bytes": 0, "max_scratch_bytes": 0},
                "safety": {"write_scope": "none"},
                "prepare": [],
                "execute": [{"op": "noop"}],
                "assertions": [{"kind": "custom_suite_oracle", "value": 1}],
                "evidence": [],
                "cleanup": [],
                "cleanup_verify": [],
            }
        )


def test_cli_suite_and_adapter_selection(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "a.json").write_text(
        json.dumps(
            {
                "id": "cli.a",
                "description": "a",
                "environment": "cli_without_workbench",
                "required_capabilities": [
                    "sim.echo",
                    "sim.filesystem",
                    "sim.baseline",
                    "sim.cleanup",
                ],
                "resources": {"min_free_bytes": 1024, "max_scratch_bytes": 4096},
                "safety": {"write_scope": "ram_volatile"},
                "prepare": [{"op": "mkdir", "path": "RAM:atest/cli/"}],
                "execute": [{"op": "echo", "text": "ok"}],
                "assertions": [{"kind": "output_equals", "value": "ok"}],
                "evidence": [{"kind": "stdout"}, {"kind": "baseline"}],
                "cleanup": [{"op": "rmdir", "path": "RAM:atest/cli/"}],
                "cleanup_verify": [
                    {"kind": "path_absent", "path": "RAM:atest/cli/"},
                    {"kind": "memory_restored"},
                ],
            }
        ),
        encoding="utf-8",
    )
    manifest = tmp_path / "suite.manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "id": "cli.suite",
                "tests": ["tests/a.json"],
                "expected": {"cli.a": {"functional": "PASS"}},
            }
        ),
        encoding="utf-8",
    )
    target = tmp_path / "target.json"
    target.write_text(
        json.dumps({"adapter": "simulated", "target_id": "sim-cli"}),
        encoding="utf-8",
    )
    rc = cli_main(
        [
            "suite",
            str(manifest),
            "--target-config",
            str(target),
            "--state-dir",
            str(tmp_path / "state"),
        ]
    )
    assert rc == 0


def test_target_config_defers_unknown_adapter_to_create():
    # Unknown adapters are validated at create_adapter so extensions can register.
    cfg = load_target_config(None)
    assert cfg.adapter == "simulated"
    with pytest.raises(Exception, match="unknown adapter"):
        create_adapter("nope_not_registered")


def test_confined_echo_requires_explicit_authorisation_and_key_path(tmp_path):
    from atestframework.adapt.builtins import ensure_builtin_adapters
    from atestframework.adapt.registry import clear_adapter_registry
    from atestframework.target_config import TargetConfigError

    clear_adapter_registry()
    ensure_builtin_adapters(force=True)
    key = tmp_path / "key"
    key.write_text("secret-material\n", encoding="utf-8")
    ami = tmp_path / "ami"
    ami.mkdir()
    with pytest.raises(TargetConfigError, match="key_path|key_env|key"):
        create_adapter(
            "confined_echo_shell",
            options={
                "host": "127.0.0.1",
                "port": 16801,
                "roster": "127.0.0.1",
                "amigent_src": str(ami),
                "objective_authorised": True,
            },
        )
    adapter = create_adapter(
        "confined_echo_shell",
        options={
            "host": "127.0.0.1",
            "port": 16801,
            "roster": "127.0.0.1",
            "key_path": str(key),
            "amigent_src": str(ami),
        },
    )
    assert adapter.objective_authorised is False
    assert adapter.physical_contact_allowed() is False
    assert adapter.key == "secret-material"


def test_register_adapter_without_factory_edit():
    from atestframework.adapt.builtins import ensure_builtin_adapters
    from atestframework.adapt.registry import clear_adapter_registry, register_adapter
    from atestframework.adapt.simulated import SimulatedAdapter

    clear_adapter_registry()
    ensure_builtin_adapters(force=True)

    def _factory(_opts):
        return SimulatedAdapter()

    register_adapter("consumer_custom_adapter", _factory)
    assert "consumer_custom_adapter" in list_adapters()
    assert isinstance(create_adapter("consumer_custom_adapter"), SimulatedAdapter)


def test_suite_label_agrees_with_exit_code(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "fail.json").write_text(
        json.dumps(
            {
                "id": "cli.fail",
                "description": "intentional fail",
                "environment": "cli_without_workbench",
                "required_capabilities": [
                    "sim.echo",
                    "sim.baseline",
                ],
                "resources": {"min_free_bytes": 0, "max_scratch_bytes": 0},
                "safety": {"write_scope": "none"},
                "prepare": [],
                "execute": [{"op": "echo", "text": "x"}],
                "assertions": [{"kind": "output_equals", "value": "y"}],
                "evidence": [{"kind": "stdout"}, {"kind": "baseline"}],
                "cleanup": [],
                "cleanup_verify": [],
            }
        ),
        encoding="utf-8",
    )
    manifest = tmp_path / "suite.manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "id": "cli.fail.suite",
                "tests": ["tests/fail.json"],
                "expected": {"cli.fail": {"functional": "FAIL"}},
            }
        ),
        encoding="utf-8",
    )
    rc = cli_main(
        [
            "suite",
            str(manifest),
            "--adapter",
            "simulated",
            "--state-dir",
            str(tmp_path / "state"),
        ]
    )
    assert rc == 2
    captured = capsys.readouterr()
    assert "SUITE_ASSERTION_FAIL" in captured.err
    payload = json.loads(captured.out)
    assert payload["label"] == "SUITE_ASSERTION_FAIL"
    assert payload["exit_code"] == 2
    assert payload["accounting"]["functional_fail"] == 1
    assert payload["accounting"]["exit_code"] == 2


def test_portable_ram_observe_on_both_adapters(tmp_path):
    root = Path(__file__).resolve().parents[2]
    defn_path = root / "examples" / "tests" / "observe_directory_listing_ram_pass.json"
    for adapter_name in ("simulated", "isolated_observation"):
        store = DispositionStore(tmp_path / adapter_name)
        adapter = create_adapter(adapter_name)
        target_id = getattr(adapter, "framework_target_id", "sim-target")
        rc = LifecycleRunner(store, adapter, target_id=target_id).run(
            __import__(
                "atestframework.model.load", fromlist=["load_test_file"]
            ).load_test_file(defn_path)
        )
        assert rc.functional == FunctionalVerdict.PASS, adapter_name
        assert rc.infrastructure == InfrastructureOutcome.COMPLETED, adapter_name
