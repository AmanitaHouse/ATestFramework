"""Restricted AmiGent discovery adapter (host-only, simulated MCP).

Implements ``TargetDiscovery``. Does not implement live transport. Does not
perform automatic retries, reconnects, fallback transports, or post-loss probes.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from atestframework.adapt.amigent.admission import assess_operation_admission
from atestframework.adapt.amigent.baseline_map import (
    BaselineMappingError,
    map_amiga_baseline,
)
from atestframework.adapt.amigent.compatibility import assess_restricted_compatibility
from atestframework.adapt.amigent.failures import (
    FailureClassification,
    classify_provider_failure,
)
from atestframework.adapt.mcp.exchange import McpError, McpExchange
from atestframework.adapt.mcp.simulated import SimulatedMcpExchange
from atestframework.capability.baseline import ProviderIndependentBaseline
from atestframework.capability.classification import CapabilityTier
from atestframework.capability.contracts import CompatibilityAssessment
from atestframework.disposition.store import DispositionStore
from atestframework.persist import atomic_write_json
from atestframework.results.types import (
    EvidenceCompleteness,
    FunctionalVerdict,
    InfrastructureOutcome,
    RunResult,
)


class RestrictedAdapterError(Exception):
    """Adapter-level refusal or mapped provider failure."""

    def __init__(
        self,
        message: str,
        *,
        classification: FailureClassification | None = None,
        result: RunResult | None = None,
    ) -> None:
        super().__init__(message)
        self.classification = classification
        self.result = result


@dataclass
class RestrictedAmiGentDiscovery:
    """Optional restricted discovery adapter behind an injectable MCP exchange.

    Physical contact is always refused. Compatible only when the exchange
    satisfies the restricted/testing compatibility contract.
    """

    exchange: McpExchange
    store: DispositionStore
    target_id: str
    claim_tier: CapabilityTier = CapabilityTier.SIMULATED_VERIFICATION
    evidence_dir: Path | None = None
    # Internal audit: counts of recovery-like actions the adapter must keep at 0.
    retry_attempts: int = 0
    reconnect_attempts: int = 0
    fallback_transport_attempts: int = 0
    post_loss_probe_attempts: int = 0
    ordinary_requests_after_hold: int = 0
    _compatibility: CompatibilityAssessment | None = field(default=None, repr=False)
    _held_for_comms: bool = False
    _preserved_evidence: list[dict[str, Any]] = field(default_factory=list, repr=False)
    _last_result: RunResult | None = field(default=None, repr=False)

    def physical_contact_allowed(self) -> bool:
        return False

    def assess_compatibility(self) -> CompatibilityAssessment:
        if self.claim_tier is CapabilityTier.OBSERVED:
            raise RestrictedAdapterError(
                "refusing Observed-tier compatibility assessment without physical authorisation"
            )
        assessment = assess_restricted_compatibility(
            self.exchange, claim_tier=self.claim_tier
        )
        self._compatibility = assessment
        self._preserve(
            {
                "kind": "compatibility_assessment",
                "assessment": assessment.to_dict(),
                "claim_tier": self.claim_tier.value,
            }
        )
        return assessment

    def discover_baseline(self) -> ProviderIndependentBaseline:
        """Perform restricted baseline discovery via the admitted tool only."""
        if self._held_for_comms:
            self.ordinary_requests_after_hold += 1
            raise RestrictedAdapterError(
                "communications-loss hold active; ordinary target operations refused "
                "until recovery boundary satisfied",
                classification=classify_provider_failure(
                    "AMIGENT_TESTING_ERR=held AMIGENT_TESTING: this Amiga is held "
                    "after a communications loss"
                ),
            )

        ok, reason = self.store.is_admissible(self.target_id)
        if not ok:
            # Durable taint from a prior process/adapter still blocks; count as a
            # refused ordinary attempt without contacting the exchange.
            self.ordinary_requests_after_hold += 1
            raise RestrictedAdapterError(
                f"durable disposition refuses discovery: {reason}",
                classification=classify_provider_failure(
                    "AMIGENT_TESTING_ERR=held AMIGENT_TESTING: this Amiga is held "
                    f"after a communications loss; {reason}"
                ),
            )

        admission = assess_operation_admission("amiga_baseline")
        if not admission.admitted:
            raise RestrictedAdapterError(admission.reason)

        assessment = self._compatibility or self.assess_compatibility()
        if not assessment.compatible:
            raise RestrictedAdapterError(
                "compatibility contract not satisfied: "
                + "; ".join(assessment.refusal_reasons or ["unspecified"])
            )

        if not self.physical_contact_allowed() and not isinstance(
            self.exchange, SimulatedMcpExchange
        ):
            # Live transports are not implemented in this increment.
            raise RestrictedAdapterError(
                "physical/live MCP transport is not implemented; only offline "
                "simulated exchanges are admitted in Increment 2"
            )

        try:
            raw = self.exchange.call_tool("amiga_baseline", {})
        except McpError as e:
            raise self._handle_provider_failure(str(e), interrupted=e.interrupted) from e
        except Exception as e:  # noqa: BLE001 — conservative unknown failures
            raise self._handle_provider_failure(
                str(e) or type(e).__name__, interrupted=False
            ) from e

        try:
            baseline = map_amiga_baseline(
                raw,
                provenance_tier=self.claim_tier,
                provenance_source=(
                    "offline_simulated_mcp"
                    if self.claim_tier is CapabilityTier.SIMULATED_VERIFICATION
                    else "provider_mcp"
                ),
            )
        except BaselineMappingError as e:
            # Malformed baseline is not a communications loss, but discovery fails.
            result = RunResult(
                run_id="discovery-baseline",
                test_id="restricted_baseline_inspect",
                target_id=self.target_id,
                functional=FunctionalVerdict.NOT_EXECUTED,
                infrastructure=InfrastructureOutcome.SETUP_FAILED,
                evidence_completeness=EvidenceCompleteness.PARTIAL,
                messages=[str(e)],
            )
            self._last_result = result
            self._preserve({"kind": "baseline_mapping_error", "error": str(e), "raw": _safe_raw(raw)})
            raise RestrictedAdapterError(str(e), result=result) from e

        # Never claim Observed/Exposed from simulated verification.
        if (
            self.claim_tier is CapabilityTier.SIMULATED_VERIFICATION
            and baseline.provenance_tier
            in {CapabilityTier.EXPOSED.value, CapabilityTier.OBSERVED.value}
        ):
            raise RestrictedAdapterError(
                "simulated verification must not be recorded as Exposed or Observed"
            )

        self._preserve(
            {
                "kind": "baseline_discovery",
                "baseline": baseline.to_dict(),
                "claim_tier": self.claim_tier.value,
            }
        )
        self._last_result = RunResult(
            run_id="discovery-baseline",
            test_id="restricted_baseline_inspect",
            target_id=self.target_id,
            functional=FunctionalVerdict.NOT_EXECUTED,
            infrastructure=InfrastructureOutcome.COMPLETED,
            evidence_completeness=EvidenceCompleteness.COMPLETE,
            messages=["restricted baseline discovery completed (non-functional)"],
        )
        return baseline

    def request_operation(self, operation: str) -> AdmissionDecisionProxy:
        """Explicit admission check for any requested provider/framework operation."""
        decision = assess_operation_admission(operation)
        if not decision.admitted:
            if self._held_for_comms:
                self.ordinary_requests_after_hold += 1
            raise RestrictedAdapterError(decision.reason)
        if self._held_for_comms:
            self.ordinary_requests_after_hold += 1
            raise RestrictedAdapterError(
                "communications-loss hold active; ordinary target operations refused"
            )
        return AdmissionDecisionProxy(decision.admitted, decision.reason)

    def last_result(self) -> RunResult | None:
        return self._last_result

    def preserved_evidence(self) -> tuple[dict[str, Any], ...]:
        return tuple(self._preserved_evidence)

    def automatic_recovery_action_counts(self) -> dict[str, int]:
        return {
            "retries": self.retry_attempts,
            "reconnects": self.reconnect_attempts,
            "fallback_transports": self.fallback_transport_attempts,
            "post_loss_probes": self.post_loss_probe_attempts,
            "ordinary_requests_after_hold": self.ordinary_requests_after_hold,
        }

    def _handle_provider_failure(
        self, message: str, *, interrupted: bool
    ) -> RestrictedAdapterError:
        classification = classify_provider_failure(
            message, interrupted=interrupted
        )
        # No automatic recovery actions — counts remain zero unless tests inject.
        result = RunResult(
            run_id="discovery-baseline",
            test_id="restricted_baseline_inspect",
            target_id=self.target_id,
            functional=classification.functional,
            infrastructure=classification.infrastructure,
            cleanup=classification.cleanup,
            evidence_completeness=EvidenceCompleteness.PARTIAL,
            messages=[classification.detail],
            tainted=classification.refuse_further_ordinary_ops,
            taint_reason=classification.kind.value if classification.refuse_further_ordinary_ops else "",
        )

        if classification.refuse_further_ordinary_ops:
            self._held_for_comms = True
            if isinstance(self.exchange, SimulatedMcpExchange):
                self.exchange.mark_held()
            if classification.durable_disposition is not None:
                try:
                    self.store.mark_tainted(
                        self.target_id,
                        reason=(
                            f"restricted adapter: {classification.kind.value}: "
                            f"{classification.detail}"
                        ),
                        disposition=classification.durable_disposition,
                    )
                    result.tainted = True
                except OSError as e:
                    result.disposition_persist_failed = True
                    result.messages.append(
                        f"durable taint persistence failed: {e}"
                    )

        self._preserve(
            {
                "kind": "provider_failure",
                "classification": classification.to_dict(),
                "result": result.to_dict(),
            }
        )
        self._last_result = result
        return RestrictedAdapterError(
            classification.detail or message,
            classification=classification,
            result=result,
        )

    def _preserve(self, payload: dict[str, Any]) -> None:
        self._preserved_evidence.append(dict(payload))
        if self.evidence_dir is None:
            return
        self.evidence_dir.mkdir(parents=True, exist_ok=True)
        path = self.evidence_dir / f"evidence-{len(self._preserved_evidence):04d}.json"
        atomic_write_json(path, payload)


@dataclass(frozen=True)
class AdmissionDecisionProxy:
    admitted: bool
    reason: str


def _safe_raw(raw: Any) -> Any:
    if isinstance(raw, (dict, list, str, int, float, type(None), bool)):
        if isinstance(raw, str) and len(raw) > 4000:
            return raw[:4000] + "…"
        return raw
    try:
        return json.loads(json.dumps(raw, default=str))
    except (TypeError, ValueError):
        return repr(raw)
