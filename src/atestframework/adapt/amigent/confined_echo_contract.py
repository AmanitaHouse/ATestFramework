"""Ratified confined Echo contract (ADR-0016).

Binds the functional oracle and the production lifecycle definition. Does not
enable physical contact. The WARN-class script is not an exact return code.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from atestframework.model.digest import test_specification_digest
from atestframework.model.load import load_test_file

CONFINED_ECHO_OPERATION = "confined_echo_oracle"
CONFINED_ECHO_CLASS = "confined_echo_execution"
PHYSICAL_CONFINED_ECHO_OBJECTIVE = "PHYSICAL_CONFINED_ECHO_ORACLE"
FUNCTIONAL_SPEC_RELATIVE = "examples/tests/amiga_dos_echo_oracle_formal.json"
LIFECYCLE_SPEC_RELATIVE = "examples/tests/confined_echo_physical_lifecycle.json"
# Canonical digest of the functional specification. ADR-0016 binds this value.
FUNCTIONAL_WORKLOAD_DIGEST = (
    "2e4f2f48c37cdf401f8f85446edfb71109fca499c8ac531c2fc1a435ac136669"
)
APPLICATION_COMMAND = "C:Echo ATEST_ORACLE_OK"
SHELL_TITLE = "ATEST-FW"
SHELL_CWD = "RAM:"
STAGING_DIR = "RAM:atest-apollo-behav"
# Stdout redirection only. No IF WARN classification.
APPROVED_STAGING_SCRIPT = f"{APPLICATION_COMMAND} >{STAGING_DIR}/stdout\n"
RETURN_CODE_CAPTURE_BLOCKED = "BLOCKED"
RETURN_CODE_BLOCK_REASON = (
    "AmigaDOS IF WARN/IF ERROR/IF FAIL classify the previous command into a "
    "severity band and write 0, 5, 10 or 20. That integer is not the command's "
    "numeric return code. The confined route's IF WARN script and the shared "
    "disposable Echo script use this classification. Existing Shell, file and "
    "AmiGent interfaces in this repository do not expose the numeric code. "
    "Exact return-code capture is BLOCKED."
)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[4]


def approved_script_digest() -> str:
    return hashlib.sha256(APPROVED_STAGING_SCRIPT.encode("ascii")).hexdigest()


def lifecycle_definition_digest() -> str:
    path = _repo_root() / LIFECYCLE_SPEC_RELATIVE
    return test_specification_digest(load_test_file(path))


def functional_workload_digest() -> str:
    path = _repo_root() / FUNCTIONAL_SPEC_RELATIVE
    return test_specification_digest(load_test_file(path))


def canonical_permitted_arguments() -> dict[str, Any]:
    """Exact arguments included in the session contract digest."""
    return {
        "command": APPLICATION_COMMAND,
        "current_directory": SHELL_CWD,
        "lifecycle_definition": LIFECYCLE_SPEC_RELATIVE,
        "script_digest": approved_script_digest(),
        "script_text": APPROVED_STAGING_SCRIPT,
        "shell_title": SHELL_TITLE,
        "staging_dir": STAGING_DIR,
        "supporting_operations": [
            "bounded_input",
            "owned_file_read",
            "ram_list",
            "screen_text",
            "session_owned_cleanup",
            "sysinfo",
            "ui_tree",
        ],
    }


@dataclass(frozen=True)
class ReturnCodeCapture:
    status: str
    value: int | None
    reason: str

    @property
    def exact_zero(self) -> bool:
        return self.status == "OBSERVED" and self.value == 0


def assess_return_code_capture(observation: Mapping[str, Any] | None) -> ReturnCodeCapture:
    """Accept only a numeric command return code.

    A WARN-class file, a missing file, or a boolean success flag is BLOCKED
    or refused. It is never rewritten to zero.
    """
    if not isinstance(observation, Mapping):
        return ReturnCodeCapture(
            RETURN_CODE_CAPTURE_BLOCKED, None, RETURN_CODE_BLOCK_REASON
        )
    mechanism = str(observation.get("mechanism") or "")
    if mechanism in {"", "warn_class", "if_warn", "unavailable"}:
        return ReturnCodeCapture(
            RETURN_CODE_CAPTURE_BLOCKED, None, RETURN_CODE_BLOCK_REASON
        )
    if mechanism != "numeric_command_return_code":
        return ReturnCodeCapture(
            RETURN_CODE_CAPTURE_BLOCKED,
            None,
            f"return-code mechanism {mechanism!r} is not a numeric command code",
        )
    value = observation.get("value")
    if type(value) is not int:
        return ReturnCodeCapture(
            RETURN_CODE_CAPTURE_BLOCKED,
            None,
            "numeric return-code observation is missing an integer value",
        )
    return ReturnCodeCapture("OBSERVED", value, "numeric command return code observed")


def shell_readiness_issues(observation: Mapping[str, Any] | None) -> list[str]:
    """Title alone is not identity, readiness or quiescence."""
    if not isinstance(observation, Mapping):
        return ["BLOCKED: dedicated Shell observation missing"]
    issues: list[str] = []
    if observation.get("identity") != SHELL_TITLE:
        issues.append("dedicated Shell identity is not ATEST-FW")
    if observation.get("identity_consistent") is not True:
        issues.append("Shell identity is not consistent throughout the route")
    if observation.get("input_focus") is not True:
        issues.append("input focus is not the dedicated Shell")
    if observation.get("idle_prompt") is not True:
        issues.append("idle prompt was not observed")
    if observation.get("pending_input") is True:
        issues.append("pending input refuses the route")
    cwd = observation.get("current_directory")
    if cwd != SHELL_CWD:
        issues.append(
            f"current directory {cwd!r} is not the bound directory {SHELL_CWD!r}"
        )
    if str(cwd or "").startswith(STAGING_DIR):
        issues.append("Shell current directory entered the staging drawer")
    if observation.get("ambiguous") is True:
        issues.append("Shell identity is ambiguous")
    if observation.get("observation_ok") is not True:
        issues.append("BLOCKED: Shell observation failed")
    return issues


def staging_absence_issues(listing: Mapping[str, Any] | None, *, name: str) -> list[str]:
    """A failed or ambiguous enumeration is not absence."""
    if not isinstance(listing, Mapping):
        return [f"BLOCKED: {name} RAM: enumeration missing"]
    if listing.get("succeeded") is not True:
        return [f"BLOCKED: {name} RAM: enumeration did not succeed"]
    if listing.get("ambiguous") is True:
        return [f"BLOCKED: {name} RAM: enumeration is ambiguous"]
    names = listing.get("names")
    if not isinstance(names, list):
        return [f"BLOCKED: {name} RAM: enumeration has no name list"]
    if "atest-apollo-behav" in names:
        return [f"{name}: owned staging drawer is present"]
    return []


def health_issues(observation: Mapping[str, Any] | None) -> list[str]:
    if not isinstance(observation, Mapping):
        return ["BLOCKED: target health observation missing"]
    issues: list[str] = []
    if observation.get("responsive") is not True:
        issues.append("target was not responsive")
    if observation.get("failure_requester") is not False:
        issues.append(
            "BLOCKED: failure-requester absence was not observed"
            if observation.get("failure_requester") is None
            else "observable failure requester"
        )
    if observation.get("sysinfo_only") is True:
        issues.append("sysinfo success alone is not target health")
    return issues


def transmission_allowed(
    approval_status: str,
    *,
    phase: str,
    elapsed_s: float,
    operation_limit_s: float,
) -> tuple[bool, str]:
    """Revoked, expired, completed or foreign authority cannot transmit."""
    if elapsed_s > operation_limit_s:
        return False, "operation deadline exceeded"
    if phase == "before_claim":
        if approval_status != "issued":
            return False, f"approval status {approval_status!r} cannot claim"
        return True, "issued"
    if phase == "during_execution":
        if approval_status != "claimed":
            return False, f"approval status {approval_status!r} cannot transmit"
        return True, "claimed"
    return False, f"unknown authority phase {phase!r}"


def canonical_arguments_digest() -> str:
    blob = json.dumps(
        canonical_permitted_arguments(), sort_keys=True, separators=(",", ":")
    ).encode("ascii")
    return hashlib.sha256(blob).hexdigest()
