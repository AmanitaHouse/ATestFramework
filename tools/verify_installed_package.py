#!/usr/bin/env python3
"""Verify the built distributions as an independent consumer would use them.

1. Builds the wheel and sdist (``python -m build``) unless ``--dist-dir`` is given,
   inspects their contents and metadata, and rebuilds a wheel from the sdist.
2. Installs the wheel non-editably (``--no-index``) into a fresh virtual
   environment outside the framework checkout, with ``PYTHONPATH`` removed.
3. Copies ``examples/consumer`` outside the checkout and runs it with the
   installed ``atest``: passing test, assertion failure, infrastructure failure
   and the resulting target hold, invalid input, suite, evidence inspection,
   extension registration and the programmatic API.

Writes a JSON report without absolute paths. Exit status 0 only when every check
passes. Simulated targets only: no emulator, network target or hardware.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import venv
import zipfile
from email.parser import Parser
from pathlib import Path

from owned_scratch import OwnedScratch, ScratchRefused
from write_once import OutputRefused, check_new_output, write_new_text

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
CONSUMER_EXAMPLE = ROOT / "examples" / "consumer"
BUILTIN_ADAPTERS = {
    "confined_echo_shell",
    "disposable_amigaos_observation",
    "disposable_lifecycle",
    "isolated_observation",
    "simulated",
}
PUBLIC_MODULES = (
    "atestframework",
    "atestframework.cli",
    "atestframework.adapt",
    "atestframework.admit",
    "atestframework.admit.host_authority",
    "atestframework.qualification_profile",
    "atestframework.qualification_plans",
    "atestframework.adapt.amigent.environment_qualification",
    "atestframework.extensions",
    "atestframework.model",
    "atestframework.validate",
    "atestframework.results",
    "atestframework.lifecycle",
    "atestframework.disposition.store",
    "atestframework.orchestrate.queue",
    "atestframework.session",
    "atestframework.target_config",
)


class Checks:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def record(self, name: str, ok: bool, detail: str = "") -> bool:
        self.items.append({"check": name, "ok": bool(ok), "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f": {detail}" if detail else ""), flush=True)
        return bool(ok)

    @property
    def passed(self) -> bool:
        return bool(self.items) and all(i["ok"] for i in self.items)


def source_version() -> str:
    tree = ast.parse((SRC / "atestframework" / "__init__.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "__version__" for t in node.targets
        ):
            return ast.literal_eval(node.value)
    raise SystemExit("cannot read __version__ from src/atestframework/__init__.py")


def source_modules() -> set[str]:
    return {
        p.relative_to(SRC).as_posix()
        for p in (SRC / "atestframework").rglob("*.py")
        if "__pycache__" not in p.parts
    }


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clean_env() -> dict[str, str]:
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "PIP_REQUIRE_VIRTUALENV"):
        env.pop(key, None)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def run(cmd: list, *, cwd: Path, check: bool = False) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        [str(c) for c in cmd], cwd=str(cwd), env=clean_env(),
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if check and proc.returncode != 0:
        raise SystemExit(
            f"command failed ({proc.returncode}): {' '.join(map(str, cmd))}\n"
            f"{proc.stdout}\n{proc.stderr}"
        )
    return proc


def is_within(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def build_distributions(dist_dir: Path) -> None:
    probe = run([sys.executable, "-m", "build", "--version"], cwd=ROOT)
    if probe.returncode != 0:
        raise SystemExit("python -m build is unavailable; install it with: python -m pip install build")
    run([sys.executable, "-m", "build", "--outdir", dist_dir, ROOT], cwd=ROOT, check=True)


def find_dists(dist_dir: Path) -> tuple[Path, Path]:
    wheels = sorted(dist_dir.glob("atestframework-*.whl"))
    sdists = sorted(dist_dir.glob("atestframework-*.tar.gz"))
    if len(wheels) != 1 or len(sdists) != 1:
        raise SystemExit(f"expected one wheel and one sdist in the dist directory, found {len(wheels)} and {len(sdists)}")
    return wheels[0], sdists[0]


def wheel_files(wheel: Path) -> list[str]:
    with zipfile.ZipFile(wheel) as zf:
        return zf.namelist()


def check_wheel(checks: Checks, wheel: Path, version: str) -> None:
    names = wheel_files(wheel)
    checks.record("wheel_filename", wheel.name == f"atestframework-{version}-py3-none-any.whl", wheel.name)
    dist_info = f"atestframework-{version}.dist-info/"
    with zipfile.ZipFile(wheel) as zf:
        meta = Parser().parsestr(zf.read(dist_info + "METADATA").decode("utf-8"))
        entry_points = zf.read(dist_info + "entry_points.txt").decode("utf-8")
    checks.record("wheel_metadata_name", meta["Name"] == "atestframework", meta["Name"])
    checks.record("wheel_metadata_version", meta["Version"] == version, meta["Version"])
    checks.record("wheel_requires_python", meta["Requires-Python"] == ">=3.11", meta["Requires-Python"] or "")
    checks.record("wheel_license_expression", meta["License-Expression"] == "MIT", meta["License-Expression"] or "missing")
    checks.record("wheel_readme_included", bool(meta.get_payload() and "ATestFramework" in meta.get_payload()))
    checks.record(
        "wheel_console_script",
        "atest = atestframework.cli:main" in entry_points.replace("  ", " "),
    )
    top_level = {n.split("/", 1)[0] for n in names}
    checks.record(
        "wheel_top_level_only_package",
        top_level == {"atestframework", f"atestframework-{version}.dist-info"},
        ", ".join(sorted(top_level)),
    )
    py_in_wheel = {n for n in names if n.endswith(".py")}
    missing = sorted(source_modules() - py_in_wheel)
    checks.record("wheel_contains_every_source_module", not missing, f"{len(py_in_wheel)} modules" if not missing else f"missing {missing[:5]}")
    licence_member = dist_info + "licenses/LICENSE"
    licence_text = ""
    if licence_member in names:
        with zipfile.ZipFile(wheel) as zf:
            licence_text = zf.read(licence_member).decode("utf-8")
    checks.record(
        "wheel_license_file",
        meta.get_all("License-File") == ["LICENSE"] and same_licence(licence_text),
        f"{licence_member}; License-File: {meta.get_all('License-File')}",
    )


def same_licence(text: str) -> bool:
    expected = (ROOT / "LICENSE").read_text(encoding="utf-8")
    return bool(text) and text.replace("\r\n", "\n").strip() == expected.replace("\r\n", "\n").strip()


def check_sdist(checks: Checks, sdist: Path, version: str) -> None:
    prefix = f"atestframework-{version}/"
    with tarfile.open(sdist) as tf:
        names = {m.name for m in tf.getmembers()}
        licence = tf.extractfile(prefix + "LICENSE") if prefix + "LICENSE" in names else None
        licence_text = licence.read().decode("utf-8") if licence else ""
    checks.record("sdist_filename", sdist.name == f"atestframework-{version}.tar.gz", sdist.name)
    required = {prefix + "pyproject.toml", prefix + "README.md", prefix + "PKG-INFO"}
    checks.record("sdist_has_project_files", required <= names, ", ".join(sorted(n[len(prefix):] for n in required - names)) or "pyproject.toml, README.md, PKG-INFO")
    missing = sorted(m for m in source_modules() if prefix + "src/" + m not in names)
    checks.record("sdist_contains_every_source_module", not missing, "" if not missing else f"missing {missing[:5]}")
    checks.record("sdist_license_file", same_licence(licence_text), "LICENSE matches the checkout's LICENSE")


def check_sdist_rebuild(checks: Checks, sdist: Path, wheel: Path, work: Path) -> None:
    out = work / "sdist-rebuild"
    out.mkdir()
    proc = run([sys.executable, "-m", "pip", "wheel", "--no-deps", "--wheel-dir", out, sdist], cwd=work)
    rebuilt = sorted(out.glob("atestframework-*.whl"))
    if proc.returncode != 0 or len(rebuilt) != 1:
        checks.record("sdist_rebuilds_equivalent_wheel", False, (proc.stderr or proc.stdout)[-300:])
        return
    same = set(wheel_files(rebuilt[0])) == set(wheel_files(wheel))
    checks.record("sdist_rebuilds_equivalent_wheel", same, "same file set as the built wheel" if same else "file sets differ")


def venv_paths(venv_dir: Path) -> tuple[Path, Path]:
    if sys.platform == "win32":
        return venv_dir / "Scripts" / "python.exe", venv_dir / "Scripts" / "atest.exe"
    return venv_dir / "bin" / "python", venv_dir / "bin" / "atest"


def parse_stderr_value(stderr: str, key: str) -> str:
    for line in stderr.splitlines():
        if line.startswith(key + "="):
            return line.split("=", 1)[1].strip()
    return ""


def inspect_run(checks: Checks, label: str, proc, *, rc: int, functional: str,
                infrastructure: str, cleanup: str, tainted: bool) -> dict:
    try:
        result = json.loads(proc.stdout)
    except json.JSONDecodeError:
        checks.record(f"{label}_result_json", False, proc.stderr[-300:])
        return {}
    dims = (result.get("functional"), result.get("infrastructure"), result.get("cleanup"), result.get("tainted"))
    checks.record(
        f"{label}_outcome",
        proc.returncode == rc and dims == (functional, infrastructure, cleanup, tainted),
        f"exit={proc.returncode} functional={dims[0]} infrastructure={dims[1]} cleanup={dims[2]} tainted={dims[3]}",
    )
    evidence_dir = Path(parse_stderr_value(proc.stderr, "evidence_dir"))
    result_file = evidence_dir / "result.json"
    index_file = evidence_dir / "evidence_index.json"
    ok = result_file.is_file() and index_file.is_file()
    detail = ""
    if ok:
        durable = json.loads(result_file.read_text(encoding="utf-8"))
        index = json.loads(index_file.read_text(encoding="utf-8"))
        payloads_ok = all(
            entry.get("status") == "durably_persisted"
            and (evidence_dir / "evidence" / entry["payload_file"]).is_file()
            for entry in index if entry.get("payload_file")
        )
        ok = durable.get("run_id") == result.get("run_id") and durable.get("functional") == functional and payloads_ok
        detail = f"{len(index)} evidence entries; completeness={durable.get('evidence_completeness')}"
    checks.record(f"{label}_evidence_inspected", ok, detail)
    return result


def consumer_scenarios(checks: Checks, py: Path, atest: Path, consumer: Path, version: str) -> None:
    proc = run([atest, "--version"], cwd=consumer)
    checks.record("cli_version", proc.returncode == 0 and proc.stdout.strip() == f"atest {version}", proc.stdout.strip())

    proc = run([atest, "list-adapters"], cwd=consumer)
    adapters = set(json.loads(proc.stdout)["adapters"]) if proc.returncode == 0 else set()
    checks.record("cli_list_adapters", BUILTIN_ADAPTERS <= adapters, ", ".join(sorted(adapters)))

    proc = run([atest, "list-capabilities", "--target-config", "targets/simulated.json"], cwd=consumer)
    caps = json.loads(proc.stdout) if proc.returncode == 0 else {}
    ops = {o["op"] for o in caps.get("operations", [])}
    checks.record(
        "extension_registration_visible",
        "tag_echo" in ops and "output_startswith" in caps.get("assertions", [])
        and "consumer_comms_fault" in caps.get("adapters", []),
        "tag_echo, output_startswith, consumer_comms_fault",
    )

    sim = ["--target-config", "targets/simulated.json"]
    fault = ["--target-config", "targets/comms_fault.json"]
    inspect_run(checks, "pass", run([atest, "run", "tests/echo_pass.json", *sim], cwd=consumer),
                rc=0, functional="PASS", infrastructure="COMPLETED", cleanup="CLEAN", tainted=False)
    inspect_run(checks, "assertion_failure", run([atest, "run", "tests/echo_assertion_fail.json", *sim], cwd=consumer),
                rc=2, functional="FAIL", infrastructure="COMPLETED", cleanup="CLEAN", tainted=False)
    inspect_run(checks, "extension_operation", run([atest, "run", "tests/tag_echo.json", *sim], cwd=consumer),
                rc=0, functional="PASS", infrastructure="COMPLETED", cleanup="CLEANUP_NOT_REQUIRED", tainted=False)
    inspect_run(checks, "application_lifecycle", run([atest, "run", "tests/app_lifecycle.json", *sim], cwd=consumer),
                rc=0, functional="PASS", infrastructure="COMPLETED", cleanup="CLEAN", tainted=False)
    inspect_run(checks, "infrastructure_failure", run([atest, "run", "tests/echo_pass.json", *fault], cwd=consumer),
                rc=1, functional="NOT_EXECUTED", infrastructure="COMMUNICATIONS_LOST",
                cleanup="CLEANUP_WITHHELD", tainted=True)
    held = run([atest, "run", "tests/echo_pass.json", *fault], cwd=consumer)
    held_result = json.loads(held.stdout) if held.stdout.strip() else {}
    record = consumer / ".atestframework" / "host-state" / "targets" / "consumer-comms-fault.json"
    disposition = json.loads(record.read_text(encoding="utf-8")).get("disposition") if record.is_file() else None
    checks.record(
        "held_target_refused",
        held.returncode == 1 and held_result.get("infrastructure") == "PREREQUISITE_BLOCKED"
        and disposition == "RECOVERY_REQUIRED",
        f"exit={held.returncode} infrastructure={held_result.get('infrastructure')} disposition={disposition}",
    )

    (consumer / "invalid.json").write_text('{"id": "broken"', encoding="utf-8")
    proc = run([atest, "run", "invalid.json", *sim], cwd=consumer)
    checks.record(
        "invalid_input_reported",
        proc.returncode == 1 and proc.stderr.strip().startswith("atest: error:") and "Traceback" not in proc.stderr,
        proc.stderr.strip().splitlines()[0] if proc.stderr.strip() else "",
    )

    proc = run([atest, "suite", "suite.manifest.json", *sim], cwd=consumer)
    summary = json.loads(proc.stdout) if proc.returncode in (0, 1, 2) and proc.stdout.strip() else {}
    acc = summary.get("accounting", {})
    checks.record(
        "suite_execution",
        proc.returncode == 0 and summary.get("label") == "SUITE_PASS" and acc.get("total") == 3
        and acc.get("functional_pass") == 3 and proc.stderr.strip().endswith("SUITE_PASS"),
        f"exit={proc.returncode} label={summary.get('label')} total={acc.get('total')}",
    )

    proc = run([py, "run_programmatically.py"], cwd=consumer)
    checks.record("programmatic_api", proc.returncode == 0 and proc.stdout.count("functional=PASS") == 2,
                  f"exit={proc.returncode}")


def admission_probe(checks: Checks, py: Path, work: Path) -> None:
    """Run admission checks with the installed interpreter, outside the checkout."""
    script = work / "verify_installed_admission.py"
    shutil.copyfile(ROOT / "tools" / "verify_installed_admission.py", script)
    fixture = work / "admission-scratch"
    proc = run([py, script, "--scratch", fixture], cwd=work)
    payload = {}
    if proc.stdout.strip():
        try:
            payload = json.loads(proc.stdout.strip().splitlines()[-1])
        except json.JSONDecodeError:
            payload = {}
    ok = (
        proc.returncode == 0
        and payload.get("result") == "PASS"
        and payload.get("transmissions") == 0
        and payload.get("emulators_launched") == 0
        and payload.get("authority_anchor_unchanged") is True
    )
    detail = payload.get("result") or (proc.stderr or proc.stdout)[-300:]
    checks.record("installed_admission_probe", ok, str(detail))


def install_checks(checks: Checks, py: Path, wheel: Path, venv_dir: Path, consumer: Path, version: str) -> None:
    proc = run([py, "-m", "pip", "install", "--no-index", "--no-deps", wheel], cwd=consumer)
    checks.record("wheel_installs_offline", proc.returncode == 0, (proc.stderr or "")[-300:] if proc.returncode else "pip install --no-index")
    probe = (
        "import json, sys, importlib.metadata as m, atestframework, pathlib\n"
        "d = m.distribution('atestframework')\n"
        "direct = json.loads(d.read_text('direct_url.json') or '{}')\n"
        "print(json.dumps({'file': str(pathlib.Path(atestframework.__file__).resolve()),"
        " 'version': atestframework.__version__, 'metadata_version': d.version,"
        " 'editable': bool(direct.get('dir_info', {}).get('editable')), 'sys_path': sys.path}))\n"
    )
    proc = run([py, "-c", probe], cwd=consumer)
    info = json.loads(proc.stdout) if proc.returncode == 0 else {}
    location = Path(info.get("file", ""))
    checks.record(
        "imported_from_installed_package",
        bool(info) and is_within(location, venv_dir) and not is_within(location, ROOT),
        "site-packages inside the consumer virtual environment",
    )
    checks.record("not_editable", info.get("editable") is False)
    checks.record("checkout_not_on_sys_path",
                  bool(info) and not any(p and is_within(Path(p), ROOT) for p in info.get("sys_path", [])))
    checks.record("version_identity",
                  info.get("version") == version and info.get("metadata_version") == version,
                  f"__version__={info.get('version')} metadata={info.get('metadata_version')}")
    failures = []
    for module in PUBLIC_MODULES:
        proc = run([py, "-c", f"import {module}"], cwd=consumer)
        if proc.returncode != 0:
            failures.append(f"{module}: {proc.stderr.strip().splitlines()[-1] if proc.stderr.strip() else proc.returncode}")
    checks.record("public_modules_import_first", not failures, f"{len(PUBLIC_MODULES)} modules" if not failures else "; ".join(failures))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dist-dir", type=Path, help="Use the wheel and sdist in this directory instead of building")
    parser.add_argument("--workdir", type=Path,
                        help="New scratch directory to create; it must not exist yet and must not overlap "
                             "the checkout, --dist-dir or --report (default: new temporary directory)")
    parser.add_argument("--report", type=Path,
                        help="Write the JSON report to this new file; an existing file, or a path inside "
                             "--dist-dir or the package source, is refused")
    parser.add_argument("--skip-sdist-rebuild", action="store_true",
                        help="Do not rebuild a wheel from the sdist (that step downloads build requirements)")
    parser.add_argument("--keep", action="store_true", help="Keep the scratch directory")
    args = parser.parse_args(argv)

    if args.dist_dir and not args.dist_dir.is_dir():
        print(f"verify_installed_package: refused: --dist-dir {args.dist_dir} is not a directory", file=sys.stderr)
        return 1
    report_path = None
    if args.report:
        try:
            report_path = check_new_output(
                args.report, keep_clear_of={"dist directory": args.dist_dir, "package source tree": SRC},
            )
        except OutputRefused as exc:
            print(f"verify_installed_package: refused: --report {exc}", file=sys.stderr)
            return 1
    try:
        scratch = OwnedScratch.create(
            args.workdir,
            prefix="atest-package-verify-",
            keep_clear_of={
                "framework checkout": ROOT,
                "dist directory": args.dist_dir,
                "report path": args.report,
            },
        )
    except ScratchRefused as exc:
        print(f"verify_installed_package: refused: {exc}", file=sys.stderr)
        return 1
    work = scratch.path
    checks = Checks()
    version = source_version()
    report = {
        "tool": "tools/verify_installed_package.py",
        "framework_version": version,
        "platform": f"{platform.system()} {platform.release()} {platform.machine()}",
        "python": platform.python_version(),
    }
    error = ""
    try:
        dist_dir = args.dist_dir.resolve() if args.dist_dir else work / "dist"
        if not args.dist_dir:
            build_distributions(dist_dir)
        wheel, sdist = find_dists(dist_dir)
        report["distributions"] = {
            "wheel": {"name": wheel.name, "sha256": sha256(wheel), "bytes": wheel.stat().st_size},
            "sdist": {"name": sdist.name, "sha256": sha256(sdist), "bytes": sdist.stat().st_size},
        }
        check_wheel(checks, wheel, version)
        check_sdist(checks, sdist, version)
        if not args.skip_sdist_rebuild:
            check_sdist_rebuild(checks, sdist, wheel, work)

        venv_dir = work / "venv"
        venv.create(venv_dir, with_pip=True, clear=True)
        py, atest = venv_paths(venv_dir)
        consumer = work / "consumer"
        shutil.copytree(CONSUMER_EXAMPLE, consumer, ignore=shutil.ignore_patterns("__pycache__", ".atestframework"))
        install_checks(checks, py, wheel, venv_dir, consumer, version)
        consumer_scenarios(checks, py, atest, consumer, version)
        admission_probe(checks, py, work)

        recorded = report["distributions"]
        checks.record(
            "distributions_unchanged_during_verification",
            sha256(wheel) == recorded["wheel"]["sha256"] and sha256(sdist) == recorded["sdist"]["sha256"],
            "SHA-256 of both files identical before and after",
        )
    except SystemExit as exc:
        error = str(exc.code)
        print(f"verify_installed_package: {error}", file=sys.stderr)
    finally:
        if args.keep:
            print(f"scratch directory kept: {work}")
        elif not scratch.cleanup():
            print(f"verify_installed_package: scratch directory {work} not removed: ownership marker missing or changed",
                  file=sys.stderr)
    passed = checks.passed and not error
    report["scratch_outside_checkout"] = not is_within(work, ROOT)
    report["checks"] = checks.items
    if error:
        report["error"] = error
    report["result"] = "PASS" if passed else "FAIL"
    if report_path:
        try:
            write_new_text(report_path, json.dumps(report, indent=2) + "\n")
        except FileExistsError:
            print(f"verify_installed_package: report {args.report} appeared during verification; not overwritten",
                  file=sys.stderr)
            passed = False
    print(f"PACKAGE_VERIFICATION_{'PASS' if passed else 'FAIL'} ({sum(i['ok'] for i in checks.items)}/{len(checks.items)} checks)")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
