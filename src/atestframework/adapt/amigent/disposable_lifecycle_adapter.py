"""Disposable WinUAE AmigaOS lifecycle observation adapter.

Genuine non-fictional ``lifecycle.application`` path for disposable loopback
AmiGent only. Uses existing Shell-route / channel primitives (sysinfo, list,
mkdir/delete, Echo, screen_text). Does not invent AmiGent capabilities, does
not resume ApolloExplorer, and does not contact physical ApolloOS.

FakeAmiga/offline fixtures remain separate; this adapter requires live
disposable contact (``fictional=False``).
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, ClassVar

from atestframework.adapt.amigent.physical_echo_shell_adapter import (
    PhysicalEchoShellAdapter,
)
from atestframework.adapt.amigent.resource_measure import measure_via_channel
from atestframework.adapt.errors import (
    AdapterError,
    BaselineError,
    CleanupError,
    CommunicationsError,
)
from atestframework.adapt.protocol import (
    AdapterStateView,
    BaselineSnapshot,
    CapabilitySet,
    ResourceSnapshot,
)
from atestframework.admit.disposable_registry import (
    DisposableTargetRegistration,
    DisposableTargetRegistry,
    LiveSessionAdmissionReceipt,
    TargetAdmissionError,
    verify_no_state_dir_bypass,
)
from atestframework.admit.registered_binding import is_genuine_binding
from atestframework.adapt.amigent.resource_measure import snapshot_from_sysinfo
from atestframework.adapt.live_baseline import (
    LIVE_BASELINE_DOMAIN,
    LIVE_PROVENANCE_SOURCE,
    LIVE_PROVENANCE_TIER,
    build_live_baseline_artefact,
)
from atestframework.adapt.live_baseline import utc_timestamp as live_utc_timestamp
from atestframework.adapt.application_ready_baseline import (
    APPLICATION_READY_BASELINE_DOMAIN,
    ApplicationReadyBaselineAdmission,
    ApplicationReadyBaselineRegistry,
)
from atestframework.amiga_dos_oracle import (
    ADMITTED_ECHO_APPLICATION_TEST_ID,
    AVAIL_COMMAND_ABSOLUTE,
    COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE,
    DISPOSABLE_ECHO_ROUTE_COMMAND,
    DISPOSABLE_LIFECYCLE_SESSION_PATH,
    FILE_UTILITY_COMMANDS,
    FILE_UTILITY_DESTINATION_BY_COMMAND,
    ORACLE_COMMAND_ABSOLUTE,
    evaluate_avail_oracle,
    require_admitted_disposable_lifecycle_command,
    require_admitted_prepare_write_path,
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
from atestframework.adapt.amigent.disposable_endpoint import (
    DISPOSABLE_MACHINE_ID,
    assert_adapter_disposable_identity,
    require_disposable_endpoint,
    require_registered_disposable_for_loopback,
)
from atestframework.adapt.amigent.disposable_observations import (
    observe_filesystem_path,
    observe_screen_health,
    verify_disposable_runtime_environment,
)
from atestframework.adapt.amigent.reclamation_diagnostic import (
    DIAGNOSTIC_CAPABILITY,
    DIAGNOSTIC_OP,
    DIAGNOSTIC_SCHEMA,
    ReclamationDiagnosticRecorder,
    diff_observations,
    memory_timeline,
)
from atestframework.adapt.amigent.shell_rc_diagnostic import (
    DIAGNOSTIC_CAPABILITY as SHELL_RC_CAPABILITY,
    DIAGNOSTIC_OP as SHELL_RC_OP,
    NUMERIC_OBSERVED_TOKEN as SHELL_RC_NUMERIC_OBSERVED,
    NUMERIC_REJECTED_TOKEN as SHELL_RC_NUMERIC_REJECTED,
    INTERACTIVE_OBJECTIVE_ID,
    INTERACTIVE_SEQUENCE_ID,
    OBJECTIVE_ID as SHELL_RC_OBJECTIVE,
    SEQUENCE_ID as SHELL_RC_SEQUENCE,
    STAGING_NAME as SHELL_RC_STAGING_NAME,
    SHELL_RC_DIAGNOSTIC_LIVE_CHANNEL_ENABLED,
    ShellRcRouteHalt,
    account_cold_baseline,
    strict_directory_names,
    require_interactive_shell_rc_binding,
    require_interactive_shell_rc_grant,
    require_shell_rc_binding,
    require_shell_rc_grant,
    run_interactive_shell_rc_route,
    run_shell_rc_shell_route,
)
from atestframework.adapt.amigent.environment_qualification import (
    MEMORY_SAFETY_MARGIN_BYTES,
    QUALIFICATION_CAPABILITY,
    QUALIFICATION_OP,
    QUALIFICATION_SCHEMA,
    RESIDENT_COMMAND,
    SHELL_WORKLOAD_COMMAND,
    guarded_requester_ui,
    evaluate_stability,
    memory_of,
    parse_plan,
    require_admitted_plan,
    run_requester_cancel,
    run_requester_command,
    summarise_qualification,
)
from atestframework.admit.registered_binding import bound_run_id
from atestframework.lifecycle.application_lifecycle import (
    ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
)
from atestframework.lifecycle.durable_artefacts import DurableRetainedArtefactStore
from atestframework.model.types import Operation
from atestframework.qualification_profile import (
    PROFILE_ID,
    PROFILE_OPERATING_SYSTEM,
    PROFILE_ROUTE_ID,
    assess_framework_resources,
    assess_initialisation,
    assess_qualification_cycles,
    build_application_ready_baseline_record,
)

# Session path is defined in amiga_dos_oracle (shared with sealed utility commands).
_WORKSPACE_PARENT = "RAM:atest"
_MARKER_NAME = "owned-marker"
_MARKER_BYTES = b"ATF-LIFECYCLE-OWNED\n"

# Echo Shell-route is an observation-mechanism demonstration only — not proof of
# long-running application lifecycle support.


def _norm(path: str) -> str:
    return path.rstrip("/") + "/"


def _norm_file(path: str) -> str:
    """Normalise an Amiga file path without forcing a trailing directory slash."""
    return path.rstrip("/")


def _task_name(row: str) -> str:
    parts = str(row).split("\t")
    name = parts[2].strip().lower() if len(parts) > 2 else str(row).strip().lower()
    return name


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class _OwnershipUnavailable(Exception):
    """The listing needed to establish ownership failed or was ambiguous."""


def _directory_present(list_dir: Any, parent: str, name: str) -> bool:
    """Whether directory ``name`` exists in ``parent``; raises when unclear."""
    try:
        entries = list(list_dir(parent))
    except Exception as exc:  # noqa: BLE001
        raise _OwnershipUnavailable(f"listing {parent} failed: {exc}") from exc
    present = False
    for entry in entries:
        entry_name = entry.get("name") if isinstance(entry, dict) else None
        if not isinstance(entry_name, str) or not entry_name:
            raise _OwnershipUnavailable(f"unrecognised entry in {parent} listing")
        if entry_name.lower() != name.lower():
            continue
        kind = entry.get("type")
        if kind is not None and str(kind).upper() != "DIR":
            raise _OwnershipUnavailable(f"{name} in {parent} exists and is not a directory")
        present = True
    return present


def _nested_directory_present(list_dir: Any, path: str) -> bool:
    """Whether directory ``path`` exists, without listing a missing parent.

    Parent absence is established only through a successful listing of the
    next outer directory (for ``RAM:atest/...``, that begins with ``RAM:``).
    When a parent is confirmed absent, deeper components are treated as absent
    without attempting to list the nonexistent parent. Ambiguous or failed
    listings refuse.
    """
    leaf = path.rstrip("/")
    if ":" not in leaf:
        raise _OwnershipUnavailable(f"path is not Amiga absolute: {path}")
    volume, rest = leaf.split(":", 1)
    parts = [part for part in rest.split("/") if part]
    if not parts:
        raise _OwnershipUnavailable(f"cannot assess volume root as nested path: {path}")
    current = f"{volume}:"
    for index, part in enumerate(parts):
        present = _directory_present(list_dir, current, part)
        if not present:
            return False
        if index < len(parts) - 1:
            current = f"{current}{part}" if current.endswith(":") else f"{current}/{part}"
    return True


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
    expected_machine_id: str = DISPOSABLE_MACHINE_ID
    registration: DisposableTargetRegistration | None = None
    last_session_receipt: LiveSessionAdmissionReceipt | None = None
    last_runtime_verification: dict[str, Any] | None = None
    last_executed_command: str = ORACLE_COMMAND_ABSOLUTE
    last_avail_report: dict[str, Any] | None = None
    # Destination bytes retrieved after sealed Sort/Copy (for assertions).
    last_file_bytes: dict[str, bytes] = field(default_factory=dict)
    last_destination_evidence: dict[str, Any] | None = None
    last_echo_capture: dict[str, Any] | None = None
    # Measured free_bytes variation vs stage-3 baseline (investigation only).
    last_reclaim_delta_bytes: int | None = None
    # Workspace parent created by this adapter after it was observed absent.
    owned_workspace_parent: str | None = None
    workspace_parent_events: list[dict[str, Any]] = field(default_factory=list)
    workspace_leaf_events: list[dict[str, Any]] = field(default_factory=list)
    # Paths whose creation failed with an unknown effect: never removed, and
    # cleanup verification fails while any is recorded.
    workspace_ownership_unestablished: list[str] = field(default_factory=list)
    # Reclamation diagnostics (``diagnose_reclamation`` only; never acceptance).
    reclamation_diagnostic_contract: bool = True
    reclamation_diagnostic_active: bool = False
    shell_rc_diagnostic_contract: bool = True
    shell_rc_diagnostic_active: bool = False
    shell_rc_sequence: str = ""
    shell_rc_execute_free_bytes: int | None = None
    shell_rc_cleanup_names: list[str] | None = None
    shell_rc_cleanup_list_error: str | None = None
    shell_rc_cleanup_enumeration_status: str | None = None
    shell_rc_case_artefact_ids: list[str] = field(default_factory=list)
    shell_rc_screen_health: dict[str, Any] | None = None
    last_shell_rc_reclamation: dict[str, Any] | None = None
    last_shell_rc_route: dict[str, Any] | None = None
    diagnostic: ReclamationDiagnosticRecorder | None = None
    diagnostic_artefacts: list[dict[str, Any]] = field(default_factory=list)
    diagnostic_routes: list[dict[str, Any]] = field(default_factory=list)
    diagnostic_retained: set[str] = field(default_factory=set)
    # Execution environment qualification (``qualify_execution_environment``).
    environment_qualification_contract: bool = True
    qualification_plan: str | None = None
    qualification_units: list[dict[str, Any]] = field(default_factory=list)
    qualification_summary: dict[str, Any] | None = None
    qualification_profile_assessment: dict[str, Any] | None = None
    diagnostic_schema: str = DIAGNOSTIC_SCHEMA
    qualified_environment_admission: dict[str, Any] | None = None
    application_ready_registry: ApplicationReadyBaselineRegistry = field(
        default_factory=ApplicationReadyBaselineRegistry
    )
    application_ready_record: dict[str, Any] | None = None
    application_ready_admission: ApplicationReadyBaselineAdmission | None = None
    application_ready_artefact: dict[str, Any] | None = None
    cold_stage3_memory: dict[str, int] | None = None
    # Current-run live Stage 3 reading (published only after runner verification).
    live_baseline_markers: dict[str, Any] | None = None
    _last_sysinfo: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        if self.registration is not None:
            self.expected_machine_id = self.registration.machine_id
        require_disposable_endpoint(
            host=self.host,
            port=self.port,
            roster=self.roster,
            machine_id=self.expected_machine_id,
            registration=self.registration,
        )
        if self.durable_artefact_root is None and self.registration is not None:
            self.durable_artefact_root = (
                Path(self.registration.authoritative_disposition_dir) / "artefacts"
            )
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

    registered_adapter_name: ClassVar[str] = "disposable_lifecycle"

    def _enforce_loopback_admission(self, *, pre_run: bool = False) -> None:
        self._before_contact(pre_run=pre_run)

    def _require_application_command(self, grant: Any, command: str, defn: Any) -> None:
        """Application commands are not the qualification-plan command set."""
        if grant.objective_id == COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE:
            if getattr(defn, "id", None) != ADMITTED_ECHO_APPLICATION_TEST_ID:
                raise TargetAdmissionError(
                    "application definition is not the admitted resident Echo "
                    f"workload under objective {grant.objective_id!r}"
                )
            if command != DISPOSABLE_ECHO_ROUTE_COMMAND:
                raise TargetAdmissionError(
                    f"command {command!r} is not the admitted resident Echo "
                    f"application under objective {grant.objective_id!r}"
                )
            if command in set(grant.qualification_commands):
                raise TargetAdmissionError(
                    f"qualification command {command!r} is not an application "
                    f"workload under objective {grant.objective_id!r}"
                )
        if command not in set(grant.allowed_commands):
            raise TargetAdmissionError(
                f"command {command!r} is not permitted under objective "
                f"{grant.objective_id!r} (allowed: {list(grant.allowed_commands)})"
            )

    def _require_qualified_echo_admission(self) -> None:
        """The live Echo objective cannot run as an unqualified historical lifecycle."""
        from atestframework.adapt.application_ready_baseline import (
            ApplicationReadyBaselineError,
            validate_qualified_environment_admission,
        )
        from atestframework.lifecycle.durable_artefacts import (
            DurableRetainedArtefactStore,
            decode_observation_payload,
        )
        from atestframework.adapt.live_baseline import (
            LIVE_BASELINE_DOMAIN,
            validate_live_markers,
        )
        from atestframework.qualification_plans import ADR0015_QUALIFICATION_PLAN
        from atestframework.qualification_profile import (
            PROFILE_ID,
            PROFILE_OPERATING_SYSTEM,
            PROFILE_ROUTE_ID,
        )

        binding = getattr(self, "registered_loopback_binding", None)
        if not is_genuine_binding(binding):
            raise TargetAdmissionError(
                "qualified Echo application requires a run-bound admission"
            )
        package = self.qualified_environment_admission
        if not package:
            raise TargetAdmissionError(
                "qualified environment admission is missing before the Echo "
                "application phase"
            )
        try:
            checked = validate_qualified_environment_admission(
                package, profile_id=PROFILE_ID
            )
        except ApplicationReadyBaselineError as exc:
            raise TargetAdmissionError(
                f"qualification admission is mismatched: {exc}"
            ) from exc
        evidence = checked["qualification_evidence"]
        if evidence.get("target_id") != binding.machine_id:
            raise TargetAdmissionError(
                "qualification admission target is foreign to the registered machine"
            )
        if evidence.get("objective_id") != binding.objective_id:
            raise TargetAdmissionError(
                "qualification admission objective is mismatched"
            )
        if evidence.get("session_id") != binding.session_id:
            raise TargetAdmissionError(
                "qualification admission session is stale"
            )
        if evidence.get("boot_id") != binding.session_id:
            raise TargetAdmissionError(
                "qualification admission boot identity is not the managed session"
            )
        if (
            evidence.get("operating_system") != PROFILE_OPERATING_SYSTEM
            or evidence.get("route_id") != PROFILE_ROUTE_ID
        ):
            raise TargetAdmissionError(
                "qualification admission route is not the admitted ADR-0015 profile"
            )
        run_id = str(evidence.get("run_id") or "")
        result_path = (
            Path(binding.authoritative_disposition_dir) / "runs" / run_id / "result.json"
        )
        try:
            result = json.loads(result_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise TargetAdmissionError(
                "qualification admission is mismatched: retained qualification "
                "result is missing"
            ) from exc
        stages = result.get("stages")
        stages_clean = (
            isinstance(stages, list)
            and len(stages) == 9
            and all(
                isinstance(stage, dict) and stage.get("status") == "completed"
                for stage in stages
            )
        )
        if (
            result.get("run_id") != run_id
            or result.get("functional") != "PASS"
            or result.get("infrastructure") != "COMPLETED"
            or result.get("cleanup") != "CLEAN"
            or result.get("tainted") is not False
            or result.get("evidence_completeness") != "COMPLETE"
            or result.get("messages")
            or not stages_clean
        ):
            raise TargetAdmissionError(
                "qualification admission is mismatched: retained qualification "
                "is not a complete clean pass"
            )
        try:
            store = DurableRetainedArtefactStore.load(
                Path(binding.authoritative_disposition_dir) / "artefacts" / run_id
            )
        except Exception as exc:  # noqa: BLE001
            raise TargetAdmissionError(
                "qualification admission is mismatched: qualification artefacts "
                f"could not be reloaded ({exc})"
            ) from exc
        profiles: list[tuple[dict[str, Any], dict[str, Any]]] = []
        live_payloads: list[dict[str, Any]] = []
        for item in store._records.values():
            try:
                decoded = decode_observation_payload(item.content)
            except Exception:  # noqa: BLE001
                continue
            if item.domain == LIVE_BASELINE_DOMAIN:
                live_payloads.append(decoded)
                continue
            if item.domain != "reclamation_diagnostic":
                continue
            artefact_binding = decoded.get("binding") or {}
            qualification = ((decoded.get("raw") or {}).get("qualification") or {})
            profile = qualification.get("profile_assessment") or {}
            if not profile:
                continue
            if (
                artefact_binding.get("run_id") != run_id
                or artefact_binding.get("target_id") != binding.machine_id
                or artefact_binding.get("session_id") != binding.session_id
                or artefact_binding.get("objective_id") != binding.objective_id
                or artefact_binding.get("verification_stage") != "cleanup"
            ):
                continue
            profiles.append((qualification, profile))
        if len(profiles) != 1:
            raise TargetAdmissionError(
                "qualification admission is mismatched: retained observations "
                "are not the cleanup-stage ADR-0015 qualification"
            )
        qualification, profile = profiles[0]
        cold = (profile.get("cold_start_comparison") or {}).get("cold")
        if (
            qualification.get("plan") != ADR0015_QUALIFICATION_PLAN
            or profile.get("verdict") != "ACCEPT"
            or profile.get("profile_id") != PROFILE_ID
            or evidence.get("initialisation") != profile.get("initialisation")
            or evidence.get("qualification") != profile.get("qualification")
            or evidence.get("framework_resources") != profile.get("framework_resources")
            or checked["cold_baseline"] != cold
        ):
            raise TargetAdmissionError(
                "qualification admission is mismatched: supplied qualification "
                "does not match the retained observations"
            )
        if len(live_payloads) != 1:
            raise TargetAdmissionError(
                "qualification admission is mismatched: retained cold baseline "
                "observation is missing"
            )
        sysinfo = (live_payloads[0].get("raw") or {}).get("sysinfo") or {}
        try:
            observed_cold = {
                "total_free": int(str(sysinfo["total_free"]).strip()),
                "chip_free": int(str(sysinfo["chip_free"]).strip()),
                "fast_free": int(str(sysinfo["fast_free"]).strip()),
            }
        except (KeyError, TypeError, ValueError) as exc:
            raise TargetAdmissionError(
                "qualification admission is mismatched: retained cold baseline "
                "observation is unreadable"
            ) from exc
        if observed_cold != cold:
            raise TargetAdmissionError(
                "qualification admission is mismatched: cold baseline does not "
                "match the retained resource observation"
            )
        provenance_path = (
            Path(binding.authoritative_disposition_dir)
            / "runs"
            / run_id
            / "evidence"
            / "live_baseline_admission.json"
        )
        try:
            sealed = json.loads(provenance_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise TargetAdmissionError(
                "qualification admission is mismatched: sealed cold-baseline "
                "provenance is missing"
            ) from exc
        provenance = checked["cold_baseline_provenance"]
        try:
            sealed_markers = validate_live_markers(sealed.get("markers"))
        except Exception as exc:  # noqa: BLE001
            raise TargetAdmissionError(
                "qualification admission is mismatched: sealed cold-baseline "
                f"provenance is not admitted ({exc})"
            ) from exc
        if (
            sealed.get("run_id") != provenance.get("run_id")
            or sealed.get("target_id") != provenance.get("target_id")
            or sealed.get("session_id") != provenance.get("session_id")
            or sealed.get("objective_id") != provenance.get("objective_id")
            or sealed.get("free_bytes") != provenance.get("free_bytes")
            or sealed_markers != provenance.get("markers")
            or sealed.get("free_bytes") != cold.get("total_free")
        ):
            raise TargetAdmissionError(
                "qualification admission is mismatched: cold-baseline provenance "
                "does not match the sealed Stage 3 admission"
            )

    def validate_run_scope(self, defn: Any) -> None:
        self._before_contact(pre_run=True)
        self.reclamation_diagnostic_active = False
        self.shell_rc_diagnostic_active = False
        self.shell_rc_sequence = ""
        self.qualification_plan = None
        execute_ops = tuple(getattr(defn, "execute", ()) or ()) if defn is not None else ()
        if any(op.op.lower() == SHELL_RC_OP for op in execute_ops):
            self._bind_shell_rc_scope(execute_ops)
        elif any(op.op.lower() == DIAGNOSTIC_OP for op in execute_ops):
            self._bind_diagnostic_scope(execute_ops)
        elif any(op.op.lower() == QUALIFICATION_OP for op in execute_ops):
            self._bind_qualification_scope(execute_ops)
        if self.last_session_receipt is not None and defn is not None:
            grant = self.last_session_receipt.objective_grant
            for op in execute_ops:
                if op.op.lower() == "observe_application_lifecycle":
                    cmd = str(op.args.get("command") or ORACLE_COMMAND_ABSOLUTE)
                    require_admitted_disposable_lifecycle_command(cmd)
                    self._require_application_command(grant, cmd, defn)
                    if grant.objective_id == COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE:
                        self._require_qualified_echo_admission()

    def _bind_shell_rc_scope(self, execute_ops: tuple[Operation, ...]) -> None:
        """Admit the three-case ``$RC`` sequence under an active grant.

        An inactive grant is refused. The live channel opens only when the
        switch is on, which it is for this objective on the proposed machine.
        Any other machine or objective is refused before contact. A controlled
        transport uses the same route without that channel.
        """
        receipt = self.last_session_receipt
        if receipt is None:
            raise TargetAdmissionError(
                "diagnose_shell_return_code requires a live ManagedSession "
                "admission receipt"
            )
        binding = getattr(self, "registered_loopback_binding", None)
        if not is_genuine_binding(binding):
            raise TargetAdmissionError(
                "diagnose_shell_return_code requires a genuine registered-target binding"
            )
        if getattr(binding, "machine_id", None) != self.expected_machine_id:
            raise TargetAdmissionError(
                "registered binding machine does not match the adapter target"
            )
        if getattr(binding, "session_id", "") != receipt.session_id:
            raise TargetAdmissionError(
                "binding session does not match the managed session"
            )
        if len(execute_ops) != 1:
            raise TargetAdmissionError(
                "diagnose_shell_return_code must be the only execute op"
            )
        op = execute_ops[0]
        sequence = op.args.get("sequence")
        if (
            op.op.lower() != SHELL_RC_OP
            or set(op.args) != {"sequence"}
            or sequence not in {SHELL_RC_SEQUENCE, INTERACTIVE_SEQUENCE_ID}
        ):
            raise TargetAdmissionError(
                "diagnose_shell_return_code sequence is not an admitted sequence"
            )
        if sequence == INTERACTIVE_SEQUENCE_ID:
            require_interactive_shell_rc_grant(receipt.objective_grant)
            require_interactive_shell_rc_binding(
                machine_id=self.expected_machine_id,
                session_id=receipt.session_id,
                managed_session=True,
                binding_genuine=True,
            )
            if self.controlled_transport is None:
                raise TargetAdmissionError(
                    "NATIVE_SHELL_INTERACTIVE_RETURN_CODE_DIAGNOSTIC is exhausted "
                    "and is not available for another live attempt"
                )
        else:
            require_shell_rc_grant(receipt.objective_grant)
            require_shell_rc_binding(
                machine_id=self.expected_machine_id,
                session_id=receipt.session_id,
                managed_session=True,
                binding_genuine=True,
            )
            if self.controlled_transport is None:
                raise TargetAdmissionError(
                    "NATIVE_SHELL_RETURN_CODE_CAPTURE_DIAGNOSTIC is exhausted "
                    "and is not available for another live attempt"
                )
        if (
            self.controlled_transport is None
            and SHELL_RC_DIAGNOSTIC_LIVE_CHANNEL_ENABLED is not True
        ):
            raise TargetAdmissionError(
                "native Shell return-code diagnostic live channel is not authorised"
            )
        self.shell_rc_sequence = sequence
        self.shell_rc_diagnostic_active = True
        self.lifecycle_objective_id = receipt.objective_grant.objective_id
        self.lifecycle_target_id = self.expected_machine_id
        self.lifecycle_session_id = receipt.session_id
        self.lifecycle_max_tolerance = ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES

    def _bind_diagnostic_scope(self, execute_ops: tuple[Operation, ...]) -> None:
        """Diagnostics run only under a live session whose grant names them.

        The Stage 8 reclaim check keeps the grant's tolerance, clamped to the
        framework maximum, exactly as a lifecycle run would.
        """
        receipt = self.last_session_receipt
        if receipt is None:
            raise TargetAdmissionError(
                "diagnose_reclamation requires a live ManagedSession admission receipt"
            )
        grant = receipt.objective_grant
        if len(execute_ops) != 1:
            raise TargetAdmissionError("diagnose_reclamation must be the only execute op")
        if DIAGNOSTIC_OP not in {p.lower() for p in grant.permitted_execute_ops}:
            raise TargetAdmissionError(
                f"diagnose_reclamation is not permitted under objective {grant.objective_id!r}"
            )
        command = str(execute_ops[0].args.get("command") or "")
        if command != AVAIL_COMMAND_ABSOLUTE or command not in set(grant.allowed_commands):
            raise TargetAdmissionError(
                f"diagnose_reclamation command {command!r} is not permitted under "
                f"objective {grant.objective_id!r}"
            )
        self.reclamation_diagnostic_active = True
        self.lifecycle_objective_id = grant.objective_id
        self.lifecycle_target_id = self.expected_machine_id
        self.lifecycle_session_id = receipt.session_id
        self.lifecycle_max_tolerance = min(
            int(grant.max_reclaim_tolerance_bytes), ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES
        )

    def _bind_qualification_scope(self, execute_ops: tuple[Operation, ...]) -> None:
        """Qualification runs one pre-registered plan whose every command is granted."""
        receipt = self.last_session_receipt
        if receipt is None:
            raise TargetAdmissionError(
                f"{QUALIFICATION_OP} requires a live ManagedSession admission receipt"
            )
        grant = receipt.objective_grant
        if len(execute_ops) != 1:
            raise TargetAdmissionError(f"{QUALIFICATION_OP} must be the only execute op")
        if QUALIFICATION_OP not in {p.lower() for p in grant.permitted_execute_ops}:
            raise TargetAdmissionError(
                f"{QUALIFICATION_OP} is not permitted under objective {grant.objective_id!r}"
            )
        plan = execute_ops[0].args.get("plan")
        if grant.objective_id == COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE:
            from atestframework.qualification_plans import ADR0015_QUALIFICATION_PLAN

            if plan != ADR0015_QUALIFICATION_PLAN:
                raise TargetAdmissionError(
                    f"qualification plan {plan!r} is not the admitted ADR-0015 plan "
                    f"{ADR0015_QUALIFICATION_PLAN!r}"
                )
        universe = grant.qualification_commands or grant.allowed_commands
        try:
            require_admitted_plan(plan, universe)
        except ValueError as exc:
            raise TargetAdmissionError(str(exc)) from exc
        self.qualification_plan = str(plan)
        self.diagnostic_schema = QUALIFICATION_SCHEMA
        self.reclamation_diagnostic_active = True
        self.lifecycle_objective_id = grant.objective_id
        self.lifecycle_target_id = self.expected_machine_id
        self.lifecycle_session_id = receipt.session_id
        self.lifecycle_max_tolerance = min(
            int(grant.max_reclaim_tolerance_bytes), ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES
        )

    def verify_authoritative_store(self, store: Any, *, ownership_id: str) -> None:
        if str(ownership_id) != str(self.expected_machine_id):
            raise TargetAdmissionError(
                f"disposition ownership mismatch: runner ownership_id {ownership_id!r} "
                f"must equal registered machine_id {self.expected_machine_id!r}"
            )
        binding = getattr(self, "registered_loopback_binding", None)
        if not is_genuine_binding(binding) or binding.machine_id != self.expected_machine_id:
            raise TargetAdmissionError(
                f"disposable lifecycle run for {self.expected_machine_id!r} is not "
                "bound to its authoritative disposition"
            )
        reg = self.registration
        if reg is None:
            reg = DisposableTargetRegistry().load(self.expected_machine_id)
            self.registration = reg
        verify_no_state_dir_bypass(reg, getattr(store, "root", None))

    def _before_contact(self, *, pre_run: bool = False) -> None:
        assert_adapter_disposable_identity(self)
        binding = getattr(self, "registered_loopback_binding", None)
        if binding is not None and getattr(binding, "machine_id", None) != self.expected_machine_id:
            raise AdapterError(
                f"run binding for {getattr(binding, 'machine_id', None)!r} does not "
                f"match adapter machine {self.expected_machine_id!r}"
            )
        receipt = require_registered_disposable_for_loopback(
            host=self.host,
            port=self.port,
            adapter_name=self.registered_adapter_name,
            binding=binding,
            allow_active_self_lock=True,
            pre_run_admission=pre_run,
        )
        assert receipt is not None
        self.registration = receipt.registration
        self.last_session_receipt = receipt
        if self.durable_artefact_root is None:
            self.durable_artefact_root = (
                receipt.authoritative_disposition_dir / "artefacts"
            )
            if self.lifecycle_run_id:
                self._use_run_artefact_store(self.lifecycle_run_id)

    def _use_run_artefact_store(self, run_id: str) -> None:
        """Retain under ``<artefacts>/<run_id>``, keeping what the run already retained there."""
        if self.durable_artefact_root is None:
            return
        root = Path(self.durable_artefact_root) / run_id
        current = getattr(self.artefact_store, "root", None)
        if current is not None and os.path.normcase(os.path.abspath(current)) == os.path.normcase(
            os.path.abspath(root)
        ):
            return
        if (root / "index.json").is_file():
            store = DurableRetainedArtefactStore.load(root)
        else:
            store = DurableRetainedArtefactStore(root=root)
        setattr(store, "require_semantic_payloads", True)
        self.artefact_store = store

    def probe_capabilities(self) -> CapabilitySet:
        return CapabilitySet(
            capabilities=frozenset(
                {
                    "lifecycle.application",
                    "obs.amiga_dos_command",
                    DIAGNOSTIC_CAPABILITY,
                    SHELL_RC_CAPABILITY,
                    QUALIFICATION_CAPABILITY,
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
        permitted_prepare_write_paths: tuple[str, ...] | frozenset[str] | None = None,
    ) -> None:
        binding = getattr(self, "registered_loopback_binding", None)
        receipt = self.last_session_receipt
        if is_genuine_binding(binding) and objective_id != binding.objective_id:
            raise TargetAdmissionError(
                f"lifecycle authorisation objective {objective_id!r} does not match "
                f"the run binding objective {binding.objective_id!r}"
            )
        if receipt is not None and int(max_reclaim_tolerance_bytes) > int(
            receipt.objective_grant.max_reclaim_tolerance_bytes
        ):
            raise TargetAdmissionError(
                f"lifecycle reclaim tolerance {max_reclaim_tolerance_bytes} exceeds the "
                f"registered objective's {receipt.objective_grant.max_reclaim_tolerance_bytes}"
            )
        self.lifecycle_run_id = run_id
        self.lifecycle_objective_id = objective_id
        # Durable evidence binds the sealed lifecycle identity. For registered
        # disposables that identity must be the verified machine_id already
        # sealed into LifecycleObjectiveAuthorisation — never inferred from a
        # logical workload id prefix.
        registered = getattr(self, "registration", None)
        if registered is not None and self.expected_machine_id:
            if target_id != self.expected_machine_id:
                raise TargetAdmissionError(
                    f"lifecycle bind target_id {target_id!r} does not match "
                    f"registered machine_id {self.expected_machine_id!r}"
                )
            self.lifecycle_target_id = self.expected_machine_id
        else:
            self.lifecycle_target_id = target_id
        self.lifecycle_session_id = session_id
        self.lifecycle_max_tolerance = max_reclaim_tolerance_bytes
        if permitted_prepare_write_paths is not None:
            self._workload_prepare_write_paths = frozenset(
                str(p) for p in permitted_prepare_write_paths
            )
        self._use_run_artefact_store(run_id)

    def seal_lifecycle_authorisation(self, defn: Any, *, target_id: str) -> Any:
        raise AdapterError(
            "disposable lifecycle adapter refuses adapter self-authorisation; "
            "supply LifecycleObjectiveAuthorisation externally"
        )

    def verified_session_acquisitions(self) -> list[VerifiedAcquisition]:
        items = list(self.pending_acquisitions)
        self.pending_acquisitions.clear()
        return items

    def read_resources(self) -> ResourceSnapshot:
        self._before_contact()
        return super().read_resources()

    def capture_baseline(self) -> BaselineSnapshot:
        self._before_contact()
        with self._with_helpers() as helpers:
            self._env()
            transport = self.controlled_transport
            opener = getattr(transport, "open_channel", None) if transport is not None else None
            if callable(opener):
                def _open_ch():
                    return opener()
            else:
                import sys as _sys

                _sys.path.insert(0, str(self.amigent_src))
                from amigent import safety
                from amigent.channel import AmigaChannel

                def _open_ch():
                    safety.resume(self.host)
                    ch = AmigaChannel(
                        self.roster,
                        self.port,
                        timeout=60.0,
                        key=self.key,
                        address=self.host,
                    )
                    ch.connect()
                    return ch

            try:
                runtime_obs = verify_disposable_runtime_environment(
                    open_channel_fn=_open_ch,
                    screen_text_fn=helpers["screen_text"],
                    ui_tree_fn=helpers["screen"].ui_tree,
                    list_dir_fn=helpers["list_dir"],
                    read_tasks_fn=self._read_tasks,
                )
            except Exception as exc:  # noqa: BLE001
                raise BaselineError(
                    f"disposable runtime/capability verification failed: {exc}"
                ) from exc
            self.last_runtime_verification = runtime_obs

        self.live_baseline_markers = None
        self._last_sysinfo = None
        snap = self.read_resources()
        # Historical integration runs keep their existing baseline contract.
        # The live objective, including its qualification phase, records the
        # controlled transport's sysinfo so a live Stage 3 reading can be sealed.
        needs_live_reading = (
            self.authorised_objective_id == COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE
            or self.authorised_objective_id in {SHELL_RC_OBJECTIVE, INTERACTIVE_OBJECTIVE_ID}
            or self.qualified_environment_admission is not None
            or self.qualification_plan is not None
        )
        if self._last_sysinfo is None and needs_live_reading:
            self._observe_controlled_sysinfo()
        reading = self._last_sysinfo
        self.baseline = BaselineSnapshot(
            free_bytes=snap.free_bytes,
            paths=tuple(sorted(self.paths)),
            owned_paths=tuple(sorted(self.owned_paths)),
            environment=self.environment,
            notes="disposable_lifecycle_winuae",
        )
        if reading is not None:
            self.cold_stage3_memory = self._memory_from_sysinfo(reading["sysinfo"])
            self._retain_live_baseline(reading, snap.free_bytes)
            if self.qualified_environment_admission is not None:
                self._establish_application_ready_baseline(reading)
        return self.baseline

    @staticmethod
    def _memory_from_sysinfo(info: dict[str, Any]) -> dict[str, int]:
        try:
            total = int(str(info["total_free"]).strip())
            chip = int(str(info["chip_free"]).strip())
            fast = int(str(info["fast_free"]).strip())
        except (KeyError, TypeError, ValueError) as exc:
            raise BaselineError(
                "application-ready sysinfo lacks total/chip/fast free-memory fields"
            ) from exc
        if total != chip + fast:
            raise BaselineError(
                "application-ready sysinfo total_free does not equal chip_free + fast_free"
            )
        return {"total_free": total, "chip_free": chip, "fast_free": fast}

    def _establish_application_ready_baseline(self, reading: dict[str, Any]) -> None:
        """Seal the fresh Stage 3 reading against the accepted same-session qualification."""
        package = self.qualified_environment_admission or {}
        evidence = package.get("qualification_evidence")
        binding = getattr(self, "registered_loopback_binding", None)
        run_id = bound_run_id(binding)
        if not run_id or not is_genuine_binding(binding):
            raise BaselineError("application-ready baseline requires a run-bound admission")
        if not isinstance(evidence, dict):
            raise BaselineError("qualified environment admission has no qualification evidence")
        for field, actual in (
            ("objective_id", binding.objective_id),
            ("target_id", binding.machine_id),
            ("session_id", binding.session_id),
        ):
            if evidence.get(field) != actual:
                raise BaselineError(
                    f"qualification evidence {field} does not match the application run"
                )
        record = build_application_ready_baseline_record(
            self._memory_from_sysinfo(reading["sysinfo"]),
            qualification_evidence=evidence,
            cold_baseline=package.get("cold_baseline") or {},
            observed_at=str(reading["observed_at"]),
            run_id=str(evidence.get("run_id") or ""),
            objective_id=binding.objective_id,
            target_id=binding.machine_id,
            operating_system=PROFILE_OPERATING_SYSTEM,
            route_id=PROFILE_ROUTE_ID,
            boot_id=str(evidence.get("boot_id") or ""),
            session_id=binding.session_id,
        )
        admission = self.application_ready_registry.establish(record)
        retained = self.artefact_store.retain(
            domain=APPLICATION_READY_BASELINE_DOMAIN,
            payload={
                "binding": {
                    "run_id": run_id,
                    "qualification_run_id": evidence["run_id"],
                    "objective_id": binding.objective_id,
                    "target_id": binding.machine_id,
                    "session_id": binding.session_id,
                    "verification_stage": "baseline",
                },
                "raw": {
                    "record": record,
                    "qualification_evidence": evidence,
                    "qualified_environment_admission": package,
                    "qualified_environment_admission_digest": package.get(
                        "content_digest"
                    ),
                },
                "semantic": {
                    "fresh_live_reading": True,
                    "profile_id": PROFILE_ID,
                    "application_ready_free_bytes": record["reading"]["total_free"],
                },
            },
        )
        self.application_ready_record = record
        self.application_ready_admission = admission
        self.application_ready_artefact = {
            "artefact_id": retained.artefact_id,
            "content_digest": retained.content_digest,
        }

    def application_ready_baseline_free_bytes(self) -> int | None:
        if self.application_ready_record is None:
            return None
        return int(self.application_ready_record["reading"]["total_free"])

    def _observe_sysinfo(self, info: dict[str, Any]) -> None:
        self._last_sysinfo = {"observed_at": live_utc_timestamp(), "sysinfo": dict(info)}

    def _observe_controlled_sysinfo(self) -> None:
        """Read Stage 3 sysinfo from the controlled transport when it supplies a channel.

        A live AmiGent measurement already records sysinfo inside ``read_resources``.
        The controlled transport's resource snapshot does not, so the same channel
        the diagnostic recorder uses supplies the reading.
        """
        transport = self.controlled_transport
        opener = getattr(transport, "open_channel", None) if transport is not None else None
        if not callable(opener):
            return
        channel = opener()
        try:
            info = channel.sysinfo()
        finally:
            closer = getattr(channel, "close", None)
            if callable(closer):
                try:
                    closer()
                except Exception:  # noqa: BLE001
                    pass
        if isinstance(info, dict):
            self._observe_sysinfo(info)

    def _retain_live_baseline(self, reading: dict[str, Any], free_bytes: int) -> None:
        """Durably retain the Stage 3 reading and describe it as current-run live.

        The runner publishes it as ``fictional: false`` only after verifying the
        binding, the managed session and this artefact independently.
        """
        binding = getattr(self, "registered_loopback_binding", None)
        run_id = bound_run_id(binding)
        if not run_id or not is_genuine_binding(binding):
            return
        _snap, observer = snapshot_from_sysinfo(reading["sysinfo"])
        self._use_run_artefact_store(run_id)
        record = self.artefact_store.retain(
            domain=LIVE_BASELINE_DOMAIN,
            payload=build_live_baseline_artefact(
                run_id=run_id,
                session_id=binding.session_id,
                target_id=binding.machine_id,
                objective_id=binding.objective_id,
                observer=observer,
                observed_at=reading["observed_at"],
                free_bytes=free_bytes,
                sysinfo=reading["sysinfo"],
            ),
        )
        self.live_baseline_markers = {
            "live_current_run_observation": True,
            "live_baseline_provenance_tier": LIVE_PROVENANCE_TIER,
            "live_baseline_provenance_source": LIVE_PROVENANCE_SOURCE,
            "live_baseline_run_id": run_id,
            "live_baseline_session_id": binding.session_id,
            "live_baseline_target_id": binding.machine_id,
            "live_baseline_observer": observer,
            "live_baseline_observed_at_utc": reading["observed_at"],
            "live_baseline_artefact_id": record.artefact_id,
            "live_baseline_content_digest": record.content_digest,
        }

    def public_baseline_metadata(self) -> dict[str, Any] | None:
        if self.live_baseline_markers is None:
            return None
        return {"fictional": False, "live": dict(self.live_baseline_markers)}

    def _with_helpers(self):
        """Bind channel helpers and always close the screen socket."""
        self._before_contact()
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
        diag = self._diagnostic_recorder() if self.reclamation_diagnostic_active else None
        if diag is not None:
            diag.full("P0_after_baseline")
            diag.series("P1_settling", 3, 5.0)
        with self._with_helpers() as helpers:
            for op in ops:
                name = op.op.lower()
                if name == "mkdir":
                    path = _norm(str(op.args["path"]))
                    if path != DISPOSABLE_LIFECYCLE_SESSION_PATH:
                        raise AdapterError(
                            f"refusing prepare mkdir of unauthorised path {path}"
                        )
                    if path in self.owned_paths:
                        raise AdapterError(f"refusing duplicate prepare of {path}")
                    # AmigaDOS MakeDir is not mkdir -p. Each directory becomes owned
                    # only when observed absent and then created here; nothing is
                    # created while ownership cannot be established.
                    self._acquire_workspace_parent(helpers)
                    if diag is not None:
                        diag.light("P2_after_parent")
                    self._acquire_workspace_leaf(helpers, path)
                    if diag is not None:
                        diag.light("P3_after_leaf_mkdir")
                    marker = path + _MARKER_NAME
                    try:
                        helpers["put_bytes"](_MARKER_BYTES, marker)
                    except Exception as exc:  # noqa: BLE001
                        # AdapterError routes the runner to the authorised cleanup of
                        # what this run has already acquired.
                        raise AdapterError(
                            f"workspace marker write failed after acquiring {path}: {exc}"
                        ) from exc
                    if diag is not None:
                        diag.light("P4_after_marker_put")
                    self.paths.add(marker)
                    self.owned_paths.add(marker)
                    self.allocations[marker] = len(_MARKER_BYTES)
                    self.scratch_used_bytes += len(_MARKER_BYTES)
                    record = self.artefact_store.retain(
                        domain="filesystem",
                        payload={
                            "binding": (
                                self._shell_rc_evidence_binding(
                                    VerificationStage.EXECUTE.value
                                )
                                if self.shell_rc_diagnostic_active
                                else self._binding_dict(VerificationStage.EXECUTE.value)
                            ),
                            "raw": {
                                "event": "acquisition",
                                "path": path,
                                "marker": marker,
                                "marker_bytes": len(_MARKER_BYTES),
                                "authorised_op": "mkdir",
                                "observed_at": _utc_now(),
                                "presence_status": "present",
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
                    continue
                if name == "write":
                    if DISPOSABLE_LIFECYCLE_SESSION_PATH not in self.owned_paths:
                        raise AdapterError(
                            "prepare write requires prior mkdir of the session path"
                        )
                    raw_path = str(op.args.get("path", ""))
                    try:
                        path = require_admitted_prepare_write_path(
                            raw_path,
                            allowed_paths=getattr(
                                self, "_workload_prepare_write_paths", None
                            ),
                        )
                    except ValueError as exc:
                        raise AdapterError(str(exc)) from exc
                    if path.endswith(_MARKER_NAME) or path == (
                        DISPOSABLE_LIFECYCLE_SESSION_PATH + _MARKER_NAME
                    ):
                        raise AdapterError(
                            f"refusing prepare write that collides with ownership marker: {path}"
                        )
                    if path in self.owned_paths or path in self.paths:
                        raise AdapterError(f"refusing duplicate prepare write of {path}")
                    if "data_hex" in op.args:
                        try:
                            data = bytes.fromhex(str(op.args["data_hex"]))
                        except ValueError as exc:
                            raise AdapterError(
                                f"prepare write data_hex is invalid for {path}"
                            ) from exc
                    else:
                        data = str(op.args.get("data", "")).encode("iso-8859-1")
                    if self.scratch_used_bytes + len(data) > max_scratch_bytes:
                        raise AdapterError(
                            f"prepare write of {path} exceeds max_scratch_bytes"
                        )
                    try:
                        helpers["put_bytes"](data, path)
                    except Exception as exc:  # noqa: BLE001
                        # Do not claim ownership or scratch for a failed write.
                        raise AdapterError(
                            f"prepare write failed for {path}: {exc}"
                        ) from exc
                    self.paths.add(path)
                    self.owned_paths.add(path)
                    self.allocations[path] = len(data)
                    self.scratch_used_bytes += len(data)
                    try:
                        record = self.artefact_store.retain(
                            domain="filesystem",
                            payload={
                                "binding": self._binding_dict(
                                    VerificationStage.EXECUTE.value
                                ),
                                "raw": {
                                    "event": "fixture_write",
                                    "path": path,
                                    "bytes": len(data),
                                    "content_digest": hashlib.sha256(data).hexdigest(),
                                    "data_hex": data.hex(),
                                    "authorised_op": "write",
                                    "observed_at": _utc_now(),
                                    "presence_status": "present",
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
                                authorised_op="write",
                            )
                        )
                    except Exception as exc:  # noqa: BLE001
                        raise AdapterError(
                            f"prepare write evidence retention failed for {path}: {exc}"
                        ) from exc
                    if diag is not None:
                        diag.light("P4b_after_fixture_write")
                    continue
                raise AdapterError(
                    "disposable lifecycle prepare admits mkdir and write only"
                )
        out: dict[str, Any] = {
            "phase": "prepare",
            "paths": sorted(self.paths),
            "owned_paths": sorted(self.owned_paths),
            # Cached from the Stage 3 baseline read; prepare takes no fresh reading.
            "free_bytes": self.free_bytes,
            "workspace_parent": self._workspace_parent_summary(),
        }
        if diag is not None:
            diag.full("P5_after_prepare")
            out["reclamation_diagnostic"] = self._retain_diagnostic_stage("prepare")
        return out

    def _acquire_workspace_parent(self, helpers: dict[str, Any]) -> None:
        if self.owned_workspace_parent is not None:
            return
        event: dict[str, Any] = {"event": "acquire", "path": _WORKSPACE_PARENT, "observed_at": _utc_now()}
        self.workspace_parent_events.append(event)
        volume, parent_name = _WORKSPACE_PARENT.split(":", 1)
        try:
            present = _directory_present(helpers["list_dir"], volume + ":", parent_name)
        except _OwnershipUnavailable as exc:
            event["outcome"] = "refused_ownership_unavailable"
            event["error"] = str(exc)
            raise AdapterError(
                f"refusing prepare before mutation: ownership of {_WORKSPACE_PARENT} "
                f"cannot be established ({exc})"
            ) from exc
        if present:
            event["outcome"] = "pre_existing_not_owned"
            return
        try:
            helpers["mkdir"](_WORKSPACE_PARENT)
        except Exception as exc:  # noqa: BLE001
            event["outcome"] = "mkdir_failed_ownership_unestablished"
            event["error"] = str(exc)
            self.workspace_ownership_unestablished.append(_WORKSPACE_PARENT)
            raise AdapterError(
                f"workspace parent {_WORKSPACE_PARENT} creation failed; its presence "
                f"and ownership are unestablished ({exc})"
            ) from exc
        event["outcome"] = "created_owned"
        self.owned_workspace_parent = _WORKSPACE_PARENT

    def _acquire_workspace_leaf(self, helpers: dict[str, Any], path: str) -> None:
        leaf = path.rstrip("/")
        parent, name = leaf.rsplit("/", 1) if "/" in leaf else leaf.split(":", 1)
        event: dict[str, Any] = {"event": "acquire", "path": leaf, "observed_at": _utc_now()}
        self.workspace_leaf_events.append(event)
        if self.owned_workspace_parent is not None:
            # Created empty by this run just now.
            event["absence_basis"] = "parent_created_by_run"
        else:
            try:
                present = _directory_present(helpers["list_dir"], parent, name)
            except _OwnershipUnavailable as exc:
                event["outcome"] = "refused_ownership_unavailable"
                event["error"] = str(exc)
                raise AdapterError(
                    f"refusing prepare before mutation: ownership of {leaf} "
                    f"cannot be established ({exc})"
                ) from exc
            if present:
                event["outcome"] = "refused_pre_existing"
                raise AdapterError(
                    f"refusing prepare: {leaf} already exists and is not owned by this run"
                )
            event["absence_basis"] = "observed_absent"
        try:
            helpers["mkdir"](leaf)
        except Exception as exc:  # noqa: BLE001
            event["outcome"] = "mkdir_failed_ownership_unestablished"
            event["error"] = str(exc)
            self.workspace_ownership_unestablished.append(leaf)
            raise AdapterError(
                f"workspace {leaf} creation failed; its presence and ownership "
                f"are unestablished ({exc})"
            ) from exc
        event["outcome"] = "created_owned"
        self.paths.add(path)
        self.owned_paths.add(path)

    def _leaf_created_by_run(self, path: str) -> bool:
        leaf = path.rstrip("/")
        return any(
            e.get("path") == leaf and e.get("outcome") == "created_owned"
            for e in self.workspace_leaf_events
        )

    def _release_workspace_parent(self, helpers: dict[str, Any]) -> None:
        parent = self.owned_workspace_parent
        if parent is None:
            return
        event: dict[str, Any] = {"event": "release", "path": parent, "observed_at": _utc_now()}
        try:
            entries = list(helpers["list_dir"](parent))
        except Exception as exc:  # noqa: BLE001
            event["outcome"] = "retained_listing_failed"
            event["error"] = str(exc)
            self.workspace_parent_events.append(event)
            return
        if entries:
            event["outcome"] = "retained_not_empty"
            event["entries"] = sorted(
                str(e.get("name") if isinstance(e, dict) else e) for e in entries
            )
            self.workspace_parent_events.append(event)
            return
        helpers["delete"](parent)
        self.owned_workspace_parent = None
        event["outcome"] = "removed"
        self.workspace_parent_events.append(event)

    def _workspace_parent_summary(self) -> dict[str, Any]:
        return {
            "path": _WORKSPACE_PARENT,
            "owned": self.owned_workspace_parent is not None,
            "events": [dict(e) for e in self.workspace_parent_events],
            "leaf_events": [dict(e) for e in self.workspace_leaf_events],
            "ownership_unestablished": list(self.workspace_ownership_unestablished),
        }

    def _open_diag_channel(self) -> Any:
        self._before_contact()
        self._contact_count += 1
        transport = self.controlled_transport
        opener = getattr(transport, "open_channel", None) if transport is not None else None
        if callable(opener):
            channel = opener()
            if channel is None:
                raise CommunicationsError(
                    "controlled transport open_channel returned nothing"
                )
            return channel
        self._env()
        import sys as _sys

        _sys.path.insert(0, str(self.amigent_src))
        from amigent import safety
        from amigent.channel import AmigaChannel

        safety.resume(self.host)
        ch = AmigaChannel(
            self.roster, self.port, timeout=60.0, key=self.key, address=self.host
        )
        try:
            ch.connect()
        except Exception as exc:  # noqa: BLE001
            raise CommunicationsError(f"diagnostic channel failed: {exc}") from exc
        return ch

    def _diagnostic_recorder(self) -> ReclamationDiagnosticRecorder:
        if self.diagnostic is None:
            run_id = bound_run_id(getattr(self, "registered_loopback_binding", None))
            if not run_id:
                raise AdapterError("reclamation diagnostics require a run-bound admission")
            self.lifecycle_run_id = run_id
            self._use_run_artefact_store(run_id)
            secrets = tuple(
                s for s in (str(self.key or "").encode("iso-8859-1", "ignore"),) if s
            )
            self.diagnostic = ReclamationDiagnosticRecorder(
                open_channel=self._open_diag_channel, secrets=secrets
            )
        return self.diagnostic

    def _retain_diagnostic_stage(self, stage: str) -> dict[str, Any]:
        """Durably retain this stage's observations before any later verdict."""
        diag = self.diagnostic
        assert diag is not None
        baseline_free = self.baseline.free_bytes if self.baseline is not None else None
        labels = sorted(set(diag.observations) - self.diagnostic_retained)
        self.diagnostic_retained.update(labels)
        raw: dict[str, Any] = {
            "schema": self.diagnostic_schema,
            "stage": stage,
            "diagnostic_only": True,
            "baseline_free_bytes": baseline_free,
            "samples": list(diag.samples),
            "observations": {k: diag.observations[k] for k in labels},
            "routes": list(self.diagnostic_routes),
            "workspace_parent": self._workspace_parent_summary(),
        }
        if self.qualification_plan is not None:
            raw["qualification"] = {
                "plan": self.qualification_plan,
                "units": list(self.qualification_units),
                "summary": self.qualification_summary,
                "profile_assessment": self.qualification_profile_assessment,
            }
        payload = {
            "binding": self._binding_dict(stage),
            "raw": raw,
            "semantic": {
                "diagnostic_only": True,
                "acceptance_result": False,
                "observations": labels,
            },
        }
        record = self.artefact_store.retain(
            domain="reclamation_diagnostic", payload=payload
        )
        ref = {
            "stage": stage,
            "artefact_id": record.artefact_id,
            "content_digest": record.content_digest,
        }
        self.diagnostic_artefacts.append(ref)
        return {
            "schema": self.diagnostic_schema,
            "diagnostic_only": True,
            "stage": stage,
            "artefacts": list(self.diagnostic_artefacts),
            "timeline": memory_timeline(diag.samples, baseline_free),
        }

    def _route_checkpoint(self, cycle: str):
        diag = self.diagnostic

        def checkpoint(label: str) -> None:
            if diag is not None:
                diag.light(f"{cycle}:{label}")

        return checkpoint

    def _run_diagnostic_execute(self, command: str) -> dict[str, Any]:
        """Instrumented workload: cold route, then warm route, both recorded."""
        diag = self._diagnostic_recorder()
        diag.series("E0_interference", 3, 0.0)
        diag.full("E1_observation_only")
        diag.light("E2_after_observation_only")
        routes = []
        for cycle in ("cold", "warm"):
            route = self._run_route(command, checkpoint=self._route_checkpoint(cycle))
            entry = {
                "cycle": cycle,
                "outcome": route.outcome,
                "reason": route.reason,
                "rc": route.rc,
                "oracle_ok": route.oracle_ok,
                "oracle_detail": route.oracle_detail,
                "steps": list(route.steps),
            }
            self.diagnostic_routes.append(entry)
            routes.append(route)
            diag.full(f"E3_after_{cycle}_route")
            if route.outcome != "PASS" or route.rc != 0:
                break
        self.last_route = routes[-1]
        self.last_output = routes[0].normalised_stdout or ""
        self.last_rc = routes[-1].rc
        summary = self._retain_diagnostic_stage("execute")
        failed = [r for r in routes if r.outcome != "PASS" or r.rc != 0]
        if failed or len(routes) != 2:
            raise AdapterError(
                f"reclamation diagnostic workload incomplete: "
                f"{[(r.outcome, r.rc, r.reason) for r in routes]}"
            )
        return {
            "phase": "execute",
            "output": self.last_output,
            "rc": self.last_rc,
            "paths": sorted(self.paths),
            "owned_paths": sorted(self.owned_paths),
            "free_bytes": self.free_bytes,
            "reclamation_diagnostic": summary,
        }

    def _run_requester_step(self, kind: str, label: str) -> dict[str, Any]:
        """Sequence A or B over one screen link; nothing outside the guard is sent."""
        helpers = self._bind_channel_helpers()
        screen = helpers["screen"]
        mark = self._route_checkpoint(label)
        try:
            tools = self._screen_tools(screen)
            ui = guarded_requester_ui(
                ui_tree=screen.ui_tree,
                menu_select=tools["menu_select"],
                type_text=screen.type_text,
                key=screen.press,
                click=screen.click,
                screen_text=helpers["screen_text"],
                activate_workbench=tools["activate_workbench"],
            )
            runner = run_requester_cancel if kind == "A" else run_requester_command
            ev = runner(ui, mark)
        finally:
            try:
                screen.close()
            except Exception:  # noqa: BLE001
                pass
        return {"outcome": ev.outcome, "reason": ev.reason, "events": list(ev.events)}

    def _run_qualification_execute(self, plan: str) -> dict[str, Any]:
        """Run every step of one pre-registered plan, measuring before and after each."""
        diag = self._diagnostic_recorder()
        diag.series("E0_interference", 3, 0.0)
        previous = "E1_observation_only"
        diag.full(previous)
        baseline_free = self.baseline.free_bytes if self.baseline is not None else None
        halted: str | None = None
        for index, step in enumerate(parse_plan(plan), start=1):
            if step.kind == "C":
                token = f"C:{step.shell}:{step.cycles}"
            elif step.kind == "I":
                token = f"I:{step.shell}"
            else:
                token = step.kind
            count = step.cycles if step.kind in {"I", "C"} else 1
            for cycle in range(1, count + 1):
                label = f"Q{index}{step.kind}" + (f"{cycle}" if step.kind == "C" else "")
                unit: dict[str, Any] = {
                    "label": label,
                    "step": token,
                    "step_index": index,
                    "cycle": cycle if step.kind in {"I", "C"} else None,
                    "initialisation": step.kind == "I",
                    "before": previous,
                }
                if step.kind in {"A", "B"}:
                    unit.update(self._run_requester_step(step.kind, label))
                else:
                    route = self._run_route(
                        RESIDENT_COMMAND if step.kind == "R" else SHELL_WORKLOAD_COMMAND,
                        checkpoint=self._route_checkpoint(label),
                        shell_open_command=(
                            step.shell_open_command
                            if step.kind in {"I", "C"} and step.shell != "newshell"
                            else None
                        ),
                        diagnostic_command=step.kind == "R",
                    )
                    unit.update(
                        {
                            "outcome": route.outcome,
                            "reason": route.reason,
                            "rc": route.rc,
                            "oracle_ok": route.oracle_ok,
                            "oracle_detail": route.oracle_detail,
                            "steps": list(route.steps),
                        }
                    )
                    if step.kind == "R":
                        unit["stdout_raw"] = route.stdout_raw
                    self.last_route = route
                diag.series(f"{label}_settle", 3, 2.0)
                previous = f"{label}_after"
                diag.full(previous)
                unit["after"] = previous
                self.qualification_units.append(unit)
                if unit.get("outcome") != "PASS":
                    halted = f"{label}: {unit.get('outcome')} {unit.get('reason')}"
                elif step.kind in {"I", "C"} and (
                    unit.get("rc") != 0 or not unit.get("oracle_ok")
                ):
                    halted = f"{label}: workload rc={unit.get('rc')} oracle={unit.get('oracle_ok')}"
                else:
                    now = memory_of(diag.observations.get(previous))
                    if (
                        baseline_free is not None
                        and now is not None
                        and now["total_free"] < baseline_free - MEMORY_SAFETY_MARGIN_BYTES
                    ):
                        halted = f"{label}: free memory below the safety margin"
                    elif (
                        step.kind == "I"
                        and plan == "Q-amigaos31-a4000-workbench-newshell"
                    ):
                        initialisation = assess_initialisation(
                            memory_of(
                                diag.observations.get("E1_observation_only")
                            ),
                            now,
                        )
                        unit["profile_assessment"] = initialisation
                        if initialisation.get("verdict") != "ACCEPT":
                            halted = (
                                f"{label}: initialisation profile rejected "
                                f"({initialisation.get('reason') or 'profile mismatch'})"
                            )
                        else:
                            initial_resources = assess_framework_resources(
                                [
                                    self._framework_resource_observation(
                                        unit, diag.observations
                                    )
                                ]
                            )
                            unit["framework_resource_assessment"] = (
                                initial_resources
                            )
                            if initial_resources.get("verdict") != "ACCEPT":
                                halted = (
                                    f"{label}: initialisation framework resource "
                                    f"assessment rejected "
                                    f"({'; '.join(initial_resources.get('failures') or [])})"
                                )
                    if (
                        halted is None
                        and step.kind == "C"
                        and plan == "Q-amigaos31-a4000-workbench-newshell"
                    ):
                        cycle_units = [
                            item
                            for item in self.qualification_units
                            if str(item.get("label", "")).startswith("Q2C")
                        ]
                        cycle_stability = evaluate_stability(
                            memory_of(
                                diag.observations.get("E1_observation_only")
                            )
                            if not any(
                                item.get("label") == "Q1I"
                                for item in self.qualification_units
                            )
                            else memory_of(
                                diag.observations.get("Q1I_after")
                            ),
                            [
                                memory_of(
                                    diag.observations.get(str(item.get("after")))
                                )
                                for item in cycle_units
                            ],
                            tolerance=ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
                        )
                        cycle_resources = assess_framework_resources(
                            [
                                self._framework_resource_observation(
                                    unit, diag.observations
                                )
                            ]
                        )
                        unit["cycle_stability"] = cycle_stability
                        unit["framework_resource_assessment"] = cycle_resources
                        self._retain_diagnostic_stage(f"execute:{label}")
                        if cycle_stability.get("verdict") != "STABLE":
                            halted = (
                                f"{label}: qualification cycle stability rejected "
                                f"({'; '.join(cycle_stability.get('failures') or [])})"
                            )
                        elif cycle_resources.get("verdict") != "ACCEPT":
                            halted = (
                                f"{label}: framework resource assessment rejected "
                                f"({'; '.join(cycle_resources.get('failures') or [])})"
                            )
                if halted:
                    break
            if halted:
                break
        self.qualification_summary = summarise_qualification(
            self.qualification_units, diag.observations
        )
        self.qualification_summary["plan"] = plan
        self.qualification_summary["halted"] = halted
        self.last_output = ""
        self.last_rc = 0 if halted is None else None
        summary = self._retain_diagnostic_stage("execute")
        if halted is not None:
            raise AdapterError(f"qualification plan {plan!r} halted: {halted}")
        return {
            "phase": "execute",
            "output": self.last_output,
            "rc": self.last_rc,
            "paths": sorted(self.paths),
            "owned_paths": sorted(self.owned_paths),
            "free_bytes": self.free_bytes,
            "environment_qualification": summary,
        }

    def _screen_tools(self, screen: Any) -> dict[str, Any]:
        """Menu selection, task listing and Workbench activation over one screen link."""

        def menu_select(path: str) -> str:
            parts = [p.strip().lower() for p in path.split("/") if p.strip()]
            entries = screen.menus()

            def find(kind, prefix, name):
                hits = [
                    e
                    for e in entries
                    if e["kind"] == kind
                    and e["path"][: len(prefix)] == prefix
                    and e["text"].strip().lower() == name
                ]
                hits = hits or [
                    e
                    for e in entries
                    if e["kind"] == kind
                    and e["path"][: len(prefix)] == prefix
                    and e["text"].strip().lower().startswith(name)
                ]
                if not hits:
                    raise AdapterError(f"no menu entry {name!r}")
                return hits[0]

            chain = []
            prefix: list = []
            for kind, name in zip(("menu", "item", "sub"), parts):
                entry = find(kind, prefix, name)
                if not entry["enabled"]:
                    raise AdapterError(f"{entry['text']!r} disabled")
                chain.append(entry)
                prefix = entry["path"]
            if len(chain) < 2:
                raise AdapterError("need menu/item")

            def centre(entry: dict) -> tuple[int, int]:
                return (
                    int(entry["x"]) + max(1, int(entry["w"]) // 2),
                    int(entry["y"]) + max(1, int(entry["h"]) // 2),
                )

            screen.move(*centre(chain[0]))
            time.sleep(0.05)
            screen.button("right", True)
            time.sleep(0.15)
            for entry in chain[1:]:
                screen.move(*centre(entry))
                time.sleep(0.15)
            screen.button("right", False)
            return " / ".join(e["text"] for e in chain)

        def tasks() -> list[str]:
            self._env()
            import sys as _sys

            _sys.path.insert(0, str(self.amigent_src))
            from amigent import safety
            from amigent.channel import AmigaChannel

            safety.resume(self.host)
            chn = AmigaChannel(
                self.roster,
                self.port,
                timeout=30.0,
                key=self.key,
                address=self.host,
            )
            chn.connect()
            try:
                rows = chn.tasks()
                return [str(r) for r in (rows or [])]
            finally:
                try:
                    chn.close()
                except Exception:  # noqa: BLE001
                    pass

        def activate_workbench() -> None:
            tree = screen.ui_tree()
            for w in tree if isinstance(tree, list) else []:
                if (
                    isinstance(w, dict)
                    and w.get("kind") == "window"
                    and "workbench" in str(w.get("title", "")).lower()
                ):
                    screen.click(
                        int(w["x"]) + max(40, int(w["w"]) // 2),
                        int(w["y"]) + 8,
                        "left",
                        False,
                    )
                    time.sleep(0.3)
                    break

        return {
            "menu_select": menu_select,
            "tasks": tasks,
            "activate_workbench": activate_workbench,
        }

    def _run_controlled_route(
        self,
        command: str,
        checkpoint: Any,
        *,
        shell_open_command: str | None,
        diagnostic_command: bool,
        run_echo_shell_route: Any,
    ):
        """Real Shell route over the controlled transport, without a live channel."""
        helpers = self._bind_channel_helpers()
        if checkpoint is not None:
            checkpoint("R0_screen_link_open")
        screen = helpers["screen"]
        tasks_fn = getattr(self.controlled_transport, "tasks", None)
        poll = getattr(self.controlled_transport, "poll_seconds", 4.0)

        def tasks() -> list[str]:
            if not callable(tasks_fn):
                raise AdapterError(
                    "controlled transport tasks() is required for disposable "
                    "Shell termination observation"
                )
            rows = tasks_fn()
            if not isinstance(rows, list):
                raise AdapterError("controlled transport tasks() did not return a list")
            return [str(row) for row in rows]

        chosen_open = shell_open_command
        if chosen_open is None:
            try:
                names = {
                    str(entry.get("name") if isinstance(entry, dict) else entry).lower()
                    for entry in list(helpers["list_dir"]("C:"))
                }
            except Exception:  # noqa: BLE001
                names = set()
            chosen_open = "NewShell" if "newshell" not in names else "C:NewShell"
        try:
            return run_echo_shell_route(
                command=command,
                list_dir=helpers["list_dir"],
                mkdir=helpers["mkdir"],
                put_bytes=helpers["put_bytes"],
                delete=helpers["delete"],
                ui_tree=screen.ui_tree,
                screen_text=helpers["screen_text"],
                type_text=screen.type_text,
                key=screen.press,
                read_text=helpers["read_text"],
                get_bytes=helpers.get("get_bytes"),
                menus=getattr(screen, "menus", None),
                menu_select=getattr(screen, "menu_select", None),
                move=getattr(screen, "move", None),
                button=getattr(screen, "button", None),
                click=screen.click,
                tasks=tasks,
                require_shell_task_termination=True,
                poll_seconds=float(poll),
                allow_disposable_utilities=True,
                checkpoint=checkpoint,
                shell_open_command=chosen_open,
                diagnostic_command=diagnostic_command,
            )
        finally:
            closer = getattr(screen, "close", None)
            if callable(closer):
                try:
                    closer()
                except Exception:  # noqa: BLE001
                    pass

    def _run_route(
        self,
        command: str,
        checkpoint: Any = None,
        *,
        shell_open_command: str | None = None,
        diagnostic_command: bool = False,
    ):
        """Disposable path: Echo Shell-route with Shell task-termination capability.

        A controlled transport uses the same route and the same admission gate.
        It does not open an AmiGent channel and it does not replace this adapter
        with the parent Echo execute path.
        """
        from atestframework.adapt.amigent.echo_shell_route_runner import (
            run_echo_shell_route,
        )

        if self.controlled_transport is not None:
            return self._run_controlled_route(
                command,
                checkpoint,
                shell_open_command=shell_open_command,
                diagnostic_command=diagnostic_command,
                run_echo_shell_route=run_echo_shell_route,
            )

        helpers = self._bind_channel_helpers()
        if checkpoint is not None:
            checkpoint("R0_screen_link_open")
        screen = helpers["screen"]
        list_dir = helpers["list_dir"]
        mkdir = helpers["mkdir"]
        put_bytes = helpers["put_bytes"]
        delete = helpers["delete"]
        read_text = helpers["read_text"]
        screen_text = helpers["screen_text"]
        tools = self._screen_tools(screen)
        menu_select = tools["menu_select"]
        tasks = tools["tasks"]

        try:
            tools["activate_workbench"]()
            return run_echo_shell_route(
                command=command,
                list_dir=list_dir,
                mkdir=mkdir,
                put_bytes=put_bytes,
                delete=delete,
                ui_tree=screen.ui_tree,
                screen_text=screen_text,
                type_text=screen.type_text,
                key=screen.press,
                read_text=read_text,
                get_bytes=helpers.get("get_bytes"),
                menus=screen.menus,
                menu_select=menu_select,
                move=screen.move,
                button=screen.button,
                click=screen.click,
                tasks=tasks,
                require_shell_task_termination=True,
                poll_seconds=90.0,
                allow_disposable_utilities=True,
                checkpoint=checkpoint,
                shell_open_command=shell_open_command,
                diagnostic_command=diagnostic_command,
            )
        finally:
            try:
                screen.close()
            except Exception:  # noqa: BLE001
                pass

    def _shell_rc_evidence_binding(self, stage: str) -> dict[str, str]:
        """Bind one diagnostic artefact to the active run, or refuse retention.

        The baseline path already reads ``bound_run_id``. Case and aggregate
        retention must use that same run, session, machine and objective.
        A missing or different identity is not stored with an empty run id.
        """
        binding = getattr(self, "registered_loopback_binding", None)
        run_id = bound_run_id(binding)
        if not is_genuine_binding(binding) or not run_id:
            raise AdapterError(
                "shell return-code evidence requires the active bound run"
            )
        if binding.objective_id not in {SHELL_RC_OBJECTIVE, INTERACTIVE_OBJECTIVE_ID}:
            raise AdapterError(
                "shell return-code evidence objective does not match the diagnostic"
            )
        expected = {
            "run_id": run_id,
            "objective_id": binding.objective_id,
            "target_id": binding.machine_id,
            "session_id": binding.session_id,
        }
        actual = {
            "run_id": run_id,
            "objective_id": self.lifecycle_objective_id,
            "target_id": self.lifecycle_target_id,
            "session_id": self.lifecycle_session_id,
        }
        if actual != expected:
            raise AdapterError(
                "shell return-code evidence identity does not match the active binding"
            )
        self.lifecycle_run_id = run_id
        self._use_run_artefact_store(run_id)
        return {**expected, "verification_stage": stage}

    def _shell_rc_runner(self):
        if self.shell_rc_sequence == INTERACTIVE_SEQUENCE_ID:
            return run_interactive_shell_rc_route
        return run_shell_rc_shell_route

    def _retain_shell_rc_case(self, case: dict[str, Any], captures: dict[str, Any]) -> str:
        """Retain one case before the route starts the next command."""
        binding = self._shell_rc_evidence_binding(VerificationStage.EXECUTE.value)
        record = self.artefact_store.retain(
            domain="filesystem",
            payload={
                "binding": binding,
                "raw": {
                    "event": "shell_rc_case",
                    "case": case,
                    "captures": captures,
                    "observed_at": _utc_now(),
                },
                "semantic": {
                    "diagnostic_only": True,
                    "acceptance_result": False,
                    "case_id": case.get("case_id"),
                    "command": case.get("command"),
                    "provenance": case.get("provenance"),
                },
            },
        )
        self.shell_rc_case_artefact_ids.append(record.artefact_id)
        return record.artefact_id

    def _run_shell_rc_route(self) -> dict[str, Any]:
        """Run the three-case route on the admitted channel helpers.

        A controlled transport and a live AmiGent channel both call
        ``run_shell_rc_shell_route``. Each completed case is retained before
        the next command. The live channel is the proposed machine only.
        """
        if self.controlled_transport is not None:
            helpers = self._bind_channel_helpers()
            screen = helpers["screen"]
            tasks_fn = getattr(self.controlled_transport, "tasks", None)
            poll = getattr(self.controlled_transport, "poll_seconds", 4.0)
            settle = getattr(self.controlled_transport, "shell_settle_seconds", 0.5)

            def tasks() -> list[str]:
                if not callable(tasks_fn):
                    raise AdapterError(
                        "controlled transport tasks() is required for the "
                        "shell return-code diagnostic"
                    )
                rows = tasks_fn()
                if not isinstance(rows, list):
                    raise AdapterError(
                        "controlled transport tasks() did not return a list"
                    )
                return [str(row) for row in rows]

            get_bytes = helpers.get("get_bytes")
            if not callable(get_bytes):
                raise AdapterError(
                    "controlled transport get_bytes() is required to retain "
                    "shell return-code captures"
                )
            try:
                return self._shell_rc_runner()(
                    list_dir=helpers["list_dir"],
                    mkdir=helpers["mkdir"],
                    put_bytes=helpers["put_bytes"],
                    get_bytes=get_bytes,
                    delete=helpers["delete"],
                    ui_tree=screen.ui_tree,
                    screen_text=helpers["screen_text"],
                    type_text=screen.type_text,
                    key=screen.press,
                    menu_select=getattr(screen, "menu_select", None),
                    click=getattr(screen, "click", None),
                    tasks=tasks,
                    observe_screen_health=observe_screen_health,
                    poll_seconds=float(poll),
                    settle_after_return=float(settle),
                    observation_kind="simulated_controlled_transport",
                    operation_timeout_seconds=float(
                        getattr(
                            self.controlled_transport,
                            "operation_timeout_seconds",
                            60.0,
                        )
                    ),
                    on_case=self._retain_shell_rc_case,
                )
            except ShellRcRouteHalt as exc:
                raise AdapterError(str(exc)) from exc
            finally:
                closer = getattr(screen, "close", None)
                if callable(closer):
                    try:
                        closer()
                    except Exception:  # noqa: BLE001
                        pass

        helpers = self._bind_channel_helpers()
        screen = helpers["screen"]
        tools = self._screen_tools(screen)
        get_bytes = helpers.get("get_bytes")
        if not callable(get_bytes):
            raise AdapterError("live channel get_bytes() is required")
        try:
            return self._shell_rc_runner()(
                list_dir=helpers["list_dir"],
                mkdir=helpers["mkdir"],
                put_bytes=helpers["put_bytes"],
                get_bytes=get_bytes,
                delete=helpers["delete"],
                ui_tree=screen.ui_tree,
                screen_text=helpers["screen_text"],
                type_text=screen.type_text,
                key=screen.press,
                menu_select=tools["menu_select"],
                click=screen.click,
                tasks=tools["tasks"],
                observe_screen_health=observe_screen_health,
                poll_seconds=60.0,
                settle_after_return=0.5,
                observation_kind="live_channel",
                operation_timeout_seconds=60.0,
                on_case=self._retain_shell_rc_case,
            )
        except ShellRcRouteHalt as exc:
            raise AdapterError(str(exc)) from exc
        finally:
            try:
                screen.close()
            except Exception:  # noqa: BLE001
                pass

    def _retain_shell_rc_captures(self, route: dict[str, Any]) -> None:
        """Retain the capture records, including a file that the listing omitted."""
        binding = self._shell_rc_evidence_binding(VerificationStage.EXECUTE.value)
        names = route.get("post_route_ram_names")
        listed = list(names) if isinstance(names, list) else []
        still = (
            [f"RAM:{SHELL_RC_STAGING_NAME}"]
            if SHELL_RC_STAGING_NAME in set(listed)
            else []
        )
        owned = list(route.get("owned_files") or [])
        record = self.artefact_store.retain(
            domain="filesystem",
            payload={
                "binding": binding,
                "raw": {
                    "event": "shell_rc_capture",
                    "captures": route.get("captures") or {},
                    "cases": route.get("cases") or [],
                    "commands_typed": list(route.get("commands_typed") or []),
                    "steps": list(route.get("steps") or []),
                    "staged_script": route.get("staged_script") or {},
                    "capture_absence_before": route.get("capture_absence_before") or {},
                    "deliveries": list(route.get("deliveries") or []),
                    "directory_observations": list(route.get("directory_observations") or []),
                    "shell_identity": route.get("shell_identity"),
                    "screen_after_execute": route.get("screen_after_execute") or "",
                    "screen_after_capture": route.get("screen_after_capture") or "",
                    "sequence_fault": route.get("sequence_fault"),
                    "post_route_ram_names": listed,
                    "owned_files": owned,
                    "observed_at": _utc_now(),
                },
                "semantic": {
                    "diagnostic_only": True,
                    "acceptance_result": False,
                    "numeric": route.get("numeric"),
                    "owned_paths": owned,
                    "still_present": still,
                },
            },
        )
        route["artefact_id"] = record.artefact_id
        route["content_digest"] = record.content_digest

    def execute(
        self, ops: tuple[Operation, ...], *, max_scratch_bytes: int
    ) -> dict[str, Any]:
        if len(ops) == 1 and ops[0].op.lower() == SHELL_RC_OP:
            if not self.shell_rc_diagnostic_active:
                raise AdapterError(
                    "diagnose_shell_return_code is not admitted for this session"
                )
            if (
                self.controlled_transport is None
                and SHELL_RC_DIAGNOSTIC_LIVE_CHANNEL_ENABLED is not True
            ):
                raise AdapterError(
                    "native Shell return-code diagnostic live channel is not authorised"
                )
            route = self._run_shell_rc_route()
            self.last_shell_rc_route = route
            self._retain_shell_rc_captures(route)
            snap = self.read_resources()
            self.shell_rc_execute_free_bytes = snap.free_bytes
            self.shell_rc_screen_health = (
                dict(route.get("screen_health"))
                if isinstance(route.get("screen_health"), dict)
                else None
            )
            self.last_executed_command = SHELL_RC_SEQUENCE
            self.last_rc = None
            token = (
                SHELL_RC_NUMERIC_OBSERVED
                if route.get("numeric") == "OBSERVED"
                else SHELL_RC_NUMERIC_REJECTED
            )
            self.last_output = token
            return {
                "phase": "execute",
                "output": token,
                "rc": None,
                "paths": sorted(self.paths),
                "owned_paths": sorted(self.owned_paths),
                "free_bytes": self.free_bytes,
                "shell_rc_diagnostic": route,
            }
        if (
            len(ops) == 1
            and ops[0].op.lower() == DIAGNOSTIC_OP
            and self.reclamation_diagnostic_active
        ):
            if DISPOSABLE_LIFECYCLE_SESSION_PATH not in self.owned_paths:
                raise AdapterError("session path not acquired under prepare")
            command = str(ops[0].args.get("command") or "")
            if command != AVAIL_COMMAND_ABSOLUTE:
                raise AdapterError(f"diagnose_reclamation command {command!r} refused")
            self.last_executed_command = command
            return self._run_diagnostic_execute(command)
        if (
            len(ops) == 1
            and ops[0].op.lower() == QUALIFICATION_OP
            and self.qualification_plan is not None
        ):
            if (
                self._leaf_created_by_run(DISPOSABLE_LIFECYCLE_SESSION_PATH)
                and DISPOSABLE_LIFECYCLE_SESSION_PATH not in self.owned_paths
            ):
                raise AdapterError("prepared session path is no longer owned")
            plan = ops[0].args.get("plan")
            if plan != self.qualification_plan:
                raise AdapterError(f"qualification plan {plan!r} differs from the admitted plan")
            self.last_executed_command = f"plan:{plan}"
            return self._run_qualification_execute(plan)
        if len(ops) != 1 or ops[0].op.lower() != "observe_application_lifecycle":
            raise AdapterError(
                "disposable lifecycle execute admits observe_application_lifecycle only"
            )
        # Independently observe a short-lived AmigaDOS process terminate.
        # The live objective refuses before prepare ownership or the route, so a
        # direct adapter call cannot become an unqualified historical Echo run.
        command = str(ops[0].args.get("command") or ORACLE_COMMAND_ABSOLUTE)
        try:
            require_admitted_disposable_lifecycle_command(command)
        except ValueError as exc:
            raise AdapterError(str(exc)) from exc
        receipt = self.last_session_receipt
        grant = receipt.objective_grant if receipt is not None else None
        live_objective = (
            self.authorised_objective_id == COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE
            or (grant is not None and grant.objective_id == COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE)
        )
        if live_objective:
            qualification_commands = set(grant.qualification_commands) if grant is not None else set()
            if (
                command != DISPOSABLE_ECHO_ROUTE_COMMAND
                or command in qualification_commands
            ):
                raise AdapterError(
                    f"command {command!r} is not the admitted resident Echo "
                    f"application under objective {COMMON_ECHO_DISPOSABLE_LIVE_OBJECTIVE!r}"
                )
            try:
                self._require_qualified_echo_admission()
            except TargetAdmissionError as exc:
                raise AdapterError(str(exc)) from exc
        path = DISPOSABLE_LIFECYCLE_SESSION_PATH
        if path not in self.owned_paths:
            raise AdapterError("session path not acquired under prepare")
        if grant is not None and command not in set(grant.allowed_commands):
            raise AdapterError(
                f"command {command!r} is not authorised under objective "
                f"{grant.objective_id!r}"
            )
        self.last_executed_command = command
        self.last_avail_report = None
        self.last_file_bytes = {}
        self.last_destination_evidence = None
        self.last_echo_capture = None
        dest = FILE_UTILITY_DESTINATION_BY_COMMAND.get(command)
        if dest is not None:
            with self._with_helpers() as helpers:
                self._require_destination_absent(helpers, dest)
        route = self._run_route(command)
        self.last_route = route
        self.last_output = route.normalised_stdout or ""
        self.last_rc = route.rc
        route_failed = (
            route.outcome != "PASS" or not route.oracle_ok or route.rc != 0
        )
        if command in FILE_UTILITY_COMMANDS and dest is not None:
            with self._with_helpers() as helpers:
                if route_failed:
                    if self._claim_destination_if_present(helpers, dest):
                        getter = helpers.get("get_bytes")
                        if callable(getter):
                            try:
                                data = getter(dest)
                            except Exception:  # noqa: BLE001
                                data = None
                            if isinstance(data, (bytes, bytearray)):
                                payload = bytes(data)
                                prior = self.allocations.get(dest, 0)
                                self.last_file_bytes[dest] = payload
                                self.allocations[dest] = len(payload)
                                self.scratch_used_bytes = max(
                                    0, self.scratch_used_bytes - prior + len(payload)
                                )
                else:
                    self._retrieve_and_own_destination(helpers, dest, command=command)
        echo_functional = command in {
            DISPOSABLE_ECHO_ROUTE_COMMAND,
            ORACLE_COMMAND_ABSOLUTE,
        }
        if route.outcome != "PASS" or (route_failed and not echo_functional):
            # Resident Echo and path-qualified C:Echo keep a completed route
            # whose oracle failed, so Stage 6 can record the functional result.
            # Avail, Sort and Copy still fail closed on route_failed.
            detail = getattr(route, "reason", "") or getattr(route, "oracle_detail", "")
            raise AdapterError(
                f"lifecycle workload ({command}) failed: outcome={route.outcome} "
                f"rc={route.rc} detail={detail}"
            )
        if command == AVAIL_COMMAND_ABSOLUTE:
            sysinfo_totals: dict[str, int] | None = None
            if self.last_runtime_verification:
                si = self.last_runtime_verification.get("os_sysinfo") or {}
                totals_tmp: dict[str, int] = {}
                for k in ("chip_total", "fast_total"):
                    if k in si and str(si[k]).strip().isdigit():
                        totals_tmp[k] = int(str(si[k]).strip())
                if totals_tmp:
                    sysinfo_totals = totals_tmp
            av_ok, av_detail, av_rep = evaluate_avail_oracle(
                route.stdout_raw, route.rc, sysinfo_totals=sysinfo_totals
            )
            if not av_ok or av_rep is None:
                raise AdapterError(f"Avail oracle cross-check failed: {av_detail}")
            self.last_avail_report = av_rep.to_dict()
        self._retain_echo_capture(route, command)

        with self._with_helpers() as helpers:
            health_raw, health_obs = self._observe_health(helpers)
            fs_raw, still = self._observe_filesystem(helpers, path, expect_present=True)
        term_raw, term_class, orderly = self._observe_termination(
            route,
            fresh_final=True,
            require_tasks=True,
        )
        res_snap = self.read_resources()
        baseline_free = (
            self.baseline.free_bytes if self.baseline is not None else res_snap.free_bytes
        )
        self.last_reclaim_delta_bytes = abs(res_snap.free_bytes - baseline_free)

        # Include session directory and independently acquired children so runner
        # ledger reconciliation covers Sort/Copy fixtures and destinations.
        evidence_owned = tuple(
            sorted(
                {
                    path,
                    *[
                        p
                        for p in self.owned_paths
                        if p == path or p.startswith(path)
                    ],
                }
            )
        )
        artefacts = self._retain_observation_set(
            stage=VerificationStage.EXECUTE,
            health_raw=health_raw,
            health_obs=health_obs,
            term_raw=term_raw,
            term_class=term_class,
            orderly=orderly,
            fs_raw=fs_raw,
            path=path,
            still_present=still,
            baseline_free=baseline_free,
            final_free=res_snap.free_bytes,
            owned_paths=evidence_owned,
        )
        evidence = self._build_evidence(
            stage=VerificationStage.EXECUTE,
            artefacts=artefacts,
            path=path,
            still_present=still,
            baseline_free=baseline_free,
            final_free=res_snap.free_bytes,
            health_obs=health_obs,
            term_class=term_class,
            orderly=orderly,
            shutdown_completed=orderly,
            reclamation_completed=False,
            observer="disposable.lifecycle.winuae",
            owned_paths_override=evidence_owned,
        )
        self.last_lifecycle_evidence = evidence.to_public_dict()
        out_exec: dict[str, Any] = {
            "phase": "execute",
            "command": command,
            "output": self.last_output,
            "rc": self.last_rc,
            "application_lifecycle": dict(self.last_lifecycle_evidence),
            "adapter_declared_success": not route_failed,
            "paths": sorted(self.paths),
            "owned_paths": sorted(self.owned_paths),
            "free_bytes": self.free_bytes,
            "durable_artefact_root": str(self.artefact_store.root or ""),
        }
        if self.last_destination_evidence is not None:
            out_exec["destination_file"] = dict(self.last_destination_evidence)
        if self.last_echo_capture is not None:
            out_exec["echo_capture"] = dict(self.last_echo_capture)
        disclosure = self._echo_route_disclosure(command)
        if disclosure is not None:
            out_exec["echo_route"] = disclosure
        return out_exec

    def _owned_children_under(self, session_path: str) -> list[str]:
        """Owned file/marker paths strictly under the session directory."""
        root = session_path if session_path.endswith("/") else session_path + "/"
        children = [
            p
            for p in sorted(self.owned_paths)
            if p.startswith(root) and p != session_path
        ]
        return children

    def _list_session_entries(self, helpers: dict[str, Any], *, purpose: str) -> list[dict]:
        parent = DISPOSABLE_LIFECYCLE_SESSION_PATH.rstrip("/")
        try:
            entries = list(helpers["list_dir"](parent))
        except Exception as exc:  # noqa: BLE001
            raise AdapterError(f"cannot {purpose}: {exc}") from exc
        checked: list[dict] = []
        for entry in entries:
            if not isinstance(entry, dict):
                raise AdapterError(
                    f"malformed AmigaDOS listing while trying to {purpose}: "
                    f"non-object entry {entry!r}"
                )
            name = entry.get("name")
            if not isinstance(name, str) or not name:
                raise AdapterError(
                    f"malformed AmigaDOS listing while trying to {purpose}: "
                    "entry missing name"
                )
            checked.append(entry)
        return checked

    def _entry_name_matches(self, entry_name: str, expected: str) -> bool:
        # AmigaDOS volume filenames are case-insensitive.
        return entry_name.casefold() == expected.casefold()

    def _require_destination_absent(
        self, helpers: dict[str, Any], dest: str
    ) -> None:
        name = dest.rsplit("/", 1)[-1]
        entries = self._list_session_entries(
            helpers, purpose=f"verify destination absence for {dest}"
        )
        for entry in entries:
            if self._entry_name_matches(str(entry["name"]), name):
                raise AdapterError(
                    f"refusing file utility execution: destination already present {dest}"
                )

    def _claim_destination_if_present(
        self, helpers: dict[str, Any], dest: str, *, size: int = 0
    ) -> bool:
        """Establish ownership from listing alone; retrieval is independent."""
        name = dest.rsplit("/", 1)[-1]
        entries = self._list_session_entries(
            helpers, purpose=f"establish destination ownership for {dest}"
        )
        present = any(
            self._entry_name_matches(str(entry["name"]), name) for entry in entries
        )
        if not present:
            return False
        if dest not in self.owned_paths:
            self.paths.add(dest)
            self.owned_paths.add(dest)
            self.allocations[dest] = max(0, int(size))
            self.scratch_used_bytes += max(0, int(size))
        return True

    def _retrieve_and_own_destination(
        self,
        helpers: dict[str, Any],
        dest: str,
        *,
        command: str,
    ) -> None:
        # Ownership first: a present output must be cleaned even if retrieval fails.
        if not self._claim_destination_if_present(helpers, dest):
            raise AdapterError(
                f"file utility destination {dest} absent after successful route"
            )
        getter = helpers.get("get_bytes")
        if not callable(getter):
            raise AdapterError(
                f"byte-preserving get_bytes helper required to retrieve {dest}"
            )
        try:
            data = getter(dest)
        except Exception as exc:  # noqa: BLE001
            raise AdapterError(
                f"failed to read utility destination {dest}: {exc}"
            ) from exc
        if not isinstance(data, (bytes, bytearray)):
            raise AdapterError(
                f"get_bytes for {dest} did not return bytes (refusing text conversion)"
            )
        payload = bytes(data)
        digest = hashlib.sha256(payload).hexdigest()
        self.last_file_bytes[dest] = payload
        prior = self.allocations.get(dest, 0)
        self.allocations[dest] = len(payload)
        self.scratch_used_bytes = max(
            0, self.scratch_used_bytes - prior + len(payload)
        )
        binding = self._binding_dict(VerificationStage.EXECUTE.value)
        record = self.artefact_store.retain(
            domain="filesystem",
            payload={
                "binding": binding,
                "raw": {
                    "event": "destination_retrieve",
                    "path": dest,
                    "command": command,
                    "bytes": len(payload),
                    "content_digest": digest,
                    "data_hex": payload.hex(),
                    "observed_at": _utc_now(),
                    "presence_status": "present",
                },
                "semantic": {
                    "owned_paths": [dest],
                    "still_present": [dest],
                },
            },
        )
        self.last_destination_evidence = {
            "path": dest,
            "command": command,
            "bytes": len(payload),
            "content_digest": digest,
            "artefact_id": record.artefact_id,
            "content_digest_record": record.content_digest,
            "run_id": binding.get("run_id"),
            "session_id": binding.get("session_id"),
            "target_id": binding.get("target_id") or binding.get("machine_id"),
            "objective_id": binding.get("objective_id"),
            "verification_stage": VerificationStage.EXECUTE.value,
        }
        self.pending_acquisitions.append(
            VerifiedAcquisition(
                path=dest,
                artefact_id=record.artefact_id,
                content_digest=record.content_digest,
                authorised_op="observe_application_lifecycle",
            )
        )

    def cleanup(self, ops: tuple[Operation, ...]) -> dict[str, Any]:
        diag = self.diagnostic if self.reclamation_diagnostic_active else None
        with self._with_helpers() as helpers:
            try:
                for op in ops:
                    if op.op.lower() != "rmdir":
                        raise CleanupError("disposable lifecycle cleanup admits rmdir only")
                    path = _norm(str(op.args.get("path", "")))
                    if path not in self.owned_paths:
                        if (
                            path == DISPOSABLE_LIFECYCLE_SESSION_PATH
                            and not self._leaf_created_by_run(path)
                        ):
                            if self.qualification_plan is not None:
                                try:
                                    present = _nested_directory_present(
                                        helpers["list_dir"], path
                                    )
                                except _OwnershipUnavailable as exc:
                                    raise CleanupError(
                                        f"cannot verify absent unowned qualification "
                                        f"workspace {path}: {exc}"
                                    ) from exc
                                if present:
                                    self.paths.add(path)
                                    raise CleanupError(
                                        f"unowned qualification workspace remains: {path}"
                                    )
                                self.paths.discard(path)
                            # Never created by this run (preparation refused or
                            # failed first): nothing of ours to remove.
                            self.workspace_leaf_events.append(
                                {
                                    "event": "release",
                                    "path": path.rstrip("/"),
                                    "observed_at": _utc_now(),
                                    "outcome": "not_acquired_skipped",
                                }
                            )
                            continue
                        raise CleanupError(f"refusing cleanup of unowned path {path}")
                    # Delete only independently established run-owned children,
                    # then the marker, then the directory. Never recurse unknowns.
                    for child in self._owned_children_under(path):
                        try:
                            helpers["delete"](child.rstrip("/"))
                        except Exception as exc:  # noqa: BLE001
                            raise CleanupError(
                                f"owned child {child} retained: {exc}"
                            ) from exc
                        self.owned_paths.discard(child)
                        self.paths.discard(child)
                        self.scratch_used_bytes = max(
                            0,
                            self.scratch_used_bytes
                            - self.allocations.pop(child, 0),
                        )
                        self.last_file_bytes.pop(child, None)
                    marker = path + _MARKER_NAME
                    if marker in self.owned_paths:
                        try:
                            helpers["delete"](marker)
                        except Exception as exc:  # noqa: BLE001
                            raise CleanupError(
                                f"owned marker {marker} retained: {exc}"
                            ) from exc
                        self.owned_paths.discard(marker)
                        self.paths.discard(marker)
                        self.scratch_used_bytes = max(
                            0,
                            self.scratch_used_bytes
                            - self.allocations.pop(marker, 0),
                        )
                    if diag is not None:
                        diag.light("K1_after_marker_delete")
                    try:
                        helpers["delete"](path.rstrip("/"))
                    except OSError:
                        raise
                    except Exception as exc:  # noqa: BLE001
                        # Target refused (for example, not empty): retained, never
                        # emptied by recursive deletion.
                        raise CleanupError(
                            f"owned workspace {path} retained: {exc}"
                        ) from exc
                    if diag is not None:
                        diag.light("K2_after_leaf_delete")
                    self.owned_paths.discard(path)
                    self.paths.discard(path)
                    self.allocations.pop(path, None)
            finally:
                # An owned parent goes only once empty, on every cleanup path.
                if not self.owned_paths:
                    try:
                        self._release_workspace_parent(helpers)
                    except Exception as exc:  # noqa: BLE001
                        self.workspace_parent_events.append(
                            {
                                "event": "release",
                                "path": self.owned_workspace_parent,
                                "observed_at": _utc_now(),
                                "outcome": "retained_delete_failed",
                                "error": str(exc),
                            }
                        )
                    if diag is not None:
                        diag.light("K3_after_parent_release")
            if self.shell_rc_diagnostic_active:
                try:
                    listed = helpers["list_dir"]("RAM:")
                except Exception as exc:  # noqa: BLE001
                    self.shell_rc_cleanup_names = None
                    self.shell_rc_cleanup_list_error = str(exc)
                    self.shell_rc_cleanup_enumeration_status = "failed"
                else:
                    try:
                        names = strict_directory_names(listed)
                    except ShellRcRouteHalt as exc:
                        self.shell_rc_cleanup_names = None
                        self.shell_rc_cleanup_list_error = str(exc)
                        self.shell_rc_cleanup_enumeration_status = "malformed"
                    else:
                        self.shell_rc_cleanup_names = names
                        self.shell_rc_cleanup_list_error = None
                        self.shell_rc_cleanup_enumeration_status = (
                            "present"
                            if SHELL_RC_STAGING_NAME in names
                            else "confirmed_absent"
                        )
        out: dict[str, Any] = {"phase": "cleanup"}
        if diag is not None:
            diag.full("K4_final_observation")
            out["reclamation_diagnostic"] = self._final_diagnostic_comparison(diag)
        # Fresh reading for the unchanged Stage 8 reclaim verification.
        self.read_resources()
        out.update(
            {
                "paths": sorted(self.paths),
                "owned_paths": sorted(self.owned_paths),
                "free_bytes": self.free_bytes,
                "workspace_parent": self._workspace_parent_summary(),
            }
        )
        return out

    def _final_diagnostic_comparison(
        self, diag: ReclamationDiagnosticRecorder
    ) -> dict[str, Any]:
        comparisons: dict[str, Any] = {}
        obs = diag.observations
        for name, (a, b) in {
            "post_baseline_to_final": ("P0_after_baseline", "K4_final_observation"),
            "observation_only": ("P0_after_baseline", "E1_observation_only"),
            "prepare": ("P0_after_baseline", "P5_after_prepare"),
            "cold_route": ("E1_observation_only", "E3_after_cold_route"),
            "warm_route": ("E3_after_cold_route", "E3_after_warm_route"),
            "cleanup": ("E3_after_warm_route", "K4_final_observation"),
        }.items():
            if a in obs and b in obs:
                comparisons[name] = diff_observations(obs[a], obs[b])
        for unit in self.qualification_units:
            a, b = str(unit.get("before")), str(unit.get("after"))
            if a in obs and b in obs:
                comparisons[f"unit:{unit.get('label')}"] = diff_observations(obs[a], obs[b])
        if self.qualification_units:
            last = str(self.qualification_units[-1].get("after"))
            if last in obs and "K4_final_observation" in obs:
                comparisons["qualification_cleanup"] = diff_observations(
                    obs[last], obs["K4_final_observation"]
                )
        retained = (comparisons.get("post_baseline_to_final") or {}).get("free_map") or {}
        try:
            contents = diag.retained_contents(retained)
        except Exception as exc:  # noqa: BLE001
            contents = [{"error": str(exc)}]
        diag.observations["K5_comparisons"] = {
            "label": "K5_comparisons",
            "comparisons": comparisons,
            "retained_block_contents": contents,
        }
        if self.qualification_plan == "Q-amigaos31-a4000-workbench-newshell":
            self.qualification_profile_assessment = self._assess_qualified_profile(diag)
        return self._retain_diagnostic_stage("cleanup")

    def _assess_qualified_profile(
        self, diag: ReclamationDiagnosticRecorder
    ) -> dict[str, Any]:
        """Assess the one bounded profile while preserving the cold comparison."""
        observations = diag.observations
        cold = self.cold_stage3_memory or memory_of(
            observations.get("P0_after_baseline")
        )
        initialisation_start = memory_of(
            observations.get("E1_observation_only")
        )
        after_init = memory_of(observations.get("Q1I_after"))
        cycle_ends = [
            memory_of(observations.get(f"Q2C{index}_after"))
            for index in range(1, 6)
        ]
        final = memory_of(observations.get("K4_final_observation"))
        initialisation = assess_initialisation(initialisation_start, after_init)
        qualification = assess_qualification_cycles(after_init, cycle_ends, min_cycles=5)

        initialisation_units = [
            unit for unit in self.qualification_units if unit.get("label") == "Q1I"
        ]
        cycle_units = [
            unit for unit in self.qualification_units if str(unit.get("label", "")).startswith("Q2C")
        ]
        resource_units = [
            initialisation_units[0] if len(initialisation_units) == 1 else {},
            *(cycle_units[index] if index < len(cycle_units) else {} for index in range(5)),
        ]
        resource_rows = [
            self._framework_resource_observation(unit, observations)
            for unit in resource_units
        ]
        framework_resources = assess_framework_resources(resource_rows)
        final_cleanup_failures: list[str] = []
        workspace_created = self._leaf_created_by_run(
            DISPOSABLE_LIFECYCLE_SESSION_PATH
        )
        cleanup_comparison: dict[str, Any] = {
            "workspace_created": workspace_created,
            "cycle_end": cycle_ends[-1] if cycle_ends else None,
            "final": final,
        }
        final_missing = final is None
        cycle_missing = not cycle_ends or cycle_ends[-1] is None
        if final_missing:
            final_cleanup_failures.append(
                "fresh post-cleanup memory observation is missing"
            )
        if cycle_missing:
            final_cleanup_failures.append(
                "final qualification-cycle comparison reading is absent"
            )
        if not final_missing and not cycle_missing:
            prepare_checkpoint = (
                memory_of(observations.get("P5_after_prepare"))
                or initialisation_start
            )
            prepare_footprint = (
                {
                    field: prepare_checkpoint[field] - cold[field]
                    for field in ("total_free", "chip_free", "fast_free")
                }
                if workspace_created
                and prepare_checkpoint is not None
                and cold is not None
                else {
                    "total_free": 0,
                    "chip_free": 0,
                    "fast_free": 0,
                }
            )
            actual_delta = {
                field: final[field] - cycle_ends[-1][field]
                for field in ("total_free", "chip_free", "fast_free")
            }
            expected_release = {
                field: -prepare_footprint[field]
                for field in ("total_free", "chip_free", "fast_free")
            }
            residual_delta = {
                field: actual_delta[field] - expected_release[field]
                for field in ("total_free", "chip_free", "fast_free")
            }
            cleanup_comparison.update(
                prepare_checkpoint=prepare_checkpoint,
                prepare_footprint=prepare_footprint,
                actual_delta=actual_delta,
                expected_workspace_release=expected_release,
                residual_delta=residual_delta,
                comparison=(
                    "inverse_measured_prepare_footprint"
                    if workspace_created
                    else "last_cycle_to_final"
                ),
            )
            for field in ("total_free", "chip_free", "fast_free"):
                delta = residual_delta[field]
                if abs(delta) > ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES:
                    final_cleanup_failures.append(
                        f"post-qualification cleanup {field} unexplained "
                        f"variation {delta} exceeds 64"
                    )
        if self.owned_paths or self.owned_workspace_parent is not None:
            final_cleanup_failures.append(
                "framework-owned workspace resources remain after cleanup"
            )
        if self.workspace_ownership_unestablished:
            final_cleanup_failures.append(
                "workspace ownership remains unestablished after cleanup"
            )
        accepted = (
            initialisation.get("verdict") == "ACCEPT"
            and qualification.get("verdict") == "ACCEPT"
            and framework_resources.get("verdict") == "ACCEPT"
            and not final_cleanup_failures
        )
        cold_delta = (
            {
                field: final[field] - cold[field]
                for field in ("total_free", "chip_free", "fast_free")
            }
            if cold is not None and final is not None
            else None
        )
        return {
            "schema": "atestframework.qualified_profile_assessment.v1",
            "profile_id": PROFILE_ID,
            "verdict": "ACCEPT" if accepted else "REJECT",
            "initialisation": initialisation,
            "qualification": qualification,
            "framework_resources": framework_resources,
            "post_qualification_cleanup": {
                "verdict": "ACCEPT" if not final_cleanup_failures else "REJECT",
                **cleanup_comparison,
                "failures": final_cleanup_failures,
            },
            "cold_start_comparison": {
                "verdict": (
                    "PASS"
                    if cold_delta is not None
                    and all(
                        abs(value) <= ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES
                        for value in cold_delta.values()
                    )
                    else "REJECT"
                ),
                "cold": cold,
                "final": final,
                "delta": cold_delta,
                "independent": True,
                "profile_initialisation_signature_subtracted": False,
            },
        }

    @staticmethod
    def _framework_resource_observation(
        unit: dict[str, Any],
        observations: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        before = observations.get(str(unit.get("before") or ""))
        after = observations.get(str(unit.get("after") or ""))
        if not isinstance(before, dict) or not isinstance(after, dict):
            return {}
        delta = diff_observations(before, after)
        inventory = delta.get("inventory")
        tasks = delta.get("tasks")
        ports = delta.get("ports")
        dos_observed = isinstance(before.get("dos"), dict) and isinstance(
            after.get("dos"), dict
        )
        added_inventory = (
            inventory.get("added") if isinstance(inventory, dict) else None
        )
        files = None
        directories = None
        if isinstance(added_inventory, list):
            files = [
                item
                for item in added_inventory
                if str((item or {}).get("type") or "").upper() != "DIR"
            ]
            directories = [
                item
                for item in added_inventory
                if str((item or {}).get("type") or "").upper() == "DIR"
            ]
        cli_slots = None
        if dos_observed:
            cli_slots = []
            if delta.get("cli_tables", {}).get("before") != delta.get(
                "cli_tables", {}
            ).get("after"):
                cli_slots.append("cli_tables_changed")
            if delta.get("task_array", {}).get("before") != delta.get(
                "task_array", {}
            ).get("after"):
                cli_slots.append("task_array_changed")
        return {
            "framework_files": files,
            "framework_directories": directories,
            "framework_tasks": (
                tasks.get("added") if isinstance(tasks, dict) else None
            ),
            "framework_ports": (
                ports.get("added") if isinstance(ports, dict) else None
            ),
            "framework_cli_slots": cli_slots,
            "framework_windows": [] if unit.get("outcome") == "PASS" else None,
        }

    def fetch_evidence(self, kinds: tuple[str, ...]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for kind in kinds:
            if kind == "stdout":
                out[kind] = self.last_output
            elif kind == "baseline":
                base_payload: dict[str, Any] = {
                    "free_bytes": self.free_bytes,
                    "paths": sorted(self.paths),
                    "environment": self.environment,
                }
                if self.last_runtime_verification is not None:
                    base_payload["runtime_verification"] = dict(
                        self.last_runtime_verification
                    )
                if self.last_session_receipt is not None:
                    base_payload["session_admission"] = {
                        "machine_id": self.last_session_receipt.registration.machine_id,
                        "objective_id": self.last_session_receipt.objective_grant.objective_id,
                        "session_id": self.last_session_receipt.session_id,
                        "session_pid": self.last_session_receipt.session_pid,
                        "session_creation_token": self.last_session_receipt.session_creation_token,
                        "process_cmdline_detail": self.last_session_receipt.process_cmdline_detail,
                        "endpoint": {
                            "host": self.last_session_receipt.registration.endpoint_host,
                            "port": self.last_session_receipt.registration.endpoint_port,
                        },
                    }
                if self.last_avail_report is not None:
                    base_payload["avail_report"] = dict(self.last_avail_report)
                out[kind] = base_payload
            elif kind == "application_lifecycle" and self.last_lifecycle_evidence:
                out[kind] = dict(self.last_lifecycle_evidence)
        return out

    def verify_cleanup(
        self,
        baseline: BaselineSnapshot,
        *,
        reclaim_baseline_free_bytes: int | None = None,
    ) -> tuple[bool, list[str]]:
        details: list[str] = []
        if self.owned_paths:
            details.append(f"owned artefacts remain: {sorted(self.owned_paths)}")
        if self.owned_workspace_parent is not None:
            details.append(
                f"owned workspace parent remains: {self.owned_workspace_parent}"
            )
        if self.workspace_ownership_unestablished:
            details.append(
                "workspace ownership unestablished after failed creation: "
                f"{self.workspace_ownership_unestablished}"
            )
        if self.shell_rc_diagnostic_active:
            status = self.shell_rc_cleanup_enumeration_status
            if status == "present":
                details.append("owned shell return-code staging remains after cleanup")
            elif status != "confirmed_absent":
                details.append(
                    "shell return-code staging enumeration "
                    f"{status or 'missing'}: positive absence was not observed"
                )
            route = (
                self.last_shell_rc_route
                if isinstance(self.last_shell_rc_route, dict)
                else None
            )
            if route is not None:
                route_status = route.get("enumeration_status")
                if route_status != "confirmed_absent":
                    details.append(
                        "shell route staging enumeration "
                        f"{route_status or 'missing'}: positive absence was not observed"
                    )
                termination = route.get("shell_termination")
                terminated = (
                    isinstance(termination, dict) and termination.get("ok") is True
                )
                if route.get("shell_created_by_session") and not terminated:
                    details.append(
                        "session-created Shell termination was not verified"
                    )
                if route.get("acquisition_uncertain"):
                    details.append("staging acquisition was not established")
                if route.get("evidence_failure"):
                    details.append("shell return-code evidence retention failed")
            if self.shell_rc_execute_free_bytes is not None:
                self.last_shell_rc_reclamation = account_cold_baseline(
                    cold_stage3_free_bytes=baseline.free_bytes,
                    execute_free_bytes=self.shell_rc_execute_free_bytes,
                    cleanup_free_bytes=self.free_bytes,
                )
            health = self.shell_rc_screen_health
            if isinstance(health, dict) and health.get("healthy") is not True:
                details.append("final screen health observation was not healthy")
        if self.qualification_plan == "Q-amigaos31-a4000-workbench-newshell":
            profile = self.qualification_profile_assessment
            if not isinstance(profile, dict) or profile.get("verdict") != "ACCEPT":
                details.append("qualified profile cleanup assessment did not pass")
            else:
                profile_final = (
                    profile.get("post_qualification_cleanup") or {}
                ).get("final")
                if (
                    not isinstance(profile_final, dict)
                    or not isinstance(profile_final.get("total_free"), int)
                    or abs(self.free_bytes - int(profile_final["total_free"]))
                    > ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES
                ):
                    details.append(
                        "fresh Stage 8 reading does not agree with the qualified "
                        "post-cleanup observation"
                    )
            # The accepted first-use signature is not a reclaim allowance.  It
            # applies only to this qualification phase; its cold comparison is
            # retained in profile_assessment and ordinary cold runs are unchanged.
            return (not details), details

        # Fail closed on unexplained absolute free_bytes variation. Application
        # runs may name their separately sealed application-ready Stage 3 reading.
        slack = max(int(self.lifecycle_max_tolerance), 0)
        reclaim_baseline = (
            int(reclaim_baseline_free_bytes)
            if reclaim_baseline_free_bytes is not None
            else baseline.free_bytes
        )
        delta = abs(self.free_bytes - reclaim_baseline)
        self.last_reclaim_delta_bytes = delta
        if delta > slack:
            details.append(
                f"free_bytes variation unexplained: final={self.free_bytes} "
                f"baseline={reclaim_baseline} delta={delta} "
                f"tolerance={slack}"
            )
        if self.last_executed_command == DISPOSABLE_ECHO_ROUTE_COMMAND:
            details.extend(self._echo_staging_absence_issues())
        return (not details), details

    def _echo_capture_binding(self, stage: str) -> dict[str, str]:
        """Bind resident Echo capture to the active registered run, or refuse.

        Identity is taken from the genuine binding and ``bound_run_id``. A
        populated but foreign, stale or missing field is refused before any
        artefact is stored. Retention uses that run's artefact store.
        """
        binding = getattr(self, "registered_loopback_binding", None)
        run_id = bound_run_id(binding)
        if not is_genuine_binding(binding) or not run_id:
            raise AdapterError("echo capture requires the active bound run")
        expected = {
            "run_id": run_id,
            "objective_id": binding.objective_id,
            "target_id": binding.machine_id,
            "session_id": binding.session_id,
            "verification_stage": stage,
        }
        actual = {
            "run_id": self.lifecycle_run_id,
            "objective_id": self.lifecycle_objective_id,
            "target_id": self.lifecycle_target_id,
            "session_id": self.lifecycle_session_id,
            "verification_stage": stage,
        }
        if actual != expected:
            raise AdapterError(
                "echo capture identity does not match the active binding"
            )
        if self.durable_artefact_root is None:
            raise AdapterError("echo capture requires the run artefact store")
        self._use_run_artefact_store(run_id)
        root = getattr(self.artefact_store, "root", None)
        expected_root = Path(self.durable_artefact_root) / run_id
        if root is None or os.path.normcase(os.path.abspath(root)) != os.path.normcase(
            os.path.abspath(expected_root)
        ):
            raise AdapterError("echo capture requires the run artefact store")
        return expected

    def _retain_echo_capture(self, route: Any, command: str) -> None:
        """Retain the same stdout and return-code bytes the route parsed.

        Text retrieved by ``read_text`` is not encoded and stored as original
        bytes. A partial retrieval is retained without inventing the missing
        side. Identity is checked before retention.
        """
        if command != DISPOSABLE_ECHO_ROUTE_COMMAND:
            return
        stdout_bytes = getattr(route, "stdout_bytes", None)
        rc_bytes = getattr(route, "rc_bytes", None)
        have_stdout = isinstance(stdout_bytes, (bytes, bytearray))
        have_rc = isinstance(rc_bytes, (bytes, bytearray))
        supplied = have_stdout and have_rc
        binding = self._echo_capture_binding(VerificationStage.EXECUTE.value)
        raw: dict[str, Any] = {
            "event": "echo_capture",
            "command": command,
            "captured_bytes_present": supplied,
            "capture_mechanism": getattr(route, "capture_mechanism", "") or "",
            "rc_parse_reason": getattr(route, "rc_parse_reason", "") or "",
            "script_staged_hex": getattr(route, "script_staged_hex", "") or "",
            "script_read_back_hex": getattr(route, "script_read_back_hex", "") or "",
            "script_read_back_matches": bool(
                getattr(route, "script_read_back_matches", False)
            ),
            "observed_at": _utc_now(),
        }
        if have_stdout:
            stdout_payload = bytes(stdout_bytes)
            raw.update(
                {
                    "stdout_data_hex": stdout_payload.hex(),
                    "stdout_byte_count": len(stdout_payload),
                    "stdout_content_digest": hashlib.sha256(stdout_payload).hexdigest(),
                }
            )
        if have_rc:
            rc_payload = bytes(rc_bytes)
            raw.update(
                {
                    "rc_data_hex": rc_payload.hex(),
                    "rc_byte_count": len(rc_payload),
                    "rc_content_digest": hashlib.sha256(rc_payload).hexdigest(),
                }
            )
        record = self.artefact_store.retain(
            domain="filesystem",
            payload={
                "binding": binding,
                "raw": raw,
                "semantic": {
                    "owned_paths": [],
                    "still_present": [],
                    "captured_bytes_present": supplied,
                },
            },
        )
        self.last_echo_capture = {
            "command": command,
            "captured_bytes_present": supplied,
            "artefact_id": record.artefact_id,
            "content_digest_record": record.content_digest,
            "stdout_content_digest": raw.get("stdout_content_digest"),
            "rc_content_digest": raw.get("rc_content_digest"),
            "run_id": binding.get("run_id"),
            "session_id": binding.get("session_id"),
            "target_id": binding.get("target_id"),
            "objective_id": binding.get("objective_id"),
            "verification_stage": VerificationStage.EXECUTE.value,
            "capture_mechanism": raw.get("capture_mechanism"),
            "rc_parse_reason": raw.get("rc_parse_reason"),
            "script_staged_hex": raw.get("script_staged_hex"),
            "script_read_back_hex": raw.get("script_read_back_hex"),
            "script_read_back_matches": raw.get("script_read_back_matches"),
        }

    def _echo_route_disclosure(self, command: str) -> dict[str, Any] | None:
        """Record the route-specific command without rewriting ``C:Echo``."""
        if command not in {DISPOSABLE_ECHO_ROUTE_COMMAND, ORACLE_COMMAND_ABSOLUTE}:
            return None
        return {
            "common_contract_command": ORACLE_COMMAND_ABSOLUTE,
            "route_command": command,
            "invocation": (
                "amigaos31_shell_resident"
                if command == DISPOSABLE_ECHO_ROUTE_COMMAND
                else "path_qualified_c_echo"
            ),
            "disk_c_echo_assumed": False,
            "observation_kind": (
                "simulated_controlled_transport"
                if self.controlled_transport is not None
                else "live_channel"
            ),
            "simulated": self.controlled_transport is not None,
        }

    def _observe_echo_staging(self) -> dict[str, Any] | None:
        """Fresh Shell-route staging observation. Empty listings stay ambiguous."""
        if self.last_executed_command != DISPOSABLE_ECHO_ROUTE_COMMAND:
            return None
        from atestframework.adapt.amigent.echo_shell_route_admission import (
            STAGING_DIR,
        )

        with self._with_helpers() as helpers:
            raw, _still = observe_filesystem_path(
                helpers["list_dir"],
                STAGING_DIR,
                expect_present=False,
                observer="disposable.echo_staging",
            )
        return raw

    def _echo_staging_absence_issues(self) -> list[str]:
        """Stage 8 must see the Shell-route staging directory gone."""
        raw = self._observe_echo_staging()
        if raw is None:
            return []
        status = str(raw.get("presence_status") or "")
        path = str(raw.get("path") or "")
        if status == "confirmed_absent":
            return []
        return [
            f"echo shell staging not confirmed absent: status={status} path={path}"
        ]

    def _read_tasks(self) -> list[str]:
        self._before_contact()
        transport = self.controlled_transport
        if transport is not None:
            tasks_fn = getattr(transport, "tasks", None)
            if not callable(tasks_fn):
                raise AdapterError(
                    "controlled transport tasks() is required for disposable "
                    "task observation"
                )
            rows = tasks_fn()
            if not isinstance(rows, list) or not rows:
                raise AdapterError(
                    "controlled transport tasks() returned no task list"
                )
            return [str(row) for row in rows]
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
        with self._with_helpers() as helpers:
            health_raw, health_obs = self._observe_health(helpers)
            fs_raw, still = self._observe_filesystem(
                helpers, path, expect_present=False
            )
        staging = self._observe_echo_staging()
        if staging is not None:
            fs_raw = dict(fs_raw)
            fs_raw["echo_staging"] = {
                "path": staging.get("path"),
                "presence_status": staging.get("presence_status"),
                "observer": staging.get("observer"),
                "observed_at": staging.get("observed_at"),
                "error": staging.get("error"),
            }
        # Fresh final termination evidence — must not reuse execute-only tasks.
        term_raw, term_class, orderly = self._observe_termination(
            self.last_route,
            fresh_final=True,
            require_tasks=True,
        )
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
        self.last_reclaim_delta_bytes = abs(res_snap.free_bytes - baseline)
        # Prefer the runner ledger snapshot. Empty tuple means fully released —
        # do not fall back to the session path (that falsely claims ownership).
        evidence_owned = tuple(owned_paths)
        artefacts = self._retain_observation_set(
            stage=VerificationStage.POST_CLEANUP,
            health_raw=health_raw,
            health_obs=health_obs,
            term_raw=term_raw,
            term_class=term_class,
            orderly=orderly,
            fs_raw=fs_raw,
            path=path,
            still_present=still,
            baseline_free=baseline,
            final_free=res_snap.free_bytes,
            owned_paths=evidence_owned,
        )
        # Filesystem clean only when absence is confirmed — not on list errors.
        reclaimed_fs = (
            fs_raw.get("presence_status") == "confirmed_absent" and not still
        )
        evidence = self._build_evidence(
            stage=VerificationStage.POST_CLEANUP,
            artefacts=artefacts,
            path=path,
            still_present=still,
            baseline_free=baseline,
            final_free=res_snap.free_bytes,
            health_obs=health_obs,
            term_class=term_class,
            orderly=orderly,
            shutdown_completed=orderly,
            reclamation_completed=reclaimed_fs,
            observer="disposable.lifecycle.winuae.final",
            owned_paths_override=evidence_owned,
        )
        return evidence.to_public_dict()

    def _observe_health(
        self, helpers: dict[str, Any]
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Return raw + observation dict; never treat empty/failed as healthy."""
        return observe_screen_health(
            helpers["screen_text"],
            observer="disposable.screen_text",
        )

    def _observe_filesystem(
        self,
        helpers: dict[str, Any],
        path: str,
        *,
        expect_present: bool,
    ) -> tuple[dict[str, Any], tuple[str, ...]]:
        """Distinguish present / confirmed_absent / empty / communication failure."""
        return observe_filesystem_path(
            helpers["list_dir"],
            path,
            expect_present=expect_present,
            observer="disposable.amiga_list",
        )

    def _observe_termination(
        self,
        route: Any,
        *,
        fresh_final: bool,
        require_tasks: bool,
    ) -> tuple[dict[str, Any], TerminationClass, bool]:
        """ORDERLY only when route succeeds and fresh tasks observation succeeds."""
        # Process termination is independent of the functional oracle. A
        # completed route whose stdout or return code is wrong still ended.
        from atestframework.adapt.amigent.shell_command_delivery import (
            interactive_shell_task_rows,
        )

        route_ok = bool(
            route is not None and getattr(route, "outcome", "") == "PASS"
        )
        rc = getattr(route, "rc", None) if route is not None else None
        command = self.last_executed_command
        echo_internal = command in {
            DISPOSABLE_ECHO_ROUTE_COMMAND,
            ORACLE_COMMAND_ABSOLUTE,
        }
        tasks_ok = False
        shell_present: bool | None = None
        separate_echo = False
        task_rows: list[str] = []
        tasks_error = ""
        if require_tasks:
            try:
                task_rows = self._read_tasks()
                if any(not str(row).strip() for row in task_rows):
                    raise AdapterError("ambiguous empty task row")
                tasks_ok = True
                shell_rows = interactive_shell_task_rows(task_rows)
                shell_present = bool(shell_rows)
                separate_echo = any(
                    _task_name(row) == "echo" or _task_name(row).startswith("echo ")
                    for row in task_rows
                )
            except Exception as exc:  # noqa: BLE001
                tasks_error = str(exc)
                tasks_ok = False
                shell_present = None
        # Command completion is the route outcome and return code. Shell
        # quiescence is the absence of an interactive Shell/CLI task. Neither
        # is a claim that a separate Echo process was terminated: resident
        # Echo runs inside the Shell.
        command_completed = bool(route_ok and rc == 0)
        shell_quiescent = shell_present is False
        orderly = bool(
            route_ok and tasks_ok and shell_quiescent and not separate_echo
        )
        raw = {
            "observer": "disposable.echo_shell_route+tasks",
            "observed_at": _utc_now(),
            "command": command,
            "rc": rc,
            "normalised_stdout": (
                getattr(route, "normalised_stdout", None) if route is not None else None
            ),
            "outcome": getattr(route, "outcome", None) if route is not None else None,
            "oracle_ok": getattr(route, "oracle_ok", None) if route is not None else None,
            "steps": list(getattr(route, "steps", ()) or ()) if route is not None else [],
            "tasks_observation_ok": tasks_ok,
            "echo_task_present": separate_echo,
            "shell_task_present": shell_present,
            "command_completed": command_completed,
            "shell_quiescent": shell_quiescent,
            "separate_echo_process_terminated": False,
            "termination_subject": (
                "interactive_shell" if echo_internal else "workload_process"
            ),
            "tasks_snapshot": task_rows[:40],
            "tasks_error": tasks_error,
            "fresh_final_observation": bool(fresh_final),
        }
        if not tasks_ok and require_tasks:
            return raw, TerminationClass.UNKNOWN, False
        if shell_present or separate_echo:
            return raw, TerminationClass.STILL_RUNNING, False
        if orderly:
            return raw, TerminationClass.ORDERLY, True
        return raw, TerminationClass.UNKNOWN, False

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
        health_obs: dict[str, Any],
        term_raw: dict[str, Any],
        term_class: TerminationClass,
        orderly: bool,
        fs_raw: dict[str, Any],
        path: str,
        still_present: tuple[str, ...],
        baseline_free: int,
        final_free: int,
        owned_paths: tuple[str, ...] | None = None,
    ) -> tuple[ObservationArtefact, ...]:
        stage_v = stage.value
        bind = self._binding_dict(stage_v)
        arts: list[ObservationArtefact] = []
        fs_owned = list(owned_paths) if owned_paths is not None else [path]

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
                "healthy": bool(health_obs.get("healthy")),
                "software_failure_detected": bool(
                    health_obs.get("software_failure_detected")
                ),
            },
        )
        retain(
            "process_termination",
            term_raw,
            {
                "classification": term_class.value,
                "orderly_shutdown_acknowledged": orderly,
                "listen_port_open": False,
            },
        )
        retain(
            "filesystem",
            fs_raw,
            {
                "owned_paths": fs_owned,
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
                "reclaim_delta_bytes": abs(final_free - baseline_free),
                "investigation_note": (
                    "absolute free_bytes reclaim uses sealed tolerance only; "
                    "Echo Shell-route NewShell jitter must not widen the clamp"
                ),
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
        health_obs: dict[str, Any],
        term_class: TerminationClass,
        orderly: bool,
        shutdown_completed: bool,
        reclamation_completed: bool,
        observer: str,
        owned_paths_override: tuple[str, ...] | None = None,
    ) -> ApplicationLifecycleEvidence:
        owned = owned_paths_override if owned_paths_override is not None else (path,)
        health_observed = bool(health_obs.get("observed"))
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
                observed=health_observed,
                healthy=bool(health_obs.get("healthy")) if health_observed else False,
                software_failure_detected=bool(
                    health_obs.get("software_failure_detected")
                ),
                software_failure_code=(
                    "screen_token"
                    if health_obs.get("software_failure_detected")
                    else None
                ),
                alert_text=str(health_obs.get("quality") or ""),
                observer=observer,
            ),
            termination=ProcessTerminationObservation(
                observed=True,
                classification=term_class,
                listen_port_open=False,
                orderly_shutdown_acknowledged=orderly,
                observer=observer,
                detail=(
                    "echo_shell_route_mechanism_demo"
                    if orderly
                    else "termination_not_orderly"
                ),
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
            notes=(
                "Echo Shell-route is an observation-mechanism demonstration; "
                "not long-running application lifecycle proof"
            ),
        )
