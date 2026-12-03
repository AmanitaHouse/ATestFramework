"""Provider-independent capability contracts.

AmiGent tool names, MCP schemas and response interpretation live in
``atestframework.adapt.amigent``, not here.
"""

from .baseline import (
    DaemonInfo,
    MemoryClassReport,
    OsIdentity,
    ProviderIndependentBaseline,
    TargetIdentity,
    VolumeReport,
)
from .classification import (
    CapabilityClaim,
    CapabilityKind,
    CapabilityTier,
)
from .contracts import (
    CompatibilityAssessment,
    CompatibilityPrerequisite,
    RestrictedDiscoveryContract,
)

__all__ = [
    "CapabilityClaim",
    "CapabilityKind",
    "CapabilityTier",
    "CompatibilityAssessment",
    "CompatibilityPrerequisite",
    "DaemonInfo",
    "MemoryClassReport",
    "OsIdentity",
    "ProviderIndependentBaseline",
    "RestrictedDiscoveryContract",
    "TargetIdentity",
    "VolumeReport",
]
