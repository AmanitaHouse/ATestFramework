"""Optional restricted AmiGent adapter (host-only Increment 2+).

Not imported by the core lifecycle runner. No mandatory install of AmiGent,
MCP SDKs, or AI providers. Physical contact remains prohibited by default.
"""

from .adapter import RestrictedAmiGentDiscovery, RestrictedAdapterError
from .admission import (
    ADMITTED_PROVIDER_TOOLS,
    FUTURE_CANDIDATE_PROVIDER_TOOLS,
    AdmissionDecision,
    assess_operation_admission,
)
from .binding import TargetBinding
from .compatibility import (
    RuntimeCompatibilityAssertions,
    assess_restricted_compatibility,
)
from .physical_admission import (
    DEFAULT_PHYSICAL_CONTACT_ALLOWED,
    POST_SESSION_OBSERVATION_NAMES,
    PhysicalAdmissionSession,
    finalize_physical_session_confirmation,
    open_restricted_physical_admission_session,
    refuse_default_physical_admission,
)
from .physical_authorisation import (
    REAL_PHYSICAL_EXECUTION_AVAILABLE,
    AdmittedExecutionOwnership,
    IssuedSessionApproval,
    SessionAuthorisation,
    associate_claim_with_run,
    build_operator_approval_attestation,
    claim_authorisation_durably,
    issue_real_session_approval,
    issue_simulated_session_approval,
    mark_provider_launch_consumed,
    mint_fictional_host_authorisation,
    mint_simulated_physical_path_authorisation,
    refuse_frozen_real_physical_execution,
    require_issued_approval_for_nonfictional,
    requires_issued_approval,
    seal_admitted_execution_ownership,
    verify_admitted_execution_ownership,
)
from .physical_binding import PhysicalTargetBinding
from .physical_limits import LIMIT_CATALOG, ProviderLifetimeGuard, SessionDeadline
from .physical_network import NetworkAdmissionContract
from .physical_operator_approval import (
    SessionApprovalProposal,
    build_session_approval_proposal,
    load_session_approval_proposal,
    persist_session_approval_proposal,
    record_operator_approval_response,
    validate_complete_approved_contract,
    validate_operator_approval_attestation,
)
from .physical_preflight import (
    BootstrapPreTelemetryRecord,
    OperatorPreflightRecord,
    SessionVolatileRefresh,
    VOLATILE_PREFLIGHT_FIELDS,
    build_operator_preflight_from_console_package,
    fictional_complete_preflight,
    load_bootstrap_pre_telemetry,
    load_session_volatile_refresh,
    persist_bootstrap_pre_telemetry,
    persist_session_volatile_refresh,
)
from .physical_registration import (
    PhysicalRegistrationStore,
    require_registration_admissible,
)
from .physical_session import (
    PhysicalSessionLayout,
    inspect_before_session,
    open_authoritative_store,
    refuse_fresh_dir_bypass,
    session_evidence_paths,
)
from .failures import (
    FailureClassification,
    FrameworkFailureKind,
    classify_provider_failure,
    host_baseline_processing_failure,
    identity_uncertainty,
)

__all__ = [
    "ADMITTED_PROVIDER_TOOLS",
    "AdmissionDecision",
    "AdmittedExecutionOwnership",
    "DEFAULT_PHYSICAL_CONTACT_ALLOWED",
    "FUTURE_CANDIDATE_PROVIDER_TOOLS",
    "FailureClassification",
    "FrameworkFailureKind",
    "IssuedSessionApproval",
    "LIMIT_CATALOG",
    "REAL_PHYSICAL_EXECUTION_AVAILABLE",
    "NetworkAdmissionContract",
    "OperatorPreflightRecord",
    "POST_SESSION_OBSERVATION_NAMES",
    "PhysicalAdmissionSession",
    "PhysicalRegistrationStore",
    "PhysicalSessionLayout",
    "PhysicalTargetBinding",
    "ProviderLifetimeGuard",
    "RestrictedAdapterError",
    "RestrictedAmiGentDiscovery",
    "RuntimeCompatibilityAssertions",
    "SessionAuthorisation",
    "SessionDeadline",
    "TargetBinding",
    "assess_operation_admission",
    "assess_restricted_compatibility",
    "BootstrapPreTelemetryRecord",
    "SessionApprovalProposal",
    "SessionVolatileRefresh",
    "VOLATILE_PREFLIGHT_FIELDS",
    "associate_claim_with_run",
    "build_operator_approval_attestation",
    "build_operator_preflight_from_console_package",
    "build_session_approval_proposal",
    "claim_authorisation_durably",
    "classify_provider_failure",
    "fictional_complete_preflight",
    "finalize_physical_session_confirmation",
    "host_baseline_processing_failure",
    "identity_uncertainty",
    "inspect_before_session",
    "issue_real_session_approval",
    "issue_simulated_session_approval",
    "load_bootstrap_pre_telemetry",
    "load_session_approval_proposal",
    "load_session_volatile_refresh",
    "mark_provider_launch_consumed",
    "mint_fictional_host_authorisation",
    "mint_simulated_physical_path_authorisation",
    "open_authoritative_store",
    "open_restricted_physical_admission_session",
    "persist_bootstrap_pre_telemetry",
    "persist_session_approval_proposal",
    "persist_session_volatile_refresh",
    "record_operator_approval_response",
    "refuse_default_physical_admission",
    "refuse_fresh_dir_bypass",
    "refuse_frozen_real_physical_execution",
    "require_issued_approval_for_nonfictional",
    "require_registration_admissible",
    "requires_issued_approval",
    "seal_admitted_execution_ownership",
    "session_evidence_paths",
    "validate_complete_approved_contract",
    "validate_operator_approval_attestation",
    "verify_admitted_execution_ownership",
]
