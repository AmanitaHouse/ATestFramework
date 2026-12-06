#!/usr/bin/env python3
"""ApolloExplorer offline compatibility against a framework wheel built from this checkout.

Produces ``apolloexplorer-offline-compatibility.json``. Offline only: never
launches WinUAE, contacts a target or modifies the ApolloExplorer checkout.

1. Hashes ApolloExplorer's protected evidence (atest/evidence/{adoption,review,raw},
   atest/artifacts) before and after.
2. Builds the framework wheel and installs it non-editably into a fresh virtual
   environment in the scratch directory (ApolloExplorer's own pinned venv is not
   touched).
3. Runs ApolloExplorer's offline unit tests as they are. Its adoption harness
   accepts only the pinned VCS installation, so the pinned-commit tests are
   expected to refuse a locally built wheel.
4. Re-runs them with only ``_verify_installed_framework`` stubbed (and AmiGent
   installed non-editably) so the remaining checks exercise the new wheel.
5. Runs ApolloExplorer's simulated suite with a scratch ``--state-dir``.

Usage:
  python apolloexplorer_offline_compat.py --consumer <ApolloExplorer checkout>
      --amigent <AmiGent checkout> --workdir <scratch dir outside both checkouts>
      --report <path>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import venv
from pathlib import Path

FRAMEWORK = Path(__file__).resolve().parents[4]
PROTECTED = ("evidence/adoption", "evidence/review", "evidence/raw", "artifacts")
PIN_STUB = '''
import pytest

@pytest.fixture(autouse=True)
def _stub_pinned_framework_gate(request, monkeypatch):
    mod = getattr(request.module, "adoption_mod", None)
    if mod is not None:
        monkeypatch.setattr(mod, "_verify_installed_framework",
                            lambda _commit: (True, "", {"pinned_gate": "stubbed"}))
'''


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
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--consumer", type=Path, required=True)
    parser.add_argument("--amigent", type=Path, required=True)
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    consumer, atest = args.consumer.resolve(), args.consumer.resolve() / "atest"
    work = args.workdir.resolve()
    shutil.rmtree(work, ignore_errors=True)
    (work / "plugins").mkdir(parents=True)
    (work / "plugins" / "ae_pin_stub.py").write_text(PIN_STUB, encoding="utf-8")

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

    proc = run([sys.executable, "-m", "build", "--wheel", "--outdir", work / "dist", FRAMEWORK], cwd=work)
    if proc.returncode != 0:
        raise SystemExit(proc.stderr[-2000:])
    [wheel] = (work / "dist").glob("atestframework-*.whl")
    report["wheel"] = {"name": wheel.name, "sha256": hashlib.sha256(wheel.read_bytes()).hexdigest()}

    venv.create(work / "venv", with_pip=True)
    bindir = work / "venv" / ("Scripts" if os.name == "nt" else "bin")
    py, atest_cli = bindir / ("python.exe" if os.name == "nt" else "python"), bindir / "atest"
    for cmd in ([py, "-m", "pip", "install", "--no-index", "--no-deps", wheel],
                [py, "-m", "pip", "install", "--quiet", "pytest"]):
        if run(cmd, cwd=work).returncode != 0:
            raise SystemExit(f"install failed: {cmd}")

    probe = run([py, "-c", "import atestframework, json; "
                 "print(json.dumps([atestframework.__file__, atestframework.__version__]))"], cwd=atest)
    location, version = json.loads(probe.stdout)
    report["framework_import"] = {
        "inside_fresh_venv": Path(location).resolve().is_relative_to((work / "venv").resolve()),
        "version": version,
    }

    pytest_args = ["-m", "pytest", "tests/unit", "-p", "no:cacheprovider", "-rA", "-q"]
    report["unit_tests"] = pytest_outcomes(run([py, *pytest_args], cwd=atest))

    if run([py, "-m", "pip", "install", "--quiet", args.amigent.resolve()], cwd=work).returncode != 0:
        raise SystemExit("AmiGent install failed")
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

    after = digests(atest)
    report["protected_evidence"] = {
        "roots": list(PROTECTED), "files": len(before), "unchanged": before == after,
        "manifest_sha256_before": hashlib.sha256(json.dumps(before, sort_keys=True).encode()).hexdigest(),
        "manifest_sha256_after": hashlib.sha256(json.dumps(after, sort_keys=True).encode()).hexdigest(),
        "changed": sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k)),
    }
    report["ae_status_after"] = git("status", "--short").splitlines()
    report["ae_worktree_unchanged"] = report["ae_status_before"] == report["ae_status_after"]
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)
    print(json.dumps({k: report[k] for k in ("protected_evidence", "ae_worktree_unchanged")}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
