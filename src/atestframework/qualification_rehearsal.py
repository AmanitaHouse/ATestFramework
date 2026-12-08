"""Offline rehearsal of qualified application lifecycle accounting.

The engine is deliberately target-free: it consumes injected memory/resource
observations and may exercise ``SimulatedAdapter``.  It never opens a socket,
launches an emulator or claims that a live environment has qualified.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence

from atestframework.adapt.application_ready_baseline import (
    ApplicationReadyBaselineAdmission,
    ApplicationReadyBaselineError,
    ApplicationReadyBaselineRegistry,
    build_qualification_evidence_record,
)
from atestframework.model.types import Operation
from atestframework.qualification_profile import (
    DEFAULT_PROFILE,
    PROFILE_OPERATING_SYSTEM,
    PROFILE_ROUTE_ID,
    QualificationProfile,
    assess_application_reclamation,
    assess_framework_resources,
    assess_initialisation,
    assess_qualification_cycles,
    build_application_ready_baseline_record,
    build_combined_report,
)

HOLD_DISPOSITIONS = frozenset({"TAINTED", "RECOVERY_REQUIRED"})


class RehearsalHalt(RuntimeError):
    """The rehearsal refused to continue after a mandatory hold."""


@dataclass(frozen=True)
class RehearsalIdentity:
    run_id: str
    objective_id: str
    target_id: str
    operating_system: str
    route_id: str
    boot_id: str
    session_id: str

    def as_dict(self) -> dict[str, str]:
        return {
            "run_id": self.run_id,
            "objective_id": self.objective_id,
            "target_id": self.target_id,
            "operating_system": self.operating_system,
            "route_id": self.route_id,
            "boot_id": self.boot_id,
            "session_id": self.session_id,
        }


def clean_framework_resource_observation() -> dict[str, list[Any]]:
    """A complete fictional observation with no framework resource retained."""
    return {
        "framework_files": [],
        "framework_directories": [],
        "framework_tasks": [],
        "framework_ports": [],
        "framework_cli_slots": [],
        "framework_windows": [],
    }


class QualifiedApplicationLifecycleRehearsal:
    """Fail-closed state machine for the ADR-0015 offline gate."""

    def __init__(
        self,
        identity: RehearsalIdentity,
        *,
        profile: QualificationProfile = DEFAULT_PROFILE,
        adapter: Any | None = None,
        cold_start_comparison: Mapping[str, Any] | None = None,
    ) -> None:
        if identity.operating_system != profile.operating_system:
            raise ValueError("rehearsal operating system does not match the profile")
        if identity.route_id != profile.route_id:
            raise ValueError("rehearsal route does not match the profile")
        self.identity = identity
        self.profile = profile
        self.adapter = adapter
        self.registry = ApplicationReadyBaselineRegistry()
        self.cold_start_comparison = dict(
            cold_start_comparison
            or {"verdict": "NOT_ASSESSED", "independent": True}
        )
        self.initialisation: dict[str, Any] = {"verdict": "NOT_EXECUTED"}
        self.qualification: dict[str, Any] = {"verdict": "NOT_EXECUTED"}
        self.framework_resources: dict[str, Any] = {"verdict": "NOT_EXECUTED"}
        self.application: dict[str, Any] = {"verdict": "NOT_EXECUTED"}
        self.teardown_result: dict[str, Any] = {
            "verdict": "NOT_EXECUTED",
            "verified": False,
        }
        self.disposition = "CLEAN"
        self.hold_reason = ""
        self.qualification_evidence: dict[str, Any] | None = None
        self.baseline_record: dict[str, Any] | None = None
        self.baseline_admission: ApplicationReadyBaselineAdmission | None = None

    def _require_active(self) -> None:
        if self.disposition in HOLD_DISPOSITIONS:
            raise RehearsalHalt(
                f"target contact refused after mandatory {self.disposition} hold: "
                f"{self.hold_reason}"
            )

    def _hold(self, reason: str, *, disposition: str = "TAINTED") -> None:
        if disposition not in HOLD_DISPOSITIONS:
            raise ValueError("mandatory hold must be TAINTED or RECOVERY_REQUIRED")
        self.disposition = disposition
        self.hold_reason = reason
        if self.baseline_admission is not None:
            try:
                self.registry.invalidate(self.baseline_admission, "mandatory_hold")
            except ApplicationReadyBaselineError:
                pass

    def initialise(
        self,
        cold: Mapping[str, Any] | None,
        after_initialisation: Mapping[str, Any] | None,
    ) -> dict[str, Any]:
        self._require_active()
        if self.initialisation["verdict"] != "NOT_EXECUTED":
            raise RehearsalHalt("initialisation may be assessed exactly once")
        self.initialisation = assess_initialisation(
            cold, after_initialisation, profile=self.profile
        )
        if self.initialisation["verdict"] != "ACCEPT":
            self._hold("initialisation assessment failed")
        return self.initialisation

    def qualify(
        self,
        post_initialisation_start: Mapping[str, Any] | None,
        cycle_ends: Sequence[Mapping[str, Any] | None],
        framework_resource_observations: Sequence[Mapping[str, Any] | None],
    ) -> dict[str, Any]:
        self._require_active()
        if self.initialisation.get("verdict") != "ACCEPT":
            raise RehearsalHalt("qualification requires accepted initialisation")
        if self.qualification["verdict"] != "NOT_EXECUTED":
            raise RehearsalHalt("qualification may be assessed exactly once")
        self.qualification = assess_qualification_cycles(
            post_initialisation_start,
            cycle_ends,
            min_cycles=5,
        )
        self.framework_resources = assess_framework_resources(
            framework_resource_observations,
            profile=self.profile,
        )
        if len(framework_resource_observations) < len(cycle_ends):
            self.framework_resources["verdict"] = "REJECT"
            self.framework_resources["failures"].append(
                "framework resource observations do not cover every qualification cycle"
            )
        if (
            self.qualification["verdict"] != "ACCEPT"
            or self.framework_resources["verdict"] != "ACCEPT"
        ):
            self._hold("qualification assessment failed")
            return self.qualification
        self.qualification_evidence = build_qualification_evidence_record(
            evidence_id=f"{self.identity.run_id}:qualification",
            profile_id=self.profile.profile_id,
            initialisation=self.initialisation,
            qualification=self.qualification,
            framework_resources=self.framework_resources,
            **self.identity.as_dict(),
        )
        return self.qualification

    def establish_application_ready_baseline(
        self,
        observation: Mapping[str, Any],
        *,
        cold_baseline: Mapping[str, Any],
        observed_at: str,
        qualification_evidence: Mapping[str, Any] | None = None,
    ) -> ApplicationReadyBaselineAdmission:
        self._require_active()
        if self.qualification_evidence is None:
            raise RehearsalHalt("application-ready baseline requires accepted qualification")
        evidence = qualification_evidence or self.qualification_evidence
        try:
            record = build_application_ready_baseline_record(
                observation,
                qualification_evidence=evidence,
                cold_baseline=cold_baseline,
                observed_at=observed_at,
                profile=self.profile,
                **self.identity.as_dict(),
            )
            admission = self.registry.establish(record)
        except (ApplicationReadyBaselineError, TypeError, ValueError) as exc:
            self._hold(f"application-ready baseline refused: {exc}")
            raise
        self.baseline_record = record
        self.baseline_admission = admission
        return admission

    def invalidate_qualification(self, reason: str = "qualification_invalidated") -> None:
        self._require_active()
        if self.baseline_admission is not None:
            self.registry.invalidate(self.baseline_admission, reason)
        self._hold(f"qualification invalidated: {reason}")

    def run_application(
        self,
        final_reading: Mapping[str, Any] | None,
        *,
        admission: ApplicationReadyBaselineAdmission | None = None,
    ) -> dict[str, Any]:
        self._require_active()
        selected = admission or self.baseline_admission
        if selected is None or self.baseline_record is None:
            raise RehearsalHalt("application execution requires an admitted baseline")
        try:
            baseline = self.registry.require_valid(
                selected,
                identities=self.identity.as_dict(),
                current_reading=self.baseline_record["reading"],
                tolerance=64,
            )
            execution: dict[str, Any] = {"simulated_adapter_exercised": False}
            if self.adapter is not None:
                app_start = baseline["reading"]
                self.adapter.free_bytes = int(app_start["total_free"])
                self.adapter.capture_baseline()
                self.adapter.bind_lifecycle_run_context(
                    run_id=self.identity.run_id,
                    objective_id=self.identity.objective_id,
                    target_id=self.identity.target_id,
                    session_id=self.identity.session_id,
                    max_reclaim_tolerance_bytes=64,
                )
                payload = self.adapter.execute(
                    (
                        Operation(
                            op="observe_application_lifecycle",
                            args={"command": "C:Avail", "scenario": "ok"},
                        ),
                    ),
                    max_scratch_bytes=65536,
                )
                self.adapter.cleanup(())
                if final_reading is not None:
                    self.adapter.free_bytes = int(final_reading["total_free"])
                final_evidence = self.adapter.collect_lifecycle_final_verification(
                    baseline_free_bytes=int(app_start["total_free"])
                )
                execution = {
                    "simulated_adapter_exercised": True,
                    "command": "C:Avail",
                    "return_code": self.adapter.last_rc,
                    "execute_evidence": payload.get("application_lifecycle"),
                    "final_evidence": final_evidence,
                }
            assessment = assess_application_reclamation(
                baseline,
                final_reading,
                tolerance=64,
            )
            assessment["execution"] = execution
            self.application = assessment
        except Exception as exc:  # noqa: BLE001 - any execution/evidence failure is objective failure
            self.application = {
                "verdict": "REJECT",
                "reason": f"exceptional application execution: {exc}",
                "exception_type": type(exc).__name__,
            }
        if self.application.get("verdict") != "ACCEPT":
            self._hold("application lifecycle assessment failed")
        return self.application

    def teardown(self, *, verified: bool, detail: str = "") -> dict[str, Any]:
        if self.teardown_result["verdict"] != "NOT_EXECUTED":
            raise RehearsalHalt("teardown may be recorded exactly once")
        self.teardown_result = {
            "verdict": "ACCEPT" if verified else "REJECT",
            "verified": bool(verified),
            "detail": detail,
        }
        if not verified:
            self._hold("managed session teardown was not verified")
        return self.teardown_result

    def report(self) -> dict[str, Any]:
        objective_accepted = all(
            result.get("verdict") == "ACCEPT"
            for result in (
                self.initialisation,
                self.qualification,
                self.framework_resources,
                self.application,
                self.teardown_result,
            )
        )
        disposition = {
            "outcome": self.disposition,
            "hold_reason": self.hold_reason,
            "contact_permitted": self.disposition not in HOLD_DISPOSITIONS,
            "objective_verdict": "ACCEPT" if objective_accepted else "REJECT",
        }
        qualification = dict(self.qualification)
        qualification["framework_resources"] = dict(self.framework_resources)
        if self.qualification_evidence is not None:
            qualification["evidence_id"] = self.qualification_evidence["evidence_id"]
            qualification["evidence_digest"] = self.qualification_evidence["content_digest"]
        application = dict(self.application)
        if self.baseline_record is not None:
            application["application_ready_baseline"] = dict(self.baseline_record)
        report = build_combined_report(
            cold_start_comparison=self.cold_start_comparison,
            initialisation=self.initialisation,
            qualification=qualification,
            application=application,
            disposition=disposition,
            teardown=self.teardown_result,
        )
        report["offline_rehearsal_only"] = True
        report["live_environment_qualified"] = False
        return report


def run_offline_rehearsal(
    *,
    identity: RehearsalIdentity,
    cold: Mapping[str, Any] | None,
    after_initialisation: Mapping[str, Any] | None,
    cycle_ends: Sequence[Mapping[str, Any] | None],
    framework_resource_observations: Sequence[Mapping[str, Any] | None],
    application_ready: Mapping[str, Any],
    application_final: Mapping[str, Any] | None,
    observed_at: str,
    adapter: Any | None = None,
    cold_start_comparison: Mapping[str, Any] | None = None,
    teardown_verified: bool = True,
) -> dict[str, Any]:
    """Run the complete offline sequence and always record teardown."""
    rehearsal = QualifiedApplicationLifecycleRehearsal(
        identity,
        adapter=adapter,
        cold_start_comparison=cold_start_comparison,
    )
    try:
        rehearsal.initialise(cold, after_initialisation)
        if rehearsal.disposition not in HOLD_DISPOSITIONS:
            rehearsal.qualify(
                after_initialisation,
                cycle_ends,
                framework_resource_observations,
            )
        if rehearsal.disposition not in HOLD_DISPOSITIONS:
            rehearsal.establish_application_ready_baseline(
                application_ready,
                cold_baseline=cold or {},
                observed_at=observed_at,
            )
        if rehearsal.disposition not in HOLD_DISPOSITIONS:
            rehearsal.run_application(application_final)
    except (ApplicationReadyBaselineError, RehearsalHalt, TypeError, ValueError):
        # The state machine already records a mandatory hold for assessment or
        # evidence refusal.  Teardown still runs in the finally block.
        if rehearsal.disposition not in HOLD_DISPOSITIONS:
            rehearsal._hold("offline rehearsal failed exceptionally")
    finally:
        rehearsal.teardown(verified=teardown_verified)
    return rehearsal.report()


def default_rehearsal_identity(
    *,
    run_id: str = "offline-run",
    target_id: str = "amigaos31-a4000-offline",
    boot_id: str = "offline-boot",
    session_id: str = "offline-session",
) -> RehearsalIdentity:
    """Convenient identity for fictional tests; never a live admission."""
    return RehearsalIdentity(
        run_id=run_id,
        objective_id="QUALIFIED_APPLICATION_LIFECYCLE_ACCEPTANCE",
        target_id=target_id,
        operating_system=PROFILE_OPERATING_SYSTEM,
        route_id=PROFILE_ROUTE_ID,
        boot_id=boot_id,
        session_id=session_id,
    )
