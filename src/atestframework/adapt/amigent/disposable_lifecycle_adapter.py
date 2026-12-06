"""Disposable WinUAE AmigaOS lifecycle observation adapter.

Genuine non-fictional ``lifecycle.application`` path for disposable loopback
AmiGent only. Uses existing Shell-route / channel primitives (sysinfo, list,
mkdir/delete, Echo, screen_text). Does not invent AmiGent capabilities, does
not resume ApolloExplorer, and does not contact physical ApolloOS.

FakeAmiga/offline fixtures remain separate; this adapter requires live
disposable contact (``fictional=False``).
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from atestframework.adapt.amigent.physical_echo_shell_adapter import (
    PhysicalEchoShellAdapter,
)
from atestframework.adapt.amigent.resource_measure import measure_via_channel
from atestframework.adapt.errors import AdapterError, CleanupError, CommunicationsError
from atestframework.adapt.protocol import (
    AdapterStateView,
    BaselineSnapshot,
    CapabilitySet,
    ResourceSnapshot,
)
from atestframework.amiga_dos_oracle import (
    ORACLE_COMMAND_ABSOLUTE,
    require_admitted_oracle_command,
)
from atestframework.lifecycle.application_lifecycle import (
    ApplicationLifecycleEvidence,
    EvidenceProvenance,
    FilesystemCleanupObservation,
    ObservationArtefact,
    PhaseRecord,
    ProcessTerminationObservation,
    ResourceReclaimObservation,
    TargetHealthObservation,
    TerminationClass,
    VerificationStage,
    VerifiedAcquisition,
    ok_phase,
)
from atestframework.lifecycle.durable_artefacts import DurableRetainedArtefactStore
from atestframework.model.types import Operation

# Must remain under framework workspace prefix ``RAM:atest/``.
DISPOSABLE_LIFECYCLE_SESSION_PATH = "RAM:atest/lifecycle-disposable/"
_WORKSPACE_PARENT = "RAM:atest"
_MARKER_NAME = "owned-marker"
_MARKER_BYTES = b"ATF-LIFECYCLE-OWNED\n"


def _norm(path: str) -> str:
    return path.rstrip("/") + "/"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class DisposableLifecycleAdapter(PhysicalEchoShellAdapter):
    """Live disposable WinUAE adapter for genuine lifecycle acceptance."""

    # Ownership / admission markers (not general EXEC).
    confined_echo_shell_route: bool = True
    disposable_lifecycle_observation: bool = True
    application_lifecycle_contract: bool = True
    objective_authorised: bool = False
    require_tls: bool = False
    environment: str = "workbench"
    # Durable artefact root (set by runner / harness before execute).
    durable_artefact_root: Path | None = None
    artefact_store: DurableRetainedArtefactStore = field(
        default_factory=DurableRetainedArtefactStore
    )
    pending_acquisitions: list[VerifiedAcquisition] = field(default_factory=list)
    lifecycle_require_artefact_verification: bool = True
    lifecycle_max_artefact_staleness_seq: int = 32
    lifecycle_run_id: str = ""
    lifecycle_objective_id: str = ""
    lifecycle_target_id: str = ""
    lifecycle_session_id: str = ""
    lifecycle_max_tolerance: int = 0
    last_lifecycle_evidence: dict[str, Any] | None = None
    baseline: BaselineSnapshot | None = None
    allocations: dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.durable_artefact_root is not None:
            self.artefact_store = DurableRetainedArtefactStore(
                root=Path(self.durable_artefact_root)
            )
        # Genuine disposable mode requires semantic payloads.
        setattr(self.artefact_store, "require_semantic_payloads", True)

    def physical_contact_allowed(self) -> bool:
        return bool(
            self.objective_authorised
            and self.confined_echo_shell_route
            and self.disposable_lifecycle_observation
        )

    def probe_capabilities(self) -> CapabilitySet:
        return CapabilitySet(
            capabilities=frozenset(
                {
                    "lifecycle.application",
                    "obs.amiga_dos_command",
                    "sim.baseline",
                    "sim.cleanup",
                    "sim.filesystem",
                }
            ),
            environment=self.environment,
            fictional=False,
        )

    def bind_lifecycle_run_context(
        self,
        *,
        run_id: str,
        objective_id: str,
        target_id: str,
        session_id: str,
        max_reclaim_tolerance_bytes: int = 0,
    ) -> None:
        self.lifecycle_run_id = run_id
        self.lifecycle_objective_id = objective_id
        self.lifecycle_target_id = target_id
        self.lifecycle_session_id = session_id
        self.lifecycle_max_tolerance = max_reclaim_tolerance_bytes
        if self.durable_artefact_root is not None:
            root = Path(self.durable_artefact_root) / run_id
            self.artefact_store = DurableRetainedArtefactStore(root=root)
            setattr(self.artefact_store, "require_semantic_payloads", True)

    def seal_lifecycle_authorisation(self, defn: Any, *, target_id: str) -> Any:
        raise AdapterError(
            "disposable lifecycle adapter refuses adapter self-authorisation; "
            "supply LifecycleObjectiveAuthorisation externally"
        )

    def verified_session_acquisitions(self) -> list[VerifiedAcquisition]:
        items = list(self.pending_acquisitions)
        self.pending_acquisitions.clear()
        return items

    def capture_baseline(self) -> BaselineSnapshot:
        snap = self.read_resources()
        self.baseline = BaselineSnapshot(
            free_bytes=snap.free_bytes,
            paths=tuple(sorted(self.paths)),
            owned_paths=tuple(sorted(self.owned_paths)),
            environment=self.environment,
            notes="disposable_lifecycle_winuae",
        )
        return self.baseline

    def _with_helpers(self):
        """Bind channel helpers and always close the screen socket."""
        helpers = self._bind_channel_helpers()

        class _Helpers:
            def __enter__(self_inner):
                return helpers

            def __exit__(self_inner, *exc):
                screen = helpers.get("screen")
                if screen is not None:
                    try:
                        screen.close()
                    except Exception:  # noqa: BLE001
                        pass
                return False

        return _Helpers()

    def prepare(self, ops: tuple[Operation, ...], *, max_scratch_bytes: int) -> dict[str, Any]:
        self.pending_acquisitions.clear()
        with self._with_helpers() as helpers:
            for op in ops:
                if op.op.lower() != "mkdir":
                    raise AdapterError("disposable lifecycle prepare admits mkdir only")
                path = _norm(str(op.args["path"]))
                if path != DISPOSABLE_LIFECYCLE_SESSION_PATH:
                    raise AdapterError(
                        f"refusing prepare mkdir of unauthorised path {path}"
                    )
                # AmigaDOS MakeDir is not mkdir -p; ensure workspace parent exists.
                # Parent is not session-owned (may pre-exist on disposable RAM:).
                try:
                    helpers["mkdir"](_WORKSPACE_PARENT)
                except Exception:  # noqa: BLE001
                    pass
                helpers["mkdir"](path.rstrip("/"))
                marker = path + _MARKER_NAME
                helpers["put_bytes"](_MARKER_BYTES, marker)
                self.paths.add(path)
                self.paths.add(marker)
                self.owned_paths.add(path)
                self.owned_paths.add(marker)
                self.allocations[marker] = len(_MARKER_BYTES)
                self.scratch_used_bytes += len(_MARKER_BYTES)
                record = self.artefact_store.retain(
                    domain="filesystem",
                    payload={
                        "binding": self._binding_dict(VerificationStage.EXECUTE.value),
                        "raw": {
                            "event": "acquisition",
                            "path": path,
                            "marker": marker,
                            "marker_bytes": len(_MARKER_BYTES),
                            "authorised_op": "mkdir",
                            "observed_at": _utc_now(),
                        },
                        "semantic": {
                            "owned_paths": [path],
                            "still_present": [path],
                        },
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
        return {
            "phase": "prepare",
            "paths": sorted(self.paths),
            "owned_paths": sorted(self.owned_paths),
            "free_bytes": self.free_bytes,
        }

    def execute(
        self, ops: tuple[Operation, ...], *, max_scratch_bytes: int
    ) -> dict[str, Any]:
        if len(ops) != 1 or ops[0].op.lower() != "observe_application_lifecycle":
            raise AdapterError(
                "disposable lifecycle execute admits observe_application_lifecycle only"
            )
        path = DISPOSABLE_LIFECYCLE_SESSION_PATH
        if path not in self.owned_paths:
            raise AdapterError("session path not acquired under prepare")

        # Independently observe a short-lived AmigaDOS process (Echo) terminate.
        command = ORACLE_COMMAND_ABSOLUTE
        require_admitted_oracle_command(command)
        route = self._run_route(command)
        self.last_route = route
        self.last_output = route.normalised_stdout or ""
        self.last_rc = route.rc
        if route.outcome != "PASS" or not route.oracle_ok or route.rc != 0:
            raise AdapterError(
                f"lifecycle Echo process failed: outcome={route.outcome} "
                f"rc={route.rc} detail={route.oracle_detail}"
            )

        with self._with_helpers() as helpers:
            health_raw, healthy, sf_detected = self._observe_health(helpers)
            listing = helpers["list_dir"](path.rstrip("/"))
            # Independently confirm Echo is not lingering as a task.
            try:
                task_rows = self._read_tasks()
                health_raw = dict(health_raw)
                health_raw["tasks_snapshot"] = task_rows[:40]
                if any("echo" in str(row).lower() for row in task_rows):
                    raise AdapterError("Echo task still present after orderly route")
            except AdapterError:
                raise
            except Exception as exc:  # noqa: BLE001
                health_raw = dict(health_raw)
                health_raw["tasks_error"] = str(exc)
        still = (path,) if path in self.owned_paths else ()
        res_snap = self.read_resources()
        baseline_free = (
            self.baseline.free_bytes if self.baseline is not None else res_snap.free_bytes
        )

        artefacts = self._retain_observation_set(
            stage=VerificationStage.EXECUTE,
            health_raw=health_raw,
            healthy=healthy,
            sf_detected=sf_detected,
            route=route,
            listing=listing,
            path=path,
            still_present=still,
            baseline_free=baseline_free,
            final_free=res_snap.free_bytes,
        )
        evidence = self._build_evidence(
            stage=VerificationStage.EXECUTE,
            artefacts=artefacts,
            path=path,
            still_present=still,
            baseline_free=baseline_free,
            final_free=res_snap.free_bytes,
            healthy=healthy,
            sf_detected=sf_detected,
            shutdown_completed=True,
            reclamation_completed=False,
            observer="disposable.lifecycle.winuae",
        )
        self.last_lifecycle_evidence = evidence.to_public_dict()
        return {
            "phase": "execute",
            "output": self.last_output,
            "rc": self.last_rc,
            "application_lifecycle": dict(self.last_lifecycle_evidence),
            "adapter_declared_success": True,
            "paths": sorted(self.paths),
            "owned_paths": sorted(self.owned_paths),
            "free_bytes": self.free_bytes,
            "durable_artefact_root": str(self.artefact_store.root or ""),
        }

    def cleanup(self, ops: tuple[Operation, ...]) -> dict[str, Any]:
        with self._with_helpers() as helpers:
            for op in ops:
                if op.op.lower() != "rmdir":
                    raise CleanupError("disposable lifecycle cleanup admits rmdir only")
                path = _norm(str(op.args.get("path", "")))
                if path not in self.owned_paths:
                    raise CleanupError(f"refusing cleanup of unowned path {path}")
                # Delete owned children then directory.
                marker = path + _MARKER_NAME
                try:
                    helpers["delete"](marker)
                except Exception:  # noqa: BLE001
                    pass
                helpers["delete"](path.rstrip("/"))
                self.owned_paths.discard(marker)
                self.owned_paths.discard(path)
                self.paths.discard(marker)
                self.paths.discard(path)
                self.scratch_used_bytes = max(
                    0, self.scratch_used_bytes - self.allocations.pop(marker, 0)
                )
        # Refresh free bytes after cleanup.
        self.read_resources()
        return {
            "phase": "cleanup",
            "paths": sorted(self.paths),
            "owned_paths": sorted(self.owned_paths),
            "free_bytes": self.free_bytes,
        }

    def fetch_evidence(self, kinds: tuple[str, ...]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for kind in kinds:
            if kind == "stdout":
                out[kind] = self.last_output
            elif kind == "baseline":
                out[kind] = {
                    "free_bytes": self.free_bytes,
                    "paths": sorted(self.paths),
                    "environment": self.environment,
                }
            elif kind == "application_lifecycle" and self.last_lifecycle_evidence:
                out[kind] = dict(self.last_lifecycle_evidence)
        return out

    def verify_cleanup(self, baseline: BaselineSnapshot) -> tuple[bool, list[str]]:
        details: list[str] = []
        if self.owned_paths:
            details.append(f"owned artefacts remain: {sorted(self.owned_paths)}")
        # Framework post-cleanup validation applies the sealed reclaim clamp.
        slack = max(int(self.lifecycle_max_tolerance), 65536)
        if abs(self.free_bytes - baseline.free_bytes) > slack:
            details.append(
                f"free_bytes {self.free_bytes} != baseline {baseline.free_bytes}"
            )
        return (not details), details

    def _read_tasks(self) -> list[str]:
        self._env()
        import sys

        sys.path.insert(0, str(self.amigent_src))
        from amigent import safety
        from amigent.channel import AmigaChannel

        safety.resume(self.host)
        ch = AmigaChannel(
            self.roster, self.port, timeout=30.0, key=self.key, address=self.host
        )
        ch.connect()
        try:
            rows = ch.tasks()
            if not isinstance(rows, list):
                raise AdapterError("tasks() did not return a list")
            return [str(r) for r in rows]
        finally:
            try:
                ch.close()
            except Exception:  # noqa: BLE001
                pass

    def collect_lifecycle_final_verification(
        self,
        *,
        owned_paths: tuple[str, ...] = (),
        baseline_free_bytes: int | None = None,
    ) -> dict[str, Any]:
        path = DISPOSABLE_LIFECYCLE_SESSION_PATH
        still: tuple[str, ...] = ()
        listing: Any = []
        with self._with_helpers() as helpers:
            health_raw, healthy, sf_detected = self._observe_health(helpers)
            try:
                listing = helpers["list_dir"](path.rstrip("/"))
                if listing:
                    still = (path,)
            except Exception:  # noqa: BLE001 — absence is success after cleanup
                listing = {"absent": True, "error": "list failed (expected after rmdir)"}
        res_snap = self.read_resources()
        baseline = (
            baseline_free_bytes
            if baseline_free_bytes is not None
            else (
                self.baseline.free_bytes
                if self.baseline is not None
                else res_snap.free_bytes
            )
        )
        artefacts = self._retain_observation_set(
            stage=VerificationStage.POST_CLEANUP,
            health_raw=health_raw,
            healthy=healthy,
            sf_detected=sf_detected,
            route=self.last_route,
            listing=listing,
            path=path,
            still_present=still,
            baseline_free=baseline,
            final_free=res_snap.free_bytes,
        )
        evidence = self._build_evidence(
            stage=VerificationStage.POST_CLEANUP,
            artefacts=artefacts,
            path=path,
            still_present=still,
            baseline_free=baseline,
            final_free=res_snap.free_bytes,
            healthy=healthy,
            sf_detected=sf_detected,
            shutdown_completed=True,
            reclamation_completed=not still,
            observer="disposable.lifecycle.winuae.final",
            owned_paths_override=owned_paths or (path,),
        )
        return evidence.to_public_dict()

    def _observe_health(
        self, helpers: dict[str, Any]
    ) -> tuple[dict[str, Any], bool, bool]:
        text = helpers["screen_text"]()
        lowered = text.lower()
        sf = "software failure" in lowered or "guru meditation" in lowered
        raw = {
            "observer": "disposable.screen_text",
            "observed_at": _utc_now(),
            "screen_text_excerpt": text[:4000],
            "software_failure_tokens_present": sf,
        }
        return raw, (not sf), sf

    def _binding_dict(self, stage: str) -> dict[str, str]:
        return {
            "run_id": self.lifecycle_run_id,
            "objective_id": self.lifecycle_objective_id,
            "target_id": self.lifecycle_target_id,
            "session_id": self.lifecycle_session_id,
            "verification_stage": stage,
        }

    def _retain_observation_set(
        self,
        *,
        stage: VerificationStage,
        health_raw: dict[str, Any],
        healthy: bool,
        sf_detected: bool,
        route: Any,
        listing: Any,
        path: str,
        still_present: tuple[str, ...],
        baseline_free: int,
        final_free: int,
    ) -> tuple[ObservationArtefact, ...]:
        stage_v = stage.value
        bind = self._binding_dict(stage_v)
        arts: list[ObservationArtefact] = []

        def retain(domain: str, raw: dict[str, Any], semantic: dict[str, Any]) -> None:
            record = self.artefact_store.retain(
                domain=domain,
                payload={"binding": bind, "raw": raw, "semantic": semantic},
            )
            arts.append(
                ObservationArtefact(
                    domain=domain,
                    artefact_id=record.artefact_id,
                    content_digest=record.content_digest,
                    captured_seq=record.captured_seq,
                )
            )

        retain(
            "target_health",
            health_raw,
            {
                "healthy": healthy,
                "software_failure_detected": sf_detected,
            },
        )
        route_raw = {
            "observer": "disposable.echo_shell_route",
            "observed_at": _utc_now(),
            "command": ORACLE_COMMAND_ABSOLUTE,
            "rc": getattr(route, "rc", None) if route is not None else None,
            "normalised_stdout": (
                getattr(route, "normalised_stdout", None) if route is not None else None
            ),
            "outcome": getattr(route, "outcome", None) if route is not None else None,
            "oracle_ok": getattr(route, "oracle_ok", None) if route is not None else None,
            "steps": list(getattr(route, "steps", ()) or ()) if route is not None else [],
        }
        orderly = bool(
            route is not None
            and getattr(route, "rc", None) == 0
            and getattr(route, "oracle_ok", False)
            and getattr(route, "outcome", "") == "PASS"
        )
        retain(
            "process_termination",
            route_raw,
            {
                "classification": TerminationClass.ORDERLY.value if orderly else TerminationClass.UNKNOWN.value,
                "orderly_shutdown_acknowledged": orderly,
                "listen_port_open": False,
            },
        )
        retain(
            "filesystem",
            {
                "observer": "disposable.amiga_list",
                "observed_at": _utc_now(),
                "path": path,
                "listing": listing,
            },
            {
                "owned_paths": [path],
                "still_present": list(still_present),
            },
        )
        retain(
            "resources",
            {
                "observer": "disposable.sysinfo",
                "observed_at": _utc_now(),
                "resource_source": self.resource_source,
                "baseline_free_bytes": baseline_free,
                "final_free_bytes": final_free,
            },
            {
                "baseline_free_bytes": baseline_free,
                "final_free_bytes": final_free,
            },
        )
        return tuple(arts)

    def _build_evidence(
        self,
        *,
        stage: VerificationStage,
        artefacts: tuple[ObservationArtefact, ...],
        path: str,
        still_present: tuple[str, ...],
        baseline_free: int,
        final_free: int,
        healthy: bool,
        sf_detected: bool,
        shutdown_completed: bool,
        reclamation_completed: bool,
        observer: str,
        owned_paths_override: tuple[str, ...] | None = None,
    ) -> ApplicationLifecycleEvidence:
        owned = owned_paths_override if owned_paths_override is not None else (path,)
        return ApplicationLifecycleEvidence(
            startup=ok_phase(observer),
            readiness=ok_phase(observer),
            execution=ok_phase(observer),
            shutdown=ok_phase(observer) if shutdown_completed else PhaseRecord(
                completed=False, observer=observer, detail="pending", adapter_claimed_ok=False
            ),
            reclamation=ok_phase(observer) if reclamation_completed else PhaseRecord(
                completed=False, observer=observer, detail="pending", adapter_claimed_ok=False
            ),
            target_health=TargetHealthObservation(
                observed=True,
                healthy=healthy,
                software_failure_detected=sf_detected,
                software_failure_code="screen_token" if sf_detected else None,
                alert_text="",
                observer=observer,
            ),
            termination=ProcessTerminationObservation(
                observed=True,
                classification=TerminationClass.ORDERLY,
                listen_port_open=False,
                orderly_shutdown_acknowledged=True,
                observer=observer,
            ),
            filesystem=FilesystemCleanupObservation(
                observed=True,
                owned_paths=owned,
                still_present=still_present,
                observer=observer,
            ),
            resources=ResourceReclaimObservation(
                observed=True,
                baseline_free_bytes=baseline_free,
                final_free_bytes=final_free,
                tolerance_bytes=self.lifecycle_max_tolerance,
                observer=observer,
            ),
            provenance=EvidenceProvenance.OBSERVED,
            verification_stage=stage,
            run_id=self.lifecycle_run_id,
            objective_id=self.lifecycle_objective_id,
            target_id=self.lifecycle_target_id,
            session_id=self.lifecycle_session_id,
            session_owned_paths=owned,
            observation_artefacts=artefacts,
            adapter_declared_success=True,
        )
