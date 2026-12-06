"""Controlled offline reference fixture for the lifecycle evidence chain.

Demonstrates:
  actual observation → retained artefact → verified content digest →
  framework validation → durable acceptance

and the ownership chain:
  authorised mutation → verified acquisition → authorised cleanup

Non-fictional / physical contact remains disabled. Trusted extensions are not a
security sandbox.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from atestframework.adapt.errors import AdapterError, CleanupError
from atestframework.adapt.simulated import SimulatedAdapter
from atestframework.lifecycle.application_lifecycle import (
    EvidenceProvenance,
    ObservationArtefact,
    VerificationStage,
    VerifiedAcquisition,
    build_orderly_lifecycle_evidence,
)
from atestframework.lifecycle.retained_artefacts import RetainedArtefactStore
from atestframework.model.types import Operation

REFERENCE_SESSION_PATH = "RAM:atest/lifecycle-reference/"


def _norm(path: str) -> str:
    return path.rstrip("/") + "/"


@dataclass
class ReferenceLifecycleFixture(SimulatedAdapter):
    """Offline target that retains real observation bytes and digests."""

    artefact_store: RetainedArtefactStore = field(default_factory=RetainedArtefactStore)
    pending_acquisitions: list[VerifiedAcquisition] = field(default_factory=list)
    # Require store re-verification (reference chain).
    lifecycle_require_artefact_verification: bool = True
    lifecycle_max_artefact_staleness_seq: int = 8
    # Fault injection for negative regressions.
    inject_nonexistent_artefact: bool = False
    inject_wrong_digest: bool = False
    inject_stale_observation: bool = False
    inject_unowned_cleanup_path: str | None = None
    lifecycle_observed_provenance: bool = True
    application_lifecycle_contract: bool = True

    def seal_lifecycle_authorisation(self, defn: Any, *, target_id: str) -> Any:
        # Reference fixture always uses externally supplied authorisation in tests.
        raise AdapterError(
            "reference fixture refuses adapter self-authorisation; "
            "supply LifecycleObjectiveAuthorisation externally"
        )

    def verified_session_acquisitions(self) -> list[VerifiedAcquisition]:
        items = list(self.pending_acquisitions)
        self.pending_acquisitions.clear()
        return items

    def _retain_domain(
        self, domain: str, payload: dict[str, Any],
    ) -> ObservationArtefact:
        record = self.artefact_store.retain(domain=domain, payload=payload)
        return ObservationArtefact(
            domain=domain,
            artefact_id=record.artefact_id,
            content_digest=record.content_digest,
            captured_seq=record.captured_seq,
        )

    def _build_observation_artefacts(
        self,
        *,
        path: str,
        baseline_free: int,
        still_present: tuple[str, ...],
        healthy: bool = True,
        termination: str = "ORDERLY",
    ) -> tuple[ObservationArtefact, ...]:
        arts = [
            self._retain_domain(
                "target_health",
                {
                    "healthy": healthy,
                    "software_failure_detected": not healthy,
                    "observer": "reference.fixture",
                },
            ),
            self._retain_domain(
                "process_termination",
                {
                    "classification": termination,
                    "orderly_shutdown_acknowledged": termination == "ORDERLY",
                    "listen_port_open": False,
                },
            ),
            self._retain_domain(
                "filesystem",
                {
                    "owned_paths": [path],
                    "still_present": list(still_present),
                },
            ),
            self._retain_domain(
                "resources",
                {
                    "baseline_free_bytes": baseline_free,
                    "final_free_bytes": self.free_bytes,
                },
            ),
        ]
        if self.inject_nonexistent_artefact:
            arts[0] = ObservationArtefact(
                domain="target_health",
                artefact_id="nonexistent-artefact-id",
                content_digest=arts[0].content_digest,
                captured_seq=arts[0].captured_seq,
            )
        if self.inject_wrong_digest:
            arts[1] = ObservationArtefact(
                domain=arts[1].domain,
                artefact_id=arts[1].artefact_id,
                content_digest="0" * 64,
                captured_seq=arts[1].captured_seq,
            )
        if self.inject_stale_observation:
            # Advance store sequence so retained artefacts become stale.
            self.artefact_store.retain(
                domain="target_health",
                payload={"padding": "advance-seq"},
            )
        return tuple(arts)

    def prepare(self, ops: tuple[Operation, ...], *, max_scratch_bytes: int) -> dict[str, Any]:
        self.clear_run_local_observation_state()
        self._contact(4)
        out = self._run_ops(ops, phase="prepare", max_scratch_bytes=max_scratch_bytes)
        for op in ops:
            if op.op.lower() == "mkdir":
                path = _norm(str(op.args["path"]))
                record = self.artefact_store.retain(
                    domain="filesystem",
                    payload={
                        "event": "acquisition",
                        "path": path,
                        "authorised_op": "mkdir",
                    },
                )
                self.pending_acquisitions.append(
                    VerifiedAcquisition(
                        path=path,
                        artefact_id=record.artefact_id,
                        content_digest=record.content_digest,
                        authorised_op="mkdir",
                    )
                )
        return out

    def execute(self, ops: tuple[Operation, ...], *, max_scratch_bytes: int) -> dict[str, Any]:
        self.clear_run_local_observation_state()
        self._contact(5)
        if len(ops) != 1 or ops[0].op.lower() != "observe_application_lifecycle":
            raise AdapterError("reference fixture admits observe_application_lifecycle only")
        path = REFERENCE_SESSION_PATH
        if path not in self.owned_paths:
            # Acquisition must have happened via authorised prepare mkdir.
            raise AdapterError("reference session path not acquired under prepare")
        baseline_free = (
            self.baseline.free_bytes if self.baseline is not None else self.free_bytes
        )
        artefacts = self._build_observation_artefacts(
            path=path,
            baseline_free=baseline_free,
            still_present=(path,),
        )
        bind = dict(
            run_id=self.lifecycle_run_id,
            objective_id=self.lifecycle_objective_id,
            target_id=self.lifecycle_target_id,
            session_id=self.lifecycle_session_id,
            provenance=EvidenceProvenance.OBSERVED,
            verification_stage=VerificationStage.EXECUTE,
            observation_artefacts=artefacts,
        )
        evidence = build_orderly_lifecycle_evidence(
            observer="reference.fixture",
            owned_paths=(path,),
            baseline_free_bytes=baseline_free,
            final_free_bytes=self.free_bytes,
            still_present=(path,),
            shutdown_completed=True,
            reclamation_completed=False,
            adapter_declared_success=True,
            **bind,
        )
        self.last_lifecycle_evidence = evidence.to_public_dict()
        self.last_output = "LIFECYCLE_PROTOCOL_OK"
        self.last_rc = 0
        return {
            "phase": "execute",
            "output": self.last_output,
            "rc": self.last_rc,
            "application_lifecycle": dict(self.last_lifecycle_evidence),
            "adapter_declared_success": True,
            "paths": sorted(self.paths),
            "owned_paths": sorted(self.owned_paths),
            "free_bytes": self.free_bytes,
        }

    def cleanup(self, ops: tuple[Operation, ...]) -> dict[str, Any]:
        self._contact(8)
        if self.inject_unowned_cleanup_path:
            ops = ops + (
                Operation(
                    op="rmdir",
                    args={"path": self.inject_unowned_cleanup_path},
                ),
            )
        for op in ops:
            if op.op.lower() != "rmdir":
                raise CleanupError("reference fixture cleanup admits rmdir only")
            path = _norm(str(op.args.get("path", "")))
            if path not in self.owned_paths:
                raise CleanupError(f"refusing cleanup of unowned path {path}")
        return self._run_ops(ops, phase="cleanup", max_scratch_bytes=0, cleanup_mode=True)

    def collect_lifecycle_final_verification(
        self,
        *,
        owned_paths: tuple[str, ...] = (),
        baseline_free_bytes: int | None = None,
    ) -> dict[str, Any]:
        path = REFERENCE_SESSION_PATH
        baseline = (
            baseline_free_bytes
            if baseline_free_bytes is not None
            else (self.baseline.free_bytes if self.baseline is not None else self.free_bytes)
        )
        still = (path,) if path in self.owned_paths else ()
        artefacts = self._build_observation_artefacts(
            path=path,
            baseline_free=baseline,
            still_present=still,
        )
        evidence = build_orderly_lifecycle_evidence(
            observer="reference.fixture.final",
            owned_paths=owned_paths or (path,),
            baseline_free_bytes=baseline,
            final_free_bytes=self.free_bytes,
            still_present=still,
            shutdown_completed=True,
            reclamation_completed=not still,
            adapter_declared_success=True,
            provenance=EvidenceProvenance.OBSERVED,
            verification_stage=VerificationStage.POST_CLEANUP,
            run_id=self.lifecycle_run_id,
            objective_id=self.lifecycle_objective_id,
            target_id=self.lifecycle_target_id,
            session_id=self.lifecycle_session_id,
            observation_artefacts=artefacts,
        )
        return evidence.to_public_dict()
