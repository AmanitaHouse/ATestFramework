#!/usr/bin/env python3
"""Deterministic AmigaOS 3.1 reference workflow.

Runs the published ``atest`` on the consumer specifications. It does not decide
what a passing result should be beyond the checks below, and it does not launch
an emulator. The genuine-admission step is expected to be refused before contact.

Usage (from this directory, with the published wheel already installed):

    python workflow.py --amigent <AmiGent checkout> --summary <new-file.json>
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WHEEL_SHA256 = "65b247e7c2daa5bdd6a02981bbb46407cd696cfcac0bde86723c1c805aa28225"
ADMISSION_NEEDLE = "does not match 'disposable-amigaos-a4000'"


def run_atest(args: list[str], *, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "atestframework.cli", *args],
        cwd=ROOT,
        env=env,
        text=True,
        encoding="utf-8",
        capture_output=True,
    )


def load_json(text: str) -> dict:
    start = text.find("{")
    if start < 0:
        raise SystemExit(f"no JSON in atest output:\n{text}")
    return json.loads(text[start:])


def require(condition: bool, message: str, problems: list[str]) -> None:
    if not condition:
        problems.append(message)


def suite_signature(summary: dict) -> list[tuple]:
    return [
        (row["test_id"], row["functional"], row["infrastructure"], row["cleanup"])
        for row in summary["results"]
    ]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--amigent", type=Path, required=True)
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument(
        "--wheel",
        type=Path,
        default=None,
        help="Published wheel. When given, its SHA-256 is checked and the install must not be editable.",
    )
    args = parser.parse_args()
    if args.summary.exists():
        raise SystemExit(f"refusing to overwrite {args.summary}")
    if not args.amigent.is_dir():
        raise SystemExit(f"AmiGent checkout is not a directory: {args.amigent}")

    problems: list[str] = []
    report: dict = {
        "classification": {
            "simulated": "amigaos31_reference_sim",
            "genuine": "pre_contact_refusal",
        },
        "wheel_sha256": None,
        "installed_version": None,
        "editable_install": None,
    }

    version = subprocess.run(
        [sys.executable, "-m", "atestframework.cli", "--version"],
        cwd=ROOT,
        text=True,
        encoding="utf-8",
        capture_output=True,
    )
    report["installed_version"] = (version.stdout or version.stderr).strip()
    require(version.returncode == 0, "atest --version failed", problems)
    require(
        "0.1.0rc2" in report["installed_version"],
        f"installed version is not 0.1.0rc2: {report['installed_version']!r}",
        problems,
    )

    if args.wheel is not None:
        import hashlib

        digest = hashlib.sha256(args.wheel.read_bytes()).hexdigest()
        report["wheel_sha256"] = digest
        require(digest == WHEEL_SHA256, f"wheel SHA-256 {digest} != published {WHEEL_SHA256}", problems)
        probe = subprocess.run(
            [
                sys.executable,
                "-c",
                "from importlib.metadata import distribution; "
                "d = distribution('atestframework'); "
                "text = ''; "
                "\nfor path in d.files or []:\n"
                "    if path.name == 'direct_url.json':\n"
                "        text = path.read_text(encoding='utf-8'); break\n"
                "print(text)",
            ],
            text=True,
            encoding="utf-8",
            capture_output=True,
        )
        direct_text = probe.stdout.strip()
        editable = '"dir_info"' in direct_text
        report["editable_install"] = editable
        report["direct_url_present"] = bool(direct_text)
        require(not editable, "install is editable; the published wheel was not installed non-editably", problems)

    sim = ROOT / "targets" / "simulated.json"
    first = run_atest(["suite", "suite.manifest.json", "--target-config", str(sim),
                       "--state-dir", str(ROOT / "run-state" / "suite-a")])
    second = run_atest(["suite", "suite.manifest.json", "--target-config", str(sim),
                        "--state-dir", str(ROOT / "run-state" / "suite-b")])
    report["suite_first_exit"] = first.returncode
    report["suite_second_exit"] = second.returncode
    require(first.returncode == 0, f"first suite exit {first.returncode}: {first.stderr}", problems)
    require(second.returncode == 0, f"second suite exit {second.returncode}: {second.stderr}", problems)
    if first.returncode == 0 and second.returncode == 0:
        first_summary = load_json(first.stdout)
        second_summary = load_json(second.stdout)
        first_summary["state_dir"] = "run-state/suite-a"
        report["suite_first"] = first_summary
        report["repeatable"] = suite_signature(first_summary) == suite_signature(second_summary)
        require(report["repeatable"], "the two suite runs did not match", problems)
        by_id = {row["test_id"]: row for row in first_summary["results"]}
        avail = by_id.get("amigaos31.avail_identity", {})
        require(avail.get("functional") == "PASS", "avail identity did not pass", problems)
        require(avail.get("cleanup") == "CLEAN", f"avail cleanup {avail.get('cleanup')}", problems)
        listing = by_id.get("amigaos31.sys_c_listing", {})
        require(listing.get("functional") == "PASS", "reference C: listing did not pass", problems)
        life = by_id.get("amigaos31.lifecycle_reclaim", {})
        require(life.get("functional") == "PASS", "lifecycle reclaim did not pass", problems)
        require(life.get("cleanup") == "CLEAN", f"lifecycle cleanup {life.get('cleanup')}", problems)

    wrong = run_atest([
        "run", "tests/avail_wrong_version.json",
        "--target-config", str(sim),
        "--state-dir", str(ROOT / "run-state" / "wrong-version"),
    ])
    report["wrong_version_exit"] = wrong.returncode
    require(wrong.returncode == 2, f"wrong version exit {wrong.returncode}, expected 2", problems)
    if wrong.returncode == 2:
        wrong_result = load_json(wrong.stdout)
        report["wrong_version"] = {
            "functional": wrong_result["functional"],
            "infrastructure": wrong_result["infrastructure"],
            "cleanup": wrong_result["cleanup"],
        }
        require(wrong_result["functional"] == "FAIL", "wrong version was not a functional failure", problems)
        require(wrong_result["cleanup"] == "CLEAN", "wrong version did not reclaim", problems)

    comms_dir = str(ROOT / "run-state" / "comms")
    comms_target = str(ROOT / "targets" / "comms-fault.json")
    held_first = run_atest([
        "run", "tests/avail_identity.json",
        "--target-config", comms_target,
        "--state-dir", comms_dir,
    ])
    held_second = run_atest([
        "run", "tests/avail_identity.json",
        "--target-config", comms_target,
        "--state-dir", comms_dir,
    ])
    report["comms_exit"] = held_first.returncode
    report["held_exit"] = held_second.returncode
    require(held_first.returncode == 1, f"comms exit {held_first.returncode}, expected 1", problems)
    require(held_second.returncode == 1, f"held exit {held_second.returncode}, expected 1", problems)
    if held_first.returncode == 1 and held_second.returncode == 1:
        first_hold = load_json(held_first.stdout)
        second_hold = load_json(held_second.stdout)
        report["comms"] = {
            "functional": first_hold["functional"],
            "infrastructure": first_hold["infrastructure"],
            "tainted": first_hold["tainted"],
        }
        report["held"] = {
            "functional": second_hold["functional"],
            "infrastructure": second_hold["infrastructure"],
        }
        require(first_hold["tainted"] is True, "communications loss did not hold the target", problems)
        require(
            second_hold["infrastructure"] == "PREREQUISITE_BLOCKED",
            f"second run infrastructure {second_hold['infrastructure']}",
            problems,
        )
        require(second_hold["functional"] == "NOT_EXECUTED", "held target still executed the test", problems)

    env = os.environ.copy()
    env["AMIGENT_SRC"] = str(args.amigent)
    env["ATEST_AMIGAOS31_DUMMY_KEY"] = "not-used-pre-contact"
    env.pop("PYTHONPATH", None)
    admission = run_atest(
        [
            "run", "tests/avail_identity.json",
            "--target-config", str(ROOT / "targets" / "genuine-admission.json"),
            "--state-dir", str(ROOT / "run-state" / "admission"),
        ],
        env=env,
    )
    report["admission_exit"] = admission.returncode
    report["admission_stderr"] = admission.stderr.strip()
    report["admission_classification"] = "pre_contact_refusal"
    require(admission.returncode == 1, f"admission exit {admission.returncode}, expected 1", problems)
    require(
        ADMISSION_NEEDLE in admission.stderr,
        "admission did not refuse the independent machine id before contact",
        problems,
    )
    require("WinUAE" not in admission.stderr, "admission output mentioned WinUAE", problems)

    report["problems"] = problems
    report["result"] = "PASS" if not problems else "FAIL"
    args.summary.parent.mkdir(parents=True, exist_ok=True)
    with args.summary.open("x", encoding="utf-8", newline="\n") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")
    print(report["result"])
    for problem in problems:
        print(problem, file=sys.stderr)
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
