"""Release tooling never overwrites evidence or artefacts and binds reports to exact files."""
from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import release_checksums  # noqa: E402
import verify_apolloexplorer_offline_compat as ae_compat  # noqa: E402
import verify_installed_package as package_verify  # noqa: E402
from write_once import OutputRefused, check_new_output, write_new_text  # noqa: E402

import atestframework  # noqa: E402

VERSION = atestframework.__version__
WHEEL = f"atestframework-{VERSION}-py3-none-any.whl"
SDIST = f"atestframework-{VERSION}.tar.gz"
AE_REPORT = ROOT / "docs" / "discovery" / "fixtures" / "developer-usability-distribution" / "apolloexplorer-offline-compatibility.json"


def _dist(tmp_path: Path) -> Path:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / WHEEL).write_bytes(b"wheel bytes")
    (dist / SDIST).write_bytes(b"sdist bytes")
    return dist


# --- release identity ------------------------------------------------------

def test_release_identity_and_licence_configuration():
    # Development identity after published v0.1.0rc3. This is not a release.
    assert VERSION == "0.1.0rc4.dev0"
    licence = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert licence.startswith("MIT License") and "Copyright (c) 2026 AmanitaHouse" in licence
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'license = "MIT"' in pyproject and 'license-files = ["LICENSE"]' in pyproject


# --- write-once outputs --------------------------------------------------------

def test_existing_output_is_refused_and_untouched(tmp_path):
    evidence = tmp_path / "evidence.json"
    evidence.write_text("historical", encoding="utf-8")
    with pytest.raises(OutputRefused, match="never overwritten"):
        check_new_output(evidence, keep_clear_of={})
    with pytest.raises(FileExistsError):
        write_new_text(evidence, "new")
    assert evidence.read_text(encoding="utf-8") == "historical"


def test_output_inside_guarded_directory_is_refused(tmp_path):
    dist = _dist(tmp_path)
    with pytest.raises(OutputRefused, match="dist directory"):
        check_new_output(dist / "report.json", keep_clear_of={"dist directory": dist})


@pytest.mark.parametrize("case", ["existing_report", "report_in_dist", "report_is_wheel", "report_in_source"])
def test_package_verifier_refuses_report_collisions_before_work(tmp_path, capsys, case):
    dist = _dist(tmp_path)
    evidence = tmp_path / "evidence.json"
    evidence.write_text("historical", encoding="utf-8")
    report = {
        "existing_report": evidence,
        "report_in_dist": dist / "report.json",
        "report_is_wheel": dist / WHEEL,
        "report_in_source": ROOT / "src" / "atestframework" / "report-refused-by-test.json",
    }[case]
    scratch = tmp_path / "scratch"
    rc = package_verify.main(["--dist-dir", str(dist), "--workdir", str(scratch), "--report", str(report)])
    assert rc == 1 and "refused: --report" in capsys.readouterr().err
    assert evidence.read_text(encoding="utf-8") == "historical"
    assert (dist / WHEEL).read_bytes() == b"wheel bytes" and sorted(p.name for p in dist.iterdir()) == sorted([WHEEL, SDIST])
    assert not scratch.exists()
    assert not (ROOT / "src" / "atestframework" / "report-refused-by-test.json").exists()


def test_ae_verifier_refuses_existing_report(tmp_path, capsys):
    consumer = tmp_path / "ApolloExplorer"
    (consumer / "atest").mkdir(parents=True)
    (consumer / "atest" / "suite.manifest.json").write_text("{}", encoding="utf-8")
    amigent = tmp_path / "amigent"
    amigent.mkdir()
    (amigent / "pyproject.toml").write_text("", encoding="utf-8")
    evidence = tmp_path / "compat.json"
    evidence.write_text("historical", encoding="utf-8")
    rc = ae_compat.main(["--consumer", str(consumer), "--amigent", str(amigent), "--report", str(evidence)])
    assert rc == 1 and "never overwritten" in capsys.readouterr().err
    assert evidence.read_text(encoding="utf-8") == "historical"


