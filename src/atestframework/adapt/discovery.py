"""Read-only target discovery contract alongside TargetAdapter.

Decision (Increment 2): baseline discovery is **not** forced into the simulated
mutation lifecycle (``TargetAdapter.prepare`` / ``execute`` / ``cleanup``).
Those methods model volatile test operations under ``RAM:`` confinement. Restricted
baseline inspection is a separate, read-oriented discovery path that:

- reuses durable disposition / evidence / infrastructure classifications where
  their semantics fit;
- does not imply Stage 3 write admission;
- remains optional and injectable (no mandatory AmiGent/MCP dependency on core).

``TargetAdapter`` continues to serve the nine-stage host runner with the
simulated adapter. Physical contact remains prohibited for both paths until
separately authorised.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from atestframework.capability.baseline import ProviderIndependentBaseline
from atestframework.capability.contracts import CompatibilityAssessment


@runtime_checkable
class TargetDiscovery(Protocol):
    """Optional read-only discovery surface for restricted baseline inspection."""

    def assess_compatibility(self) -> CompatibilityAssessment: ...

    def discover_baseline(self) -> ProviderIndependentBaseline: ...

    def physical_contact_allowed(self) -> bool: ...
