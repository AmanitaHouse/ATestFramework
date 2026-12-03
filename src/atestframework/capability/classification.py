"""Independent capability classification tiers (ADR-0009).

Simulated verification must never be recorded as Exposed or Observed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class CapabilityTier(str, Enum):
    """Epistemic tier for a capability claim."""

    DOCUMENTED = "documented"
    EXPOSED = "exposed"
    OBSERVED = "observed"
    SIMULATED_VERIFICATION = "simulated_verification"


class CapabilityKind(str, Enum):
    """Minimum provider-independent kinds for restricted baseline discovery."""

    RUNTIME_IDENTITY = "runtime_identity"
    TOOL_ENUMERATION = "tool_enumeration"
    RESTRICTED_BASELINE = "restricted_baseline"
    TESTING_COMMS_MARKERS = "testing_comms_markers"
    RESTRICTED_RUNTIME_PROFILE = "restricted_runtime_profile"


@dataclass(frozen=True)
class CapabilityClaim:
    """One classified claim about a capability.

    ``tier`` is authoritative. A claim with
    ``CapabilityTier.SIMULATED_VERIFICATION`` must not be treated as runtime
    exposure or physical observation.
    """

    kind: CapabilityKind
    identifier: str
    tier: CapabilityTier
    present: bool
    detail: str = ""
    evidence_refs: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind.value,
            "identifier": self.identifier,
            "tier": self.tier.value,
            "present": self.present,
            "detail": self.detail,
            "evidence_refs": list(self.evidence_refs),
            "metadata": dict(self.metadata),
        }
