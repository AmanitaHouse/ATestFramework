"""Preparation for a native Shell ``$RC`` capture diagnostic.

The diagnostic question is whether a Commodore AmigaOS 3.1 Shell expands
``$RC`` to the preceding command's numeric return code. This module binds the
three admitted cases, parses capture files strictly, and accounts a cold
Stage 3 baseline without subtracting the historical 1360-byte initialisation
signature.

It does not open an emulator, mint a grant, register a target, or claim that
a controlled fixture demonstrates native Shell semantics. Live contact stays
disabled. A numeric observation and a reclamation classification are retained
as separate outcomes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from atestframework.admit.disposable_registry import (
    ObjectiveAuthorisationGrant,
    TargetAdmissionError,
)
from atestframework.lifecycle.application_lifecycle import (
    ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
)

OBJECTIVE_ID = "NATIVE_SHELL_RETURN_CODE_CAPTURE_DIAGNOSTIC"
PREPARATION_AUTHORITY = "NATIVE_SHELL_RETURN_CODE_CAPTURE_DIAGNOSTIC_PREPARATION"
DIAGNOSTIC_OP = "diagnose_shell_return_code"
DIAGNOSTIC_CAPABILITY = "diag.shell_return_code"
SEQUENCE_ID = "native_shell_rc_three_cases"

PROPOSED_TARGET_ID = "amigaos31-a4000-shell-rc-diag-1"
TAINTED_ECHO_TARGET_ID = "amigaos31-a4000-echo-1"

STAGING_DIR = "RAM:atest-shell-rc"
# Historical AmigaOS 3.1 initialisation signature. Recorded so accounting can
# show it was not subtracted. It is not a diagnostic adjustment.
HISTORICAL_INITIALISATION_SIGNATURE_BYTES = 1360

# Live channel contact is not part of this preparation.
SHELL_RC_DIAGNOSTIC_CONTACT_ENABLED = False

CASE_IDS = ("0", "7", "20")
EXPECTED_RC = {"0": 0, "7": 7, "20": 20}
EXPECTED_STDOUT = {"0": "ATEST_SHELL_RC_0", "7": None, "20": None}
CLASSIFIED_MECHANISMS = frozenset({"warn_class", "if_warn", "unavailable", "classified"})
SEVERITY_TOKENS = frozenset({"OK", "WARN", "ERROR", "FAIL"})

_CAPTURE_RC = {
    "0": f"{STAGING_DIR}/case0.rc",
    "7": f"{STAGING_DIR}/case7.rc",
    "20": f"{STAGING_DIR}/case20.rc",
}
_CAPTURE_STDOUT = {"0": f"{STAGING_DIR}/case0.stdout"}

BOUND_SCRIPTS: dict[str, str] = {
    f"{STAGING_DIR}/case0.script": (
        f"Echo ATEST_SHELL_RC_0 >{STAGING_DIR}/case0.stdout\n"
        f"Echo >{STAGING_DIR}/case0.rc $RC\n"
    ),
    f"{STAGING_DIR}/quit7.script": "Quit 7\n",
    f"{STAGING_DIR}/case7.script": (
        "FailAt 21\n"
        f"Execute {STAGING_DIR}/quit7.script\n"
        f"Echo >{STAGING_DIR}/case7.rc $RC\n"
    ),
    f"{STAGING_DIR}/quit20.script": "Quit 20\n",
    f"{STAGING_DIR}/case20.script": (
        "FailAt 21\n"
        f"Execute {STAGING_DIR}/quit20.script\n"
        f"Echo >{STAGING_DIR}/case20.rc $RC\n"
    ),
}

ADMITTED_COMMANDS = (
    f"Execute {STAGING_DIR}/case0.script",
    f"Execute {STAGING_DIR}/case7.script",
    f"Execute {STAGING_DIR}/case20.script",
)

ADMITTED_CAPABILITIES = (
    DIAGNOSTIC_CAPABILITY,
    "sim.baseline",
    "sim.cleanup",
    "sim.filesystem",
)

CAPTURE_PATHS = (
    f"{STAGING_DIR}/case0.stdout",
    f"{STAGING_DIR}/case0.rc",
    f"{STAGING_DIR}/case7.rc",
    f"{STAGING_DIR}/case20.rc",
)


def proposed_shell_rc_grant() -> ObjectiveAuthorisationGrant:
    """Grant shape for a later registration. ``active`` stays false."""
    return ObjectiveAuthorisationGrant(
        objective_id=OBJECTIVE_ID,
        authorised_under=PREPARATION_AUTHORITY,
        permitted_capabilities=ADMITTED_CAPABILITIES,
        allowed_commands=ADMITTED_COMMANDS,
        permitted_prepare_ops=("mkdir",),
        permitted_cleanup_ops=("rmdir",),
        permitted_execute_ops=(DIAGNOSTIC_OP,),
        max_reclaim_tolerance_bytes=ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
        active=False,
    )


def require_shell_rc_grant(grant: ObjectiveAuthorisationGrant) -> None:
    """Admit only the inactive preparation grant for the three Execute lines."""
    if not isinstance(grant, ObjectiveAuthorisationGrant):
        raise TargetAdmissionError(
            "shell return-code diagnostic requires an ObjectiveAuthorisationGrant"
        )
    if grant.objective_id != OBJECTIVE_ID:
        raise TargetAdmissionError(
            "shell return-code diagnostic is not permitted under objective "
            f"{grant.objective_id!r}"
        )
    if grant.authorised_under != PREPARATION_AUTHORITY:
        raise TargetAdmissionError(
            "shell return-code diagnostic grant is not the preparation authority"
        )
    if grant.active:
        raise TargetAdmissionError(
            "shell return-code diagnostic live grant is not authorised"
        )
    if grant.max_reclaim_tolerance_bytes != ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES:
        raise TargetAdmissionError(
            "shell return-code diagnostic refuses reclaim tolerance "
            f"{grant.max_reclaim_tolerance_bytes}; the limit is "
            f"{ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES}"
        )
    if tuple(grant.permitted_execute_ops) != (DIAGNOSTIC_OP,):
        raise TargetAdmissionError(
            "shell return-code diagnostic admits only diagnose_shell_return_code"
        )
    if tuple(grant.allowed_commands) != ADMITTED_COMMANDS:
        raise TargetAdmissionError(
            "shell return-code diagnostic commands are not the three admitted "
            "Execute lines"
        )
    if tuple(grant.permitted_capabilities) != ADMITTED_CAPABILITIES:
        raise TargetAdmissionError(
            "shell return-code diagnostic capabilities are not the admitted set"
        )
    if tuple(grant.permitted_prepare_ops) != ("mkdir",):
        raise TargetAdmissionError(
            "shell return-code diagnostic prepare operations are not admitted"
        )
    if tuple(grant.permitted_cleanup_ops) != ("rmdir",):
        raise TargetAdmissionError(
            "shell return-code diagnostic cleanup operations are not admitted"
        )
    if grant.qualification_commands or grant.admitted_qualification_plan:
        raise TargetAdmissionError(
            "shell return-code diagnostic does not admit a qualification plan"
        )


def require_shell_rc_binding(
    *,
    machine_id: str,
    session_id: str,
    managed_session: bool,
    binding_genuine: bool,
) -> None:
    """One proposed target, one managed session, no historical Echo target."""
    if machine_id == TAINTED_ECHO_TARGET_ID:
        raise TargetAdmissionError(
            f"{TAINTED_ECHO_TARGET_ID} remains TAINTED and cannot be reused"
        )
    if machine_id != PROPOSED_TARGET_ID:
        raise TargetAdmissionError(
            "shell return-code diagnostic admits only "
            f"{PROPOSED_TARGET_ID!r}"
        )
    if not isinstance(session_id, str) or not session_id.strip():
        raise TargetAdmissionError(
            "shell return-code diagnostic requires one managed session id"
        )
    if managed_session is not True:
        raise TargetAdmissionError(
            "shell return-code diagnostic requires a managed session"
        )
    if binding_genuine is not True:
        raise TargetAdmissionError(
            "shell return-code diagnostic requires a genuine registered-target binding"
        )


def parse_shell_rc_capture(
    text: str | None,
    *,
    expected: int,
    mechanism: str = "shell_rc_file",
) -> dict[str, Any]:
    """Interpret one capture file. A well-formed integer is never remapped.

    ``7`` stays ``7``. An unexpected integer is reported as that integer.
    This function does not infer why the integer differs from ``expected``.
    """
    if mechanism in CLASSIFIED_MECHANISMS:
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": (
                f"classified {mechanism} capture is not a numeric command return code"
            ),
        }
    if mechanism != "shell_rc_file":
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": f"capture mechanism {mechanism!r} is not a Shell $RC file",
        }
    if text is None:
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": "capture file missing",
        }
    if not isinstance(text, str):
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": "malformed rc capture",
        }
    if "$" in text:
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": "literal $RC was not expanded",
        }
    body = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not body:
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": "empty rc capture",
        }
    lines = body.split("\n")
    if len(lines) != 1:
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": "malformed rc capture",
        }
    line = lines[0]
    if line in SEVERITY_TOKENS:
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": "classified severity token is not a numeric return code",
        }
    if not line.isdigit() or line != str(int(line)):
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": "malformed rc capture",
        }
    value = int(line)
    if value != expected:
        return {
            "status": "rejected",
            "value": value,
            "expected": expected,
            "reason": (
                f"unexpected numeric return code {value}; expected {expected}; "
                "cause not inferred"
            ),
        }
    return {
        "status": "observed",
        "value": value,
        "expected": expected,
        "reason": "numeric return code matched the admitted case",
    }


def account_cold_baseline(
    *,
    cold_stage3_free_bytes: int,
    execute_free_bytes: int,
    cleanup_free_bytes: int,
) -> dict[str, Any]:
    """Raw cleanup-minus-cold delta. The 1360-byte signature is not applied."""
    cold = _require_free_bytes(cold_stage3_free_bytes, "cold_stage3_free_bytes")
    execute = _require_free_bytes(execute_free_bytes, "execute_free_bytes")
    cleanup = _require_free_bytes(cleanup_free_bytes, "cleanup_free_bytes")
    delta = cleanup - cold
    tolerance = ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES
    if abs(delta) > tolerance:
        classification = "RECLAMATION_REJECTED"
        reason = f"reclaim delta {delta} exceeds {tolerance}"
    else:
        classification = "WITHIN_TOLERANCE"
        reason = f"cold Stage 3 to cleanup delta within {tolerance}"
    return {
        "cold_stage3_free_bytes": cold,
        "execute_free_bytes": execute,
        "cleanup_free_bytes": cleanup,
        "execute_delta_bytes": execute - cold,
        "delta_bytes": delta,
        "tolerance_bytes": tolerance,
        "initialisation_signature_bytes_subtracted": 0,
        "historical_initialisation_signature_bytes": (
            HISTORICAL_INITIALISATION_SIGNATURE_BYTES
        ),
        "classification": classification,
        "reason": reason,
    }


def _require_free_bytes(value: Any, field: str) -> int:
    if type(value) is not int:  # noqa: E721 — bool is not a byte count
        raise TargetAdmissionError(f"{field} must be an int byte count")
    if value < 0:
        raise TargetAdmissionError(f"{field} must be non-negative")
    return value


@dataclass(frozen=True)
class ShellRcCaseObservation:
    case_id: str
    rc_text: str | None
    stdout_text: str | None = None
    mechanism: str = "shell_rc_file"


@dataclass(frozen=True)
class ShellRcResourceObservation:
    cold_stage3_free_bytes: int
    execute_free_bytes: int
    cleanup_free_bytes: int


@dataclass(frozen=True)
class ControlledShellRcFixture:
    """Framework-supplied observations. Not a native Shell execution."""

    objective_id: str
    session_id: str
    machine_id: str
    cases: tuple[ShellRcCaseObservation, ...]
    resources: ShellRcResourceObservation
    captures_absent_before: bool
    staging_absent_after_cleanup: bool
    teardown_verified: bool


def _stdout_observation(case_id: str, text: str | None) -> dict[str, Any]:
    expected = EXPECTED_STDOUT[case_id]
    if expected is None:
        return {"status": "not_required", "value": None, "expected": None, "reason": ""}
    if text is None:
        return {
            "status": "rejected",
            "value": None,
            "expected": expected,
            "reason": "stdout capture file missing",
        }
    body = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if body == expected:
        return {
            "status": "observed",
            "value": body,
            "expected": expected,
            "reason": "stdout matched the admitted Echo text",
        }
    return {
        "status": "rejected",
        "value": body,
        "expected": expected,
        "reason": (
            f"unexpected stdout {body!r}; expected {expected!r}; cause not inferred"
        ),
    }


def _stage_owned_scripts() -> dict[str, str]:
    """Copy the bound scripts into an owned map. Capture paths must be absent."""
    owned = dict(BOUND_SCRIPTS)
    for path in CAPTURE_PATHS:
        if path in owned:
            raise TargetAdmissionError(f"capture path {path} collides with a staged script")
    for path, text in owned.items():
        if text != BOUND_SCRIPTS[path]:
            raise TargetAdmissionError(f"staged script {path} is not the bound text")
    return owned


def run_controlled_shell_rc_diagnostic(
    grant: ObjectiveAuthorisationGrant,
    fixture: ControlledShellRcFixture,
    *,
    machine_id: str,
    session_id: str,
    binding_genuine: bool,
) -> dict[str, Any]:
    """Apply the admitted sequence to a controlled fixture.

    The fixture shows how the framework classifies supplied observations.
    It is not evidence of native ``$RC`` expansion.
    """
    require_shell_rc_grant(grant)
    require_shell_rc_binding(
        machine_id=machine_id,
        session_id=session_id,
        managed_session=True,
        binding_genuine=binding_genuine,
    )
    if not isinstance(fixture, ControlledShellRcFixture):
        raise TargetAdmissionError("shell return-code diagnostic fixture is not admitted")
    if fixture.objective_id != grant.objective_id or fixture.objective_id != OBJECTIVE_ID:
        raise TargetAdmissionError(
            "fixture objective does not match the admitted diagnostic objective"
        )
    if fixture.machine_id != machine_id or fixture.session_id != session_id:
        raise TargetAdmissionError(
            "fixture is not bound to the admitted session and target"
        )
    if tuple(case.case_id for case in fixture.cases) != CASE_IDS:
        raise TargetAdmissionError(
            "fixture cases are not the admitted 0, 7 and 20 sequence"
        )

    owned = _stage_owned_scripts()
    staged = {path: owned[path] for path in BOUND_SCRIPTS}
    resources = account_cold_baseline(
        cold_stage3_free_bytes=fixture.resources.cold_stage3_free_bytes,
        execute_free_bytes=fixture.resources.execute_free_bytes,
        cleanup_free_bytes=fixture.resources.cleanup_free_bytes,
    )
    cases: list[dict[str, Any]] = []
    if fixture.captures_absent_before is not True:
        for case in fixture.cases:
            cases.append(
                {
                    "case_id": case.case_id,
                    "rc": {
                        "status": "rejected",
                        "value": None,
                        "expected": EXPECTED_RC[case.case_id],
                        "reason": "capture file was present before acquisition",
                    },
                    "stdout": {
                        "status": "rejected",
                        "value": None,
                        "expected": EXPECTED_STDOUT[case.case_id],
                        "reason": "capture file was present before acquisition",
                    },
                }
            )
        acquisition = "PRESENT_BEFORE"
    else:
        acquisition = "ABSENT_BEFORE"
        for case in fixture.cases:
            cases.append(
                {
                    "case_id": case.case_id,
                    "capture_path": _CAPTURE_RC[case.case_id],
                    "rc": parse_shell_rc_capture(
                        case.rc_text,
                        expected=EXPECTED_RC[case.case_id],
                        mechanism=case.mechanism,
                    ),
                    "stdout": _stdout_observation(case.case_id, case.stdout_text),
                }
            )

    owned.clear()
    staging = (
        "ABSENT"
        if fixture.staging_absent_after_cleanup is True and not owned
        else "RETAINED"
    )
    numeric = "OBSERVED"
    for case in cases:
        rc_ok = case["rc"]["status"] == "observed"
        stdout_ok = case["stdout"]["status"] in {"observed", "not_required"}
        if not rc_ok or not stdout_ok:
            numeric = "REJECTED"
            break
    teardown = "VERIFIED" if fixture.teardown_verified is True else "UNVERIFIED"
    outcomes = {
        "numeric": numeric,
        "reclamation": resources["classification"],
        "teardown": teardown,
        "staging": staging,
        "acquisition": acquisition,
    }
    if acquisition != "ABSENT_BEFORE":
        disposition = "ACQUISITION_REFUSED"
    elif teardown != "VERIFIED":
        disposition = "TEARDOWN_UNVERIFIED"
    elif staging != "ABSENT":
        disposition = "STAGING_RETAINED"
    elif numeric != "OBSERVED":
        disposition = "NUMERIC_REJECTED"
    elif resources["classification"] != "WITHIN_TOLERANCE":
        disposition = "NUMERIC_OBSERVED_RECLAMATION_REJECTED"
    else:
        disposition = "CONTROLLED_OBSERVATION_ONLY"

    return {
        "observation_source": "controlled_fixture",
        "native_shell_semantics": False,
        "live_execution": False,
        "contact_enabled": SHELL_RC_DIAGNOSTIC_CONTACT_ENABLED,
        "transmitted": False,
        "objective_id": OBJECTIVE_ID,
        "machine_id": machine_id,
        "session_id": session_id,
        "sequence": SEQUENCE_ID,
        "admitted_commands": list(ADMITTED_COMMANDS),
        "staged_scripts": staged,
        "owned_paths_after_cleanup": sorted(owned),
        "cases": cases,
        "resources": resources,
        "outcomes": outcomes,
        "authoritative_disposition": disposition,
        "managed_session_teardown_required": True,
        "application_qualification": False,
    }


def shell_rc_ownership_shape(defn: Any, adapter: Any) -> bool:
    """Structural ownership for a later contact gate. Contact stays separate."""
    from atestframework.admit.registered_binding import is_genuine_binding
    from atestframework.lifecycle.application_lifecycle import lifecycle_required

    if adapter is None or lifecycle_required(defn):
        return False
    if getattr(adapter, "shell_rc_diagnostic_contract", False) is not True:
        return False
    if getattr(adapter, "disposable_lifecycle_observation", False) is not True:
        return False
    if not is_genuine_binding(getattr(adapter, "registered_loopback_binding", None)):
        return False
    allowed = getattr(adapter, "physical_contact_allowed", None)
    if not callable(allowed) or allowed() is not True:
        return False
    execute = tuple(getattr(defn, "execute", ()) or ())
    if len(execute) != 1:
        return False
    op = execute[0]
    return (
        str(op.op).lower() == DIAGNOSTIC_OP
        and op.args.get("sequence") == SEQUENCE_ID
        and set(op.args) == {"sequence"}
    )


def shell_rc_nonfictional_ownership(defn: Any, adapter: Any) -> bool:
    """Non-fictional admission. False while preparation refuses contact."""
    if SHELL_RC_DIAGNOSTIC_CONTACT_ENABLED is not True:
        return False
    return shell_rc_ownership_shape(defn, adapter)


def admitted_script_inventory() -> Mapping[str, str]:
    """Exact script bytes the diagnostic may stage."""
    return dict(BOUND_SCRIPTS)
