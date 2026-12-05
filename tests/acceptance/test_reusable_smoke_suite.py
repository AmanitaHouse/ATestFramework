"""Acceptance: independent suite runs via public APIs without ApolloOS modules."""
from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SUITE_SCRIPT = ROOT / "examples" / "suites" / "reusable_smoke" / "run_suite.py"


def test_reusable_smoke_suite_passes_contract(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    spec = importlib.util.spec_from_file_location("reusable_smoke_suite", SUITE_SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.main() == 0


def test_reusable_smoke_suite_does_not_import_apolloos_catalogue():
    text = SUITE_SCRIPT.read_text(encoding="utf-8")
    assert "apolloos_native_coverage" not in text
    assert "native_coverage_shell_route" not in text
