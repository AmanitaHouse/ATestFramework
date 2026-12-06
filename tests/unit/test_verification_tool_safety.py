"""Verification tools own their scratch directories and report honest verdicts."""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import owned_scratch  # noqa: E402
import verify_apolloexplorer_offline_compat as ae_compat  # noqa: E402
import verify_installed_package as package_verify  # noqa: E402
from owned_scratch import OwnedScratch, ScratchRefused  # noqa: E402

AE_REPORT = ROOT / "docs" / "discovery" / "fixtures" / "developer-usability-distribution" / "apolloexplorer-offline-compatibility.json"


def _user_dir(path: Path) -> Path:
    path.mkdir(parents=True)
    (path / "precious.txt").write_text("user data", encoding="utf-8")
    return path


# --- owned scratch ---------------------------------------------------------

def test_existing_directory_is_refused_and_untouched(tmp_path):
    existing = _user_dir(tmp_path / "existing")
    with pytest.raises(ScratchRefused, match="already exists"):
        OwnedScratch.create(existing, prefix="t-", keep_clear_of={})
    assert (existing / "precious.txt").read_text(encoding="utf-8") == "user data"


def test_missing_parent_is_refused(tmp_path):
    with pytest.raises(ScratchRefused, match="parent directory"):
        OwnedScratch.create(tmp_path / "no" / "such", prefix="t-", keep_clear_of={})
    assert not (tmp_path / "no").exists()


def test_symlink_is_refused(tmp_path):
    target = _user_dir(tmp_path / "target")
    link = tmp_path / "link"
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks unavailable")
    with pytest.raises(ScratchRefused):
        OwnedScratch.create(link, prefix="t-", keep_clear_of={})
    assert (target / "precious.txt").exists()


@pytest.mark.parametrize("relation", ["scratch_inside_guarded", "guarded_inside_scratch"])
def test_overlap_with_guarded_path_is_refused(tmp_path, relation):
    if relation == "scratch_inside_guarded":
        guarded = _user_dir(tmp_path / "checkout")
        requested = guarded / "scratch"
    else:
        requested = tmp_path / "scratch"
        guarded = requested / "report.json"
    with pytest.raises(ScratchRefused, match="overlaps the guarded thing"):
        OwnedScratch.create(requested, prefix="t-", keep_clear_of={"guarded thing": guarded})
    assert not requested.exists()


def test_fresh_scratch_is_removed_only_while_marker_matches(tmp_path):
    scratch = OwnedScratch.create(tmp_path / "fresh", prefix="t-", keep_clear_of={})
    (scratch.path / "work.txt").write_text("x", encoding="utf-8")
    assert scratch.owns() and scratch.cleanup()
    assert not scratch.path.exists()

    tampered = OwnedScratch.create(None, prefix="atest-test-", keep_clear_of={})
    (tampered.path / owned_scratch.MARKER).write_text("someone else", encoding="ascii")
    assert not tampered.cleanup() and tampered.path.is_dir()
    (tampered.path / owned_scratch.MARKER).unlink()
    assert not tampered.cleanup() and tampered.path.is_dir()
    tampered.path.rmdir()


# --- tools/verify_installed_package.py ----------------------------------------

@pytest.mark.parametrize("case", ["existing_workdir", "workdir_is_dist_dir", "workdir_in_checkout", "report_in_workdir"])
def test_package_verifier_refuses_unsafe_workdir(tmp_path, capsys, case):
    dist = _user_dir(tmp_path / "dist")
    existing = _user_dir(tmp_path / "existing")
    argv = ["--dist-dir", str(dist), "--skip-sdist-rebuild"]
    if case == "existing_workdir":
        argv += ["--workdir", str(existing)]
    elif case == "workdir_is_dist_dir":
        argv += ["--workdir", str(dist)]
    elif case == "workdir_in_checkout":
        argv += ["--workdir", str(ROOT / "scratch-refused-by-test")]
    else:
        argv += ["--workdir", str(tmp_path / "new"), "--report", str(tmp_path / "new" / "r.json")]
    assert package_verify.main(argv) == 1
    assert "refused" in capsys.readouterr().err
    assert (dist / "precious.txt").exists() and (existing / "precious.txt").exists()
    assert not (ROOT / "scratch-refused-by-test").exists() and not (tmp_path / "new").exists()


