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
# Candidate resident-Shell capture. Each line is newline-terminated.
# The second line is expanded by the Shell before Echo runs, if $RC expansion
# works. This binding does not establish that expansion on ATEST-FW.
APPROVED_STAGING_SCRIPT = (
    f"{APPLICATION_COMMAND} >{STAGING_DIR}/stdout\n"
    f"Echo >{STAGING_DIR}/rc $RC\n"
)
RETURN_CODE_CAPTURE_BLOCKED = "BLOCKED"
RETURN_CODE_BLOCK_REASON = (
    "The approved script is C:Echo with stdout redirection, then "
    "`Echo >RAM:atest-apollo-behav/rc $RC`. AmigaDOS IF WARN writes a severity "
    "band and is not this capture. A decimal reading of an rc file is not an "
    "established resident-Shell observation. Empty text, a literal $RC and "
    "malformed text are not zero. Exact return-code capture on the resident "
    "ATEST-FW Shell is BLOCKED."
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


def interpret_shell_rc_file(text: str | None) -> tuple[str, int | None, str]:
    """Interpret an rc file without treating a missing expansion as zero.

    Returns ``("integer", value, reason)`` or ``("rejected", None, reason)``.
    An integer result is only a reading of the text. It does not establish
    that a Shell expanded ``$RC``.
    """
    if text is None:
        return "rejected", None, "rc capture is missing"
    if "$" in text:
        return "rejected", None, "literal $RC was not expanded and is not zero"
    body = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if body == "":
        return "rejected", None, "empty rc capture is not zero"
    if "\n" in body or not body.isascii() or not body.isdigit():
        return "rejected", None, "rc capture is not a single decimal integer"
    if body != str(int(body)):
        return "rejected", None, "rc capture has a malformed decimal integer"
    return "integer", int(body), f"rc file text interprets as {int(body)}"


def production_shell_rc_capture(text: str | None) -> ReturnCodeCapture:
    """Parse rc text and keep the production observation BLOCKED.

    Resident ATEST-FW expansion, and retention of a code outside the standard
    condition flags, are not established. A well-formed integer is reported in
    the reason and is not stored as ``last_rc``.
    """
    kind, value, reason = interpret_shell_rc_file(text)
    if kind != "integer":
        return ReturnCodeCapture(RETURN_CODE_CAPTURE_BLOCKED, None, reason)
    return ReturnCodeCapture(
        RETURN_CODE_CAPTURE_BLOCKED,
        None,
        (
            f"{reason}; resident ATEST-FW Shell expansion is not established, "
            f"so {value} is not a command return code"
        ),
    )


def assess_return_code_capture(observation: Mapping[str, Any] | None) -> ReturnCodeCapture:
    """Classify a return-code claim. None of these paths sets an exact zero.

    A WARN-class value, a caller-supplied integer, and an rc file text are
    not an established resident-Shell ``$RC`` observation.
    """
    if not isinstance(observation, Mapping):
        return ReturnCodeCapture(
            RETURN_CODE_CAPTURE_BLOCKED, None, RETURN_CODE_BLOCK_REASON
        )
    mechanism = str(observation.get("mechanism") or "")
    if mechanism == "shell_rc_file":
        text = observation.get("text")
        return production_shell_rc_capture(text if isinstance(text, str) else None)
    if mechanism in {"", "warn_class", "if_warn", "unavailable"}:
        return ReturnCodeCapture(
            RETURN_CODE_CAPTURE_BLOCKED, None, RETURN_CODE_BLOCK_REASON
        )
    if mechanism == "numeric_command_return_code":
        return ReturnCodeCapture(
            RETURN_CODE_CAPTURE_BLOCKED,
            None,
            "a caller-supplied integer is not a Shell $RC capture",
        )
    return ReturnCodeCapture(
        RETURN_CODE_CAPTURE_BLOCKED,
        None,
        f"return-code mechanism {mechanism!r} is not an established Shell capture",
    )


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
