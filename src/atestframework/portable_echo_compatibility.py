"""Portable Echo compatibility readiness (offline).

Common workload: ``C:Echo ATEST_ORACLE_OK`` with exact normalised stdout and
return code 0. Platform-specific adapters are permitted; equivalent functional
and resource-accounting requirements are retained.

This module does **not** enable live physical admission or contact. It defines
how a confined Echo route binds to external session authority and authoritative
disposition, and provides offline refusal / assessment helpers.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from atestframework.amiga_dos_oracle import (
    ORACLE_COMMAND_ABSOLUTE,
    ORACLE_RC,
    ORACLE_STDOUT,
    evaluate_oracle_capture,
)
from atestframework.lifecycle.application_lifecycle import (
    ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
)
from atestframework.lifecycle.behavioural_lease import (
    BehaviouralEchoShellLease,
    is_genuine_behavioural_echo_lease,
    seal_behavioural_echo_shell_lease,
)
from atestframework.model.load import load_test_file
from atestframework.model.types import TestDefinition

PORTABLE_COMPATIBILITY_READINESS = "PORTABLE_COMPATIBILITY_READINESS"
ECHO_FORMAL_RELATIVE = "examples/tests/amiga_dos_echo_oracle_formal.json"
_BINDING_SEAL = object()


@dataclass(frozen=True)
class PortableEchoPhysicalBinding:
    """Sealed binding of confined Echo to external physical session authority.

    Construction outside :func:`seal_portable_echo_physical_binding` is refused.
    A sealed binding still does **not** enable live contact unless the caller
    separately presents enabled admission and a genuine session approval under
    an authorised live objective.
    """

    objective_id: str
    target_id: str
    disposition_root: str
    disposition: str
    physical_admission_enabled: bool
    session_authority_id: str
    session_authority_kind: str
    command: str
    reclaim_tolerance_bytes: int
    offline_helper: bool
    _seal: object

    def __post_init__(self) -> None:
        if self._seal is not _BINDING_SEAL:
            raise PermissionError(
                "PortableEchoPhysicalBinding must be created via "
                "seal_portable_echo_physical_binding"
            )
        if self.objective_id != PORTABLE_COMPATIBILITY_READINESS:
            raise PermissionError(
                f"portable Echo binding refuses objective {self.objective_id!r}"
            )
        if self.command != ORACLE_COMMAND_ABSOLUTE:
            raise PermissionError("portable Echo binding refuses non-oracle command")
        if self.reclaim_tolerance_bytes != ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES:
            raise PermissionError(
                "portable Echo binding refuses reclaim tolerance other than "
                f"{ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES}"
            )


def is_genuine_portable_echo_binding(obj: Any) -> bool:
    return (
        isinstance(obj, PortableEchoPhysicalBinding)
        and getattr(obj, "_seal", None) is _BINDING_SEAL
    )


def seal_portable_echo_physical_binding(
    *,
    target_id: str,
    disposition_root: Path | str,
    disposition: str,
    physical_admission_enabled: bool,
    session_authority_id: str,
    session_authority_kind: str,
    offline_helper: bool = True,
) -> PortableEchoPhysicalBinding:
    """Seal a portable Echo physical binding (offline helper by default)."""
    if not str(target_id).strip():
        raise PermissionError("portable Echo binding requires target_id")
    if not str(session_authority_id).strip():
        raise PermissionError("portable Echo binding requires session_authority_id")
    if session_authority_kind not in {
        "issued_session_approval",
        "offline_refused_placeholder",
        "offline_assessment_helper",
    }:
        raise PermissionError(
            f"portable Echo binding refuses session_authority_kind "
            f"{session_authority_kind!r}"
        )
    return PortableEchoPhysicalBinding(
        objective_id=PORTABLE_COMPATIBILITY_READINESS,
        target_id=str(target_id).strip(),
        disposition_root=str(Path(disposition_root)),
        disposition=str(disposition).strip().upper(),
        physical_admission_enabled=bool(physical_admission_enabled),
        session_authority_id=str(session_authority_id).strip(),
        session_authority_kind=session_authority_kind,
        command=ORACLE_COMMAND_ABSOLUTE,
        reclaim_tolerance_bytes=ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
        offline_helper=bool(offline_helper),
        _seal=_BINDING_SEAL,
    )


@dataclass(frozen=True)
class PortableEchoAdmissionDecision:
    allowed: bool
    reason: str
    checks: Mapping[str, bool]


def assess_portable_echo_physical_admission(
    *,
    binding: PortableEchoPhysicalBinding | None,
    expected_target_id: str,
    authoritative_disposition_root: Path | str | None,
    command: str,
    held_dispositions: frozenset[str] = frozenset({"TAINTED", "RECOVERY_REQUIRED"}),
) -> PortableEchoAdmissionDecision:
    """Assess whether confined physical Echo contact may proceed.

    ADR-0011 restricted discovery is not Echo authorisation. A CLEAN disposition
    alone is not contact authorisation. Disabled admission refuses contact.
    """
    checks: dict[str, bool] = {
        "genuine_binding": False,
        "objective_match": False,
        "target_identity_match": False,
        "authoritative_disposition_root": False,
        "disposition_not_held": False,
        "physical_admission_enabled": False,
        "session_authority_present": False,
        "session_authority_not_foreign_placeholder": False,
        "oracle_command": False,
        "live_contact_not_offline_helper": False,
    }
    if not is_genuine_portable_echo_binding(binding):
        return PortableEchoAdmissionDecision(
            False, "missing or forged portable Echo physical binding", checks
        )
    assert binding is not None
    checks["genuine_binding"] = True
    checks["objective_match"] = binding.objective_id == PORTABLE_COMPATIBILITY_READINESS
    checks["target_identity_match"] = binding.target_id == expected_target_id
    if authoritative_disposition_root is None:
        checks["authoritative_disposition_root"] = False
    else:
        checks["authoritative_disposition_root"] = Path(
            binding.disposition_root
        ).resolve() == Path(authoritative_disposition_root).resolve()
    checks["disposition_not_held"] = binding.disposition not in held_dispositions
    checks["physical_admission_enabled"] = binding.physical_admission_enabled is True
    checks["session_authority_present"] = bool(binding.session_authority_id)
    checks["session_authority_not_foreign_placeholder"] = (
        binding.session_authority_kind == "issued_session_approval"
        and binding.session_authority_id
        not in {"", "missing", "foreign", "temporary-demo"}
    )
    checks["oracle_command"] = command == ORACLE_COMMAND_ABSOLUTE == binding.command
    checks["live_contact_not_offline_helper"] = binding.offline_helper is False

    if not checks["objective_match"]:
        return PortableEchoAdmissionDecision(
            False, "portable Echo objective mismatch", checks
        )
    if not checks["target_identity_match"]:
        return PortableEchoAdmissionDecision(
            False, "mismatched target identity for portable Echo", checks
        )
    if not checks["authoritative_disposition_root"]:
        return PortableEchoAdmissionDecision(
            False,
            "portable Echo requires authoritative disposition store binding",
            checks,
        )
    if not checks["disposition_not_held"]:
        return PortableEchoAdmissionDecision(
            False, f"held disposition refuses portable Echo ({binding.disposition})", checks
        )
    if not checks["physical_admission_enabled"]:
        return PortableEchoAdmissionDecision(
            False, "physical admission disabled; CLEAN alone does not authorise contact", checks
        )
    if not checks["session_authority_present"]:
        return PortableEchoAdmissionDecision(
            False, "missing session authority for portable Echo", checks
        )
    if not checks["session_authority_not_foreign_placeholder"]:
        return PortableEchoAdmissionDecision(
            False, "foreign or non-issued session authority refused", checks
        )
    if not checks["oracle_command"]:
        return PortableEchoAdmissionDecision(
            False, "unauthorised command for portable Echo", checks
        )
    if not checks["live_contact_not_offline_helper"]:
        return PortableEchoAdmissionDecision(
            False,
            "offline helper binding cannot authorise live physical Echo contact",
            checks,
        )
    return PortableEchoAdmissionDecision(True, "portable Echo admission allowed", checks)


def refuse_legacy_demo_self_authorisation() -> PortableEchoAdmissionDecision:
    """Historical demos used objective_authorised=True + temporary disposition."""
    return PortableEchoAdmissionDecision(
        False,
        "legacy confined Echo demo self-authorisation is not authoritative admission",
        {
            "legacy_objective_authorised_flag": False,
            "temporary_disposition_store": False,
            "authoritative_admission": False,
        },
    )


@dataclass(frozen=True)
class PortableEchoFunctionalAssessment:
    functional_success: bool
    stdout_ok: bool
    return_code_ok: bool
    normalised_stdout: str
    return_code: int | None
    reason: str


def assess_portable_echo_functional(
    *,
    stdout: str,
    return_code: int | None,
) -> PortableEchoFunctionalAssessment:
    """Independent functional oracle for the shared Echo definition."""
    ok, detail = evaluate_oracle_capture(stdout, return_code)
    return PortableEchoFunctionalAssessment(
        functional_success=ok,
        stdout_ok=ok,
        return_code_ok=ok and return_code == ORACLE_RC,
        normalised_stdout=ORACLE_STDOUT if ok else str(stdout),
        return_code=return_code,
        reason=(
            "functional Echo oracle satisfied"
            if ok
            else f"functional Echo oracle failed ({detail})"
        ),
    )


@dataclass(frozen=True)
class PortableEchoLifecycleAssessment:
    lifecycle_accepted: bool
    functional_success: bool
    cleanup_independently_verified: bool
    reclaim_within_tolerance: bool
    reclaim_delta_bytes: int | None
    tolerance_bytes: int
    reason: str


def assess_portable_echo_lifecycle(
    *,
    functional: PortableEchoFunctionalAssessment,
    cleanup_independently_verified: bool,
    reclaim_delta_bytes: int | None,
    dedicated_shell_residency_bytes: int = 0,
    baseline_explicitly_measured: bool = False,
) -> PortableEchoLifecycleAssessment:
    """Lifecycle acceptance is stricter than functional success.

    Physical route must present an explicitly measured baseline and account for
    any pre-existing dedicated Shell residency inside the measured boundary.
    Unconditional adapter ``verify_cleanup`` success is not independent evidence.
    """
    tol = ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES
    if reclaim_delta_bytes is None:
        reclaim_ok = False
    else:
        # Residencies declared outside the measured boundary are refused.
        if dedicated_shell_residency_bytes < 0:
            reclaim_ok = False
        else:
            reclaim_ok = abs(int(reclaim_delta_bytes)) <= tol
    accepted = (
        functional.functional_success
        and cleanup_independently_verified
        and reclaim_ok
        and baseline_explicitly_measured
    )
    if not functional.functional_success:
        reason = "lifecycle refused: functional Echo oracle not satisfied"
    elif not baseline_explicitly_measured:
        reason = "lifecycle refused: physical/disposable baseline not explicitly measured"
    elif not cleanup_independently_verified:
        reason = (
            "lifecycle refused: independent cleanup evidence absent "
            "(unconditional adapter verify_cleanup is insufficient)"
        )
    elif not reclaim_ok:
        reason = (
            f"lifecycle refused: reclaim delta {reclaim_delta_bytes} outside "
            f"{tol}-byte tolerance (dedicated Shell residency accounted as "
            f"{dedicated_shell_residency_bytes})"
        )
    else:
        reason = "lifecycle acceptance criteria satisfied"
    return PortableEchoLifecycleAssessment(
        lifecycle_accepted=accepted,
        functional_success=functional.functional_success,
        cleanup_independently_verified=cleanup_independently_verified,
        reclaim_within_tolerance=reclaim_ok,
        reclaim_delta_bytes=reclaim_delta_bytes,
        tolerance_bytes=tol,
        reason=reason,
    )


def load_shared_echo_definition(repo_root: Path | str) -> TestDefinition:
    path = Path(repo_root) / ECHO_FORMAL_RELATIVE
    return load_test_file(path)


def seal_offline_echo_lease(
    *,
    run_id: str,
    target_id: str,
    defn: TestDefinition,
) -> BehaviouralEchoShellLease:
    lease = seal_behavioural_echo_shell_lease(
        run_id=run_id,
        target_id=target_id,
        defn=defn,
        objective=PORTABLE_COMPATIBILITY_READINESS,
    )
    if not is_genuine_behavioural_echo_lease(lease):
        raise PermissionError("failed to seal behavioural Echo lease")
    return lease


def assess_unrelated_operation(op_name: str) -> PortableEchoAdmissionDecision:
    allowed = op_name.lower() in {
        "observe_amiga_dos_command",
        # prepare/baseline ops are route-specific and assessed elsewhere
    }
    if allowed:
        return PortableEchoAdmissionDecision(
            True, "operation class may be assessed under portable Echo", {"operation": True}
        )
    return PortableEchoAdmissionDecision(
        False,
        f"unrelated operation refused under portable Echo ({op_name})",
        {"operation": False},
    )


__all__ = [
    "PORTABLE_COMPATIBILITY_READINESS",
    "ECHO_FORMAL_RELATIVE",
    "PortableEchoPhysicalBinding",
    "PortableEchoAdmissionDecision",
    "PortableEchoFunctionalAssessment",
    "PortableEchoLifecycleAssessment",
    "assess_portable_echo_functional",
    "assess_portable_echo_lifecycle",
    "assess_portable_echo_physical_admission",
    "assess_unrelated_operation",
    "is_genuine_portable_echo_binding",
    "load_shared_echo_definition",
    "refuse_legacy_demo_self_authorisation",
    "seal_offline_echo_lease",
    "seal_portable_echo_physical_binding",
]
