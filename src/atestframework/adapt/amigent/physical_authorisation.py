"""Narrowly scoped session authorisation with durable single-use claims.

Object-local ``consumed`` is not authoritative. A durable atomic claim under the
authoritative disposition root is required before launch. Physical mode stays
disabled for non-fictional minting.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_limits import (
    BASELINE_OPERATION_S,
    PROVIDER_PROCESS_WALL_S,
)
from atestframework.adapt.amigent.physical_preflight import OperatorPreflightRecord
from atestframework.adapt.paths import validate_target_id
from atestframework.persist import atomic_write_json

ContactMode = Literal["host_simulated_tls", "physical"]
PERMITTED_OPERATION = "amiga_baseline"


def _tls_fingerprint(material: bytes | str) -> str:
    """SHA-256 fingerprint of TLS pin/certificate material."""
    raw = material.encode("utf-8") if isinstance(material, str) else material
    return "sha256:" + hashlib.sha256(raw).hexdigest()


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
    secret: str = field(default_factory=lambda: secrets.token_hex(16))

    def __post_init__(self) -> None:
        validate_target_id(self.framework_target_id)
        if self.permitted_operation != PERMITTED_OPERATION:
            raise PermissionError(
                f"only {PERMITTED_OPERATION!r} may be authorised; "
                f"got {self.permitted_operation!r}"
            )
        if self.contact_mode == "physical" and not self.fictional:
            raise PermissionError(
                "this increment does not mint non-fictional physical authorisation"
            )
        if not self.tls_certificate_fingerprint.startswith("sha256:"):
            raise PermissionError(
                "tls_certificate_fingerprint must be sha256:<hex> of pin material"
            )
        if ":" not in self.network_endpoint:
            raise PermissionError(
                "network_endpoint must include host:base_port (exact authorised endpoint)"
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
            "fictional": self.fictional,
            "process_wall_s": self.process_wall_s,
            "baseline_operation_s": self.baseline_operation_s,
        }


def claim_authorisation_durably(
    *,
    authoritative_root: Path,
    authorisation: SessionAuthorisation,
) -> Path:
    """Atomically claim authorisation_id and session_id under the disposition root.

    Survives process restart / object reconstruction. Concurrent or reuse claims
    raise PermissionError. Existing session evidence directories are refused.
    """
    root = Path(authoritative_root).resolve()
    if root != Path(authorisation.authoritative_root).resolve():
        raise PermissionError("authorisation authoritative_root mismatch for claim")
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
    # Create session directory exclusively (refuse reuse/overwrite).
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
) -> SessionAuthorisation:
    """Mint a fictional host_simulated_tls authorisation for verification only."""
    preflight.assert_admissible()
    fp = _tls_fingerprint(tls_pin_material)
    # Binding tls_peer_identity must already be the fingerprint for host verify.
    if binding.tls_peer_identity != fp:
        raise PermissionError(
            "binding.tls_peer_identity must equal sha256 fingerprint of pin material"
        )
    reg_digest = hashlib.sha256(
        json.dumps(binding.to_dict(), sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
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
        registration_contract_digest=reg_digest,
        session_id=session_id,
        fictional=True,
    )


__all__ = [
    "PERMITTED_OPERATION",
    "SessionAuthorisation",
    "claim_authorisation_durably",
    "mint_fictional_host_authorisation",
    "_tls_fingerprint",
]
