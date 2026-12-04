"""Narrowly scoped session authorisation with durable issuance and claims.

A caller-constructed ``SessionAuthorisation`` (and its self-generated digest)
does **not** establish that the operator issued the authorisation. Non-fictional
physical admission requires a previously written durable approval record under
the authoritative root, matching the complete session contract. That issuance is
distinct from the subsequent single-use durable execution claim.

Physical mode stays disabled for real minting in this increment; verification
uses explicitly simulated issuance records under isolation.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_limits import (
    BASELINE_OPERATION_S,
    PROVIDER_PROCESS_WALL_S,
)
from atestframework.adapt.amigent.physical_network import tls_fingerprint
from atestframework.adapt.amigent.physical_preflight import OperatorPreflightRecord
from atestframework.adapt.paths import validate_target_id
from atestframework.persist import atomic_write_json

ContactMode = Literal["host_simulated_tls", "physical"]
PERMITTED_OPERATION = "amiga_baseline"
SAFE_AUTH_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SAFE_SESSION = SAFE_AUTH_ID

# Private seal for admitted execution ownership (launcher gate).
_ADMISSION_OWNERSHIP_SEAL = object()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_authorisation_id(authorisation_id: str) -> str:
    if not isinstance(authorisation_id, str) or not SAFE_AUTH_ID.match(authorisation_id):
        raise ValueError(f"invalid authorisation_id {authorisation_id!r}")
    return authorisation_id


def validate_session_id_for_claim(session_id: str) -> str:
    if not isinstance(session_id, str) or not SAFE_SESSION.match(session_id):
        raise ValueError(f"invalid session_id {session_id!r}")
    return session_id


def approval_path(authoritative_root: Path, authorisation_id: str) -> Path:
    validate_authorisation_id(authorisation_id)
    return Path(authoritative_root).resolve() / "auth_approvals" / f"{authorisation_id}.issued"


def registration_contract_digest(binding: PhysicalTargetBinding) -> str:
    blob = json.dumps(
        binding.to_dict(), sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(blob).hexdigest()


def _tls_fingerprint(material: bytes | str) -> str:
    return tls_fingerprint(material)


@dataclass(frozen=True)
class SessionAuthorisation:
    """Immutable one-shot authorisation bound to the full contract digests."""

    authorisation_id: str
    contact_mode: ContactMode
    framework_target_id: str
    amigent_roster_id: str
    machine_selector: str
    network_endpoint: str  # host:base_port (configured amigentd base)
    tls_certificate_fingerprint: str  # sha256:... of pin material
    operator_hardware_identity: str
    runtime_identity_digest: str
    runtime_package_file: str
    runtime_package_version: str
    runtime_mcp_version: str
    authoritative_root: str
    preflight_contract_digest: str
    registration_contract_digest: str
    session_id: str
    permitted_operation: str = PERMITTED_OPERATION
    process_wall_s: float = PROVIDER_PROCESS_WALL_S
    baseline_operation_s: float = BASELINE_OPERATION_S
    fictional: bool = True
    operator_supervision_confirmed: bool = False
    residual_host_egress_acknowledged: bool = False
    # Simulated exercise of the physical launch path (loopback FakeAmiga only).
    path_verification: bool = False
    secret: str = field(default_factory=lambda: secrets.token_hex(16))

    def __post_init__(self) -> None:
        validate_authorisation_id(self.authorisation_id)
        validate_session_id_for_claim(self.session_id)
        validate_target_id(self.framework_target_id)
        if self.permitted_operation != PERMITTED_OPERATION:
            raise PermissionError(
                f"only {PERMITTED_OPERATION!r} may be authorised; "
                f"got {self.permitted_operation!r}"
            )
        if self.path_verification:
            if not self.fictional:
                raise PermissionError(
                    "path_verification authorisation must be fictional "
                    "(does not enable real physical contact)"
                )
            if self.contact_mode != "physical":
                raise PermissionError(
                    "path_verification requires contact_mode='physical' "
                    "(exercises the restricted physical launch path)"
                )
            host, _ = self.network_endpoint.split(":", 1) if "://" not in self.network_endpoint else ("", 0)
            # Defer strict host parse to network helpers at launch; require loopback hint.
            if not any(
                self.network_endpoint.startswith(p)
                for p in ("127.0.0.1:", "::1:", "localhost:")
            ):
                raise PermissionError(
                    "path_verification authorisation requires loopback endpoint"
                )
        if self.contact_mode == "physical" and not self.fictional:
            # Capable of representing a future non-fictional authorisation.
            # This module still does not mint one.
            if not self.operator_supervision_confirmed:
                raise PermissionError(
                    "non-fictional physical authorisation requires "
                    "operator_supervision_confirmed=True"
                )
            if not self.residual_host_egress_acknowledged:
                raise PermissionError(
                    "non-fictional physical authorisation requires explicit "
                    "residual_host_egress_acknowledged=True (ADR-0011)"
                )
            if self.path_verification:
                raise PermissionError(
                    "non-fictional physical authorisation cannot be path_verification"
                )
        if not self.tls_certificate_fingerprint.startswith("sha256:"):
            raise PermissionError(
                "tls_certificate_fingerprint must be sha256:<hex> of pin material"
            )
        if ":" not in self.network_endpoint:
            raise PermissionError(
                "network_endpoint must include host:base_port (exact authorised endpoint)"
            )
        for name, value, maximum in (
            ("process_wall_s", self.process_wall_s, PROVIDER_PROCESS_WALL_S),
            ("baseline_operation_s", self.baseline_operation_s, BASELINE_OPERATION_S),
        ):
            if type(value) is not float and type(value) is not int:
                raise PermissionError(f"{name} must be a finite positive number")
            if not math.isfinite(float(value)) or float(value) <= 0:
                raise PermissionError(f"{name} must be finite and positive")
            # Shorter fictional/test limits OK; never silently exceed approved maxima.
            if float(value) > float(maximum):
                raise PermissionError(
                    f"{name}={value} exceeds approved maximum {maximum}; "
                    "refusing silent over-limit authorisation"
                )

    def contract_digest(self) -> str:
        payload = {
            "authorisation_id": self.authorisation_id,
            "contact_mode": self.contact_mode,
            "framework_target_id": self.framework_target_id,
            "amigent_roster_id": self.amigent_roster_id,
            "machine_selector": self.machine_selector,
            "network_endpoint": self.network_endpoint,
            "tls_certificate_fingerprint": self.tls_certificate_fingerprint,
            "operator_hardware_identity": self.operator_hardware_identity,
            "runtime_identity_digest": self.runtime_identity_digest,
            "runtime_package_file": self.runtime_package_file,
            "runtime_package_version": self.runtime_package_version,
            "runtime_mcp_version": self.runtime_mcp_version,
            "authoritative_root": str(Path(self.authoritative_root).resolve()),
            "preflight_contract_digest": self.preflight_contract_digest,
            "registration_contract_digest": self.registration_contract_digest,
            "session_id": self.session_id,
            "permitted_operation": self.permitted_operation,
            "process_wall_s": self.process_wall_s,
            "baseline_operation_s": self.baseline_operation_s,
            "fictional": self.fictional,
            "path_verification": self.path_verification,
            "operator_supervision_confirmed": self.operator_supervision_confirmed,
            "residual_host_egress_acknowledged": self.residual_host_egress_acknowledged,
            "secret": self.secret,
        }
        blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        return hashlib.sha256(blob).hexdigest()

    def assert_matches_binding(self, binding: PhysicalTargetBinding) -> None:
        checks = (
            ("framework_target_id", self.framework_target_id, binding.framework_target_id),
            ("amigent_roster_id", self.amigent_roster_id, binding.amigent_roster_id),
            ("machine_selector", self.machine_selector, binding.machine_selector),
            ("network_endpoint", self.network_endpoint, binding.network_endpoint),
            (
                "tls_certificate_fingerprint",
                self.tls_certificate_fingerprint,
                binding.tls_peer_identity,
            ),
            (
                "operator_hardware_identity",
                self.operator_hardware_identity,
                binding.operator_hardware_identity,
            ),
        )
        for name, left, right in checks:
            if left != right:
                raise PermissionError(
                    f"authorisation {name} mismatch: {left!r} != {right!r}"
                )
        digest = registration_contract_digest(binding)
        if digest != self.registration_contract_digest:
            raise PermissionError(
                "authorisation registration_contract_digest mismatch "
                "(full immutable registration binding required)"
            )

    def assert_matches_preflight(self, preflight: OperatorPreflightRecord) -> None:
        if preflight.contract_digest() != self.preflight_contract_digest:
            raise PermissionError(
                "authorisation preflight_contract_digest mismatch "
                "(full immutable preflight required, not record_id alone)"
            )
        if preflight.framework_target_id != self.framework_target_id:
            raise PermissionError("authorisation/preflight target mismatch")
        preflight.assert_admissible()

    def to_dict(self) -> dict[str, Any]:
        return {
            "authorisation_id": self.authorisation_id,
            "contact_mode": self.contact_mode,
            "framework_target_id": self.framework_target_id,
            "session_id": self.session_id,
            "network_endpoint": self.network_endpoint,
            "tls_certificate_fingerprint": self.tls_certificate_fingerprint,
            "permitted_operation": self.permitted_operation,
            "contract_digest": self.contract_digest(),
            "registration_contract_digest": self.registration_contract_digest,
            "fictional": self.fictional,
            "operator_supervision_confirmed": self.operator_supervision_confirmed,
            "residual_host_egress_acknowledged": self.residual_host_egress_acknowledged,
            "path_verification": self.path_verification,
            "process_wall_s": self.process_wall_s,
            "baseline_operation_s": self.baseline_operation_s,
        }


@dataclass(frozen=True)
class IssuedSessionApproval:
    """Durable operator (or simulated) issuance matching a session contract."""

    authorisation_id: str
    session_id: str
    contract_digest: str
    framework_target_id: str
    contact_mode: ContactMode
    fictional: bool
    path_verification: bool
    runtime_interpreter: str
    dedicated_xdg_config_home: str
    runtime_identity_digest: str
    simulated_issuance: bool
    issued_at: str
    status: str = "issued"

    def to_dict(self) -> dict[str, Any]:
        return {
            "authorisation_id": self.authorisation_id,
            "session_id": self.session_id,
            "contract_digest": self.contract_digest,
            "framework_target_id": self.framework_target_id,
            "contact_mode": self.contact_mode,
            "fictional": self.fictional,
            "path_verification": self.path_verification,
            "runtime_interpreter": self.runtime_interpreter,
            "dedicated_xdg_config_home": str(
                Path(self.dedicated_xdg_config_home).resolve()
            ),
            "runtime_identity_digest": self.runtime_identity_digest,
            "simulated_issuance": self.simulated_issuance,
            "issued_at": self.issued_at,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "IssuedSessionApproval":
        return cls(
            authorisation_id=str(data["authorisation_id"]),
            session_id=str(data["session_id"]),
            contract_digest=str(data["contract_digest"]),
            framework_target_id=str(data["framework_target_id"]),
            contact_mode=data["contact_mode"],  # type: ignore[arg-type]
            fictional=bool(data["fictional"]),
            path_verification=bool(data.get("path_verification")),
            runtime_interpreter=str(data["runtime_interpreter"]),
            dedicated_xdg_config_home=str(data["dedicated_xdg_config_home"]),
            runtime_identity_digest=str(data["runtime_identity_digest"]),
            simulated_issuance=bool(data.get("simulated_issuance", True)),
            issued_at=str(data.get("issued_at") or ""),
            status=str(data.get("status") or "issued"),
        )


@dataclass(frozen=True)
class AdmittedExecutionOwnership:
    """Sealed proof that admission claimed approval and holds exclusive execution.

    Required by the restricted physical launcher. Ordinary API construction is
    refused — only ``seal_admitted_execution_ownership`` may create instances.
    """

    authorisation_id: str
    session_id: str
    run_id: str
    contract_digest: str
    claim_path: str
    authoritative_root: str
    runtime_interpreter: str
    dedicated_xdg_config_home: str
    approval_path: str
    _seal: object = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self._seal is not _ADMISSION_OWNERSHIP_SEAL:
            raise PermissionError(
                "AdmittedExecutionOwnership requires seal_admitted_execution_ownership; "
                "forged construction refused"
            )


def requires_issued_approval(authorisation: SessionAuthorisation) -> bool:
    """Non-fictional physical execution requires a prior durable approval record."""
    return (
        authorisation.contact_mode == "physical"
        and not authorisation.fictional
        and not authorisation.path_verification
    )


def issue_simulated_session_approval(
    *,
    authoritative_root: Path,
    authorisation: SessionAuthorisation,
    runtime_interpreter: str | Path,
    dedicated_xdg_config_home: str | Path,
) -> IssuedSessionApproval:
    """Trusted local issuance of a durable approval record (simulated only).

    Does **not** mint a real physical authorisation. Writes an approval matching
    the complete session contract and binds the dedicated runtime interpreter
    and configuration. Distinct from the later single-use execution claim.
    """
    validate_authorisation_id(authorisation.authorisation_id)
    validate_session_id_for_claim(authorisation.session_id)
    root = Path(authoritative_root).resolve()
    if root != Path(authorisation.authoritative_root).resolve():
        raise PermissionError("authorisation authoritative_root mismatch for issuance")
    interpreter = str(Path(runtime_interpreter).expanduser().absolute())
    xdg = str(Path(dedicated_xdg_config_home).resolve())
    if not interpreter:
        raise PermissionError("runtime_interpreter required for session approval")
    if not xdg:
        raise PermissionError("dedicated_xdg_config_home required for session approval")
    path = approval_path(root, authorisation.authorisation_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    record = IssuedSessionApproval(
        authorisation_id=authorisation.authorisation_id,
        session_id=authorisation.session_id,
        contract_digest=authorisation.contract_digest(),
        framework_target_id=authorisation.framework_target_id,
        contact_mode=authorisation.contact_mode,
        fictional=authorisation.fictional,
        path_verification=authorisation.path_verification,
        runtime_interpreter=interpreter,
        dedicated_xdg_config_home=xdg,
        runtime_identity_digest=authorisation.runtime_identity_digest,
        simulated_issuance=True,
        issued_at=_now(),
        status="issued",
    )
    try:
        fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as e:
        raise PermissionError(
            f"authorisation {authorisation.authorisation_id!r} already issued; "
            "reuse of issued approval id refused"
        ) from e
    try:
        os.write(fd, (json.dumps(record.to_dict(), sort_keys=True) + "\n").encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    return record


def load_issued_approval(
    *,
    authoritative_root: Path,
    authorisation: SessionAuthorisation,
) -> IssuedSessionApproval:
    """Load and match a durable approval; refuse missing or mismatched records."""
    root = Path(authoritative_root).resolve()
    path = approval_path(root, authorisation.authorisation_id)
    if not path.is_file():
        raise PermissionError(
            f"no durable issued approval for authorisation "
            f"{authorisation.authorisation_id!r}; caller-constructed "
            "SessionAuthorisation alone does not admit non-fictional physical execution"
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise PermissionError(f"issued approval unreadable: {e}") from e
    if not isinstance(data, dict):
        raise PermissionError("issued approval must be a JSON object")
    record = IssuedSessionApproval.from_dict(data)
    if record.contract_digest != authorisation.contract_digest():
        raise PermissionError(
            "issued approval contract_digest mismatch "
            "(complete session contract must match)"
        )
    if record.session_id != authorisation.session_id:
        raise PermissionError("issued approval session_id mismatch")
    if record.framework_target_id != authorisation.framework_target_id:
        raise PermissionError("issued approval framework_target_id mismatch")
    if record.contact_mode != authorisation.contact_mode:
        raise PermissionError("issued approval contact_mode mismatch")
    if bool(record.fictional) != bool(authorisation.fictional):
        raise PermissionError("issued approval fictional flag mismatch")
    if bool(record.path_verification) != bool(authorisation.path_verification):
        raise PermissionError("issued approval path_verification mismatch")
    if record.runtime_identity_digest != authorisation.runtime_identity_digest:
        raise PermissionError("issued approval runtime_identity_digest mismatch")
    if record.status not in {"issued", "claimed"}:
        raise PermissionError(f"issued approval status {record.status!r} not usable")
    return record


def require_issued_approval_for_nonfictional(
    *,
    authoritative_root: Path,
    authorisation: SessionAuthorisation,
) -> IssuedSessionApproval | None:
    """Require issued approval for non-fictional physical; optional otherwise."""
    if not requires_issued_approval(authorisation):
        return None
    return load_issued_approval(
        authoritative_root=authoritative_root, authorisation=authorisation
    )


def mark_approval_claimed(
    *,
    authoritative_root: Path,
    authorisation: SessionAuthorisation,
    claim_path: Path,
) -> IssuedSessionApproval:
    """Transition issued approval → claimed (distinct durable execution claim)."""
    record = load_issued_approval(
        authoritative_root=authoritative_root, authorisation=authorisation
    )
    if record.status == "claimed":
        raise PermissionError(
            f"issued approval {authorisation.authorisation_id!r} already claimed; "
            "reuse refused"
        )
    if record.status != "issued":
        raise PermissionError(
            f"issued approval status {record.status!r} cannot be claimed"
        )
    path = approval_path(Path(authoritative_root), authorisation.authorisation_id)
    updated = IssuedSessionApproval(
        authorisation_id=record.authorisation_id,
        session_id=record.session_id,
        contract_digest=record.contract_digest,
        framework_target_id=record.framework_target_id,
        contact_mode=record.contact_mode,
        fictional=record.fictional,
        path_verification=record.path_verification,
        runtime_interpreter=record.runtime_interpreter,
        dedicated_xdg_config_home=record.dedicated_xdg_config_home,
        runtime_identity_digest=record.runtime_identity_digest,
        simulated_issuance=record.simulated_issuance,
        issued_at=record.issued_at,
        status="claimed",
    )
    payload = updated.to_dict()
    payload["execution_claim_path"] = str(Path(claim_path).resolve())
    payload["claimed_at"] = _now()
    atomic_write_json(path, payload)
    return updated


def seal_admitted_execution_ownership(
    *,
    authorisation: SessionAuthorisation,
    run_id: str,
    claim_path: Path,
    approval: IssuedSessionApproval | None,
    runtime_interpreter: str | Path,
    dedicated_xdg_config_home: str | Path,
) -> AdmittedExecutionOwnership:
    """Seal exclusive admission ownership for the restricted physical launcher."""
    interpreter = str(Path(runtime_interpreter).expanduser().absolute())
    xdg = str(Path(dedicated_xdg_config_home).resolve())
    if approval is not None:
        if Path(approval.runtime_interpreter).expanduser().absolute() != Path(
            interpreter
        ):
            raise PermissionError(
                "admission ownership runtime_interpreter must match issued approval"
            )
        if Path(approval.dedicated_xdg_config_home).resolve() != Path(xdg):
            raise PermissionError(
                "admission ownership XDG_CONFIG_HOME must match issued approval"
            )
        approval_file = str(
            approval_path(
                Path(authorisation.authoritative_root), authorisation.authorisation_id
            )
        )
    else:
        approval_file = ""
    return AdmittedExecutionOwnership(
        authorisation_id=authorisation.authorisation_id,
        session_id=authorisation.session_id,
        run_id=run_id,
        contract_digest=authorisation.contract_digest(),
        claim_path=str(Path(claim_path).resolve()),
        authoritative_root=str(Path(authorisation.authoritative_root).resolve()),
        runtime_interpreter=interpreter,
        dedicated_xdg_config_home=xdg,
        approval_path=approval_file,
        _seal=_ADMISSION_OWNERSHIP_SEAL,
    )


def claim_authorisation_durably(
    *,
    authoritative_root: Path,
    authorisation: SessionAuthorisation,
    issued_approval: IssuedSessionApproval | None = None,
) -> Path:
    """Atomically claim authorisation_id and session_id under the disposition root.

    Validates identifiers before creating claim files or session directories.
    When ``issued_approval`` is provided (required for non-fictional physical),
    marks the durable approval as claimed — distinct from issuance.
    """
    validate_authorisation_id(authorisation.authorisation_id)
    validate_session_id_for_claim(authorisation.session_id)
    root = Path(authoritative_root).resolve()
    if root != Path(authorisation.authoritative_root).resolve():
        raise PermissionError("authorisation authoritative_root mismatch for claim")
    if requires_issued_approval(authorisation):
        if issued_approval is None:
            raise PermissionError(
                "non-fictional physical claim requires a previously issued "
                "durable approval record"
            )
        if issued_approval.contract_digest != authorisation.contract_digest():
            raise PermissionError("issued approval contract_digest mismatch for claim")
    claims = root / "auth_claims"
    claims.mkdir(parents=True, exist_ok=True)
    claim_path = claims / f"{authorisation.authorisation_id}.claimed"
    session_dir = root / "sessions" / authorisation.session_id
    if session_dir.exists():
        raise PermissionError(
            f"session {authorisation.session_id!r} evidence directory already exists; "
            "silent reuse/overwrite refused"
        )
    payload = {
        "authorisation_id": authorisation.authorisation_id,
        "session_id": authorisation.session_id,
        "contract_digest": authorisation.contract_digest(),
        "status": "claimed",
        "issued_approval_required": requires_issued_approval(authorisation),
    }
    try:
        fd = os.open(str(claim_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as e:
        raise PermissionError(
            f"authorisation {authorisation.authorisation_id!r} already claimed; "
            "reuse across reconstruction/restart/concurrent admission refused"
        ) from e
    try:
        os.write(fd, (json.dumps(payload, sort_keys=True) + "\n").encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    (root / "sessions").mkdir(parents=True, exist_ok=True)
    try:
        os.mkdir(session_dir)
    except FileExistsError as e:
        raise PermissionError(
            f"session {authorisation.session_id!r} evidence directory already exists; "
            "silent reuse/overwrite refused"
        ) from e
    marker = session_dir / ".session_claimed"
    fd2 = os.open(str(marker), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.write(fd2, (json.dumps(payload, sort_keys=True) + "\n").encode())
        os.fsync(fd2)
    finally:
        os.close(fd2)
    atomic_write_json(session_dir / "authorisation.json", authorisation.to_dict())
    if issued_approval is not None or requires_issued_approval(authorisation):
        mark_approval_claimed(
            authoritative_root=root,
            authorisation=authorisation,
            claim_path=claim_path,
        )
    return claim_path


def mint_fictional_host_authorisation(
    *,
    binding: PhysicalTargetBinding,
    preflight: OperatorPreflightRecord,
    runtime_identity: dict[str, Any],
    authoritative_root: Path,
    session_id: str,
    authorisation_id: str = "fictional-auth-1",
    tls_pin_material: bytes | str,
    process_wall_s: float | None = None,
    baseline_operation_s: float | None = None,
) -> SessionAuthorisation:
    """Mint a fictional host_simulated_tls authorisation for verification only."""
    preflight.assert_admissible()
    fp = _tls_fingerprint(tls_pin_material)
    if binding.tls_peer_identity != fp:
        raise PermissionError(
            "binding.tls_peer_identity must equal sha256 fingerprint of pin material"
        )
    kwargs: dict[str, Any] = {}
    if process_wall_s is not None:
        kwargs["process_wall_s"] = float(process_wall_s)
    if baseline_operation_s is not None:
        kwargs["baseline_operation_s"] = float(baseline_operation_s)
    return SessionAuthorisation(
        authorisation_id=authorisation_id,
        contact_mode="host_simulated_tls",
        framework_target_id=binding.framework_target_id,
        amigent_roster_id=binding.amigent_roster_id,
        machine_selector=binding.machine_selector,
        network_endpoint=binding.network_endpoint,
        tls_certificate_fingerprint=fp,
        operator_hardware_identity=binding.operator_hardware_identity,
        runtime_identity_digest=str(runtime_identity["src_content_digest"]),
        runtime_package_file=str(runtime_identity["package_file"]),
        runtime_package_version=str(runtime_identity["package_version"]),
        runtime_mcp_version=str(runtime_identity["mcp_version"]),
        authoritative_root=str(Path(authoritative_root).resolve()),
        preflight_contract_digest=preflight.contract_digest(),
        registration_contract_digest=registration_contract_digest(binding),
        session_id=session_id,
        fictional=True,
        **kwargs,
    )


def mint_simulated_physical_path_authorisation(
    *,
    binding: PhysicalTargetBinding,
    preflight: OperatorPreflightRecord,
    runtime_identity: dict[str, Any],
    authoritative_root: Path,
    session_id: str,
    authorisation_id: str = "fictional-phys-path-1",
    tls_pin_material: bytes | str,
    process_wall_s: float | None = None,
    baseline_operation_s: float | None = None,
) -> SessionAuthorisation:
    """Mint a fictional path-verification authorisation for the physical launch path.

    Loopback FakeAmiga only. Does **not** enable real physical contact and is not
    a non-fictional session authorisation.
    """
    preflight.assert_admissible()
    fp = _tls_fingerprint(tls_pin_material)
    if binding.tls_peer_identity != fp:
        raise PermissionError(
            "binding.tls_peer_identity must equal sha256 fingerprint of pin material"
        )
    host, _ = binding.network_endpoint.split(":", 1)
    if host not in {"127.0.0.1", "::1", "localhost"}:
        raise PermissionError(
            "simulated physical path authorisation requires loopback binding"
        )
    kwargs: dict[str, Any] = {}
    if process_wall_s is not None:
        kwargs["process_wall_s"] = float(process_wall_s)
    if baseline_operation_s is not None:
        kwargs["baseline_operation_s"] = float(baseline_operation_s)
    return SessionAuthorisation(
        authorisation_id=authorisation_id,
        contact_mode="physical",
        framework_target_id=binding.framework_target_id,
        amigent_roster_id=binding.amigent_roster_id,
        machine_selector=binding.machine_selector,
        network_endpoint=binding.network_endpoint,
        tls_certificate_fingerprint=fp,
        operator_hardware_identity=binding.operator_hardware_identity,
        runtime_identity_digest=str(runtime_identity["src_content_digest"]),
        runtime_package_file=str(runtime_identity["package_file"]),
        runtime_package_version=str(runtime_identity["package_version"]),
        runtime_mcp_version=str(runtime_identity["mcp_version"]),
        authoritative_root=str(Path(authoritative_root).resolve()),
        preflight_contract_digest=preflight.contract_digest(),
        registration_contract_digest=registration_contract_digest(binding),
        session_id=session_id,
        fictional=True,
        path_verification=True,
        **kwargs,
    )


__all__ = [
    "PERMITTED_OPERATION",
    "AdmittedExecutionOwnership",
    "IssuedSessionApproval",
    "SessionAuthorisation",
    "approval_path",
    "claim_authorisation_durably",
    "issue_simulated_session_approval",
    "load_issued_approval",
    "mark_approval_claimed",
    "mint_fictional_host_authorisation",
    "mint_simulated_physical_path_authorisation",
    "registration_contract_digest",
    "require_issued_approval_for_nonfictional",
    "requires_issued_approval",
    "seal_admitted_execution_ownership",
    "validate_authorisation_id",
    "validate_session_id_for_claim",
    "_tls_fingerprint",
]
