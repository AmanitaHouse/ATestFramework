#!/usr/bin/env python3
"""Deterministic offline reference workflow for the published 0.1.0rc2 wheel.

Each invocation creates a new state directory and leaves every earlier
invocation in place, including its dispositions. It replays statically
inspected file facts. It does not execute C:Avail, and it does not launch an
emulator. Genuine disposable admission is refused before contact; that refusal
is the Phase 5 architectural blocker.

Usage (from this directory, with the published wheel already installed):

    python workflow.py --wheel <published-wheel> --amigent <AmiGent checkout> --summary <new-file.json>
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import uuid
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent
PUBLISHED_WHEEL_SHA256 = "65b247e7c2daa5bdd6a02981bbb46407cd696cfcac0bde86723c1c805aa28225"
ADMITTED_MACHINE_ID = "disposable-amigaos-a4000"
ADMITTED_PORT = 16801
IDENTITY_NEEDLE = f"does not match {ADMITTED_MACHINE_ID!r}"
ENDPOINT_NEEDLE = f"port {ADMITTED_PORT + 1} is not {ADMITTED_PORT}"


def require(condition: bool, message: str, problems: list[str]) -> None:
    if not condition:
        problems.append(message)


def consumer_env(base: dict[str, str] | None = None) -> dict[str, str]:
    """Environment for atest. A source tree on PYTHONPATH is not admitted."""
    env = dict(os.environ if base is None else base)
    env.pop("PYTHONPATH", None)
    return env


def allocate_invocation_root(base: Path) -> Path:
    """Create a new invocation directory. Never removes or reuses another one."""
    root = base / "invocations" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=False)
    return root


def file_url_to_path(url: str) -> Path | None:
    if not url.startswith("file:"):
        return None
    raw = unquote(urlparse(url).path)
    if os.name == "nt" and len(raw) >= 3 and raw[0] == "/" and raw[2] == ":":
        raw = raw[1:]
    return Path(raw)


def installed_archive_sha256(direct_url: dict) -> str:
    archive = direct_url.get("archive_info") or {}
    hashes = archive.get("hashes") or {}
    if isinstance(hashes, dict) and hashes.get("sha256"):
        return str(hashes["sha256"])
    legacy = str(archive.get("hash") or "")
    if legacy.startswith("sha256="):
        return legacy.split("=", 1)[1]
    return ""


def installation_problems(
    *,
    wheel: Path,
    wheel_sha256: str,
    direct_url: dict,
    module_file: Path,
    prefix: Path,
) -> list[str]:
    """The running install must be the non-editable published wheel, and that wheel only."""
    problems: list[str] = []
    require(
        wheel_sha256 == PUBLISHED_WHEEL_SHA256,
        f"wheel SHA-256 {wheel_sha256} != published {PUBLISHED_WHEEL_SHA256}",
        problems,
    )
    require("dir_info" not in direct_url, "install is editable (direct_url dir_info)", problems)
    installed = installed_archive_sha256(direct_url)
    require(
        installed == wheel_sha256,
        f"installed archive SHA-256 {installed or '(missing)'} != wheel {wheel_sha256}",
        problems,
    )
    origin = file_url_to_path(str(direct_url.get("url") or ""))
    require(origin is not None, "installed direct_url has no file URL for the wheel", problems)
    if origin is not None:
        require(
            origin.resolve() == wheel.resolve(),
            f"install origin {origin} is not the supplied wheel {wheel}",
            problems,
        )
    try:
        module_file.resolve().relative_to(prefix.resolve())
    except ValueError:
        problems.append(
            f"atestframework loaded from {module_file}, outside the installation prefix {prefix}"
        )
    return problems


def probe_installation() -> dict:
    from importlib.metadata import distribution

    import atestframework

    text = ""
    for path in distribution("atestframework").files or []:
        if path.name == "direct_url.json":
            text = path.read_text(encoding="utf-8")
            break
    return {
        "direct_url": json.loads(text) if text else {},
        "module_file": str(Path(atestframework.__file__).resolve()),
        "prefix": str(Path(sys.prefix).resolve()),
    }


def hold_sequence_problems(first: dict, second: dict) -> list[str]:
    """The first run must lose communications; the next run must be held.

    Callers must pass complete result objects. An exit status is not evidence.
    """
    problems: list[str] = []
    require(
        first.get("infrastructure") == "COMMUNICATIONS_LOST",
        f"initial infrastructure {first.get('infrastructure')!r} != COMMUNICATIONS_LOST",
        problems,
    )
    require(first.get("functional") == "NOT_EXECUTED", "communications loss executed the test", problems)
    require(first.get("tainted") is True, "communications loss did not hold the target", problems)
    require(
        second.get("infrastructure") == "PREREQUISITE_BLOCKED",
        f"subsequent infrastructure {second.get('infrastructure')!r} != PREREQUISITE_BLOCKED",
        problems,
    )
    require(second.get("functional") == "NOT_EXECUTED", "held target still executed the test", problems)
    return problems


_RUN_FIELDS = {
    "wrong-version": ("functional", "infrastructure", "cleanup"),
    "communications-loss": ("functional", "infrastructure", "tainted"),
    "held-target": ("functional", "infrastructure"),
}
_SUITE_ROW_FIELDS = ("test_id", "functional", "infrastructure", "cleanup")


def invocation_result(problems: list[str]) -> str:
    """Overall workflow verdict. Any evidence problem is a failure."""
    return "PASS" if not problems else "FAIL"


def _missing_fields(value: dict, fields: tuple[str, ...]) -> list[str]:
    missing: list[str] = []
    for name in fields:
        if name not in value or value[name] is None or value[name] == "":
            missing.append(name)
    return missing


def parse_result_object(stdout: str, label: str) -> tuple[dict | None, list[str]]:
    """Parse mandatory JSON result evidence. Exit status is not a substitute."""
    text = stdout.strip()
    if not text:
        return None, [f"{label} result evidence is missing"]
    start = text.find("{")
    if start < 0:
        return None, [f"{label} result evidence is malformed"]
    try:
        value = json.loads(text[start:])
    except json.JSONDecodeError:
        return None, [f"{label} result evidence is malformed"]
    if not isinstance(value, dict):
        return None, [f"{label} result evidence is malformed"]
    return value, []


def parse_run_evidence(stdout: str, label: str) -> tuple[dict | None, list[str]]:
    """A run result is mandatory, and it must carry every field that check uses."""
    value, problems = parse_result_object(stdout, label)
    if value is None:
        return None, problems
    missing = _missing_fields(value, _RUN_FIELDS[label])
    if missing:
        problems.append(
            f"{label} result evidence is incomplete: missing {', '.join(missing)}"
        )
        return None, problems
    return value, problems


def wrong_version_problems(returncode: int, stdout: str) -> tuple[dict, list[str]]:
    """Exit 2 is required and is not sufficient. The result must say why."""
    problems: list[str] = []
    require(returncode == 2, f"wrong version exit {returncode}, expected 2", problems)
    evidence, evidence_problems = parse_run_evidence(stdout, "wrong-version")
    problems.extend(evidence_problems)
    if evidence is None:
        return {}, problems
    report = {
        "classification": "simulated_replay",
        "functional": evidence["functional"],
        "infrastructure": evidence["infrastructure"],
        "cleanup": evidence["cleanup"],
    }
    require(evidence["functional"] == "FAIL", "wrong version was not a functional failure", problems)
    require(
        evidence["infrastructure"] == "COMPLETED",
        "wrong version infrastructure was not COMPLETED",
        problems,
    )
    require(evidence["cleanup"] == "CLEAN", "wrong version did not reclaim", problems)
    return report, problems


def communications_loss_problems(returncode: int, stdout: str) -> tuple[dict, list[str]]:
    """Exit 1 is required and is not sufficient for COMMUNICATIONS_LOST."""
    problems: list[str] = []
    require(returncode == 1, f"comms exit {returncode}, expected 1", problems)
    evidence, evidence_problems = parse_run_evidence(stdout, "communications-loss")
    problems.extend(evidence_problems)
    if evidence is None:
        return {}, problems
    return {
        "functional": evidence["functional"],
        "infrastructure": evidence["infrastructure"],
        "tainted": evidence["tainted"],
    }, problems


def held_target_problems(returncode: int, stdout: str) -> tuple[dict, list[str]]:
    """Exit 1 is required and is not sufficient for PREREQUISITE_BLOCKED."""
    problems: list[str] = []
    require(returncode == 1, f"held exit {returncode}, expected 1", problems)
    evidence, evidence_problems = parse_run_evidence(stdout, "held-target")
    problems.extend(evidence_problems)
    if evidence is None:
        return {}, problems
    return {
        "functional": evidence["functional"],
        "infrastructure": evidence["infrastructure"],
    }, problems


def assess_negative_results(
    *,
    wrong_exit: int,
    wrong_stdout: str,
    comms_exit: int,
    comms_stdout: str,
    held_exit: int,
    held_stdout: str,
) -> tuple[dict, list[str]]:
    """Judge the wrong-version run and the communications-loss hold.

    The returned problems are part of the workflow verdict. Empty result
    output leaves them non-empty, so the invocation cannot pass.
    """
    fragment: dict = {
        "wrong_version_exit": wrong_exit,
        "comms_exit": comms_exit,
        "held_exit": held_exit,
    }
    problems: list[str] = []
    wrong_report, wrong_problems = wrong_version_problems(wrong_exit, wrong_stdout)
    problems.extend(wrong_problems)
    if wrong_report:
        fragment["wrong_version"] = wrong_report
    comms_report, comms_problems = communications_loss_problems(comms_exit, comms_stdout)
    held_report, held_problems = held_target_problems(held_exit, held_stdout)
    problems.extend(comms_problems)
    problems.extend(held_problems)
    if comms_report:
        fragment["comms"] = comms_report
    if held_report:
        fragment["held"] = held_report
    if comms_report and held_report:
        problems.extend(hold_sequence_problems(comms_report, held_report))
    return fragment, problems


def suite_result_problems(
    returncode: int,
    stdout: str,
    label: str,
    stderr: str = "",
) -> tuple[dict | None, list[str]]:
    """A suite exit of 0 still needs a complete results array."""
    problems: list[str] = []
    detail = f": {stderr.strip()}" if stderr.strip() else ""
    require(returncode == 0, f"{label} exit {returncode}{detail}", problems)
    evidence, parse_problems = parse_result_object(stdout, label)
    if evidence is None:
        return None, problems + parse_problems
    results = evidence.get("results")
    if not isinstance(results, list) or not results:
        return None, problems + [f"{label} result evidence is incomplete: missing results"]
    for row in results:
        if not isinstance(row, dict):
            return None, problems + [f"{label} result evidence is malformed"]
        missing = _missing_fields(row, _SUITE_ROW_FIELDS)
        if missing:
            return None, problems + [
                f"{label} result evidence is incomplete: missing {', '.join(missing)}"
            ]
    return evidence, problems


def suite_outcome_problems(summary: dict) -> list[str]:
    """The replayed suite must pass the three recorded checks."""
    problems: list[str] = []
    by_id = {row["test_id"]: row for row in summary["results"]}
    avail = by_id.get("amigaos31.avail_identity", {})
    require(avail.get("functional") == "PASS", "recorded Avail version replay did not pass", problems)
    require(avail.get("cleanup") == "CLEAN", f"avail cleanup {avail.get('cleanup')}", problems)
    listing = by_id.get("amigaos31.sys_c_listing", {})
    require(listing.get("functional") == "PASS", "reference C: count replay did not pass", problems)
    life = by_id.get("amigaos31.lifecycle_reclaim", {})
    require(life.get("functional") == "PASS", "simulated lifecycle reclaim did not pass", problems)
    require(life.get("cleanup") == "CLEAN", f"lifecycle cleanup {life.get('cleanup')}", problems)
    return problems


def suite_signature(summary: dict) -> list[tuple]:
    return [
        (row["test_id"], row["functional"], row["infrastructure"], row["cleanup"])
        for row in summary["results"]
    ]


def run_atest(args: list[str], *, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "atestframework.cli", *args],
        cwd=ROOT,
        env=env,
        text=True,
        encoding="utf-8",
        capture_output=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--wheel", type=Path, required=True)
    parser.add_argument("--amigent", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    args = parser.parse_args()
    if args.summary.exists():
        raise SystemExit(f"refusing to overwrite {args.summary}")
    if not args.wheel.is_file():
        raise SystemExit(f"published wheel not found: {args.wheel}")
    if not args.amigent.is_dir():
        raise SystemExit(f"AmiGent checkout is not a directory: {args.amigent}")

    problems: list[str] = []
    invocation = allocate_invocation_root(ROOT / "run-state")
    report: dict = {
        "increment": "offline_reference_consumer",
        "genuine_application_testing": "not_accepted",
        "evidence_classes": {
            "static_inspection": "host-side read of embedded $VER strings and the C: file count",
            "simulated_replay": (
                "amigaos31_reference_sim replays those recorded facts; "
                "this is not functional execution of C:Avail"
            ),
            "genuine_execution": "not performed",
        },
        "invocation_dir": invocation.relative_to(ROOT).as_posix(),
        "installed_version": None,
    }

    wheel_sha = hashlib.sha256(args.wheel.read_bytes()).hexdigest()
    probe = probe_installation()
    report["wheel_sha256"] = wheel_sha
    report["installed_archive_sha256"] = installed_archive_sha256(probe["direct_url"])
    try:
        Path(probe["module_file"]).resolve().relative_to(Path(probe["prefix"]).resolve())
        report["module_file_inside_prefix"] = True
    except ValueError:
        report["module_file_inside_prefix"] = False
    problems.extend(
        installation_problems(
            wheel=args.wheel,
            wheel_sha256=wheel_sha,
            direct_url=probe["direct_url"],
            module_file=Path(probe["module_file"]),
            prefix=Path(probe["prefix"]),
        )
    )

    env = consumer_env()
    version = subprocess.run(
        [sys.executable, "-m", "atestframework.cli", "--version"],
        cwd=ROOT,
        env=env,
        text=True,
        encoding="utf-8",
        capture_output=True,
    )
    report["installed_version"] = (version.stdout or version.stderr).strip()
    require(version.returncode == 0, "atest --version failed", problems)
    require(
        report["installed_version"] == "atest 0.1.0rc2",
        f"installed version {report['installed_version']!r} != 'atest 0.1.0rc2'",
        problems,
    )

    sim = str(ROOT / "targets" / "simulated.json")

    def state(name: str) -> str:
        path = invocation / name
        path.mkdir(exist_ok=False)
        return str(path)

    first = run_atest(
        ["suite", "suite.manifest.json", "--target-config", sim, "--state-dir", state("suite-a")],
        env=env,
    )
    second = run_atest(
        ["suite", "suite.manifest.json", "--target-config", sim, "--state-dir", state("suite-b")],
        env=env,
    )
    report["suite_first_exit"] = first.returncode
    report["suite_second_exit"] = second.returncode
    first_summary, first_problems = suite_result_problems(
        first.returncode, first.stdout, "first suite", first.stderr
    )
    second_summary, second_problems = suite_result_problems(
        second.returncode, second.stdout, "second suite", second.stderr
    )
    problems.extend(first_problems)
    problems.extend(second_problems)
    if first_summary is not None and not first_problems:
        stored = dict(first_summary)
        stored["state_dir"] = (invocation / "suite-a").relative_to(ROOT).as_posix()
        report["suite_first"] = stored
        problems.extend(suite_outcome_problems(first_summary))
    if (
        first_summary is not None
        and second_summary is not None
        and not first_problems
        and not second_problems
    ):
        report["suite_repeatable_within_invocation"] = (
            suite_signature(first_summary) == suite_signature(second_summary)
        )
        require(
            report["suite_repeatable_within_invocation"],
            "the two suite runs did not match",
            problems,
        )

    wrong = run_atest(
        [
            "run", "tests/avail_wrong_version.json",
            "--target-config", sim,
            "--state-dir", state("wrong-version"),
        ],
        env=env,
    )
    comms_target = str(ROOT / "targets" / "comms-fault.json")
    comms_dir = state("comms")
    held_first = run_atest(
        ["run", "tests/avail_identity.json", "--target-config", comms_target, "--state-dir", comms_dir],
        env=env,
    )
    held_second = run_atest(
        ["run", "tests/avail_identity.json", "--target-config", comms_target, "--state-dir", comms_dir],
        env=env,
    )
    fragment, negative_problems = assess_negative_results(
        wrong_exit=wrong.returncode,
        wrong_stdout=wrong.stdout,
        comms_exit=held_first.returncode,
        comms_stdout=held_first.stdout,
        held_exit=held_second.returncode,
        held_stdout=held_second.stdout,
    )
    report.update(fragment)
    problems.extend(negative_problems)

    admission_env = consumer_env()
    admission_env["AMIGENT_SRC"] = str(args.amigent)
    admission_env["ATEST_AMIGAOS31_DUMMY_KEY"] = "not-used-pre-contact"
    identity = run_atest(
        [
            "run", "tests/avail_identity.json",
            "--target-config", str(ROOT / "targets" / "genuine-admission.json"),
            "--state-dir", state("admission-identity"),
        ],
        env=admission_env,
    )
    endpoint = run_atest(
        [
            "run", "tests/avail_identity.json",
            "--target-config", str(ROOT / "targets" / "genuine-endpoint.json"),
            "--state-dir", state("admission-endpoint"),
        ],
        env=admission_env,
    )
    report["architectural_blocker"] = {
        "phase": 5,
        "kind": "hardcoded_disposable_identity_and_endpoint",
        "admitted_machine_id": ADMITTED_MACHINE_ID,
        "admitted_port": ADMITTED_PORT,
        "identity_exit": identity.returncode,
        "identity_stderr": identity.stderr.strip(),
        "endpoint_exit": endpoint.returncode,
        "endpoint_stderr": endpoint.stderr.strip(),
        "classification": "pre_contact_refusal",
        "genuine_execution": "not performed",
    }
    require(identity.returncode == 1, f"identity admission exit {identity.returncode}, expected 1", problems)
    require(IDENTITY_NEEDLE in identity.stderr, "identity restriction was not refused before contact", problems)
    require(endpoint.returncode == 1, f"endpoint admission exit {endpoint.returncode}, expected 1", problems)
    require(ENDPOINT_NEEDLE in endpoint.stderr, "endpoint restriction was not refused before contact", problems)
    require("WinUAE" not in identity.stderr and "WinUAE" not in endpoint.stderr, "admission output mentioned WinUAE", problems)

    report["problems"] = problems
    report["result"] = invocation_result(problems)
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    with args.summary.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")
    print(report["result"])
    print(report["invocation_dir"])
    for problem in problems:
        print(problem, file=sys.stderr)
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
