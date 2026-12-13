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
from types import MappingProxyType
from typing import Any, Literal, Mapping

from atestframework.adapt.amigent.list_admission import (
    ADMITTED_LIST_TOOL,
    assert_exact_list_contract_arguments,
    canonical_list_contract_arguments,
)
from atestframework.adapt.amigent.screen_text_admission import (
    ADMITTED_SCREEN_TEXT_TOOL,
    assert_exact_screen_text_contract_arguments,
    canonical_screen_text_contract_arguments,
)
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
OperationClass = Literal[
    "bootstrap_discovery",
    "readonly_discovery",
    "formal_observation",
    "confined_echo_execution",
    "supervised_session",
    "physical_intervention",
]
PERMITTED_OPERATION = "amiga_baseline"  # legacy default for baseline contracts
PERMITTED_OPERATIONS = frozenset(
    {
        "amiga_baseline",
        "amiga_list",
        "amiga_screen_text",
        "confined_echo_oracle",
    }
)
SAFE_AUTH_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SAFE_SESSION = SAFE_AUTH_ID

# Autonomous Stage 2 classes: no continuous supervision / no manual telemetry.
AUTONOMOUS_DISCOVERY_CLASSES = frozenset({
    "bootstrap_discovery",
    "readonly_discovery",
})
# Phase 3 formal observation: bounded autonomous execution of one approved,
# digest-bound test specification (no continuous supervision).
FORMAL_OBSERVATION_CLASS = "formal_observation"
CONFINED_ECHO_CLASS = "confined_echo_execution"
AUTONOMOUS_OPERATION_CLASSES = AUTONOMOUS_DISCOVERY_CLASSES | {
    FORMAL_OBSERVATION_CLASS,
    CONFINED_ECHO_CLASS,
}
# Classes whose pre-operation evidence is ReadonlyDiscoveryPreEvidence.
RETAINED_BASELINE_PRE_EVIDENCE_CLASSES = frozenset({
    "readonly_discovery",
    FORMAL_OBSERVATION_CLASS,
})
_HEX64 = re.compile(r"^[0-9a-f]{64}$")

