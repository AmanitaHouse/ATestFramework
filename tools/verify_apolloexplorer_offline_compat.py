#!/usr/bin/env python3
"""ApolloExplorer offline compatibility against a framework wheel built from this checkout.

Offline only: never launches WinUAE, contacts a target or modifies the
ApolloExplorer checkout.

1. Hashes ApolloExplorer's protected evidence (atest/evidence/{adoption,review,raw},
   atest/artifacts) and records ``git status`` before and after.
2. Builds the framework wheel and installs it non-editably into a fresh virtual
   environment in an owned scratch directory (ApolloExplorer's own pinned venv
   is not touched).
3. Runs ApolloExplorer's offline unit tests as they are. Its adoption harness
   accepts only the pinned VCS installation, so the pinned-commit tests are
   expected to refuse a locally built wheel.
4. Re-runs them with only ``_verify_installed_framework`` stubbed (and AmiGent
   installed non-editably) so the remaining checks exercise the new wheel.
5. Runs ApolloExplorer's simulated suite with a scratch ``--state-dir``.

The verdict is ``COMPATIBLE_WITH_VERSION_GATE_STUBBED`` only when every
failure is attributable to the stubbed version gate, the suite passes and no
protected evidence or working-tree state changed; otherwise ``FAIL`` and exit 1.
The stubbed gate is always disclosed: this is not unconditional compatibility.

Usage:
  python tools/verify_apolloexplorer_offline_compat.py --consumer <ApolloExplorer checkout>
      --amigent <AmiGent checkout> --report <path> [--workdir <new scratch dir>]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
import venv
from pathlib import Path

from owned_scratch import OwnedScratch, ScratchRefused, overlaps

FRAMEWORK = Path(__file__).resolve().parents[1]
PROTECTED = ("evidence/adoption", "evidence/review", "evidence/raw", "artifacts")
PIN_IDENTITY_TEST = (
    "tests/unit/test_consumer_adoption_contracts.py::"
    "test_installed_framework_verification_checks_pinned_commit"
)
RESULT_COMPATIBLE = "COMPATIBLE_WITH_VERSION_GATE_STUBBED"
DISCLOSURE = (
    "ApolloExplorer's adoption harness accepts only its pinned framework commit installed "
    "non-editably from version control. This check stubs that version gate "
    "(run_ae_lifecycle_adoption._verify_installed_framework), so a compatible result shows "
    "only that ApolloExplorer's offline tests and simulated suite work with this wheel. It "
    "does not show that ApolloExplorer accepts this build as its pinned dependency, and it "
    "is not a claim of unconditional compatibility."
)
PIN_STUB = '''
import pytest

@pytest.fixture(autouse=True)
def _stub_pinned_framework_gate(request, monkeypatch):
    mod = getattr(request.module, "adoption_mod", None)
    if mod is not None:
        monkeypatch.setattr(mod, "_verify_installed_framework",
                            lambda _commit: (True, "", {"pinned_gate": "stubbed"}))
'''


class StepFailed(Exception):
    pass


def digests(atest: Path) -> dict[str, str]:
    out = {}
    for root in PROTECTED:
        for p in sorted((atest / root).rglob("*")):
            if p.is_file():
                out[p.relative_to(atest).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def run(cmd, cwd: Path, extra_env: dict | None = None) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in {"PYTHONPATH", "VIRTUAL_ENV"}}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env.update(extra_env or {})
    return subprocess.run([str(c) for c in cmd], cwd=cwd, env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def pytest_outcomes(proc: subprocess.CompletedProcess) -> dict:
    lines = proc.stdout.splitlines()
    return {
        "returncode": proc.returncode,
        "passed": sorted(l.split(" ", 1)[1] for l in lines if l.startswith("PASSED ")),
        "failed": sorted(l.split(" ", 1)[1].split(" - ")[0] for l in lines if l.startswith("FAILED ")),
        "errors": sorted(l.split(" ", 1)[1].split(" - ")[0] for l in lines if l.startswith("ERROR ")),
    }


def _pytest_problems(label: str, outcome: dict, explained_failures: set[str]) -> list[str]:
    problems = []
    rc, failed, errors = outcome.get("returncode"), outcome.get("failed", []), outcome.get("errors", [])
    if rc not in (0, 1):
        problems.append(f"{label}: pytest exited {rc} (interrupted, usage error or nothing collected)")
    if errors:
        problems.append(f"{label}: errors {errors}")
    if not outcome.get("passed"):
        problems.append(f"{label}: no passing tests recorded")
    unexpected = sorted(set(failed) - explained_failures)
    if unexpected:
        problems.append(f"{label}: failures not attributable to the version gate {unexpected}")
    if rc == 1 and not failed and not errors:
        problems.append(f"{label}: pytest reported failure without naming a failed test")
    return problems


def evaluate(report: dict) -> list[str]:
    """Every reason the report does not support the stubbed-gate compatibility result."""
    problems = []
    if report.get("error"):
        problems.append(report["error"])
    if not (report.get("framework_import") or {}).get("inside_fresh_venv"):
        problems.append("framework was not imported from the fresh virtual environment")
    stubbed = report.get("unit_tests_pin_gate_stubbed") or {}
    problems += _pytest_problems("unit tests with version gate stubbed", stubbed, {PIN_IDENTITY_TEST})
    gate_explained = set(stubbed.get("passed", [])) | {PIN_IDENTITY_TEST}
    problems += _pytest_problems("unit tests as shipped", report.get("unit_tests") or {}, gate_explained)
    suite = report.get("simulated_suite") or {}
    if suite.get("returncode") != 0 or suite.get("label") != "SUITE_PASS":
        problems.append(f"simulated suite: exit {suite.get('returncode')} label {suite.get('label')}")
    evidence = report.get("protected_evidence") or {}
    if not evidence.get("files"):
        problems.append("no protected evidence files found; is --consumer the ApolloExplorer checkout?")
    if not evidence.get("unchanged") or evidence.get("changed"):
        problems.append(f"protected evidence changed: {evidence.get('changed')}")
    if not report.get("ae_worktree_unchanged"):
        problems.append("ApolloExplorer working-tree status changed")
    return problems


def exercise_wheel(report: dict, atest: Path, amigent: Path, work: Path) -> None:
    (work / "plugins").mkdir()
    (work / "plugins" / "ae_pin_stub.py").write_text(PIN_STUB, encoding="utf-8")

    proc = run([sys.executable, "-m", "build", "--wheel", "--outdir", work / "dist", FRAMEWORK], cwd=work)
    wheels = sorted((work / "dist").glob("atestframework-*.whl"))
    if proc.returncode != 0 or len(wheels) != 1:
        raise StepFailed(f"wheel build failed: {(proc.stderr or proc.stdout)[-500:]}")
    wheel = wheels[0]
    report["wheel"] = {"name": wheel.name, "sha256": hashlib.sha256(wheel.read_bytes()).hexdigest()}

    venv.create(work / "venv", with_pip=True)
    bindir = work / "venv" / ("Scripts" if os.name == "nt" else "bin")
    py, atest_cli = bindir / ("python.exe" if os.name == "nt" else "python"), bindir / "atest"
    for cmd in ([py, "-m", "pip", "install", "--no-index", "--no-deps", wheel],
                [py, "-m", "pip", "install", "--quiet", "pytest"]):
        if run(cmd, cwd=work).returncode != 0:
            raise StepFailed(f"install failed: {' '.join(map(str, cmd[3:]))}")

    probe = run([py, "-c", "import atestframework, json; "
                 "print(json.dumps([atestframework.__file__, atestframework.__version__]))"], cwd=atest)
    if probe.returncode != 0:
        raise StepFailed(f"framework import failed: {probe.stderr[-300:]}")
    location, version = json.loads(probe.stdout)
    report["framework_import"] = {
        "inside_fresh_venv": Path(location).resolve().is_relative_to((work / "venv").resolve()),
        "version": version,
    }

    pytest_args = ["-m", "pytest", "tests/unit", "-p", "no:cacheprovider", "-rA", "-q"]
    report["unit_tests"] = pytest_outcomes(run([py, *pytest_args], cwd=atest))

    if run([py, "-m", "pip", "install", "--quiet", amigent], cwd=work).returncode != 0:
        raise StepFailed("AmiGent install failed")
    stubbed = pytest_outcomes(run([py, *pytest_args, "-p", "ae_pin_stub"], cwd=atest,
                                  extra_env={"PYTHONPATH": str(work / "plugins")}))
    stubbed["note"] = ("only run_ae_lifecycle_adoption._verify_installed_framework stubbed; "
                       "amigent installed non-editably")
    report["unit_tests_pin_gate_stubbed"] = stubbed

    suite = run([atest_cli, "suite", "suite.manifest.json", "--target-config", "targets/simulated.json",
                 "--state-dir", work / "suite-state"], cwd=atest, extra_env={"PYTHONPATH": str(atest)})
    summary = json.loads(suite.stdout) if suite.stdout.strip().startswith("{") else {}
    report["simulated_suite"] = {"returncode": suite.returncode, "label": summary.get("label"),
                                 "accounting": summary.get("accounting"),
                                 "stderr_tail": suite.stderr.strip().splitlines()[-1:]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--consumer", type=Path, required=True, help="ApolloExplorer checkout")
    parser.add_argument("--amigent", type=Path, required=True, help="AmiGent checkout")
    parser.add_argument("--report", type=Path, required=True,
                        help="JSON report path, outside both checkouts and the scratch directory")
    parser.add_argument("--workdir", type=Path,
                        help="New scratch directory to create; it must not exist yet and must not overlap "
                             "any checkout or the report (default: new temporary directory)")
    args = parser.parse_args(argv)

    consumer, amigent, report_path = args.consumer.resolve(), args.amigent.resolve(), args.report.resolve()
    atest = consumer / "atest"
    if not (atest / "suite.manifest.json").is_file():
        print(f"refused: {args.consumer} is not an ApolloExplorer checkout (no atest/suite.manifest.json)",
              file=sys.stderr)
        return 1
    if not (amigent / "pyproject.toml").is_file():
        print(f"refused: {args.amigent} is not an AmiGent checkout (no pyproject.toml)", file=sys.stderr)
        return 1
    for label, checkout in (("ApolloExplorer", consumer), ("AmiGent", amigent)):
        if overlaps(report_path, checkout):
            print(f"refused: --report must be outside the {label} checkout", file=sys.stderr)
            return 1
    try:
        scratch = OwnedScratch.create(
            args.workdir,
            prefix="atest-ae-compat-",
            keep_clear_of={
                "framework checkout": FRAMEWORK,
                "ApolloExplorer checkout": consumer,
                "AmiGent checkout": amigent,
                "report path": report_path,
            },
        )
    except ScratchRefused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 1

    def git(*a):
        return subprocess.run(["git", *a], cwd=consumer, capture_output=True, text=True).stdout.strip()

    report = {
        "framework_commit": subprocess.run(["git", "rev-parse", "HEAD"], cwd=FRAMEWORK,
                                           capture_output=True, text=True).stdout.strip(),
        "ae_commit": git("rev-parse", "HEAD"),
        "ae_status_before": git("status", "--short").splitlines(),
        "platform": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
    }
    before = digests(atest)
    try:
        exercise_wheel(report, atest, amigent, scratch.path)
    except StepFailed as exc:
        report["error"] = str(exc)
    finally:
        if not scratch.cleanup():
            print(f"scratch directory {scratch.path} not removed: ownership marker missing or changed",
                  file=sys.stderr)

    after = digests(atest)
    report["protected_evidence"] = {
        "roots": list(PROTECTED), "files": len(before), "unchanged": before == after,
        "manifest_sha256_before": hashlib.sha256(json.dumps(before, sort_keys=True).encode()).hexdigest(),
        "manifest_sha256_after": hashlib.sha256(json.dumps(after, sort_keys=True).encode()).hexdigest(),
        "changed": sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k)),
    }
    report["ae_status_after"] = git("status", "--short").splitlines()
    report["ae_worktree_unchanged"] = report["ae_status_before"] == report["ae_status_after"]

    problems = evaluate(report)
    report["result"] = "FAIL" if problems else RESULT_COMPATIBLE
    report["disclosure"] = DISCLOSURE
    report["problems"] = problems
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    for problem in problems:
        print(f"problem: {problem}", file=sys.stderr)
    print(f"AE_OFFLINE_COMPAT_{report['result']}")
    print(DISCLOSURE)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
