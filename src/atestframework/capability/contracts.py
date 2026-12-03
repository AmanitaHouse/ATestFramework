"""Minimum provider-independent contracts for restricted baseline discovery."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .classification import CapabilityClaim, CapabilityKind


@dataclass(frozen=True)
class CompatibilityPrerequisite:
    """Something required for safe restricted discovery that metadata did not prove."""

    identifier: str
    description: str
    established: bool
    how_to_establish: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "identifier": self.identifier,
            "description": self.description,
            "established": self.established,
            "how_to_establish": self.how_to_establish,
        }


@dataclass
class CompatibilityAssessment:
    """Result of assessing a provider runtime for restricted discovery.

    Separates actual MCP metadata, simulated compatibility assertions, and
    independently established runtime-configuration prerequisites.
    """

    compatible: bool
    claims: list[CapabilityClaim] = field(default_factory=list)
    prerequisites: list[CompatibilityPrerequisite] = field(default_factory=list)
    refusal_reasons: list[str] = field(default_factory=list)
    read_only_hint_sufficient: bool = False
    testing_comms_behaviour_established: bool = False
    restricted_profile_established: bool = False
    required_tools_present: bool = False
    mcp_metadata: dict[str, Any] = field(default_factory=dict)
    simulated_compatibility_assertions: dict[str, Any] = field(default_factory=dict)
    runtime_verification_prerequisites: list[CompatibilityPrerequisite] = field(
        default_factory=list
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "compatible": self.compatible,
            "claims": [c.to_dict() for c in self.claims],
            "prerequisites": [p.to_dict() for p in self.prerequisites],
            "refusal_reasons": list(self.refusal_reasons),
            "read_only_hint_sufficient": self.read_only_hint_sufficient,
            "testing_comms_behaviour_established": (
                self.testing_comms_behaviour_established
            ),
            "restricted_profile_established": self.restricted_profile_established,
            "required_tools_present": self.required_tools_present,
            "mcp_metadata": dict(self.mcp_metadata),
            "simulated_compatibility_assertions": dict(
                self.simulated_compatibility_assertions
            ),
            "runtime_verification_prerequisites": [
                p.to_dict() for p in self.runtime_verification_prerequisites
            ],
        }


@dataclass(frozen=True)
class RestrictedDiscoveryContract:
    """Minimum contract kinds the restricted discovery path must support."""

    required_kinds: tuple[CapabilityKind, ...] = (
        CapabilityKind.RUNTIME_IDENTITY,
        CapabilityKind.TOOL_ENUMERATION,
        CapabilityKind.RESTRICTED_BASELINE,
        CapabilityKind.TESTING_COMMS_MARKERS,
        CapabilityKind.RESTRICTED_RUNTIME_PROFILE,
    )
    admitted_discovery_operation: str = "restricted_baseline_inspect"
    physical_contact_prohibited: bool = True
