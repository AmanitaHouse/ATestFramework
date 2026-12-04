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

    def to_dict(self) -> dict[str, Any]:
        return {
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
            "process_wall_s": self.process_wall_s,
            "baseline_operation_s": self.baseline_operation_s,
            "operator_supervision_confirmed": self.operator_supervision_confirmed,
            "residual_host_egress_acknowledged": self.residual_host_egress_acknowledged,
            "o5_daemon_tls_uncertainty_accepted": self.o5_daemon_tls_uncertainty_accepted,
            "presented_at": self.presented_at,
            "proposal_digest": self.proposal_digest,
        }

    def presentation_text(self) -> str:
        """Human-readable exact proposal for Cursor to present to the operator."""
        lines = [
            "EXACT PHYSICAL SESSION APPROVAL PROPOSAL",
            f"proposal_digest: {self.proposal_digest}",
            f"contract_digest: {self.contract_digest}",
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
            f"process_wall_s: {self.process_wall_s}",
            f"baseline_operation_s: {self.baseline_operation_s}",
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
    """Build the exact proposal Cursor must present before requesting approval."""
    if authorisation.fictional or authorisation.path_verification:
        raise PermissionError(
            "session approval proposal requires non-fictional physical authorisation"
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
        "process_wall_s": authorisation.process_wall_s,
        "baseline_operation_s": authorisation.baseline_operation_s,
        "operator_supervision_confirmed": authorisation.operator_supervision_confirmed,
        "residual_host_egress_acknowledged": (
            authorisation.residual_host_egress_acknowledged
        ),
        "o5_daemon_tls_uncertainty_accepted": (
            authorisation.o5_daemon_tls_uncertainty_accepted
        ),
        "presented_at": presented_at,
    }
    digest = _proposal_digest_payload(body)
    return SessionApprovalProposal(proposal_digest=digest, **body)  # type: ignore[arg-type]


def persist_session_approval_proposal(
    *,
    authoritative_root: Path,
    proposal: SessionApprovalProposal,
) -> Path:
    """Persist the presented proposal under the authoritative root (local)."""
    root = Path(authoritative_root).resolve()
    path = root / "auth_proposals" / f"{proposal.proposal_id}.proposal.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise PermissionError(f"proposal {proposal.proposal_id!r} already persisted")
    atomic_write_json(path, proposal.to_dict())
    return path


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
    return {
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
        "operator_supervision_confirmed": True,
        "residual_host_egress_acknowledged": True,
        "o5_daemon_tls_uncertainty_accepted": True,
        "operator_response_text": operator_response_text.strip(),
        "permitted_operation": proposal.permitted_operation,
        "process_wall_s": proposal.process_wall_s,
        "baseline_operation_s": proposal.baseline_operation_s,
        "volatile_session_refresh_digest": proposal.volatile_session_refresh_digest,
        "preflight_contract_digest": proposal.preflight_contract_digest,
    }


def validate_operator_approval_attestation(
    attestation: Mapping[str, Any],
    *,
    authorisation: SessionAuthorisation,
    runtime_interpreter: str | Path,
    dedicated_xdg_config_home: str | Path,
) -> None:
    """Refuse caller-synthesised approved=True without presentation provenance."""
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
    for name in (
        "operator_supervision_confirmed",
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


__all__ = [
    "APPROVE_RESPONSE",
    "PROVENANCE_CURSOR_PRESENTED",
    "SessionApprovalProposal",
    "build_session_approval_proposal",
    "persist_session_approval_proposal",
    "record_operator_approval_response",
    "validate_operator_approval_attestation",
]
