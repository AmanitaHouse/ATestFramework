"""Trusted local operator approval presentation and response recording (R62).

Cursor presents an exact session-contract proposal (including digest) to the
operator, then records the operator's explicit response. A caller-constructed
``approved=True`` mapping is not independently obtained operator approval.

No cryptographic signing or external identity service.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from atestframework.adapt.amigent.list_admission import assert_exact_list_contract_arguments
from atestframework.adapt.amigent.screen_text_admission import (
    assert_exact_screen_text_contract_arguments,
)
from atestframework.adapt.amigent.physical_authorisation import SessionAuthorisation
from atestframework.persist import atomic_write_json

PROVENANCE_CURSOR_PRESENTED = "cursor_presented_operator_response"
APPROVE_RESPONSE = re.compile(
    r"(?is)^\s*I\s+approve\s+session\s+contract\s+"
    r"(?P<digest>[0-9a-f]{64})\s*\.?\s*$"
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _require_strict_true(value: Any, *, field_name: str) -> None:
    if value is not True:
        raise PermissionError(
            f"{field_name} must be the Boolean True "
            f"(strict; truthiness coercion refused); got {value!r}"
        )


@dataclass(frozen=True)
class SessionApprovalProposal:
    """Exact complete contract presented to the operator before approval."""

    proposal_id: str
    authorisation_id: str
    session_id: str
    contract_digest: str
    framework_target_id: str
    network_endpoint: str
    tls_certificate_fingerprint: str
    runtime_interpreter: str
    dedicated_xdg_config_home: str
    runtime_identity_digest: str
    runtime_package_file: str
    runtime_package_version: str
    runtime_mcp_version: str
    preflight_contract_digest: str
    registration_contract_digest: str
    volatile_session_refresh_digest: str
    permitted_operation: str
    process_wall_s: float
    baseline_operation_s: float
    operator_supervision_confirmed: bool
    residual_host_egress_acknowledged: bool
    o5_daemon_tls_uncertainty_accepted: bool
    presented_at: str
    proposal_digest: str
    operation_class: str = "supervised_session"
    permitted_arguments: dict[str, Any] | None = None
    test_specification_digest: str = ""
    application_workload_digest: str = ""

    def to_dict(self) -> dict[str, Any]:
        out = {
            "proposal_id": self.proposal_id,
            "authorisation_id": self.authorisation_id,
            "session_id": self.session_id,
            "contract_digest": self.contract_digest,
            "framework_target_id": self.framework_target_id,
            "network_endpoint": self.network_endpoint,
            "tls_certificate_fingerprint": self.tls_certificate_fingerprint,
            "runtime_interpreter": self.runtime_interpreter,
            "dedicated_xdg_config_home": self.dedicated_xdg_config_home,
            "runtime_identity_digest": self.runtime_identity_digest,
            "runtime_package_file": self.runtime_package_file,
            "runtime_package_version": self.runtime_package_version,
            "runtime_mcp_version": self.runtime_mcp_version,
            "preflight_contract_digest": self.preflight_contract_digest,
            "registration_contract_digest": self.registration_contract_digest,
            "volatile_session_refresh_digest": self.volatile_session_refresh_digest,
            "permitted_operation": self.permitted_operation,
            "permitted_arguments": dict(self.permitted_arguments or {}),
            "process_wall_s": self.process_wall_s,
            "baseline_operation_s": self.baseline_operation_s,
            "operation_class": self.operation_class,
            "operator_supervision_confirmed": self.operator_supervision_confirmed,
            "residual_host_egress_acknowledged": self.residual_host_egress_acknowledged,
            "o5_daemon_tls_uncertainty_accepted": self.o5_daemon_tls_uncertainty_accepted,
            "presented_at": self.presented_at,
            "proposal_digest": self.proposal_digest,
        }
        if self.test_specification_digest:
            out["test_specification_digest"] = self.test_specification_digest
        if self.application_workload_digest:
            out["application_workload_digest"] = self.application_workload_digest
        return out

    def presentation_text(self) -> str:
        """Human-readable exact proposal for Cursor to present to the operator."""
        lines = [
            "EXACT PHYSICAL SESSION APPROVAL PROPOSAL",
            f"proposal_digest: {self.proposal_digest}",
            f"contract_digest: {self.contract_digest}",
            f"operation_class: {self.operation_class}",
        ]
        if self.test_specification_digest:
            lines.append(
                f"test_specification_digest: {self.test_specification_digest}"
            )
        if self.application_workload_digest:
            lines.append(
                f"application_workload_digest: {self.application_workload_digest}"
            )
        lines += [
            f"authorisation_id: {self.authorisation_id}",
            f"session_id: {self.session_id}",
            f"framework_target_id: {self.framework_target_id}",
            f"network_endpoint: {self.network_endpoint}",
            f"tls_certificate_fingerprint: {self.tls_certificate_fingerprint}",
            f"runtime_interpreter: {self.runtime_interpreter}",
            f"dedicated_xdg_config_home: {self.dedicated_xdg_config_home}",
            f"runtime_identity_digest: {self.runtime_identity_digest}",
            f"runtime_package: {self.runtime_package_version} / mcp {self.runtime_mcp_version}",
            f"preflight_contract_digest: {self.preflight_contract_digest}",
            f"volatile_session_refresh_digest: {self.volatile_session_refresh_digest}",
            f"permitted_operation: {self.permitted_operation}",
            f"permitted_arguments: {dict(self.permitted_arguments or {})}",
            f"process_wall_s: {self.process_wall_s}",
            f"baseline_operation_s: {self.baseline_operation_s}",
            f"operator_supervision_confirmed: {self.operator_supervision_confirmed}",
            f"o5_daemon_tls_uncertainty_accepted: {self.o5_daemon_tls_uncertainty_accepted}",
            "",
            "To approve, reply exactly:",
            f"I approve session contract {self.proposal_digest}",
        ]
        return "\n".join(lines)


def _proposal_digest_payload(fields: Mapping[str, Any]) -> str:
    blob = json.dumps(dict(fields), sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(blob).hexdigest()


def build_session_approval_proposal(
    *,
    authorisation: SessionAuthorisation,
    runtime_interpreter: str | Path,
    dedicated_xdg_config_home: str | Path,
    proposal_id: str | None = None,
) -> SessionApprovalProposal:
    """Build the exact proposal Cursor must present before requesting approval.

    Non-fictional physical authorisations use this for real issuance. Path-
    verification authorisations may use it only for explicitly simulated
    FakeAmiga acceptance of the same operator procedure (simulated_issuance).
    """
    if authorisation.path_verification:
        if not authorisation.fictional:
            raise PermissionError(
                "path_verification approval proposal requires fictional authorisation"
            )
    elif authorisation.fictional:
        raise PermissionError(
            "session approval proposal requires non-fictional physical authorisation "
            "(or fictional path_verification for simulated FakeAmiga acceptance)"
        )
    interpreter = str(Path(runtime_interpreter).expanduser().absolute())
    xdg = str(Path(dedicated_xdg_config_home).resolve())
    presented_at = _now()
    pid = proposal_id or f"proposal-{authorisation.authorisation_id}"
    body = {
        "proposal_id": pid,
        "authorisation_id": authorisation.authorisation_id,
        "session_id": authorisation.session_id,
        "contract_digest": authorisation.contract_digest(),
        "framework_target_id": authorisation.framework_target_id,
        "network_endpoint": authorisation.network_endpoint,
        "tls_certificate_fingerprint": authorisation.tls_certificate_fingerprint,
        "runtime_interpreter": interpreter,
        "dedicated_xdg_config_home": xdg,
        "runtime_identity_digest": authorisation.runtime_identity_digest,
        "runtime_package_file": authorisation.runtime_package_file,
        "runtime_package_version": authorisation.runtime_package_version,
        "runtime_mcp_version": authorisation.runtime_mcp_version,
        "preflight_contract_digest": authorisation.preflight_contract_digest,
        "registration_contract_digest": authorisation.registration_contract_digest,
        "volatile_session_refresh_digest": authorisation.volatile_session_refresh_digest,
        "permitted_operation": authorisation.permitted_operation,
        "permitted_arguments": dict(authorisation.permitted_arguments or {}),
        "process_wall_s": authorisation.process_wall_s,
        "baseline_operation_s": authorisation.baseline_operation_s,
        "operation_class": authorisation.operation_class,
        "operator_supervision_confirmed": authorisation.operator_supervision_confirmed,
        "residual_host_egress_acknowledged": (
            authorisation.residual_host_egress_acknowledged
        ),
        "o5_daemon_tls_uncertainty_accepted": (
            authorisation.o5_daemon_tls_uncertainty_accepted
        ),
        "presented_at": presented_at,
    }
    if authorisation.test_specification_digest:
        body["test_specification_digest"] = authorisation.test_specification_digest
    if authorisation.application_workload_digest:
        body["application_workload_digest"] = authorisation.application_workload_digest
    digest = _proposal_digest_payload(body)
    return SessionApprovalProposal(proposal_digest=digest, **body)  # type: ignore[arg-type]


def proposal_path(authoritative_root: Path, proposal_id: str) -> Path:
    return (
        Path(authoritative_root).resolve()
        / "auth_proposals"
        / f"{proposal_id}.proposal.json"
    )


def persist_session_approval_proposal(
    *,
    authoritative_root: Path,
    proposal: SessionApprovalProposal,
) -> Path:
    """Persist the presented proposal under the authoritative root (local)."""
    root = Path(authoritative_root).resolve()
    path = proposal_path(root, proposal.proposal_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise PermissionError(f"proposal {proposal.proposal_id!r} already persisted")
    atomic_write_json(path, proposal.to_dict())
    return path


def _proposal_body_from_mapping(data: Mapping[str, Any]) -> dict[str, Any]:
    """Fields that participate in proposal_digest (excludes proposal_digest itself).

    Historical baseline proposals omit ``permitted_arguments``. Digests for those
    records are recomputed without inventing the key, preserving provenance.
    ``test_specification_digest`` is present only on formal_observation proposals.
    """
    keys = (
        "proposal_id",
        "authorisation_id",
        "session_id",
        "contract_digest",
        "framework_target_id",
        "network_endpoint",
        "tls_certificate_fingerprint",
        "runtime_interpreter",
        "dedicated_xdg_config_home",
        "runtime_identity_digest",
        "runtime_package_file",
        "runtime_package_version",
        "runtime_mcp_version",
        "preflight_contract_digest",
        "registration_contract_digest",
        "volatile_session_refresh_digest",
        "permitted_operation",
        "permitted_arguments",
        "process_wall_s",
        "baseline_operation_s",
        "operation_class",
        "operator_supervision_confirmed",
        "residual_host_egress_acknowledged",
        "o5_daemon_tls_uncertainty_accepted",
        "presented_at",
        "test_specification_digest",
        "application_workload_digest",
    )
    body: dict[str, Any] = {}
    for key in keys:
        if key not in data:
            if key in (
                "permitted_arguments",
                "test_specification_digest",
                "application_workload_digest",
            ):
                # Omit from digest body for records that never carried the key.
                continue
            raise PermissionError(f"persisted proposal missing field {key!r}")
        body[key] = data[key]
    return body


def load_session_approval_proposal(
    *,
    authoritative_root: Path,
    proposal_id: str,
) -> SessionApprovalProposal:
    """Load the persisted proposal and verify its recomputed digest."""
    path = proposal_path(authoritative_root, proposal_id)
    if not path.is_file():
        raise PermissionError(
            f"no durable session approval proposal {proposal_id!r}; "
            "operator response cannot be validated without the persisted proposal"
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise PermissionError(f"session approval proposal unreadable: {e}") from e
    if not isinstance(data, dict):
        raise PermissionError("session approval proposal must be a JSON object")
    if "operation_class" not in data:
        # Pre-amendment proposals default to supervised_session.
        data = dict(data)
        data["operation_class"] = "supervised_session"
    body = _proposal_body_from_mapping(data)
    recomputed = _proposal_digest_payload(body)
    stored = data.get("proposal_digest")
    if stored != recomputed:
        raise PermissionError(
            "persisted proposal_digest mismatch vs recomputed digest "
            "(proposal altered after presentation)"
        )
    # Expose empty arguments for historical baseline proposals without rewriting
    # the stored digest payload (key remains absent from recomputation above).
    if "permitted_arguments" not in body:
        body["permitted_arguments"] = {}
    return SessionApprovalProposal(proposal_digest=recomputed, **body)  # type: ignore[arg-type]


def record_operator_approval_response(
    *,
    proposal: SessionApprovalProposal,
    operator_response_text: str,
    response_recorded_at: str | None = None,
) -> dict[str, Any]:
    """Record the operator's explicit response after Cursor presented the proposal.

    Requires the exact approve phrase including the proposal digest. Does not
    accept a bare ``approved=True`` construction as operator approval.
    """
    if not isinstance(operator_response_text, str) or not operator_response_text.strip():
        raise PermissionError("operator_response_text required")
    match = APPROVE_RESPONSE.match(operator_response_text.strip())
    if match is None:
        raise PermissionError(
            "operator response is not an explicit approve of the presented "
            "proposal digest; expected exactly: "
            f"'I approve session contract {proposal.proposal_digest}'"
        )
    if match.group("digest") != proposal.proposal_digest:
        raise PermissionError(
            "operator response proposal digest mismatch "
            f"(got {match.group('digest')!r}, expected {proposal.proposal_digest!r})"
        )
    from atestframework.adapt.amigent.physical_authorisation import (
        AUTONOMOUS_OPERATION_CLASSES,
    )

    autonomous = proposal.operation_class in AUTONOMOUS_OPERATION_CLASSES
    if autonomous:
        if proposal.operator_supervision_confirmed is True:
            raise PermissionError(
                f"{proposal.operation_class} proposal must not claim continuous supervision"
            )
    else:
        _require_strict_true(
            proposal.operator_supervision_confirmed,
            field_name="proposal.operator_supervision_confirmed",
        )
    _require_strict_true(
        proposal.residual_host_egress_acknowledged,
        field_name="proposal.residual_host_egress_acknowledged",
    )
    _require_strict_true(
        proposal.o5_daemon_tls_uncertainty_accepted,
        field_name="proposal.o5_daemon_tls_uncertainty_accepted",
    )
    out = {
        "approved": True,
        "approved_at": response_recorded_at or _now(),
        "provenance": PROVENANCE_CURSOR_PRESENTED,
        "proposal_id": proposal.proposal_id,
        "proposal_digest": proposal.proposal_digest,
        "contract_digest": proposal.contract_digest,
        "authorisation_id": proposal.authorisation_id,
        "session_id": proposal.session_id,
        "framework_target_id": proposal.framework_target_id,
        "network_endpoint": proposal.network_endpoint,
        "tls_certificate_fingerprint": proposal.tls_certificate_fingerprint,
        "runtime_interpreter": proposal.runtime_interpreter,
        "dedicated_xdg_config_home": proposal.dedicated_xdg_config_home,
        "runtime_identity_digest": proposal.runtime_identity_digest,
        "operation_class": proposal.operation_class,
        "operator_supervision_confirmed": bool(
            proposal.operator_supervision_confirmed is True
        ),
        "residual_host_egress_acknowledged": True,
        "o5_daemon_tls_uncertainty_accepted": True,
        "operator_response_text": operator_response_text.strip(),
        "permitted_operation": proposal.permitted_operation,
        "permitted_arguments": dict(proposal.permitted_arguments or {}),
        "process_wall_s": proposal.process_wall_s,
        "baseline_operation_s": proposal.baseline_operation_s,
        "volatile_session_refresh_digest": proposal.volatile_session_refresh_digest,
        "preflight_contract_digest": proposal.preflight_contract_digest,
    }
    if proposal.test_specification_digest:
        out["test_specification_digest"] = proposal.test_specification_digest
    return out


def validate_operator_approval_attestation(
    attestation: Mapping[str, Any],
    *,
    authorisation: SessionAuthorisation,
    runtime_interpreter: str | Path,
    dedicated_xdg_config_home: str | Path,
    authoritative_root: Path | None = None,
) -> SessionApprovalProposal | None:
    """Refuse caller-synthesised approved=True without presentation provenance.

    When ``authoritative_root`` is provided, requires the actual persisted
    proposal and validates its recomputed digest against the operator response.
    """
    if not isinstance(attestation, Mapping):
        raise PermissionError("operator_approval_attestation must be a mapping")
    if attestation.get("approved") is not True:
        raise PermissionError(
            "operator_approval_attestation.approved must be Boolean True "
            "(strict; truthiness coercion refused)"
        )
    if attestation.get("provenance") != PROVENANCE_CURSOR_PRESENTED:
        raise PermissionError(
            "operator_approval_attestation lacks cursor_presented_operator_response "
            "provenance; caller-generated approved=True is not operator approval"
        )
    if not isinstance(attestation.get("operator_response_text"), str):
        raise PermissionError("operator_approval_attestation missing operator_response_text")
    if attestation.get("contract_digest") != authorisation.contract_digest():
        raise PermissionError("attestation contract_digest mismatch")
    if attestation.get("proposal_digest") in (None, ""):
        raise PermissionError("attestation proposal_digest required")
    if attestation.get("authorisation_id") != authorisation.authorisation_id:
        raise PermissionError("attestation authorisation_id mismatch")
    if attestation.get("session_id") != authorisation.session_id:
        raise PermissionError("attestation session_id mismatch")
    if attestation.get("test_specification_digest", "") != (
        authorisation.test_specification_digest
    ):
        raise PermissionError("attestation test_specification_digest mismatch")
    autonomous = authorisation.is_autonomous()
    if autonomous:
        if attestation.get("operator_supervision_confirmed") is True:
            raise PermissionError(
                f"{authorisation.operation_class} attestation must not claim "
                "continuous supervision"
            )
    elif attestation.get("operator_supervision_confirmed") is not True:
        raise PermissionError(
            "attestation.operator_supervision_confirmed must be Boolean True (strict)"
        )
    for name in (
        "residual_host_egress_acknowledged",
        "o5_daemon_tls_uncertainty_accepted",
    ):
        if attestation.get(name) is not True:
            raise PermissionError(
                f"attestation.{name} must be Boolean True (strict)"
            )
    interpreter = str(Path(runtime_interpreter).expanduser().absolute())
    xdg = str(Path(dedicated_xdg_config_home).resolve())
    if attestation.get("runtime_interpreter") != interpreter:
        raise PermissionError("attestation runtime_interpreter mismatch")
    if Path(str(attestation.get("dedicated_xdg_config_home") or "")).resolve() != Path(
        xdg
    ):
        raise PermissionError("attestation dedicated_xdg_config_home mismatch")
    if attestation.get("tls_certificate_fingerprint") != (
        authorisation.tls_certificate_fingerprint
    ):
        raise PermissionError("attestation tls_certificate_fingerprint mismatch")
    if attestation.get("volatile_session_refresh_digest") != (
        authorisation.volatile_session_refresh_digest
    ):
        raise PermissionError("attestation volatile_session_refresh_digest mismatch")
    if attestation.get("permitted_operation") != authorisation.permitted_operation:
        raise PermissionError("attestation permitted_operation mismatch")
    if attestation.get("operation_class") != authorisation.operation_class:
        raise PermissionError("attestation operation_class mismatch")
    if dict(attestation.get("permitted_arguments") or {}) != dict(
        authorisation.permitted_arguments or {}
    ):
        raise PermissionError("attestation permitted_arguments mismatch")
    if authorisation.permitted_operation == "amiga_list":
        assert_exact_list_contract_arguments(
            attestation.get("permitted_arguments"),
            label="attestation amiga_list",
        )
    if authorisation.permitted_operation == "amiga_screen_text":
        assert_exact_screen_text_contract_arguments(
            attestation.get("permitted_arguments"),
            label="attestation amiga_screen_text",
        )

    proposal: SessionApprovalProposal | None = None
    if authoritative_root is not None:
        proposal_id = attestation.get("proposal_id")
        if not isinstance(proposal_id, str) or not proposal_id.strip():
            raise PermissionError(
                "attestation proposal_id required to load persisted proposal"
            )
        proposal = load_session_approval_proposal(
            authoritative_root=authoritative_root,
            proposal_id=proposal_id,
        )
        if proposal.proposal_digest != attestation.get("proposal_digest"):
            raise PermissionError(
                "attestation proposal_digest mismatch vs persisted proposal"
            )
        # Re-bind operator response to the persisted proposal digest.
        match = APPROVE_RESPONSE.match(
            str(attestation.get("operator_response_text") or "").strip()
        )
        if match is None or match.group("digest") != proposal.proposal_digest:
            raise PermissionError(
                "operator response digest does not match persisted proposal_digest"
            )
        if proposal.contract_digest != authorisation.contract_digest():
            raise PermissionError("persisted proposal contract_digest mismatch")
        if proposal.runtime_interpreter != interpreter:
            raise PermissionError("persisted proposal runtime_interpreter mismatch")
        if Path(proposal.dedicated_xdg_config_home).resolve() != Path(xdg):
            raise PermissionError(
                "persisted proposal dedicated_xdg_config_home mismatch"
            )
        if proposal.tls_certificate_fingerprint != (
            authorisation.tls_certificate_fingerprint
        ):
            raise PermissionError(
                "persisted proposal tls_certificate_fingerprint mismatch"
            )
        if proposal.volatile_session_refresh_digest != (
            authorisation.volatile_session_refresh_digest
        ):
            raise PermissionError(
                "persisted proposal volatile_session_refresh_digest mismatch"
            )
        if proposal.runtime_identity_digest != authorisation.runtime_identity_digest:
            raise PermissionError(
                "persisted proposal runtime_identity_digest mismatch"
            )
        if proposal.test_specification_digest != (
            authorisation.test_specification_digest
        ):
            raise PermissionError(
                "persisted proposal test_specification_digest mismatch"
            )
    return proposal


def validate_complete_approved_contract(
    *,
    authorisation: SessionAuthorisation,
    proposal: SessionApprovalProposal,
    runtime_interpreter: str | Path,
    dedicated_xdg_config_home: str | Path,
) -> None:
    """Validate the complete approved contract against interpreter, config and pin."""
    interpreter = str(Path(runtime_interpreter).expanduser().absolute())
    xdg = str(Path(dedicated_xdg_config_home).resolve())
    if proposal.authorisation_id != authorisation.authorisation_id:
        raise PermissionError("approved contract authorisation_id mismatch")
    if proposal.session_id != authorisation.session_id:
        raise PermissionError("approved contract session_id mismatch")
    if proposal.contract_digest != authorisation.contract_digest():
        raise PermissionError("approved contract_digest mismatch")
    if proposal.framework_target_id != authorisation.framework_target_id:
        raise PermissionError("approved contract framework_target_id mismatch")
    if proposal.network_endpoint != authorisation.network_endpoint:
        raise PermissionError("approved contract network_endpoint mismatch")
    if proposal.tls_certificate_fingerprint != (
        authorisation.tls_certificate_fingerprint
    ):
        raise PermissionError("approved contract TLS pin fingerprint mismatch")
    if proposal.runtime_interpreter != interpreter:
        raise PermissionError("approved contract runtime_interpreter mismatch")
    if Path(proposal.dedicated_xdg_config_home).resolve() != Path(xdg):
        raise PermissionError("approved contract dedicated_xdg_config_home mismatch")
    if proposal.runtime_identity_digest != authorisation.runtime_identity_digest:
        raise PermissionError("approved contract runtime_identity_digest mismatch")
    if proposal.preflight_contract_digest != authorisation.preflight_contract_digest:
        raise PermissionError("approved contract preflight_contract_digest mismatch")
    if proposal.registration_contract_digest != (
        authorisation.registration_contract_digest
    ):
        raise PermissionError(
            "approved contract registration_contract_digest mismatch"
        )
    if proposal.volatile_session_refresh_digest != (
        authorisation.volatile_session_refresh_digest
    ):
        raise PermissionError(
            "approved contract volatile_session_refresh_digest mismatch"
        )
    if proposal.permitted_operation != authorisation.permitted_operation:
        raise PermissionError("approved contract permitted_operation mismatch")
    if dict(proposal.permitted_arguments or {}) != dict(
        authorisation.permitted_arguments or {}
    ):
        raise PermissionError("approved contract permitted_arguments mismatch")
    if proposal.operation_class != authorisation.operation_class:
        raise PermissionError("approved contract operation_class mismatch")
    if proposal.test_specification_digest != authorisation.test_specification_digest:
        raise PermissionError("approved contract test_specification_digest mismatch")
    if authorisation.operation_class == "formal_observation" and not (
        proposal.test_specification_digest
    ):
        raise PermissionError(
            "approved formal_observation contract requires test_specification_digest"
        )
    # Enforce intended operation/class pairing and validate the proposal's own
    # arguments (not only the authorisation copy).
    list_classes = ("readonly_discovery", "formal_observation")
    if authorisation.permitted_operation == "amiga_list":
        if authorisation.operation_class not in list_classes:
            raise PermissionError(
                "approved contract refuses amiga_list without readonly_discovery "
                "or formal_observation"
            )
        if proposal.operation_class not in list_classes:
            raise PermissionError(
                "approved proposal refuses amiga_list without readonly_discovery "
                "or formal_observation"
            )
        assert_exact_list_contract_arguments(
            authorisation.permitted_arguments,
            label="approved contract authorisation amiga_list",
        )
        assert_exact_list_contract_arguments(
            proposal.permitted_arguments,
            label="approved contract proposal amiga_list",
        )
    if authorisation.permitted_operation == "amiga_screen_text":
        if authorisation.operation_class != "readonly_discovery":
            raise PermissionError(
                "approved contract refuses amiga_screen_text without "
                "readonly_discovery"
            )
        if proposal.operation_class != "readonly_discovery":
            raise PermissionError(
                "approved proposal refuses amiga_screen_text without "
                "readonly_discovery"
            )
        assert_exact_screen_text_contract_arguments(
            authorisation.permitted_arguments,
            label="approved contract authorisation amiga_screen_text",
        )
        assert_exact_screen_text_contract_arguments(
            proposal.permitted_arguments,
            label="approved contract proposal amiga_screen_text",
        )
    if (
        authorisation.permitted_operation == "amiga_baseline"
        and authorisation.operation_class == "readonly_discovery"
    ):
        raise PermissionError(
            "approved contract refuses amiga_baseline with readonly_discovery"
        )
    if (
        proposal.permitted_operation == "amiga_baseline"
        and proposal.operation_class == "readonly_discovery"
    ):
        raise PermissionError(
            "approved proposal refuses amiga_baseline with readonly_discovery"
        )
    if authorisation.permitted_operation == "confined_application":
        if authorisation.operation_class != "supervised_session":
            raise PermissionError(
                "approved contract refuses confined_application without "
                "supervised_session"
            )
        if proposal.operation_class != "supervised_session":
            raise PermissionError(
                "approved proposal refuses confined_application without "
                "supervised_session"
            )
        if authorisation.application_workload_digest != (
            proposal.application_workload_digest
        ):
            raise PermissionError(
                "approved contract application_workload_digest mismatch"
            )
        if not authorisation.application_workload_digest:
            raise PermissionError(
                "approved contract confined_application requires "
                "application_workload_digest"
            )
    if float(proposal.process_wall_s) != float(authorisation.process_wall_s):
        raise PermissionError("approved contract process_wall_s mismatch")
    if float(proposal.baseline_operation_s) != float(
        authorisation.baseline_operation_s
    ):
        raise PermissionError("approved contract baseline_operation_s mismatch")


__all__ = [
    "APPROVE_RESPONSE",
    "PROVENANCE_CURSOR_PRESENTED",
    "SessionApprovalProposal",
    "build_session_approval_proposal",
    "load_session_approval_proposal",
    "persist_session_approval_proposal",
    "proposal_path",
    "record_operator_approval_response",
    "validate_complete_approved_contract",
    "validate_operator_approval_attestation",
]
