"""Suite manifests are validated before execution and can never yield a false SUITE_PASS."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from atestframework.cli import load_suite_manifest, main as cli_main, suite_accounting
from atestframework.disposition.store import DispositionStore
from atestframework.extensions.registry import clear_extensions

ROOT = Path(__file__).resolve().parents[2]
ECHO_PASS = ROOT / "examples" / "consumer" / "tests" / "echo_pass.json"
ECHO_ID = "consumer.echo_pass"


@pytest.fixture(autouse=True)
def _clean_extensions():
    clear_extensions()
    yield
    clear_extensions()


@pytest.fixture()
def suite_dir(tmp_path):
    (tmp_path / "tests").mkdir()
    shutil.copy(ECHO_PASS, tmp_path / "tests" / "echo_pass.json")
    return tmp_path


def _run_suite(suite_dir: Path, manifest, *extra: str) -> int:
    path = suite_dir / "suite.manifest.json"
    path.write_text(manifest if isinstance(manifest, str) else json.dumps(manifest), encoding="utf-8")
    return cli_main(["suite", str(path), "--adapter", "simulated",
                     "--state-dir", str(suite_dir / "state"), *extra])


@pytest.mark.parametrize(
    "manifest,fragment",
    [
        ("[]", "must be a JSON object"),
        ({"id": "s"}, "'tests' must be a list"),
        ({"tests": "tests/echo_pass.json"}, "'tests' must be a list"),
        ({"tests": []}, "'tests' is empty"),
        ({"tests": [3]}, "tests[0] must be a non-empty path string"),
        ({"tests": [" "]}, "tests[0] must be a non-empty path string"),
        ({"id": 7, "tests": ["tests/echo_pass.json"]}, "'id' must be a string"),
        ({"tests": ["tests/echo_pass.json"], "expectd": {}}, "unknown fields ['expectd']"),
        ({"tests": ["tests/echo_pass.json"], "expected": []}, "'expected' must be an object"),
        ({"tests": ["tests/echo_pass.json"], "expected": {ECHO_ID: "PASS"}}, "must be a non-empty object"),
        ({"tests": ["tests/echo_pass.json"], "expected": {ECHO_ID: {}}}, "must be a non-empty object"),
        ({"tests": ["tests/echo_pass.json"], "expected": {ECHO_ID: {"functional": "pass"}}},
         "functional must be one of"),
        ({"tests": ["tests/echo_pass.json"], "expected": {ECHO_ID: {"infrastructure": "COMPLETED"}}},
         "unsupported fields ['infrastructure']"),
        ({"tests": ["tests/echo_pass.json"], "expected": {"consumer.echo_typo": {"functional": "PASS"}}},
         "refers to test ids ['consumer.echo_typo']"),
        ({"tests": ["tests/missing.json"]}, "test definition not found"),
    ],
)
def test_invalid_manifest_refused_before_execution(suite_dir, capsys, manifest, fragment):
    rc = _run_suite(suite_dir, manifest)
    captured = capsys.readouterr()
    assert rc == 1
    assert captured.err.startswith("atest: error:") and fragment in captured.err, captured.err
    assert "Traceback" not in captured.err and "SUITE_PASS" not in captured.out + captured.err
    runs = suite_dir / "state" / "runs"
    assert not runs.exists() or not any(runs.iterdir()), "no test may run for an invalid manifest"


def test_held_target_is_suite_infra_fail_not_pass(suite_dir, capsys):
    DispositionStore(suite_dir / "state").mark_tainted("held-target", "simulated earlier communications loss")
    rc = _run_suite(
        suite_dir,
        {"tests": ["tests/echo_pass.json"], "expected": {ECHO_ID: {"functional": "PASS"}}},
        "--target-id", "held-target",
    )
    captured = capsys.readouterr()
    summary = json.loads(captured.out)
    assert rc == 1
    assert summary["label"] == "SUITE_INFRA_FAIL"
    assert summary["not_executed"] == [ECHO_ID]
    assert summary["accounting"]["not_executed"] == 1
    assert captured.err.strip().endswith("SUITE_INFRA_FAIL")


def test_valid_manifest_still_passes(suite_dir, capsys):
    rc = _run_suite(suite_dir, {"id": "s", "description": "d", "tests": ["tests/echo_pass.json"],
                                "expected": {ECHO_ID: {"functional": "PASS"}}})
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["label"] == "SUITE_PASS"


def test_accounting_never_passes_with_unexecuted_or_no_results():
    assert suite_accounting([], [])["label"] == "SUITE_INFRA_FAIL"
    assert suite_accounting([], [], not_executed=2)["exit_code"] == 1


@pytest.mark.parametrize("manifest", sorted((ROOT / "examples").rglob("suite.manifest.json")),
                         ids=lambda p: p.parent.name)
def test_shipped_example_manifests_validate(manifest):
    assert load_suite_manifest(manifest)["tests"]
