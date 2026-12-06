"""Regression coverage for the offline AmigaOS 3.1 reference increment.

These tests lock the consumer workflow's state isolation, wheel binding and
hold sequence, and the disposable identity/endpoint restriction. They do not
admit another target and they do not launch an emulator.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from atestframework.adapt.amigent.disposable_endpoint import (
    DISPOSABLE_ALLOWED_PORT,
    DISPOSABLE_MACHINE_ID,
    require_disposable_endpoint,
)
from atestframework.adapt.errors import AdapterError
from atestframework.session.winuae import DISPOSABLE_ENDPOINT

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW_PATH = ROOT / "examples" / "amigaos31-reference-consumer" / "workflow.py"


def load_workflow():
    spec = importlib.util.spec_from_file_location("amigaos31_reference_workflow", WORKFLOW_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def workflow():
    return load_workflow()


def test_each_invocation_gets_a_new_directory_and_keeps_the_previous_one(workflow, tmp_path: Path):
    first = workflow.allocate_invocation_root(tmp_path)
    (first / "targets").mkdir()
    (first / "targets" / "held.json").write_text('{"disposition": "TAINTED"}\n', encoding="utf-8")
    second = workflow.allocate_invocation_root(tmp_path)
    assert first != second
    assert first.is_dir() and second.is_dir()
    assert json.loads((first / "targets" / "held.json").read_text(encoding="utf-8"))["disposition"] == "TAINTED"
    assert not (second / "targets").exists()


def test_consumer_env_drops_source_tree_injection(workflow, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", r"D:\Development\per\ATestFramework\src")
    env = workflow.consumer_env()
    assert "PYTHONPATH" not in env


def test_installation_must_be_the_supplied_published_wheel(workflow, tmp_path: Path):
    wheel = tmp_path / "atestframework-0.1.0rc2-py3-none-any.whl"
    wheel.write_bytes(b"wheel-bytes")
    digest = workflow.hashlib.sha256(wheel.read_bytes()).hexdigest()
    assert workflow.PUBLISHED_WHEEL_SHA256 == (
        "65b247e7c2daa5bdd6a02981bbb46407cd696cfcac0bde86723c1c805aa28225"
    )
    prefix = tmp_path / "venv"
    module = prefix / "Lib" / "site-packages" / "atestframework" / "__init__.py"
    module.parent.mkdir(parents=True)
    module.write_text("", encoding="utf-8")
    direct = {
        "archive_info": {"hashes": {"sha256": digest}},
        "url": wheel.resolve().as_uri(),
    }
    unpublished = workflow.installation_problems(
        wheel=wheel,
        wheel_sha256=digest,
        direct_url={
            "archive_info": {"hashes": {"sha256": digest}},
            "url": wheel.resolve().as_uri(),
        },
        module_file=tmp_path / "unused",
        prefix=tmp_path,
    )
    assert any("!= published" in item for item in unpublished)
    workflow.PUBLISHED_WHEEL_SHA256 = digest
    try:
        assert workflow.installation_problems(
            wheel=wheel,
            wheel_sha256=digest,
            direct_url=direct,
            module_file=module,
            prefix=prefix,
        ) == []
        editable = {"dir_info": {"editable": True}, "url": wheel.resolve().as_uri()}
        assert workflow.installation_problems(
            wheel=wheel,
            wheel_sha256=digest,
            direct_url=editable,
            module_file=module,
            prefix=prefix,
        )
        other = tmp_path / "other.whl"
        other.write_bytes(b"other")
        assert workflow.installation_problems(
            wheel=wheel,
            wheel_sha256=digest,
            direct_url={"archive_info": {"hashes": {"sha256": digest}}, "url": other.resolve().as_uri()},
            module_file=module,
            prefix=prefix,
        )
        outside = tmp_path / "src" / "atestframework" / "__init__.py"
        outside.parent.mkdir(parents=True)
        outside.write_text("", encoding="utf-8")
        injected = workflow.installation_problems(
            wheel=wheel,
            wheel_sha256=digest,
            direct_url=direct,
            module_file=outside,
            prefix=prefix,
        )
        assert any("outside the installation prefix" in item for item in injected)
    finally:
        workflow.PUBLISHED_WHEEL_SHA256 = (
            "65b247e7c2daa5bdd6a02981bbb46407cd696cfcac0bde86723c1c805aa28225"
        )


def test_missing_result_output_cannot_produce_an_overall_pass(workflow):
    """Exit 1 and exit 2 do not stand in for the result JSON."""
    _summary, suite_problems = workflow.suite_result_problems(0, "", "first suite")
    fragment, negative_problems = workflow.assess_negative_results(
        wrong_exit=2,
        wrong_stdout="",
        comms_exit=1,
        comms_stdout="",
        held_exit=1,
        held_stdout="",
    )
    problems = [*suite_problems, *negative_problems]
    assert workflow.invocation_result(problems) == "FAIL"
    assert "wrong_version" not in fragment
    assert "comms" not in fragment
    assert "held" not in fragment
    assert any("wrong-version result evidence is missing" in item for item in problems)
    assert any("communications-loss result evidence is missing" in item for item in problems)
    assert any("held-target result evidence is missing" in item for item in problems)
    assert any("first suite result evidence is missing" in item for item in problems)


def test_malformed_or_incomplete_result_evidence_cannot_pass(workflow):
    malformed, malformed_problems = workflow.assess_negative_results(
        wrong_exit=2,
        wrong_stdout="not-json",
        comms_exit=1,
        comms_stdout="[]",
        held_exit=1,
        held_stdout="{",
    )
    assert workflow.invocation_result(malformed_problems) == "FAIL"
    assert "wrong_version" not in malformed
    assert all("malformed" in item or "exit" in item for item in malformed_problems)

    incomplete, incomplete_problems = workflow.assess_negative_results(
        wrong_exit=2,
        wrong_stdout=json.dumps({"functional": "FAIL"}),
        comms_exit=1,
        comms_stdout=json.dumps(
            {"functional": "NOT_EXECUTED", "infrastructure": "COMMUNICATIONS_LOST"}
        ),
        held_exit=1,
        held_stdout=json.dumps({"infrastructure": "PREREQUISITE_BLOCKED"}),
    )
    assert workflow.invocation_result(incomplete_problems) == "FAIL"
    assert "wrong_version" not in incomplete
    assert "comms" not in incomplete
    assert "held" not in incomplete
    assert any("incomplete" in item for item in incomplete_problems)


def test_complete_negative_result_evidence_still_has_no_problems(workflow):
    fragment, problems = workflow.assess_negative_results(
        wrong_exit=2,
        wrong_stdout=json.dumps(
            {
                "functional": "FAIL",
                "infrastructure": "COMPLETED",
                "cleanup": "CLEAN",
                "run_id": "recorded",
            }
        ),
        comms_exit=1,
        comms_stdout=json.dumps(
            {
                "functional": "NOT_EXECUTED",
                "infrastructure": "COMMUNICATIONS_LOST",
                "tainted": True,
            }
        ),
        held_exit=1,
        held_stdout=json.dumps(
            {
                "functional": "NOT_EXECUTED",
                "infrastructure": "PREREQUISITE_BLOCKED",
            }
        ),
    )
    assert problems == []
    assert workflow.invocation_result(problems) == "PASS"
    assert fragment["wrong_version"]["functional"] == "FAIL"
    assert fragment["comms"]["infrastructure"] == "COMMUNICATIONS_LOST"
    assert fragment["held"]["infrastructure"] == "PREREQUISITE_BLOCKED"


def test_hold_sequence_requires_communications_lost_then_prerequisite_blocked(workflow):
    assert workflow.hold_sequence_problems(
        {"infrastructure": "COMMUNICATIONS_LOST", "functional": "NOT_EXECUTED", "tainted": True},
        {"infrastructure": "PREREQUISITE_BLOCKED", "functional": "NOT_EXECUTED"},
    ) == []
    reused = workflow.hold_sequence_problems(
        {"infrastructure": "PREREQUISITE_BLOCKED", "functional": "NOT_EXECUTED", "tainted": False},
        {"infrastructure": "PREREQUISITE_BLOCKED", "functional": "NOT_EXECUTED"},
    )
    assert any("COMMUNICATIONS_LOST" in item for item in reused)


def test_disposable_identity_and_endpoint_remain_a_single_hardcoded_restriction():
    assert DISPOSABLE_MACHINE_ID == "disposable-amigaos-a4000"
    assert DISPOSABLE_ALLOWED_PORT == 16801
    assert DISPOSABLE_ENDPOINT.port == DISPOSABLE_ALLOWED_PORT
    assert DISPOSABLE_ENDPOINT.host == "127.0.0.1"
    with pytest.raises(AdapterError, match="does not match 'disposable-amigaos-a4000'"):
        require_disposable_endpoint(
            host="127.0.0.1",
            port=16801,
            machine_id="amigaos31-winuae-reference",
        )
    with pytest.raises(AdapterError, match="port 16802 is not 16801"):
        require_disposable_endpoint(
            host="127.0.0.1",
            port=16802,
            machine_id=DISPOSABLE_MACHINE_ID,
        )
