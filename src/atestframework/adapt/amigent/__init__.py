"""Optional restricted AmiGent adapter (host-only Increment 2).

Not imported by the core lifecycle runner. No mandatory install of AmiGent,
MCP SDKs, or AI providers. Physical / live transport is not implemented here.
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
from .physical_binding import PhysicalTargetBinding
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
    "FUTURE_CANDIDATE_PROVIDER_TOOLS",
    "FailureClassification",
    "FrameworkFailureKind",
    "RestrictedAdapterError",
    "RestrictedAmiGentDiscovery",
    "RuntimeCompatibilityAssertions",
    "PhysicalSessionLayout",
    "PhysicalTargetBinding",
    "TargetBinding",
    "inspect_before_session",
    "open_authoritative_store",
    "refuse_fresh_dir_bypass",
    "session_evidence_paths",
    "assess_operation_admission",
    "assess_restricted_compatibility",
    "classify_provider_failure",
    "identity_uncertainty",
]
