"""Consumer-facing CLI behaviour and import robustness (developer usability)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from atestframework import __version__
from atestframework.cli import main as cli_main
from atestframework.extensions.registry import clear_extensions

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
CONSUMER = ROOT / "examples" / "consumer"

PUBLIC_MODULES = [
    "atestframework.extensions",
    "atestframework.extensions.registry",
    "atestframework.validate",
    "atestframework.model",
    "atestframework.adapt",
    "atestframework.lifecycle",
    "atestframework.session",
    "atestframework.cli",
]


@pytest.fixture(autouse=True)
def _clean_extensions():
    clear_extensions()
    yield
    clear_extensions()


@pytest.mark.parametrize("module", PUBLIC_MODULES)
def test_public_module_imports_first_in_fresh_interpreter(module):
    env = {**os.environ, "PYTHONPATH": str(SRC)}
    proc = subprocess.run(
        [sys.executable, "-c", f"import {module}"],
        env=env, capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stderr


def test_model_load_functions_remain_importable_from_package():
    from atestframework.model import TestDefinition, load_test_definition, load_test_file

    assert callable(load_test_definition) and callable(load_test_file)
    assert TestDefinition.__name__ == "TestDefinition"


def test_version_flag_reports_package_version(capsys):
    with pytest.raises(SystemExit) as exc:
        cli_main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == f"atest {__version__}"


def test_list_capabilities_includes_builtins_and_target_config_extensions(
    monkeypatch, capsys,
):
    from atestframework.adapt.builtins import ensure_builtin_adapters
    from atestframework.adapt.registry import clear_adapter_registry

    monkeypatch.chdir(CONSUMER)
    monkeypatch.syspath_prepend(str(CONSUMER))
    try:
        assert cli_main(["list-capabilities", "--target-config", "targets/simulated.json"]) == 0
    finally:
        sys.modules.pop("consumer_extensions", None)
        clear_adapter_registry()
        ensure_builtin_adapters(force=True)
    caps = json.loads(capsys.readouterr().out)
    ops = {o["op"]: o for o in caps["operations"]}
    assert ops["mkdir"]["mutating"] is True and ops["mkdir"]["capability"] == "sim.filesystem"
    assert ops["tag_echo"]["capability"] == "consumer.tag_echo"
    assert {"output_equals", "output_startswith"} <= set(caps["assertions"])
    assert {"exec", "amiga_exec", "physical_exec"} <= set(caps["refused_operations"])
    assert "consumer_comms_fault" in caps["adapters"]


@pytest.mark.parametrize(
    "argv,fragment",
    [
        (["run", "missing.json"], "test definition not found"),
        (["run", "broken.json"], "broken.json: invalid JSON"),
        (["run", "invalid.json"], "invalid.json: invalid test definition"),
        (["run", "ok.json", "--adapter", "no_such_adapter"], "unknown adapter"),
        (["run", "ok.json", "--target-config", "no_such_target.json"], "target configuration not found"),
        (["run", "ok.json", "--extension", "no_such_extension_module"], "failed to import extension module"),
        (["suite", "missing.manifest.json"], "suite manifest not found"),
        (["suite", "ok.json"], "ok.json: invalid suite manifest: unknown fields"),
    ],
)
def test_input_errors_are_reported_without_traceback_and_exit_1(
    tmp_path, monkeypatch, capsys, argv, fragment,
):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "broken.json").write_text("{not json", encoding="utf-8")
    (tmp_path / "invalid.json").write_text('{"id": "x"}', encoding="utf-8")
    (tmp_path / "ok.json").write_text(
        (CONSUMER / "tests" / "echo_pass.json").read_text(encoding="utf-8"), encoding="utf-8",
    )
    rc = cli_main([*argv, "--state-dir", str(tmp_path / "state")])
    err = capsys.readouterr().err
    assert rc == 1
    assert err.startswith("atest: error:") and fragment in err


@pytest.mark.parametrize("argv", [["run"], ["no-such-command"], ["run", "x.json", "--bogus"]])
def test_usage_errors_exit_1_not_the_assertion_failure_code(argv, capsys):
    with pytest.raises(SystemExit) as exc:
        cli_main(argv)
    assert exc.value.code == 1
    assert "error:" in capsys.readouterr().err
