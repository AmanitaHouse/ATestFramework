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
    PhysicalAdmissionSession,
    open_restricted_physical_admission_session,
    refuse_default_physical_admission,
)
from .physical_authorisation import (
    SessionAuthorisation,
    mint_fictional_host_authorisation,
    mint_simulated_physical_path_authorisation,
)
from .physical_binding import PhysicalTargetBinding
from .physical_limits import LIMIT_CATALOG, ProviderLifetimeGuard, SessionDeadline
from .physical_network import NetworkAdmissionContract
from .physical_preflight import (
    OperatorPreflightRecord,
    fictional_complete_preflight,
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
    identity_uncertainty,
)

__all__ = [
    "ADMITTED_PROVIDER_TOOLS",
    "AdmissionDecision",
    "DEFAULT_PHYSICAL_CONTACT_ALLOWED",
    "FUTURE_CANDIDATE_PROVIDER_TOOLS",
    "FailureClassification",
    "FrameworkFailureKind",
    "LIMIT_CATALOG",
    "NetworkAdmissionContract",
    "OperatorPreflightRecord",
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
    "classify_provider_failure",
    "fictional_complete_preflight",
    "identity_uncertainty",
    "inspect_before_session",
    "mint_fictional_host_authorisation",
    "mint_simulated_physical_path_authorisation",
    "open_authoritative_store",
    "open_restricted_physical_admission_session",
    "refuse_default_physical_admission",
    "refuse_fresh_dir_bypass",
    "require_registration_admissible",
    "session_evidence_paths",
]
