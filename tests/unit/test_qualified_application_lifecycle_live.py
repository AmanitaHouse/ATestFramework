"""Host-only regressions for the qualified live harness."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARNESS = (
    ROOT
    / "examples"
    / "amigaos31-independent-consumer"
    / "qualified_application_lifecycle.py"
)


def _harness():
    spec = importlib.util.spec_from_file_location("_qualified_live_harness", HARNESS)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_preflight_requires_amigent_host_dependencies():
    harness = _harness()
    assert "PIL" in harness.REQUIRED_PREFLIGHT_IMPORTS
    assert "PIL.Image" in harness.REQUIRED_PREFLIGHT_IMPORTS
    assert "capstone" in harness.REQUIRED_PREFLIGHT_IMPORTS
    assert "packaging" in harness.REQUIRED_PREFLIGHT_IMPORTS
    assert {
        "amigent.pictures",
        "amigent.screentext",
        "amigent.amigentd",
        "amigent.channel",
    }.issubset(harness.AMIGENT_LIFECYCLE_HELPER_IMPORTS)


def test_preflight_refuses_wrong_amigent_source_root(tmp_path):
    harness = _harness()
    checkout = tmp_path / "amigent"
    (checkout / "src" / "amigent").mkdir(parents=True)
    (checkout / "src" / "amigent" / "__init__.py").write_text(
        "", encoding="utf-8"
    )
    ok, detail = harness.verify_amigent_source(checkout)
    assert ok is False
    assert detail["source"] == str(checkout.resolve())
    ok, detail = harness.verify_amigent_source(checkout / "src")
    assert ok is True
    assert Path(detail["module"]) == (
        checkout / "src" / "amigent" / "__init__.py"
    ).resolve()


def test_dependency_preflight_imports_helpers_and_catches_transitive_failure(tmp_path):
    harness = _harness()
    root = tmp_path / "amigent"
    source = root / "src"
    package = source / "amigent"
    package.mkdir(parents=True)
    (root / "pyproject.toml").write_text(
        """
[project]
name = "amigent"
version = "1.0"
dependencies = ["mcp>=1.2,<2", "pillow>=10", "capstone>=5"]
""".strip()
        + "\n",
        encoding="utf-8",
    )
    for module in ("__init__", "safety", "screentext", "amigentd", "channel"):
        (package / f"{module}.py").write_text("", encoding="utf-8")
    (package / "pictures.py").write_text(
        "import missing_amigent_transitive_dependency\n",
        encoding="utf-8",
    )

    ok, detail = harness.verify_amigent_host_dependencies(source)
    assert ok is False
    assert "ModuleNotFoundError" in detail["helper_imports"]["amigent.pictures"]
    assert any(
        "amigent.pictures import failed" in problem
        for problem in detail["problems"]
    )


def test_qualified_outside_session_probe_requires_managed_session_refusal():
    harness = _harness()
    proc = subprocess.CompletedProcess(
        ["atest", "run"],
        1,
        stdout=json.dumps(
            {
                "infrastructure": "PREREQUISITE_BLOCKED",
                "functional": "NOT_EXECUTED",
                "messages": [
                    "managed session verification failed: ATEST_MANAGED_SESSION_RECORD not set"
                ],
            }
        ),
        stderr="",
    )
    result = harness.probe_reached_session_gate(proc)
    assert result["refused_at_session_gate_before_contact"] is True


def test_dry_target_template_requires_exact_objective_and_loopback(tmp_path):
    harness = _harness()
    source = (
        ROOT
        / "examples"
        / "amigaos31-independent-consumer"
        / "specs"
        / "qualified_live_target_template.json"
    )
    assert harness._preflight_template(source)["objective_id"] == harness.OBJECTIVE
    changed = json.loads(source.read_text(encoding="utf-8"))
    changed["endpoint_host"] = "192.0.2.1"
    path = tmp_path / "wrong.json"
    path.write_text(json.dumps(changed), encoding="utf-8")
    try:
        harness._preflight_template(path)
    except ValueError as exc:
        assert "loopback" in str(exc)
    else:
        raise AssertionError("non-loopback preflight template was accepted")

    changed = json.loads(source.read_text(encoding="utf-8"))
    changed["permitted_execute_ops"].append("diagnose_reclamation")
    path = tmp_path / "overbroad.json"
    path.write_text(json.dumps(changed), encoding="utf-8")
    try:
        harness._preflight_template(path)
    except ValueError as exc:
        assert "execute operations" in str(exc)
    else:
        raise AssertionError("overbroad preflight template was accepted")