# --- ApolloExplorer dependency pin --------------------------------------------

PIN = "36c762aac816e14d08d8d6472b1ff74d22253e71"


def _fake_pin(atest: Path, harness_commit: str = PIN) -> None:
    (atest / "tools").mkdir(parents=True)
    (atest / "pyproject.toml").write_text(
        f'dependencies = ["atestframework @ git+https://github.com/AmanitaHouse/ATestFramework.git@{PIN}"]\n',
        encoding="utf-8")
    (atest / "tools" / "run_ae_lifecycle_adoption.py").write_text(
        f'PINNED_FRAMEWORK_COMMIT = "{harness_commit}"\n', encoding="utf-8")
    dist_info = atest / ".venv-win" / "Lib" / "site-packages" / "atestframework-0.1.0rc1.dist-info"
    dist_info.mkdir(parents=True)
    (dist_info / "direct_url.json").write_text(json.dumps({"vcs_info": {"commit_id": PIN}}), encoding="utf-8")


def test_dependency_pin_is_recorded_read_only(tmp_path):
    atest = tmp_path / "atest"
    _fake_pin(atest)
    before = {p: p.read_bytes() for p in atest.rglob("*") if p.is_file()}
    pin = ae_compat.dependency_pin(atest)
    assert {v["commit"] for v in pin.values()} == {PIN} and len(pin) == 3
    assert {p: p.read_bytes() for p in atest.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("harness_commit,changed,fragment", [
    (PIN, True, "pin changed"),
    ("0" * 40, False, "missing or inconsistent"),
])
def test_ae_verdict_fails_on_pin_change_or_inconsistency(tmp_path, harness_commit, changed, fragment):
    atest = tmp_path / "atest"
    _fake_pin(atest, harness_commit)
    before = ae_compat.dependency_pin(atest)
    after = copy.deepcopy(before)
    if changed:
        after["pyproject.toml"]["sha256"] = "0" * 64
    report = json.loads(AE_REPORT.read_text(encoding="utf-8"))
    report["dependency_pin"] = {"before": before, "after": after, "unchanged": before == after}
    assert any(fragment in p for p in ae_compat.evaluate(report))


# --- SHA256SUMS ---------------------------------------------------------------

def _report(path: Path, dist: Path, **overrides) -> Path:
    data = {
        "framework_version": VERSION,
        "distributions": {
            "wheel": {"name": WHEEL, "sha256": hashlib.sha256((dist / WHEEL).read_bytes()).hexdigest()},
            "sdist": {"name": SDIST, "sha256": hashlib.sha256((dist / SDIST).read_bytes()).hexdigest()},
        },
        "checks": [{"check": "distributions_unchanged_during_verification", "ok": True}],
        "result": "PASS",
    }
    data.update(overrides)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_checksums_write_then_verify_with_bound_reports(tmp_path, capsys):
    dist = _dist(tmp_path)
    sums = tmp_path / "SHA256SUMS"
    assert release_checksums.main(["write", str(dist), "--output", str(sums)]) == 0
    lines = sums.read_text(encoding="utf-8").splitlines()
    assert [l.split("  ")[1] for l in lines] == sorted([WHEEL, SDIST])
    report = _report(tmp_path / "linux.json", dist)
    assert release_checksums.main(["verify", str(sums), "--dist-dir", str(dist), "--report", str(report)]) == 0
    assert "RELEASE_ASSETS_VERIFIED" in capsys.readouterr().out
    assert release_checksums.main(["write", str(dist), "--output", str(sums)]) == 1


@pytest.mark.parametrize("case", ["stray_file", "output_in_dist", "wrong_version"])
def test_checksums_write_refuses_ambiguous_input(tmp_path, case):
    dist = _dist(tmp_path)
    argv = ["write", str(dist), "--output", str(tmp_path / "SHA256SUMS")]
    if case == "stray_file":
        (dist / "atestframework-0.1.0rc1-py3-none-any.whl").write_bytes(b"old")
    elif case == "output_in_dist":
        argv[-1] = str(dist / "SHA256SUMS")
    else:
        argv += ["--version", "0.1.0rc1"]
    assert release_checksums.main(argv) == 1
    assert not (tmp_path / "SHA256SUMS").exists() and not (dist / "SHA256SUMS").exists()


def _compat(path: Path, dist: Path, **overrides) -> Path:
    data = {
        "wheel": {"name": WHEEL, "sha256": hashlib.sha256((dist / WHEEL).read_bytes()).hexdigest()},
        "wheel_source": "given (--wheel); not rebuilt",
        "result": ae_compat.RESULT_COMPATIBLE,
        "disclosure": ae_compat.DISCLOSURE,
        "problems": [],
    }
    data.update(overrides)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_compat_constant_matches_ae_tool():
    assert release_checksums.COMPATIBLE == ae_compat.RESULT_COMPATIBLE


@pytest.mark.parametrize("overrides,ok", [
    ({}, True),
    ({"wheel_source": "built from the framework checkout"}, False),
    ({"result": "FAIL", "problems": ["x"]}, False),
    ({"disclosure": ""}, False),
    ({"wheel": {"name": WHEEL, "sha256": "0" * 64}}, False),
])
def test_checksums_verify_binds_compat_report_to_wheel(tmp_path, overrides, ok):
    dist = _dist(tmp_path)
    sums = tmp_path / "SHA256SUMS"
    release_checksums.main(["write", str(dist), "--output", str(sums)])
    compat = _compat(tmp_path / "compat.json", dist, **overrides)
    rc = release_checksums.main(["verify", str(sums), "--dist-dir", str(dist), "--compat-report", str(compat)])
    assert (rc == 0) is ok


@pytest.mark.parametrize("case", ["substituted_wheel", "missing_sdist", "report_other_file", "report_failed", "report_unbound"])
def test_checksums_verify_detects_substitution(tmp_path, capsys, case):
    dist = _dist(tmp_path)
    sums = tmp_path / "SHA256SUMS"
    release_checksums.main(["write", str(dist), "--output", str(sums)])
    report = _report(tmp_path / "r.json", dist)
    if case == "substituted_wheel":
        (dist / WHEEL).write_bytes(b"rebuilt wheel")
    elif case == "missing_sdist":
        (dist / SDIST).unlink()
    elif case == "report_other_file":
        data = json.loads(report.read_text(encoding="utf-8"))
        data["distributions"]["wheel"]["sha256"] = "0" * 64
        report.write_text(json.dumps(data), encoding="utf-8")
    elif case == "report_failed":
        _report(report, dist, result="FAIL")
    else:
        _report(report, dist, checks=[{"check": "wheel_filename", "ok": True}])
    rc = release_checksums.main(["verify", str(sums), "--dist-dir", str(dist), "--report", str(report)])
    assert rc == 1 and "RELEASE_ASSETS_NOT_VERIFIED" in capsys.readouterr().out


def test_installed_admission_probe_uses_an_isolated_anchor(tmp_path):
    import subprocess

    from atestframework.admit.host_authority import authority_file_path

    anchor = authority_file_path()
    before = anchor.read_bytes() if anchor.is_file() else None
    scratch = tmp_path / "admission"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "verify_installed_admission.py"), "--scratch", str(scratch)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    report = json.loads(proc.stdout.strip().splitlines()[-1])
    assert report["result"] == "PASS"
    assert report["transmissions"] == 0 and report["emulators_launched"] == 0
    assert report["authority_anchor_unchanged"] is True
    after = anchor.read_bytes() if anchor.is_file() else None
    assert before == after