# Informational only: this checkout does not declare that a physical session is
# operationally available. Non-fictional physical execution is gated solely by a
# durable real IssuedSessionApproval (simulated_issuance=False,
# unit_test_nominal_only=False) — not by toggling this Boolean.
REAL_PHYSICAL_EXECUTION_AVAILABLE = False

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
    # Exact tool arguments bound into the contract (excluding machine selector).
    # For amiga_baseline: empty. For amiga_list: path=RAM:, recursive=False.
    # For amiga_screen_text: frozen defaults (empty filters / zero region).
    permitted_arguments: dict[str, Any] = field(default_factory=dict)
    process_wall_s: float = PROVIDER_PROCESS_WALL_S
    baseline_operation_s: float = BASELINE_OPERATION_S
    fictional: bool = True
    operator_supervision_confirmed: bool = False
    residual_host_egress_acknowledged: bool = False
    # Non-fictional: digest of session-time volatile refresh or bootstrap
    # pre-telemetry uncertainty record + O5 uncertainty accept.
    volatile_session_refresh_digest: str = ""
    o5_daemon_tls_uncertainty_accepted: bool = False
    # ADR-0011 operation class (amended): autonomous discovery classes are unattended.
    operation_class: OperationClass = "supervised_session"
    # Simulated exercise of the physical launch path (loopback FakeAmiga only).
    path_verification: bool = False
    secret: str = field(default_factory=lambda: secrets.token_hex(16))
    # formal_observation or confined_echo_execution: sha256 of the canonical test.
    test_specification_digest: str = ""
    # Included in the contract digest when set. A caller label outside this
    # field is not authority.
    objective_id: str = ""
    # Production lifecycle definition, distinct from the functional workload.
    lifecycle_definition_digest: str = ""

    def is_bootstrap_discovery(self) -> bool:
        return self.operation_class == "bootstrap_discovery"

    def is_readonly_discovery(self) -> bool:
        return self.operation_class == "readonly_discovery"

    def is_formal_observation(self) -> bool:
        return self.operation_class == FORMAL_OBSERVATION_CLASS

    def is_autonomous_discovery(self) -> bool:
        return self.operation_class in AUTONOMOUS_DISCOVERY_CLASSES

    def is_autonomous(self) -> bool:
        """Discovery or formal observation: no continuous supervision."""
        return self.operation_class in AUTONOMOUS_OPERATION_CLASSES

    def uses_retained_baseline_pre_evidence(self) -> bool:
        return self.operation_class in RETAINED_BASELINE_PRE_EVIDENCE_CLASSES

    def __post_init__(self) -> None:
        validate_authorisation_id(self.authorisation_id)
        validate_session_id_for_claim(self.session_id)
        validate_target_id(self.framework_target_id)
        if self.permitted_operation not in PERMITTED_OPERATIONS:
            raise PermissionError(
                f"only {sorted(PERMITTED_OPERATIONS)} may be authorised; "
                f"got {self.permitted_operation!r}"
            )
        if self.operation_class not in {
            "bootstrap_discovery",
            "readonly_discovery",
            FORMAL_OBSERVATION_CLASS,
            CONFINED_ECHO_CLASS,
            "supervised_session",
            "physical_intervention",
        }:
            raise PermissionError(
                f"unsupported operation_class {self.operation_class!r}"
            )
        if type(self.test_specification_digest) is not str:  # noqa: E721
            raise PermissionError("test_specification_digest must be a string")
        if self.operation_class == FORMAL_OBSERVATION_CLASS:
            if not _HEX64.match(self.test_specification_digest):
                raise PermissionError(
                    "formal_observation requires test_specification_digest "
                    "(64 lowercase hex chars of the canonical approved test)"
                )
            if self.permitted_operation != ADMITTED_LIST_TOOL:
                raise PermissionError(
                    "formal_observation authorises only amiga_list "
                    f"(got {self.permitted_operation!r})"
                )
        elif self.operation_class == CONFINED_ECHO_CLASS:
            self._validate_confined_echo_contract()
        elif self.test_specification_digest:
            raise PermissionError(
                "test_specification_digest is bound only to formal_observation "
                f"or confined_echo_execution contracts "
                f"(operation_class={self.operation_class!r})"
            )
        elif self.lifecycle_definition_digest or (
            self.objective_id and self.operation_class == CONFINED_ECHO_CLASS
        ):
            raise PermissionError(
                "lifecycle_definition_digest is bound only to "
                "confined_echo_execution"
            )
        # Freeze / normalise permitted_arguments for the selected operation.
        if self.permitted_operation == "amiga_baseline":
            if self.permitted_arguments:
                raise PermissionError(
                    "amiga_baseline contract must not bind tool path arguments; "
                    f"got {dict(self.permitted_arguments)!r}"
                )
            if self.operation_class == "readonly_discovery":
                raise PermissionError(
                    "amiga_baseline cannot use readonly_discovery operation_class"
                )
            object.__setattr__(
                self, "permitted_arguments", MappingProxyType({})
            )
        elif self.permitted_operation == ADMITTED_LIST_TOOL:
            expected = assert_exact_list_contract_arguments(
                self.permitted_arguments,
                label="amiga_list contract",
            )
            object.__setattr__(
                self, "permitted_arguments", MappingProxyType(dict(expected))
            )
            if self.operation_class not in RETAINED_BASELINE_PRE_EVIDENCE_CLASSES:
                raise PermissionError(
                    "amiga_list physical contracts must use "
                    "readonly_discovery or formal_observation operation_class "
                    "(do not relabel as bootstrap_discovery)"
                )
        elif self.permitted_operation == ADMITTED_SCREEN_TEXT_TOOL:
            expected = assert_exact_screen_text_contract_arguments(
                self.permitted_arguments,
                label="amiga_screen_text contract",
            )
            object.__setattr__(
                self, "permitted_arguments", MappingProxyType(dict(expected))
            )
            if self.operation_class != "readonly_discovery":
                raise PermissionError(
                    "amiga_screen_text physical contracts must use "
                    "readonly_discovery operation_class "
                    "(do not relabel as bootstrap_discovery)"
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
            autonomous = self.is_autonomous()
            if autonomous:
                # Unattended bounded discovery: continuous supervision not required.
                if self.operator_supervision_confirmed is True:
                    raise PermissionError(
                        f"{self.operation_class} must not claim continuous "
                        "operator_supervision_confirmed=True"
                    )
            elif self.operator_supervision_confirmed is not True:
                raise PermissionError(
                    "non-autonomous physical authorisation requires "
                    "operator_supervision_confirmed=True (strict Boolean)"
                )
            if self.residual_host_egress_acknowledged is not True:
                raise PermissionError(
                    "non-fictional physical authorisation requires explicit "
                    "residual_host_egress_acknowledged=True (strict Boolean)"
                )
            if self.o5_daemon_tls_uncertainty_accepted is not True:
                raise PermissionError(
                    "non-fictional physical authorisation requires "
                    "o5_daemon_tls_uncertainty_accepted=True (strict Boolean)"
                )
            if not (
                isinstance(self.volatile_session_refresh_digest, str)
                and len(self.volatile_session_refresh_digest) == 64
            ):
                raise PermissionError(
                    "non-fictional physical authorisation requires "
                    "volatile_session_refresh_digest (64 hex chars)"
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

    def _validate_confined_echo_contract(self) -> None:
        from atestframework.adapt.amigent.confined_echo_contract import (
            APPLICATION_COMMAND,
            CONFINED_ECHO_OPERATION,
            FUNCTIONAL_WORKLOAD_DIGEST,
            PHYSICAL_CONFINED_ECHO_OBJECTIVE,
            canonical_permitted_arguments,
            lifecycle_definition_digest,
        )

        if self.permitted_operation != CONFINED_ECHO_OPERATION:
            raise PermissionError(
                "confined_echo_execution authorises only confined_echo_oracle "
                f"(got {self.permitted_operation!r})"
            )
        if self.objective_id != PHYSICAL_CONFINED_ECHO_OBJECTIVE:
            raise PermissionError(
                "confined_echo_execution requires objective_id "
                f"{PHYSICAL_CONFINED_ECHO_OBJECTIVE!r} inside the contract "
                f"(got {self.objective_id!r})"
            )
        if self.test_specification_digest != FUNCTIONAL_WORKLOAD_DIGEST:
            raise PermissionError(
                "confined_echo_execution functional digest mismatch"
            )
        expected_lifecycle = lifecycle_definition_digest()
        if self.lifecycle_definition_digest != expected_lifecycle:
            raise PermissionError(
                "confined_echo_execution lifecycle definition digest mismatch"
            )
        expected_args = canonical_permitted_arguments()
        if dict(self.permitted_arguments) != expected_args:
            raise PermissionError(
                "confined_echo_execution permitted_arguments mismatch"
            )
        command = self.permitted_arguments.get("command")
        if command != APPLICATION_COMMAND:
            raise PermissionError(
                f"confined Echo command {command!r} refused"
            )
        object.__setattr__(
            self, "permitted_arguments", MappingProxyType(dict(expected_args))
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
            # MappingProxyType is not JSON-native; digest uses a plain dict.
            "permitted_arguments": dict(self.permitted_arguments),
            "process_wall_s": self.process_wall_s,
            "baseline_operation_s": self.baseline_operation_s,
            "fictional": self.fictional,
            "path_verification": self.path_verification,
            "operation_class": self.operation_class,
            "operator_supervision_confirmed": self.operator_supervision_confirmed,
            "residual_host_egress_acknowledged": self.residual_host_egress_acknowledged,
            "volatile_session_refresh_digest": self.volatile_session_refresh_digest,
            "o5_daemon_tls_uncertainty_accepted": self.o5_daemon_tls_uncertainty_accepted,
            "secret": self.secret,
        }
        # Present only when bound, so historical contract digests are unchanged.
        if self.test_specification_digest:
            payload["test_specification_digest"] = self.test_specification_digest
        if self.objective_id:
            payload["objective_id"] = self.objective_id
        if self.lifecycle_definition_digest:
            payload["lifecycle_definition_digest"] = self.lifecycle_definition_digest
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
        if requires_issued_approval(self) and preflight.fictional is not False:
            raise PermissionError(
                "non-fictional physical admission refuses fictional preflight"
            )
        if preflight.contract_digest() != self.preflight_contract_digest:
            raise PermissionError(
                "authorisation preflight_contract_digest mismatch "
                "(full immutable preflight required, not record_id alone)"
            )
        if preflight.framework_target_id != self.framework_target_id:
            raise PermissionError("authorisation/preflight target mismatch")
        preflight.assert_admissible()

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "authorisation_id": self.authorisation_id,
            "contact_mode": self.contact_mode,
            "framework_target_id": self.framework_target_id,
            "session_id": self.session_id,
            "network_endpoint": self.network_endpoint,
            "tls_certificate_fingerprint": self.tls_certificate_fingerprint,
            "permitted_operation": self.permitted_operation,
            "permitted_arguments": dict(self.permitted_arguments),
            "contract_digest": self.contract_digest(),
            "registration_contract_digest": self.registration_contract_digest,
            "fictional": self.fictional,
            "operation_class": self.operation_class,
            "operator_supervision_confirmed": self.operator_supervision_confirmed,
            "residual_host_egress_acknowledged": self.residual_host_egress_acknowledged,
            "path_verification": self.path_verification,
            "process_wall_s": self.process_wall_s,
            "baseline_operation_s": self.baseline_operation_s,
        }
        if self.test_specification_digest:
            out["test_specification_digest"] = self.test_specification_digest
        if self.objective_id:
            out["objective_id"] = self.objective_id
        if self.lifecycle_definition_digest:
            out["lifecycle_definition_digest"] = self.lifecycle_definition_digest
        return out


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
    # Persisted marker for tests-only planted records — production always refuses.
    unit_test_nominal_only: bool = False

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
            "unit_test_nominal_only": self.unit_test_nominal_only,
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
            unit_test_nominal_only=bool(data.get("unit_test_nominal_only", False)),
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
    framework_target_id: str
    runtime_interpreter: str
    dedicated_xdg_config_home: str
    approval_path: str
    test_specification_digest: str = ""
    objective_id: str = ""
    lifecycle_definition_digest: str = ""
    _seal: object = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self._seal is not _ADMISSION_OWNERSHIP_SEAL:
            raise PermissionError(
                "AdmittedExecutionOwnership requires seal_admitted_execution_ownership; "
                "forged construction refused"
            )

    def is_genuine(self) -> bool:
        return self._seal is _ADMISSION_OWNERSHIP_SEAL


def requires_issued_approval(authorisation: SessionAuthorisation) -> bool:
    """Non-fictional physical execution requires a prior durable approval record."""
    return (
        authorisation.contact_mode == "physical"
        and not authorisation.fictional
        and not authorisation.path_verification
    )


def refuse_frozen_real_physical_execution(authorisation: SessionAuthorisation) -> None:
    """Deprecated compatibility shim.

    PR #15 freeze removed: non-fictional physical execution is gated by durable
    real issuance (``require_issued_approval_for_nonfictional`` /
    ``issue_real_session_approval``), not by ``REAL_PHYSICAL_EXECUTION_AVAILABLE``.
    """
    del authorisation  # retained signature for call-site compatibility


def validate_pre_operation_evidence_for_authorisation(
    *,
    authoritative_root: Path,
    authorisation: SessionAuthorisation,
) -> None:
    """Load and validate the durable pre-operation evidence for this class.

    - ``bootstrap_discovery`` → BootstrapPreTelemetryRecord (no fresh O7/O8)
    - ``readonly_discovery`` → ReadonlyDiscoveryPreEvidence (retained Observed
      baseline reference; no fresh console telemetry / no re-bootstrap)
    - supervised / intervention → SessionVolatileRefresh (manual O7/O8)
    """
    root = Path(authoritative_root).resolve()
    if authorisation.operation_class == CONFINED_ECHO_CLASS:
        # The admitted session collects its own telemetry. This class does not
        # demand a manual volatile refresh, and it does not treat a missing
        # manual record as a successful observation.
        return
    if authorisation.is_bootstrap_discovery():
        from atestframework.adapt.amigent.physical_preflight import (
            load_bootstrap_pre_telemetry,
            validate_bootstrap_pre_telemetry_for_authorisation,
        )

        boot = load_bootstrap_pre_telemetry(
            authoritative_root=root, session_id=authorisation.session_id
        )
        validate_bootstrap_pre_telemetry_for_authorisation(
            boot,
            authorisation_volatile_digest=authorisation.volatile_session_refresh_digest,
        )
        return
    if authorisation.uses_retained_baseline_pre_evidence():
        from atestframework.adapt.amigent.physical_preflight import (
            load_readonly_discovery_pre_evidence,
            validate_readonly_discovery_pre_evidence_for_authorisation,
        )

        evidence = load_readonly_discovery_pre_evidence(
            authoritative_root=root, session_id=authorisation.session_id
        )
        validate_readonly_discovery_pre_evidence_for_authorisation(
            evidence,
            authorisation_volatile_digest=authorisation.volatile_session_refresh_digest,
            authoritative_root=root,
            authorisation=authorisation,
        )
        return
    from atestframework.adapt.amigent.physical_preflight import (
        load_session_volatile_refresh,
        validate_session_volatile_refresh_for_authorisation,
    )

    refresh = load_session_volatile_refresh(
        authoritative_root=root, session_id=authorisation.session_id
    )
    validate_session_volatile_refresh_for_authorisation(
        refresh,
        authorisation_volatile_digest=authorisation.volatile_session_refresh_digest,
        o5_daemon_tls_uncertainty_accepted=(
            authorisation.o5_daemon_tls_uncertainty_accepted
        ),
    )


def issue_simulated_session_approval(
    *,
    authoritative_root: Path,
    authorisation: SessionAuthorisation,
    runtime_interpreter: str | Path,
    dedicated_xdg_config_home: str | Path,
    operator_approval_attestation: Mapping[str, Any] | None = None,
) -> IssuedSessionApproval:
    """Trusted local issuance of a durable approval record (simulated only).

    Refuses non-fictional physical authorisations. Does **not** mint a real
    physical authorisation. Distinct from the later single-use execution claim.

    Path-verification FakeAmiga acceptance may supply an explicitly simulated
    operator attestation; when present, the persisted proposal and
    SessionVolatileRefresh are validated like real issuance.
    """
    validate_authorisation_id(authorisation.authorisation_id)
    validate_session_id_for_claim(authorisation.session_id)
    if requires_issued_approval(authorisation):
        raise PermissionError(
            "simulated issuance refuses non-fictional physical authorisations; "
            "real physical admission requires a separately authorised real "
            "issuance procedure (not available in this increment)"
        )
    root = Path(authoritative_root).resolve()
    if root != Path(authorisation.authoritative_root).resolve():
        raise PermissionError("authorisation authoritative_root mismatch for issuance")
    interpreter = str(Path(runtime_interpreter).expanduser().absolute())
    xdg = str(Path(dedicated_xdg_config_home).resolve())
    if not interpreter:
        raise PermissionError("runtime_interpreter required for session approval")
    if not xdg:
        raise PermissionError("dedicated_xdg_config_home required for session approval")

    proposal = None
    if operator_approval_attestation is not None:
        if not authorisation.path_verification:
            raise PermissionError(
                "simulated issuance with operator attestation requires "
                "path_verification (FakeAmiga acceptance only)"
            )
        if not authorisation.volatile_session_refresh_digest:
            raise PermissionError(
                "simulated path_verification attestation requires "
                "volatile_session_refresh_digest on the authorisation"
            )
        from atestframework.adapt.amigent.physical_operator_approval import (
            validate_complete_approved_contract,
            validate_operator_approval_attestation,
        )

        validate_pre_operation_evidence_for_authorisation(
            authoritative_root=root,
            authorisation=authorisation,
        )
        proposal = validate_operator_approval_attestation(
            operator_approval_attestation,
            authorisation=authorisation,
            runtime_interpreter=interpreter,
            dedicated_xdg_config_home=xdg,
            authoritative_root=root,
        )
        if proposal is None:
            raise PermissionError(
                "simulated attestation validation requires persisted proposal"
            )
        validate_complete_approved_contract(
            authorisation=authorisation,
            proposal=proposal,
            runtime_interpreter=interpreter,
            dedicated_xdg_config_home=xdg,
        )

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
        payload = record.to_dict()
        payload["issuance_kind"] = "simulated"
        if operator_approval_attestation is not None and proposal is not None:
            payload["proposal_digest"] = proposal.proposal_digest
            payload["proposal_id"] = proposal.proposal_id
            payload["operator_approval_attestation"] = dict(
                operator_approval_attestation
            )
            payload["simulated_operator_approval"] = True
        if authorisation.test_specification_digest:
            payload["test_specification_digest"] = (
                authorisation.test_specification_digest
            )
        os.write(fd, (json.dumps(payload, sort_keys=True) + "\n").encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    return record


def load_issued_approval_payload(
    *,
    authoritative_root: Path,
    authorisation: SessionAuthorisation,
) -> dict[str, Any]:
    """Load the full durable approval JSON (including attestation provenance)."""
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
    return data


def load_issued_approval(
    *,
    authoritative_root: Path,
    authorisation: SessionAuthorisation,
) -> IssuedSessionApproval:
    """Load and match a durable approval; refuse missing or mismatched records."""
    data = load_issued_approval_payload(
        authoritative_root=authoritative_root, authorisation=authorisation
    )
    record = IssuedSessionApproval.from_dict(data)
    if record.contract_digest != authorisation.contract_digest():
        raise PermissionError(
            "issued approval contract_digest mismatch "
            "(complete session contract must match)"
        )
    if data.get("test_specification_digest", "") != (
        authorisation.test_specification_digest
    ):
        raise PermissionError("issued approval test_specification_digest mismatch")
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


def revalidate_issued_approval_associations(
    *,
    authoritative_root: Path,
    authorisation: SessionAuthorisation,
    runtime_interpreter: str | Path | None = None,
    dedicated_xdg_config_home: str | Path | None = None,
    require_attestation: bool = True,
) -> IssuedSessionApproval:
    """Revalidate approval provenance, proposal and pre-operation evidence.

    Used at admission and lower-level physical launch. A non-empty digest alone
    is not sufficient — the class-appropriate durable pre-operation evidence and
    proposal must still match.
    """
    root = Path(authoritative_root).resolve()
    payload = load_issued_approval_payload(
        authoritative_root=root, authorisation=authorisation
    )
    record = load_issued_approval(
        authoritative_root=root, authorisation=authorisation
    )

    if authorisation.volatile_session_refresh_digest:
        validate_pre_operation_evidence_for_authorisation(
            authoritative_root=root,
            authorisation=authorisation,
        )

    attestation = payload.get("operator_approval_attestation")
    if require_attestation or attestation is not None:
        if not isinstance(attestation, dict):
            raise PermissionError(
                "issued approval missing operator_approval_attestation for revalidation"
            )
        interpreter = runtime_interpreter or record.runtime_interpreter
        xdg = dedicated_xdg_config_home or record.dedicated_xdg_config_home
        from atestframework.adapt.amigent.physical_operator_approval import (
            validate_complete_approved_contract,
            validate_operator_approval_attestation,
        )

        proposal = validate_operator_approval_attestation(
            attestation,
            authorisation=authorisation,
            runtime_interpreter=interpreter,
            dedicated_xdg_config_home=xdg,
            authoritative_root=root,
        )
        if proposal is None:
            raise PermissionError(
                "issued approval revalidation requires persisted proposal"
            )
        validate_complete_approved_contract(
            authorisation=authorisation,
            proposal=proposal,
            runtime_interpreter=interpreter,
            dedicated_xdg_config_home=xdg,
        )
        if payload.get("proposal_digest") != proposal.proposal_digest:
            raise PermissionError(
                "issued approval proposal_digest mismatch vs persisted proposal"
            )
    if runtime_interpreter is not None:
        if Path(record.runtime_interpreter).expanduser().absolute() != Path(
            runtime_interpreter
        ).expanduser().absolute():
            raise PermissionError(
                "issued approval runtime_interpreter mismatch at revalidation"
            )
    if dedicated_xdg_config_home is not None:
        if Path(record.dedicated_xdg_config_home).resolve() != Path(
            dedicated_xdg_config_home
        ).resolve():
            raise PermissionError(
                "issued approval dedicated_xdg_config_home mismatch at revalidation"
            )
    return record


def require_issued_approval_for_nonfictional(
    *,
    authoritative_root: Path,
    authorisation: SessionAuthorisation,
    runtime_interpreter: str | Path | None = None,
    dedicated_xdg_config_home: str | Path | None = None,
) -> IssuedSessionApproval | None:
    """Require issued approval for non-fictional physical; optional otherwise.

    Independently refuses ``simulated_issuance=True`` records for real physical
    admission, regardless of other matching fields. Revalidates approval
    provenance and associated proposal / volatile refresh records.
    """
    if not requires_issued_approval(authorisation):
        return None
    # Refuse simulated / nominal markers before deeper association revalidation
    # so those dedicated refusals remain observable.
    record = load_issued_approval(
        authoritative_root=authoritative_root, authorisation=authorisation
    )
    if record.simulated_issuance:
        raise PermissionError(
            "real physical admission refuses simulated issuance records; "
            "a separately authorised real issuance procedure is required"
        )
    if record.unit_test_nominal_only:
        raise PermissionError(
            "production admission refuses unit-test nominal approval records; "
            "nominal test helpers cannot admit real physical execution"
        )
    return revalidate_issued_approval_associations(
        authoritative_root=authoritative_root,
        authorisation=authorisation,
        runtime_interpreter=runtime_interpreter,
        dedicated_xdg_config_home=dedicated_xdg_config_home,
        require_attestation=True,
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
    # Preserve attestation / proposal provenance across claim transition.
    try:
        prior = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        prior = {}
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
        unit_test_nominal_only=record.unit_test_nominal_only,
    )
    payload = updated.to_dict()
    for key in (
        "issuance_kind",
        "operator_approval_attestation",
        "proposal_digest",
        "proposal_id",
        "volatile_session_refresh_digest",
        "simulated_operator_approval",
        "test_specification_digest",
    ):
        if key in prior:
            payload[key] = prior[key]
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
        framework_target_id=authorisation.framework_target_id,
        runtime_interpreter=interpreter,
        dedicated_xdg_config_home=xdg,
        approval_path=approval_file,
        test_specification_digest=authorisation.test_specification_digest,
        objective_id=authorisation.objective_id,
        lifecycle_definition_digest=authorisation.lifecycle_definition_digest,
        _seal=_ADMISSION_OWNERSHIP_SEAL,
    )


def verify_admitted_execution_ownership(
    *,
    authorisation: SessionAuthorisation,
    admission_ownership: Any,
    identity: Mapping[str, Any] | None = None,
    expected_xdg_config_home: str | Path | None = None,
) -> AdmittedExecutionOwnership:
    """Validate genuine sealed ownership, durable claim contents and exclusion.

    Application-level enforcement: refuses forged duck-typed objects, unrelated
    claim files, nonexistent/completed runs and mismatched exclusion holders.
    """
    if admission_ownership is None:
        raise PermissionError(
            "restricted physical launch refused: admitted execution ownership "
            "required (direct launcher invocation without admission claim / "
            "exclusive ownership is not permitted)"
        )
    if not isinstance(admission_ownership, AdmittedExecutionOwnership):
        raise PermissionError(
            "restricted physical launch refused: genuine AdmittedExecutionOwnership "
            "required (forged or duck-typed ownership refused)"
        )
    if not admission_ownership.is_genuine():
        raise PermissionError(
            "restricted physical launch refused: forged AdmittedExecutionOwnership seal"
        )
    ownership = admission_ownership
    if ownership.authorisation_id != authorisation.authorisation_id:
        raise PermissionError(
            "restricted physical launch refused: ownership authorisation_id mismatch"
        )
    if ownership.session_id != authorisation.session_id:
        raise PermissionError(
            "restricted physical launch refused: ownership session_id mismatch"
        )
    if ownership.framework_target_id != authorisation.framework_target_id:
        raise PermissionError(
            "restricted physical launch refused: ownership framework_target_id mismatch"
        )
    if ownership.contract_digest != authorisation.contract_digest():
        raise PermissionError(
            "restricted physical launch refused: ownership contract_digest mismatch"
        )
    if ownership.test_specification_digest != authorisation.test_specification_digest:
        raise PermissionError(
            "restricted physical launch refused: ownership "
            "test_specification_digest mismatch"
        )
    if ownership.objective_id != authorisation.objective_id:
        raise PermissionError(
            "restricted physical launch refused: ownership objective_id mismatch"
        )
    if ownership.lifecycle_definition_digest != (
        authorisation.lifecycle_definition_digest
    ):
        raise PermissionError(
            "restricted physical launch refused: ownership "
            "lifecycle_definition_digest mismatch"
        )
    if Path(ownership.authoritative_root).resolve() != Path(
        authorisation.authoritative_root
    ).resolve():
        raise PermissionError(
            "restricted physical launch refused: ownership authoritative_root mismatch"
        )

    claim_path = Path(ownership.claim_path)
    if not claim_path.is_file():
        raise PermissionError(
            "restricted physical launch refused: durable execution claim missing"
        )
    try:
        claim = json.loads(claim_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise PermissionError(
            f"restricted physical launch refused: claim unreadable: {e}"
        ) from e
    if not isinstance(claim, dict):
        raise PermissionError(
            "restricted physical launch refused: claim must be a JSON object"
        )
    for key, expected in (
        ("authorisation_id", authorisation.authorisation_id),
        ("session_id", authorisation.session_id),
        ("contract_digest", authorisation.contract_digest()),
        ("status", "claimed"),
        ("framework_target_id", authorisation.framework_target_id),
        ("run_id", ownership.run_id),
    ):
        if claim.get(key) != expected:
            raise PermissionError(
                f"restricted physical launch refused: claim {key} mismatch "
                f"(got {claim.get(key)!r}, expected {expected!r}); "
                "a claim file alone does not establish exclusive ownership"
            )
    if claim.get("test_specification_digest", "") != (
        authorisation.test_specification_digest
    ):
        raise PermissionError(
            "restricted physical launch refused: claim test_specification_digest "
            "mismatch"
        )
    if claim.get("objective_id", "") != authorisation.objective_id:
        raise PermissionError(
            "restricted physical launch refused: claim objective_id mismatch"
        )
    if claim.get("lifecycle_definition_digest", "") != (
        authorisation.lifecycle_definition_digest
    ):
        raise PermissionError(
            "restricted physical launch refused: claim lifecycle_definition_digest "
            "mismatch"
        )

    root = Path(ownership.authoritative_root).resolve()
    from atestframework.disposition.store import DispositionStore

    store = DispositionStore(root)
    marker = store._read_marker(authorisation.framework_target_id)
    if marker is None:
        raise PermissionError(
            "restricted physical launch refused: no exclusive exclusion for target; "
            "a claim file alone does not establish exclusive ownership"
        )
    if marker.get("run_id") != ownership.run_id:
        raise PermissionError(
            "restricted physical launch refused: exclusion belongs to another run "
            f"{marker.get('run_id')!r}"
        )
    if marker.get("target_id") != authorisation.framework_target_id:
        raise PermissionError(
            "restricted physical launch refused: exclusion target_id mismatch"
        )
    if marker.get("status") != "in_progress":
        raise PermissionError(
            f"restricted physical launch refused: exclusion status "
            f"{marker.get('status')!r} is not in_progress"
        )
    holder = store.marker_holder_state(authorisation.framework_target_id)
    if holder != "active":
        raise PermissionError(
            f"restricted physical launch refused: exclusion holder is {holder!r}, "
            "not active"
        )

    run_marker_path = store.runs / ownership.run_id / "marker.json"
    if not run_marker_path.is_file():
        raise PermissionError(
            "restricted physical launch refused: run marker missing "
            "(nonexistent run cannot own execution)"
        )
    try:
        run_marker = json.loads(run_marker_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise PermissionError(
            f"restricted physical launch refused: run marker unreadable: {e}"
        ) from e
    run_status = run_marker.get("status")
    if run_status != "in_progress":
        raise PermissionError(
            f"restricted physical launch refused: run status {run_status!r} "
            "must be in_progress (completed/stale ownership refused)"
        )
    if run_marker.get("target_id") != authorisation.framework_target_id:
        raise PermissionError(
            "restricted physical launch refused: run marker target_id mismatch"
        )
    if run_marker.get("run_id") != ownership.run_id:
        raise PermissionError(
            "restricted physical launch refused: run marker run_id mismatch"
        )
    # provider_launch_consumed is enforced by mark_provider_launch_consumed at
    # open time so validate can re-run after the first launch is marked.

    if identity is not None:
        exe = identity.get("executable") or identity.get("candidate_python")
        if not ownership.runtime_interpreter or not exe:
            raise PermissionError(
                "restricted physical launch refused: bound runtime interpreter missing"
            )
        if Path(ownership.runtime_interpreter).expanduser().absolute() != Path(
            str(exe)
        ).expanduser().absolute():
            raise PermissionError(
                "restricted physical launch refused: interpreter does not match "
                "approved session runtime"
            )
    if expected_xdg_config_home is not None:
        if Path(ownership.dedicated_xdg_config_home).resolve() != Path(
            expected_xdg_config_home
        ).resolve():
            raise PermissionError(
                "restricted physical launch refused: XDG_CONFIG_HOME does not match "
                "approved session configuration"
            )
    return ownership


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
        if issued_approval.simulated_issuance:
            raise PermissionError(
                "non-fictional physical claim refuses simulated issuance records"
            )
        if issued_approval.unit_test_nominal_only:
            raise PermissionError(
                "non-fictional physical claim refuses unit-test nominal approval records"
            )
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
        "framework_target_id": authorisation.framework_target_id,
        "status": "claimed",
        "issued_approval_required": requires_issued_approval(authorisation),
        "run_id": None,
    }
    if authorisation.test_specification_digest:
        payload["test_specification_digest"] = authorisation.test_specification_digest
    if authorisation.objective_id:
        payload["objective_id"] = authorisation.objective_id
    if authorisation.lifecycle_definition_digest:
        payload["lifecycle_definition_digest"] = (
            authorisation.lifecycle_definition_digest
        )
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


def associate_claim_with_run(
    *,
    claim_path: Path,
    authorisation: SessionAuthorisation,
    run_id: str,
) -> dict[str, Any]:
    """Bind the durable claim to the exclusive run after begin_execution."""
    if not isinstance(run_id, str) or not run_id.strip():
        raise PermissionError("run_id required to associate durable claim")
    path = Path(claim_path)
    if not path.is_file():
        raise PermissionError("durable execution claim missing for run association")
    try:
        claim = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise PermissionError(f"durable claim unreadable: {e}") from e
    if not isinstance(claim, dict):
        raise PermissionError("durable claim must be a JSON object")
    if claim.get("authorisation_id") != authorisation.authorisation_id:
        raise PermissionError("claim authorisation_id mismatch for run association")
    if claim.get("session_id") != authorisation.session_id:
        raise PermissionError("claim session_id mismatch for run association")
    if claim.get("contract_digest") != authorisation.contract_digest():
        raise PermissionError("claim contract_digest mismatch for run association")
    if claim.get("framework_target_id") != authorisation.framework_target_id:
        raise PermissionError("claim framework_target_id mismatch for run association")
    if claim.get("status") != "claimed":
        raise PermissionError(f"claim status {claim.get('status')!r} cannot bind run")
    if claim.get("run_id") not in (None, "", run_id):
        raise PermissionError(
            f"claim already associated with run {claim.get('run_id')!r}; "
            "ordinary repeated launch association refused"
        )
    if claim.get("provider_launch_consumed"):
        raise PermissionError(
            "claim provider launch already consumed; repeated provider launch refused"
        )
    claim["run_id"] = run_id
    claim["framework_target_id"] = authorisation.framework_target_id
    atomic_write_json(path, claim)
    session_marker = (
        Path(authorisation.authoritative_root)
        / "sessions"
        / authorisation.session_id
        / ".session_claimed"
    )
    if session_marker.is_file():
        atomic_write_json(session_marker, claim)
    return claim


def provider_launch_consume_path(claim_path: Path) -> Path:
    """Exclusive consume marker beside the durable claim (atomic O_EXCL gate)."""
    path = Path(claim_path)
    return path.with_name(path.name + ".launch_consumed")


def mark_provider_launch_consumed(
    *,
    claim_path: Path,
    authorisation: SessionAuthorisation,
    run_id: str,
    approval: IssuedSessionApproval | None = None,
) -> dict[str, Any]:
    """Atomically consume single-use provider launch ownership (R64).

    Uses ``O_CREAT|O_EXCL`` on a dedicated consume marker so concurrent readers
    cannot both pass a check-then-write race. Consumption is bound to the
    canonical approval/claim/target/session/run. Failed launches do not unwind
    consumption (no automatic reuse).
    """
    path = Path(claim_path)
    if not path.is_file():
        raise PermissionError("durable execution claim missing for provider launch")
    try:
        claim = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise PermissionError(f"durable claim unreadable: {e}") from e
    if not isinstance(claim, dict):
        raise PermissionError("durable claim must be a JSON object")
    if claim.get("authorisation_id") != authorisation.authorisation_id:
        raise PermissionError("claim authorisation_id mismatch for provider launch")
    if claim.get("session_id") != authorisation.session_id:
        raise PermissionError("claim session_id mismatch for provider launch")
    if claim.get("contract_digest") != authorisation.contract_digest():
        raise PermissionError("claim contract_digest mismatch for provider launch")
    if claim.get("framework_target_id") != authorisation.framework_target_id:
        raise PermissionError("claim framework_target_id mismatch for provider launch")
    if claim.get("run_id") != run_id:
        raise PermissionError(
            f"claim run_id {claim.get('run_id')!r} != ownership run {run_id!r}"
        )
    if claim.get("status") != "claimed":
        raise PermissionError(
            f"claim status {claim.get('status')!r} cannot consume provider launch"
        )
    if approval is not None or requires_issued_approval(authorisation):
        # Lower-level launch revalidates canonical approval associations.
        root = Path(authorisation.authoritative_root)
        payload = load_issued_approval_payload(
            authoritative_root=root, authorisation=authorisation
        )
        has_attestation = isinstance(
            payload.get("operator_approval_attestation"), dict
        )
        revalidated = revalidate_issued_approval_associations(
            authoritative_root=root,
            authorisation=authorisation,
            runtime_interpreter=(
                approval.runtime_interpreter if approval is not None else None
            ),
            dedicated_xdg_config_home=(
                approval.dedicated_xdg_config_home if approval is not None else None
            ),
            require_attestation=requires_issued_approval(authorisation)
            or has_attestation,
        )
        if approval is not None:
            if approval.contract_digest != revalidated.contract_digest:
                raise PermissionError(
                    "provider launch consume refused: approval contract_digest mismatch"
                )
            if approval.authorisation_id != authorisation.authorisation_id:
                raise PermissionError(
                    "provider launch consume refused: approval authorisation_id mismatch"
                )
            if approval.session_id != authorisation.session_id:
                raise PermissionError(
                    "provider launch consume refused: approval session_id mismatch"
                )
            if approval.framework_target_id != authorisation.framework_target_id:
                raise PermissionError(
                    "provider launch consume refused: approval framework_target_id mismatch"
                )
            if Path(approval.runtime_interpreter).expanduser().absolute() != Path(
                revalidated.runtime_interpreter
            ).expanduser().absolute():
                raise PermissionError(
                    "provider launch consume refused: approved interpreter mismatch"
                )
            if Path(approval.dedicated_xdg_config_home).resolve() != Path(
                revalidated.dedicated_xdg_config_home
            ).resolve():
                raise PermissionError(
                    "provider launch consume refused: approved XDG config mismatch"
                )
    consume_path = provider_launch_consume_path(path)
    payload = {
        "authorisation_id": authorisation.authorisation_id,
        "session_id": authorisation.session_id,
        "contract_digest": authorisation.contract_digest(),
        "framework_target_id": authorisation.framework_target_id,
        "run_id": run_id,
        "claim_path": str(path.resolve()),
        "provider_launch_consumed": True,
        "provider_launched_at": _now(),
        "approval_path": (
            str(
                approval_path(
                    Path(authorisation.authoritative_root),
                    authorisation.authorisation_id,
                )
            )
            if requires_issued_approval(authorisation) or approval is not None
            else ""
        ),
    }
    try:
        fd = os.open(str(consume_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as e:
        raise PermissionError(
            "provider launch already consumed; concurrent or repeated launch refused "
            "(atomic exclusive consume marker)"
        ) from e
    try:
        os.write(fd, (json.dumps(payload, sort_keys=True) + "\n").encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    # Mirror into claim for readability; exclusive gate is the consume marker.
    claim["provider_launch_consumed"] = True
    claim["provider_launched_at"] = payload["provider_launched_at"]
    claim["provider_launch_consume_path"] = str(consume_path.resolve())
    atomic_write_json(path, claim)
    session_marker = (
        Path(authorisation.authoritative_root)
        / "sessions"
        / authorisation.session_id
        / ".session_claimed"
    )
    if session_marker.is_file():
        atomic_write_json(session_marker, claim)
    return payload


def issue_real_session_approval(
    *,
    authoritative_root: Path,
    authorisation: SessionAuthorisation,
    runtime_interpreter: str | Path,
    dedicated_xdg_config_home: str | Path,
    operator_approval_attestation: Mapping[str, Any],
) -> IssuedSessionApproval:
    """Durable real issuance for non-fictional physical authorisation.

    Requires a prior operator approval attestation bound to the exact session
    contract. Distinct from simulated issuance and from the later execution claim.
    Calling this during development does not by itself execute a physical session.
    """
    if not requires_issued_approval(authorisation):
        raise PermissionError(
            "real issuance requires non-fictional physical authorisation shape"
        )
    if authorisation.fictional or authorisation.path_verification:
        raise PermissionError(
            "real issuance refuses fictional or path_verification authorisations"
        )
    if authorisation.is_autonomous():
        if authorisation.operator_supervision_confirmed is True:
            raise PermissionError(
                f"{authorisation.operation_class} issuance refuses continuous "
                "supervision claim"
            )
    elif authorisation.operator_supervision_confirmed is not True:
        raise PermissionError(
            "real issuance requires operator_supervision_confirmed=True (strict)"
        )
    if authorisation.residual_host_egress_acknowledged is not True:
        raise PermissionError(
            "real issuance requires residual_host_egress_acknowledged=True (strict)"
        )
    if authorisation.o5_daemon_tls_uncertainty_accepted is not True:
        raise PermissionError(
            "real issuance requires o5_daemon_tls_uncertainty_accepted=True (strict)"
        )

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

    from atestframework.adapt.amigent.physical_operator_approval import (
        validate_complete_approved_contract,
        validate_operator_approval_attestation,
    )

    # Attestation provenance first (refuse caller approved=True before other gates).
    proposal = validate_operator_approval_attestation(
        operator_approval_attestation,
        authorisation=authorisation,
        runtime_interpreter=interpreter,
        dedicated_xdg_config_home=xdg,
        authoritative_root=root,
    )
    if proposal is None:
        raise PermissionError(
            "real issuance requires the actual persisted session proposal"
        )
    validate_complete_approved_contract(
        authorisation=authorisation,
        proposal=proposal,
        runtime_interpreter=interpreter,
        dedicated_xdg_config_home=xdg,
    )

    validate_pre_operation_evidence_for_authorisation(
        authoritative_root=root,
        authorisation=authorisation,
    )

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
        simulated_issuance=False,
        issued_at=_now(),
        status="issued",
        unit_test_nominal_only=False,
    )
    try:
        fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as e:
        raise PermissionError(
            f"authorisation {authorisation.authorisation_id!r} already issued; "
            "reuse of issued approval id refused"
        ) from e
    try:
        payload = record.to_dict()
        payload["issuance_kind"] = "real_operator"
        payload["proposal_digest"] = proposal.proposal_digest
        payload["proposal_id"] = proposal.proposal_id
        # Full attestation retained for provenance through claim transitions.
        payload["operator_approval_attestation"] = dict(operator_approval_attestation)
        payload["volatile_session_refresh_digest"] = (
            authorisation.volatile_session_refresh_digest
        )
        if authorisation.test_specification_digest:
            payload["test_specification_digest"] = (
                authorisation.test_specification_digest
            )
        os.write(fd, (json.dumps(payload, sort_keys=True) + "\n").encode())
        os.fsync(fd)
    finally:
        os.close(fd)
    return record


def build_operator_approval_attestation(
    *,
    authorisation: SessionAuthorisation,
    approved: bool,
    approved_at: str | None = None,
) -> dict[str, Any]:
    """Deprecated helper — does **not** constitute independently obtained approval.

    Real issuance requires ``record_operator_approval_response`` after Cursor
    presents ``build_session_approval_proposal``.
    """
    raise PermissionError(
        "build_operator_approval_attestation cannot create independently obtained "
        "operator approval; present build_session_approval_proposal via Cursor and "
        "record_operator_approval_response with the operator's explicit reply"
    )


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
    permitted_operation: str = PERMITTED_OPERATION,
    permitted_arguments: dict[str, Any] | None = None,
    operation_class: OperationClass = "supervised_session",
) -> SessionAuthorisation:
    """Mint a fictional host_simulated_tls authorisation for verification only."""
    preflight.assert_admissible()
    fp = _tls_fingerprint(tls_pin_material)
    if binding.tls_peer_identity != fp:
        raise PermissionError(
            "binding.tls_peer_identity must equal sha256 fingerprint of pin material"
        )
    kwargs: dict[str, Any] = {
        "permitted_operation": permitted_operation,
        "permitted_arguments": dict(permitted_arguments or {}),
        "operation_class": operation_class,
    }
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
    permitted_operation: str = PERMITTED_OPERATION,
    permitted_arguments: dict[str, Any] | None = None,
    operation_class: OperationClass = "supervised_session",
    test_specification_digest: str = "",
    volatile_session_refresh_digest: str = "",
) -> SessionAuthorisation:
    """Mint a fictional path-verification authorisation for the physical launch path.

    Loopback FakeAmiga only. Does **not** enable real physical contact and is not
    a non-fictional session authorisation. ``formal_observation`` rehearsals bind
    ``test_specification_digest`` and the retained pre-evidence digest.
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
    kwargs: dict[str, Any] = {
        "permitted_operation": permitted_operation,
        "permitted_arguments": dict(permitted_arguments or {}),
        "operation_class": operation_class,
    }
    if test_specification_digest:
        kwargs["test_specification_digest"] = test_specification_digest
    if volatile_session_refresh_digest:
        kwargs["volatile_session_refresh_digest"] = volatile_session_refresh_digest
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
    "AUTONOMOUS_DISCOVERY_CLASSES",
    "AUTONOMOUS_OPERATION_CLASSES",
    "FORMAL_OBSERVATION_CLASS",
    "RETAINED_BASELINE_PRE_EVIDENCE_CLASSES",
    "PERMITTED_OPERATION",
    "PERMITTED_OPERATIONS",
    "AdmittedExecutionOwnership",
    "IssuedSessionApproval",
    "SessionAuthorisation",
    "approval_path",
    "build_operator_approval_attestation",
    "claim_authorisation_durably",
    "REAL_PHYSICAL_EXECUTION_AVAILABLE",
    "associate_claim_with_run",
    "issue_real_session_approval",
    "issue_simulated_session_approval",
    "load_issued_approval",
    "load_issued_approval_payload",
    "mark_approval_claimed",
    "mark_provider_launch_consumed",
    "mint_fictional_host_authorisation",
    "mint_simulated_physical_path_authorisation",
    "provider_launch_consume_path",
    "refuse_frozen_real_physical_execution",
    "registration_contract_digest",
    "require_issued_approval_for_nonfictional",
    "requires_issued_approval",
    "revalidate_issued_approval_associations",
    "seal_admitted_execution_ownership",
    "validate_authorisation_id",
    "validate_pre_operation_evidence_for_authorisation",
    "validate_session_id_for_claim",
    "verify_admitted_execution_ownership",
    "_tls_fingerprint",
]
