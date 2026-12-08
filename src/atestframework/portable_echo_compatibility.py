"""Portable Echo compatibility readiness (offline).

Common workload: ``C:Echo ATEST_ORACLE_OK`` with exact normalised stdout and
return code 0. Authority is resolved from the existing physical registration,
disposition and issued-session-approval stores — caller-supplied enablement or
disposition claims are refused.

``PORTABLE_COMPATIBILITY_READINESS`` never authorises live contact. The proposed
future live objective id is distinct and is not enabled by this module.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from atestframework.adapt.amigent.physical_authorisation import (
    PERMITTED_OPERATIONS,
    IssuedSessionApproval,
    approval_path,
    validate_authorisation_id,
)
from atestframework.adapt.amigent.physical_network import parse_endpoint
from atestframework.adapt.amigent.physical_registration import PhysicalRegistrationStore
from atestframework.amiga_dos_oracle import (
    ORACLE_COMMAND_ABSOLUTE,
    ORACLE_RC,
    ORACLE_STDOUT,
    evaluate_oracle_capture,
)
from atestframework.disposition.store import CorruptStateError, DispositionStore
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
PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION = (
    "PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION"
)
ECHO_FORMAL_RELATIVE = "examples/tests/amiga_dos_echo_oracle_formal.json"
# Proposed permitted_operation for a future ratified Echo execution contract.
# Not present in physical_authorisation.PERMITTED_OPERATIONS today.
PROPOSED_CONFINED_ECHO_OPERATION = "confined_echo_oracle"
# This increment refuses genuine non-loopback confined Echo contact even if
# ``confined_echo_oracle`` is later added to PERMITTED_OPERATIONS. Enablement
# requires a separately reviewed issuance, claim, execution-ownership and
# contact-boundary implementation. Do not flip this flag as a shortcut.
CONFINED_ECHO_REAL_CONTACT_ENABLED = False
ECHO_EXECUTION_CONTRACT_GAP = (
    "existing physical_authorisation PERMITTED_OPERATIONS admits only "
    f"{sorted(PERMITTED_OPERATIONS)}; formal_observation currently authorises "
    "amiga_list, not confined Echo. A separately ratified confined Echo "
    "execution contract is required before genuine physical contact authority"
)
_BINDING_SEAL = object()
_OFFLINE_SIM_SEAL = object()
_HELD = frozenset({"TAINTED", "RECOVERY_REQUIRED"})


@dataclass(frozen=True)
class PortableEchoPhysicalBinding:
    """Sealed reference to independently stored physical authority.

    Stores only the authoritative root, approval id and objective id. Disposition,
    enablement, endpoint and TLS are resolved from existing stores at assess time.
    """

    authoritative_root: str
    authorisation_id: str
    objective_id: str
    _seal: object

    def __post_init__(self) -> None:
        if self._seal is not _BINDING_SEAL:
            raise PermissionError(
                "PortableEchoPhysicalBinding must be created via "
                "seal_portable_echo_physical_binding"
            )
        validate_authorisation_id(self.authorisation_id)
        if self.objective_id not in {
            PORTABLE_COMPATIBILITY_READINESS,
            PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
        }:
            raise PermissionError(
                f"portable Echo binding refuses objective {self.objective_id!r}"
            )


def is_genuine_portable_echo_binding(obj: Any) -> bool:
    return (
        isinstance(obj, PortableEchoPhysicalBinding)
        and getattr(obj, "_seal", None) is _BINDING_SEAL
    )


def seal_portable_echo_physical_binding(
    *,
    authoritative_root: Path | str,
    authorisation_id: str,
    objective_id: str,
) -> PortableEchoPhysicalBinding:
    """Seal a binding that will resolve authority from existing stores."""
    root = Path(authoritative_root).resolve()
    if not root.is_dir():
        raise PermissionError(
            f"authoritative_root is not a directory: {root}"
        )
    return PortableEchoPhysicalBinding(
        authoritative_root=str(root),
        authorisation_id=validate_authorisation_id(authorisation_id),
        objective_id=str(objective_id).strip(),
        _seal=_BINDING_SEAL,
    )


@dataclass(frozen=True)
class PortableEchoAdmissionDecision:
    allowed: bool
    reason: str
    checks: Mapping[str, bool]
    resolved: Mapping[str, Any] | None = None


def _load_registration_payload(root: Path, target_id: str) -> dict[str, Any]:
    path = root / "registration" / f"{target_id}.json"
    if not path.is_file():
        raise FileNotFoundError(f"no registration for {target_id!r}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PermissionError(f"registration unreadable/malformed: {exc}") from exc
    if not isinstance(data, dict):
        raise PermissionError("registration must be a JSON object")
    return data


def _load_issued_payload(root: Path, authorisation_id: str) -> dict[str, Any]:
    path = approval_path(root, authorisation_id)
    if not path.is_file():
        raise PermissionError(
            f"no durable issued approval for {authorisation_id!r}; "
            "caller-constructed claims do not establish issuance"
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PermissionError(f"issued approval unreadable/malformed: {exc}") from exc
    if not isinstance(data, dict):
        raise PermissionError("issued approval must be a JSON object")
    return data


@dataclass(frozen=True)
class PortableEchoOfflineSimulatedExecution:
    """Structurally separate offline simulated execution authority.

    Authorises LifecycleRunner exercise with a controlled transport only.
    Never implies ``physical_contact_allowed`` or real target contact.
    """

    authoritative_root: str
    target_id: str
    objective_id: str
    session_id: str
    _seal: object

    def __post_init__(self) -> None:
        if self._seal is not _OFFLINE_SIM_SEAL:
            raise PermissionError(
                "PortableEchoOfflineSimulatedExecution must be sealed; "
                "forged construction refused"
            )


def is_genuine_offline_simulated_execution(obj: Any) -> bool:
    return (
        isinstance(obj, PortableEchoOfflineSimulatedExecution)
        and getattr(obj, "_seal", None) is _OFFLINE_SIM_SEAL
    )


def seal_portable_echo_offline_simulated_execution(
    *,
    authoritative_root: Path | str,
    target_id: str,
    objective_id: str,
    session_id: str,
) -> PortableEchoOfflineSimulatedExecution:
    """Seal offline simulated Echo execution (controlled transport only)."""
    root = Path(authoritative_root).resolve()
    if not root.is_dir():
        raise PermissionError(f"authoritative_root is not a directory: {root}")
    return PortableEchoOfflineSimulatedExecution(
        authoritative_root=str(root),
        target_id=str(target_id).strip(),
        objective_id=str(objective_id).strip(),
        session_id=str(session_id).strip(),
        _seal=_OFFLINE_SIM_SEAL,
    )


def classify_portable_echo_physical_readiness() -> PortableEchoAdmissionDecision:
    """Accurate readiness class for genuine physical Echo contact authority."""
    return PortableEchoAdmissionDecision(
        False,
        f"BLOCKED readiness prerequisite: {ECHO_EXECUTION_CONTRACT_GAP}",
        {
            "echo_in_permitted_operations": PROPOSED_CONFINED_ECHO_OPERATION
            in PERMITTED_OPERATIONS,
            "formal_observation_is_amiga_list_only": True,
            "real_physical_contact_authority": False,
        },
        resolved={
            "proposed_permitted_operation": PROPOSED_CONFINED_ECHO_OPERATION,
            "current_permitted_operations": sorted(PERMITTED_OPERATIONS),
            "classification": "BLOCKED",
        },
    )


def assess_portable_echo_physical_admission(
    *,
    binding: PortableEchoPhysicalBinding | None,
    expected_target_id: str,
    command: str,
    adapter_host: str | None = None,
    adapter_port: int | None = None,
    adapter_tls_fingerprint: str | None = None,
) -> PortableEchoAdmissionDecision:
    """Resolve physical Echo contact authority via existing issuance machinery.

    Never allows live contact under ``PORTABLE_COMPATIBILITY_READINESS``.
    Never treats fictional, simulated, path-verification or unit-test-nominal
    approvals as genuine physical-contact authority. Controlled transports do
    not confer permission here.

    Until a separately ratified confined Echo execution contract exists under
    ``physical_authorisation.PERMITTED_OPERATIONS``, genuine contact remains
    refused even when other store fields look complete.
    """
    checks: dict[str, bool] = {
        "genuine_binding": False,
        "objective_is_live_not_readiness": False,
        "echo_execution_contract_ratified": False,
        "registration_present": False,
        "registration_target_match": False,
        "physical_admission_enabled": False,
        "disposition_readable": False,
        "disposition_not_held": False,
        "issued_approval_present": False,
        "issued_approval_structurally_valid": False,
        "approval_not_fictional": False,
        "approval_not_simulated": False,
        "approval_not_path_verification": False,
        "approval_not_unit_test_nominal": False,
        "approval_target_match": False,
        "approval_status_usable": False,
        "approval_not_launch_consumed": False,
        "endpoint_match": False,
        "tls_identity_match": False,
        "oracle_command": False,
        "approval_echo_operation_bound": False,
    }
    resolved: dict[str, Any] = {
        "classification": "REFUSED",
        "echo_contract_gap": ECHO_EXECUTION_CONTRACT_GAP,
    }

    if not is_genuine_portable_echo_binding(binding):
        return PortableEchoAdmissionDecision(
            False, "missing or forged portable Echo physical binding", checks, resolved
        )
    assert binding is not None
    checks["genuine_binding"] = True
    root = Path(binding.authoritative_root).resolve()

    if binding.objective_id == PORTABLE_COMPATIBILITY_READINESS:
        return PortableEchoAdmissionDecision(
            False,
            "PORTABLE_COMPATIBILITY_READINESS never authorises live physical contact",
            checks,
            resolved={**resolved, "objective_id": binding.objective_id},
        )
    checks["objective_is_live_not_readiness"] = (
        binding.objective_id == PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION
    )
    if not checks["objective_is_live_not_readiness"]:
        return PortableEchoAdmissionDecision(
            False,
            f"portable Echo refuses objective {binding.objective_id!r}",
            checks,
            resolved,
        )

    checks["echo_execution_contract_ratified"] = (
        PROPOSED_CONFINED_ECHO_OPERATION in PERMITTED_OPERATIONS
    )

    try:
        reg = _load_registration_payload(root, expected_target_id)
        PhysicalRegistrationStore(root).load(expected_target_id)
    except FileNotFoundError:
        return PortableEchoAdmissionDecision(
            False, "unknown physical registration for portable Echo target", checks, resolved
        )
    except PermissionError as exc:
        return PortableEchoAdmissionDecision(False, str(exc), checks, resolved)
    except Exception as exc:  # noqa: BLE001
        return PortableEchoAdmissionDecision(
            False, f"malformed physical registration: {exc}", checks, resolved
        )
    checks["registration_present"] = True
    checks["registration_target_match"] = (
        str(reg.get("framework_target_id", "")) == expected_target_id
    )
    if not checks["registration_target_match"]:
        return PortableEchoAdmissionDecision(
            False, "registration framework_target_id mismatch", checks, resolved
        )
    enabled = reg.get("physical_admission_enabled")
    checks["physical_admission_enabled"] = enabled is True
    resolved["physical_admission_enabled"] = enabled
    if not checks["physical_admission_enabled"]:
        return PortableEchoAdmissionDecision(
            False,
            "physical admission disabled; CLEAN alone does not authorise contact",
            checks,
            resolved=resolved,
        )

    try:
        store = DispositionStore(root)
        record = store.load_target(expected_target_id)
        disp = record.disposition.value if hasattr(record.disposition, "value") else str(
            record.disposition
        )
    except CorruptStateError as exc:
        return PortableEchoAdmissionDecision(
            False, f"malformed disposition: {exc}", checks, resolved=resolved
        )
    except Exception as exc:  # noqa: BLE001
        return PortableEchoAdmissionDecision(
            False, f"disposition unreadable: {exc}", checks, resolved=resolved
        )
    checks["disposition_readable"] = True
    disp_u = str(disp).upper()
    resolved["disposition"] = disp_u
    checks["disposition_not_held"] = disp_u not in _HELD and disp_u != "UNKNOWN"
    if disp_u in _HELD:
        return PortableEchoAdmissionDecision(
            False, f"held disposition refuses portable Echo ({disp_u})", checks, resolved
        )
    if disp_u == "UNKNOWN":
        return PortableEchoAdmissionDecision(
            False, "unknown disposition refuses portable Echo", checks, resolved
        )

    try:
        approval_raw = _load_issued_payload(root, binding.authorisation_id)
        record_iss = IssuedSessionApproval.from_dict(approval_raw)
    except PermissionError as exc:
        return PortableEchoAdmissionDecision(False, str(exc), checks, resolved)
    except (KeyError, TypeError, ValueError) as exc:
        return PortableEchoAdmissionDecision(
            False,
            f"issued approval malformed for IssuedSessionApproval: {exc}",
            checks,
            resolved,
        )
    checks["issued_approval_present"] = True
    checks["issued_approval_structurally_valid"] = True
    resolved["approval_status"] = record_iss.status
    resolved["session_id"] = record_iss.session_id
    resolved["fictional"] = record_iss.fictional
    resolved["simulated_issuance"] = record_iss.simulated_issuance
    resolved["path_verification"] = record_iss.path_verification
    resolved["unit_test_nominal_only"] = record_iss.unit_test_nominal_only

    checks["approval_target_match"] = (
        record_iss.framework_target_id == expected_target_id
    )
    if not checks["approval_target_match"]:
        return PortableEchoAdmissionDecision(
            False,
            "issued approval framework_target_id mismatch (foreign session)",
            checks,
            resolved,
        )

    checks["approval_status_usable"] = record_iss.status in {"issued", "claimed"}
    if record_iss.status in {"consumed", "expired", "revoked"}:
        return PortableEchoAdmissionDecision(
            False,
            f"issued approval status {record_iss.status!r} not usable",
            checks,
            resolved,
        )
    if not checks["approval_status_usable"]:
        return PortableEchoAdmissionDecision(
            False,
            f"issued approval status {record_iss.status!r} not usable",
            checks,
            resolved,
        )

    claim_side = (
        root / "auth_claims" / f"{binding.authorisation_id}.claimed.launch_consumed"
    )
    checks["approval_not_launch_consumed"] = not claim_side.is_file()
    if claim_side.is_file():
        return PortableEchoAdmissionDecision(
            False, "issued approval provider launch already consumed", checks, resolved
        )

    # Production admission refuses fictional / simulated / nominal markers
    # (aligned with require_issued_approval_for_nonfictional).
    checks["approval_not_fictional"] = record_iss.fictional is False
    if record_iss.fictional:
        return PortableEchoAdmissionDecision(
            False,
            "real physical admission refuses fictional approval records",
            checks,
            resolved,
        )
    checks["approval_not_simulated"] = record_iss.simulated_issuance is False
    if record_iss.simulated_issuance:
        return PortableEchoAdmissionDecision(
            False,
            "real physical admission refuses simulated issuance records; "
            "a separately authorised real issuance procedure is required",
            checks,
            resolved,
        )
    checks["approval_not_path_verification"] = record_iss.path_verification is False
    if record_iss.path_verification:
        return PortableEchoAdmissionDecision(
            False,
            "real physical admission refuses path_verification approvals",
            checks,
            resolved,
        )
    checks["approval_not_unit_test_nominal"] = (
        record_iss.unit_test_nominal_only is False
    )
    if record_iss.unit_test_nominal_only:
        return PortableEchoAdmissionDecision(
            False,
            "production admission refuses unit-test nominal approval records",
            checks,
            resolved,
        )
    if record_iss.contact_mode != "physical":
        return PortableEchoAdmissionDecision(
            False,
            f"issued approval contact_mode {record_iss.contact_mode!r} is not physical",
            checks,
            resolved,
        )

    endpoint = str(reg.get("network_endpoint") or "")
    try:
        host, base_port = parse_endpoint(endpoint)
    except Exception as exc:  # noqa: BLE001
        return PortableEchoAdmissionDecision(
            False, f"registration endpoint malformed: {exc}", checks, resolved
        )
    if adapter_host is not None and adapter_port is not None:
        checks["endpoint_match"] = (
            host == adapter_host and int(base_port) == int(adapter_port)
        )
        if not checks["endpoint_match"]:
            return PortableEchoAdmissionDecision(
                False,
                "adapter endpoint mismatches registered network_endpoint",
                checks,
                resolved,
            )
    else:
        checks["endpoint_match"] = True

    tls = str(reg.get("tls_peer_identity") or "")
    if adapter_tls_fingerprint is not None:
        checks["tls_identity_match"] = tls == adapter_tls_fingerprint
        if not checks["tls_identity_match"]:
            return PortableEchoAdmissionDecision(
                False, "adapter TLS identity mismatches registration", checks, resolved
            )
    else:
        checks["tls_identity_match"] = bool(tls)

    checks["oracle_command"] = command == ORACLE_COMMAND_ABSOLUTE
    if not checks["oracle_command"]:
        return PortableEchoAdmissionDecision(
            False, "unauthorised command for portable Echo", checks, resolved
        )

    permitted = str(
        approval_raw.get("permitted_operation") or approval_raw.get("operation") or ""
    )
    obj_bound = str(approval_raw.get("objective_id") or "")
    # A nonempty test_specification_digest alone is not Echo permission.
    digest_only = str(approval_raw.get("test_specification_digest") or "") != ""
    checks["approval_echo_operation_bound"] = (
        permitted == PROPOSED_CONFINED_ECHO_OPERATION
        and obj_bound == PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION
    )
    if digest_only and not checks["approval_echo_operation_bound"]:
        return PortableEchoAdmissionDecision(
            False,
            "nonempty test_specification_digest is not proof of confined Echo permission",
            checks,
            resolved,
        )
    if not checks["approval_echo_operation_bound"]:
        # Until the Echo contract is ratified, report the blocked prerequisite
        # rather than implying the existing formal_observation/amiga_list path
        # could authorise Echo via a nonempty digest or similar bypass.
        if not checks["echo_execution_contract_ratified"]:
            resolved["classification"] = "BLOCKED"
            return PortableEchoAdmissionDecision(
                False,
                f"BLOCKED: {ECHO_EXECUTION_CONTRACT_GAP}",
                checks,
                resolved,
            )
        return PortableEchoAdmissionDecision(
            False,
            "issued approval not bound to ratified confined Echo operation/objective",
            checks,
            resolved,
        )

    if not checks["echo_execution_contract_ratified"]:
        resolved["classification"] = "BLOCKED"
        return PortableEchoAdmissionDecision(
            False,
            f"BLOCKED: {ECHO_EXECUTION_CONTRACT_GAP}",
            checks,
            resolved,
        )

    # Fail closed for this increment. Membership in PERMITTED_OPERATIONS is not
    # an enablement switch for the incomplete authority path.
    resolved["classification"] = "BLOCKED"
    resolved["confined_echo_real_contact_enabled"] = CONFINED_ECHO_REAL_CONTACT_ENABLED
    return PortableEchoAdmissionDecision(
        False,
        "this increment unconditionally refuses genuine non-loopback confined "
        "Echo contact; adding confined_echo_oracle to PERMITTED_OPERATIONS alone "
        "does not enable contact; future enablement requires separately reviewed "
        "issuance, claim, execution ownership and contact-boundary implementation",
        checks,
        resolved,
    )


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
class PortableEchoCleanupObservations:
    """Observed cleanup evidence bound to run/session/target/objective."""

    run_id: str
    session_id: str
    target_id: str
    objective_id: str
    owned_paths_remaining: tuple[str, ...]
    staging_absent: bool | None
    baseline_free_bytes: int | None
    final_free_bytes: int | None
    command_completed: bool
    target_health_ok: bool | None
    shell_quiescent: bool | None
    # True when only window/command completion was observed — not process death.
    window_or_command_completion_only: bool


@dataclass(frozen=True)
class PortableEchoLifecycleAssessment:
    lifecycle_accepted: bool
    functional_success: bool
    cleanup_independently_verified: bool
    reclaim_within_tolerance: bool
    reclaim_delta_bytes: int | None
    tolerance_bytes: int
    reason: str
    process_termination_claimed: bool = False


def assess_portable_echo_cleanup(
    observations: PortableEchoCleanupObservations | None,
    *,
    expected_run_id: str,
    expected_session_id: str,
    expected_target_id: str,
    expected_objective_id: str,
) -> tuple[bool, str, int | None]:
    """Derive cleanup acceptance from retained observations (not a boolean flag)."""
    if observations is None:
        return False, "cleanup observations missing", None
    if observations.run_id != expected_run_id:
        return False, "cleanup observations bound to unrelated run", None
    if observations.session_id != expected_session_id:
        return False, "cleanup observations bound to unrelated session", None
    if observations.target_id != expected_target_id:
        return False, "cleanup observations bound to unrelated target", None
    if observations.objective_id != expected_objective_id:
        return False, "cleanup observations bound to unrelated objective", None
    if observations.owned_paths_remaining:
        return (
            False,
            f"owned staging paths retained: {observations.owned_paths_remaining}",
            None,
        )
    if observations.staging_absent is not True:
        return False, "staging absence not observed", None
    if not observations.command_completed:
        return False, "command completion not observed", None
    if observations.target_health_ok is not True:
        return False, "target health observation missing or failed", None
    if observations.shell_quiescent is not True:
        return False, "shell quiescence not observed", None
    if (
        observations.baseline_free_bytes is None
        or observations.final_free_bytes is None
    ):
        return False, "baseline/final resource measurements missing", None
    delta = int(observations.final_free_bytes) - int(observations.baseline_free_bytes)
    if abs(delta) > ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES:
        return (
            False,
            f"reclaim delta {delta} exceeds {ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES}",
            delta,
        )
    return True, "cleanup observations verified", delta


def assess_portable_echo_lifecycle(
    *,
    functional: PortableEchoFunctionalAssessment,
    cleanup_observations: PortableEchoCleanupObservations | None,
    expected_run_id: str,
    expected_session_id: str,
    expected_target_id: str,
    expected_objective_id: str,
    dedicated_shell_residency_bytes: int = 0,
    baseline_explicitly_measured: bool = False,
) -> PortableEchoLifecycleAssessment:
    tol = ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES
    cleanup_ok, cleanup_reason, delta = assess_portable_echo_cleanup(
        cleanup_observations,
        expected_run_id=expected_run_id,
        expected_session_id=expected_session_id,
        expected_target_id=expected_target_id,
        expected_objective_id=expected_objective_id,
    )
    reclaim_ok = delta is not None and abs(delta) <= tol
    if dedicated_shell_residency_bytes < 0:
        reclaim_ok = False
    process_term_claimed = bool(
        cleanup_observations is not None
        and not cleanup_observations.window_or_command_completion_only
    )
    accepted = (
        functional.functional_success
        and cleanup_ok
        and reclaim_ok
        and baseline_explicitly_measured
    )
    if not functional.functional_success:
        reason = "lifecycle refused: functional Echo oracle not satisfied"
    elif not baseline_explicitly_measured:
        reason = "lifecycle refused: baseline not explicitly measured"
    elif not cleanup_ok:
        reason = f"lifecycle refused: {cleanup_reason}"
    elif not reclaim_ok:
        reason = (
            f"lifecycle refused: reclaim delta {delta} outside {tol}-byte tolerance "
            f"(dedicated Shell residency accounted as {dedicated_shell_residency_bytes})"
        )
    else:
        reason = "lifecycle acceptance criteria satisfied"
    return PortableEchoLifecycleAssessment(
        lifecycle_accepted=accepted,
        functional_success=functional.functional_success,
        cleanup_independently_verified=cleanup_ok,
        reclaim_within_tolerance=bool(reclaim_ok),
        reclaim_delta_bytes=delta,
        tolerance_bytes=tol,
        reason=reason,
        process_termination_claimed=process_term_claimed,
    )


def load_shared_echo_definition(repo_root: Path | str) -> TestDefinition:
    return load_test_file(Path(repo_root) / ECHO_FORMAL_RELATIVE)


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
    if op_name.lower() == "observe_amiga_dos_command":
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
    "PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION",
    "ECHO_FORMAL_RELATIVE",
    "ECHO_EXECUTION_CONTRACT_GAP",
    "PROPOSED_CONFINED_ECHO_OPERATION",
    "PortableEchoPhysicalBinding",
    "PortableEchoOfflineSimulatedExecution",
    "PortableEchoAdmissionDecision",
    "PortableEchoFunctionalAssessment",
    "PortableEchoLifecycleAssessment",
    "PortableEchoCleanupObservations",
    "assess_portable_echo_cleanup",
    "assess_portable_echo_functional",
    "assess_portable_echo_lifecycle",
    "assess_portable_echo_physical_admission",
    "assess_unrelated_operation",
    "classify_portable_echo_physical_readiness",
    "is_genuine_offline_simulated_execution",
    "is_genuine_portable_echo_binding",
    "load_shared_echo_definition",
    "refuse_legacy_demo_self_authorisation",
    "seal_offline_echo_lease",
    "seal_portable_echo_offline_simulated_execution",
    "seal_portable_echo_physical_binding",
]