def test_package_verifier_failure_reports_and_removes_only_its_scratch(tmp_path, capsys):
    dist = _user_dir(tmp_path / "dist")
    scratch = tmp_path / "scratch"
    report = tmp_path / "report.json"
    rc = package_verify.main(["--dist-dir", str(dist), "--workdir", str(scratch), "--report", str(report)])
    out = capsys.readouterr().out
    assert rc == 1 and "PACKAGE_VERIFICATION_FAIL" in out
    assert json.loads(report.read_text(encoding="utf-8"))["result"] == "FAIL"
    assert not scratch.exists()
    assert (dist / "precious.txt").exists()


# --- tools/verify_apolloexplorer_offline_compat.py ----------------------------

def _fake_checkouts(tmp_path):
    consumer = tmp_path / "ApolloExplorer"
    (consumer / "atest").mkdir(parents=True)
    (consumer / "atest" / "suite.manifest.json").write_text("{}", encoding="utf-8")
    amigent = tmp_path / "amigent"
    amigent.mkdir()
    (amigent / "pyproject.toml").write_text("", encoding="utf-8")
    return consumer, amigent


@pytest.mark.parametrize("case", ["report_in_consumer", "existing_workdir", "workdir_in_amigent", "not_a_checkout"])
def test_ae_verifier_refuses_unsafe_paths(tmp_path, capsys, case):
    consumer, amigent = _fake_checkouts(tmp_path)
    existing = _user_dir(tmp_path / "existing")
    argv = ["--consumer", str(consumer), "--amigent", str(amigent), "--report", str(tmp_path / "r.json")]
    if case == "report_in_consumer":
        argv[-1] = str(consumer / "atest" / "r.json")
    elif case == "existing_workdir":
        argv += ["--workdir", str(existing)]
    elif case == "workdir_in_amigent":
        argv += ["--workdir", str(amigent / "scratch")]
    else:
        argv[1] = str(tmp_path / "existing")
    assert ae_compat.main(argv) == 1
    assert "refused" in capsys.readouterr().err
    assert (existing / "precious.txt").exists() and not (amigent / "scratch").exists()
    assert not (tmp_path / "r.json").exists()


def _recorded_report() -> dict:
    return json.loads(AE_REPORT.read_text(encoding="utf-8"))


def test_recorded_ae_report_is_compatible_only_with_disclosed_stub():
    report = _recorded_report()
    assert ae_compat.evaluate(report) == []
    assert report["result"] == ae_compat.RESULT_COMPATIBLE and report["problems"] == []
    assert report["disclosure"] == ae_compat.DISCLOSURE
    assert "not a claim of unconditional compatibility" in report["disclosure"]
    assert report["unit_tests_pin_gate_stubbed"]["failed"] == [ae_compat.PIN_IDENTITY_TEST]


def _mutate(path: str, value):
    def apply(report):
        node = report
        *parents, leaf = path.split(".")
        for key in parents:
            node = node[key]
        node[leaf] = value(node[leaf]) if callable(value) else value
    return apply


@pytest.mark.parametrize(
    "mutation,fragment",
    [
        (_mutate("unit_tests_pin_gate_stubbed.failed", lambda f: f + ["tests/unit/x.py::test_new"]),
         "failures not attributable"),
        (_mutate("unit_tests.failed", lambda f: f + ["tests/unit/x.py::test_unexplained"]),
         "failures not attributable"),
        (_mutate("unit_tests_pin_gate_stubbed.errors", ["tests/unit/x.py"]), "errors"),
        (_mutate("unit_tests_pin_gate_stubbed.returncode", 5), "pytest exited 5"),
        (_mutate("unit_tests.passed", []), "no passing tests"),
        (_mutate("simulated_suite.label", "SUITE_INFRA_FAIL"), "simulated suite"),
        (_mutate("protected_evidence.changed", ["evidence/raw/x"]), "protected evidence changed"),
        (_mutate("protected_evidence.files", 0), "no protected evidence files"),
        (_mutate("ae_worktree_unchanged", False), "working-tree status changed"),
        (_mutate("framework_import.inside_fresh_venv", False), "fresh virtual environment"),
        (lambda r: r.update(error="wheel build failed: boom"), "wheel build failed"),
    ],
)
def test_ae_verdict_fails_on_unexpected_outcomes(mutation, fragment):
    report = copy.deepcopy(_recorded_report())
    mutation(report)
    problems = ae_compat.evaluate(report)
    assert problems and any(fragment in p for p in problems), problems
