"""Generic application-lifecycle acceptance contract (post-0.1.0rc1 development).

Independent of any one consumer application. The runner validates structured
lifecycle evidence; adapter-declared success flags are never sufficient alone.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Mapping


LIFECYCLE_CAPABILITY = "lifecycle.application"


class TerminationClass(str, Enum):
    ORDERLY = "ORDERLY"
    CRASH = "CRASH"
    PORT_CLOSED_WITHOUT_ORDERLY = "PORT_CLOSED_WITHOUT_ORDERLY"
    STILL_RUNNING = "STILL_RUNNING"
    UNKNOWN = "UNKNOWN"


class LifecyclePhase(str, Enum):
    STARTUP = "startup"
    READINESS = "readiness"
    EXECUTION = "execution"
    SHUTDOWN = "shutdown"
    RECLAMATION = "reclamation"


@dataclass(frozen=True)
class PhaseRecord:
    """One mandatory lifecycle phase with independently checkable fields."""

    completed: bool
    observer: str
    detail: str = ""
    # Adapter may claim success; runner still requires completed+observer.
    adapter_claimed_ok: bool = False


@dataclass(frozen=True)
class TargetHealthObservation:
    """Independently observed target health (not an adapter success flag)."""

    observed: bool
    healthy: bool
    software_failure_detected: bool
    software_failure_code: str | None = None
    alert_text: str = ""
    observer: str = "unspecified"


@dataclass(frozen=True)
class ProcessTerminationObservation:
    """Independently observed process/listener disposition."""

    observed: bool
    classification: TerminationClass
    listen_port_open: bool | None = None
    orderly_shutdown_acknowledged: bool = False
    observer: str = "unspecified"
    detail: str = ""


@dataclass(frozen=True)
class FilesystemCleanupObservation:
    """Independently observed filesystem cleanup of session-owned paths."""

    observed: bool
    owned_paths: tuple[str, ...] = ()
    still_present: tuple[str, ...] = ()
    observer: str = "unspecified"

    @property
    def clean(self) -> bool:
        return self.observed and not self.still_present


@dataclass(frozen=True)
class ResourceReclaimObservation:
    """Baseline-relative resource reclaim (independent measurement)."""

    observed: bool
    baseline_free_bytes: int | None = None
    final_free_bytes: int | None = None
    # Allow small measurement jitter; exact equality when tolerance_bytes == 0.
    tolerance_bytes: int = 0
    observer: str = "unspecified"

    @property
    def restored(self) -> bool:
        if (
            not self.observed
            or self.baseline_free_bytes is None
            or self.final_free_bytes is None
        ):
            return False
        delta = abs(int(self.final_free_bytes) - int(self.baseline_free_bytes))
        return delta <= int(self.tolerance_bytes)


@dataclass
class ApplicationLifecycleEvidence:
    """Mandatory evidence bundle for application-lifecycle workloads."""

    startup: PhaseRecord
    readiness: PhaseRecord
    execution: PhaseRecord
    shutdown: PhaseRecord
    reclamation: PhaseRecord
    target_health: TargetHealthObservation
    termination: ProcessTerminationObservation
    filesystem: FilesystemCleanupObservation
    resources: ResourceReclaimObservation
    session_owned_paths: tuple[str, ...] = ()
    # Explicitly ignored by validate_application_lifecycle_evidence alone.
    adapter_declared_success: bool = False
    notes: str = ""

    def to_public_dict(self) -> dict[str, Any]:
        data = asdict(self)
        # dataclasses.asdict leaves str-Enum members as Enum objects; JSON and
        # round-trip validation need the plain value string.
        classification = self.termination.classification
        data["termination"]["classification"] = (
            classification.value
            if isinstance(classification, TerminationClass)
            else str(classification)
        )
        return data


def lifecycle_required(defn: object) -> bool:
    caps = getattr(defn, "required_capabilities", ()) or ()
    return LIFECYCLE_CAPABILITY in set(caps)


def validate_application_lifecycle_evidence(
    evidence: ApplicationLifecycleEvidence | Mapping[str, Any] | None,
    *,
    require_filesystem_clean: bool = True,
    require_resource_reclaim: bool = True,
) -> list[str]:
    """Fail-closed independent validation. Does not trust adapter_declared_success."""

    issues: list[str] = []
    if evidence is None:
        return ["application lifecycle evidence missing"]

    if isinstance(evidence, Mapping):
        try:
            evidence = _from_mapping(evidence)
        except (KeyError, TypeError, ValueError) as exc:
            return [f"application lifecycle evidence malformed: {exc}"]

    if evidence.adapter_declared_success and not (
        evidence.startup.completed
        and evidence.readiness.completed
        and evidence.execution.completed
        and evidence.shutdown.completed
        and evidence.reclamation.completed
    ):
        issues.append(
            "adapter_declared_success is insufficient without completed phase records"
        )

    for phase_name, phase in (
        ("startup", evidence.startup),
        ("readiness", evidence.readiness),
        ("execution", evidence.execution),
        ("shutdown", evidence.shutdown),
        ("reclamation", evidence.reclamation),
    ):
        if not phase.completed:
            issues.append(f"lifecycle phase not completed: {phase_name}")
        if not str(phase.observer).strip():
            issues.append(f"lifecycle phase missing observer: {phase_name}")

    health = evidence.target_health
    if not health.observed:
        issues.append("target-health observation missing")
    else:
        if health.software_failure_detected:
            code = health.software_failure_code or "unknown"
            issues.append(f"software failure detected: {code}")
        if not health.healthy:
            issues.append("target-health reported unhealthy")

    term = evidence.termination
    if not term.observed:
        issues.append("process termination observation missing")
    else:
        if term.classification == TerminationClass.CRASH:
            issues.append("process termination classified as CRASH")
        elif term.classification == TerminationClass.PORT_CLOSED_WITHOUT_ORDERLY:
            issues.append(
                "listen port closed without orderly shutdown acknowledgement"
            )
        elif term.classification == TerminationClass.STILL_RUNNING:
            issues.append("process/listener still running after shutdown phase")
        elif term.classification == TerminationClass.UNKNOWN:
            issues.append("process termination classification UNKNOWN")
        elif term.classification == TerminationClass.ORDERLY:
            if not term.orderly_shutdown_acknowledged:
                issues.append(
                    "ORDERLY termination requires orderly_shutdown_acknowledged"
                )
            if term.listen_port_open is True:
                issues.append("ORDERLY termination but listen port still open")

    fs = evidence.filesystem
    if require_filesystem_clean:
        if not fs.observed:
            issues.append("filesystem cleanup observation missing")
        elif fs.still_present:
            issues.append(
                "session-owned paths still present: "
                + ", ".join(fs.still_present)
            )

    res = evidence.resources
    if require_resource_reclaim:
        if not res.observed:
            issues.append("baseline-relative resource reclaim observation missing")
        elif not res.restored:
            issues.append(
                "free memory not restored to baseline "
                f"(baseline={res.baseline_free_bytes}, final={res.final_free_bytes})"
            )

    return issues


def _from_mapping(data: Mapping[str, Any]) -> ApplicationLifecycleEvidence:
    def phase(key: str) -> PhaseRecord:
        raw = data[key]
        return PhaseRecord(
            completed=bool(raw["completed"]),
            observer=str(raw.get("observer", "")),
            detail=str(raw.get("detail", "")),
            adapter_claimed_ok=bool(raw.get("adapter_claimed_ok", False)),
        )

    th = data["target_health"]
    term = data["termination"]
    fs = data["filesystem"]
    res = data["resources"]
    return ApplicationLifecycleEvidence(
        startup=phase("startup"),
        readiness=phase("readiness"),
        execution=phase("execution"),
        shutdown=phase("shutdown"),
        reclamation=phase("reclamation"),
        target_health=TargetHealthObservation(
            observed=bool(th["observed"]),
            healthy=bool(th["healthy"]),
            software_failure_detected=bool(th["software_failure_detected"]),
            software_failure_code=th.get("software_failure_code"),
            alert_text=str(th.get("alert_text", "")),
            observer=str(th.get("observer", "unspecified")),
        ),
        termination=ProcessTerminationObservation(
            observed=bool(term["observed"]),
            classification=TerminationClass(str(term["classification"])),
            listen_port_open=term.get("listen_port_open"),
            orderly_shutdown_acknowledged=bool(
                term.get("orderly_shutdown_acknowledged", False)
            ),
            observer=str(term.get("observer", "unspecified")),
            detail=str(term.get("detail", "")),
        ),
        filesystem=FilesystemCleanupObservation(
            observed=bool(fs["observed"]),
            owned_paths=tuple(fs.get("owned_paths") or ()),
            still_present=tuple(fs.get("still_present") or ()),
            observer=str(fs.get("observer", "unspecified")),
        ),
        resources=ResourceReclaimObservation(
            observed=bool(res["observed"]),
            baseline_free_bytes=res.get("baseline_free_bytes"),
            final_free_bytes=res.get("final_free_bytes"),
            tolerance_bytes=int(res.get("tolerance_bytes") or 0),
            observer=str(res.get("observer", "unspecified")),
        ),
        session_owned_paths=tuple(data.get("session_owned_paths") or ()),
        adapter_declared_success=bool(data.get("adapter_declared_success", False)),
        notes=str(data.get("notes", "")),
    )


def ok_phase(observer: str, detail: str = "") -> PhaseRecord:
    return PhaseRecord(
        completed=True, observer=observer, detail=detail, adapter_claimed_ok=True
    )


def missing_phase(observer: str = "none") -> PhaseRecord:
    return PhaseRecord(completed=False, observer=observer, detail="missing")


def disposition_for_lifecycle_issues(issues: list[str]) -> str:
    """Map independent lifecycle failures to durable disposition names.

    Incomplete safety/lifecycle evidence → UNKNOWN.
    Crash / Software Failure / failed reclaim → TAINTED.
    """
    joined = " | ".join(issues).lower()
    incomplete = (
        "missing",
        "incomplete",
        "unknown",
        "not completed",
        "malformed",
    )
    if any(tok in joined for tok in incomplete) and "software failure" not in joined:
        if "crash" not in joined and "still present" not in joined:
            return "UNKNOWN"
    return "TAINTED"


def build_orderly_lifecycle_evidence(
    *,
    observer: str,
    owned_paths: tuple[str, ...],
    baseline_free_bytes: int,
    final_free_bytes: int | None = None,
    adapter_declared_success: bool = True,
) -> ApplicationLifecycleEvidence:
    """Complete positive evidence bundle (still subject to independent validation)."""
    final = baseline_free_bytes if final_free_bytes is None else final_free_bytes
    return ApplicationLifecycleEvidence(
        startup=ok_phase(observer, "started"),
        readiness=ok_phase(observer, "ready"),
        execution=ok_phase(observer, "protocol executed"),
        shutdown=ok_phase(observer, "orderly shutdown"),
        reclamation=ok_phase(observer, "resources reclaimed"),
        target_health=TargetHealthObservation(
            observed=True,
            healthy=True,
            software_failure_detected=False,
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
            owned_paths=owned_paths,
            still_present=(),
            observer=observer,
        ),
        resources=ResourceReclaimObservation(
            observed=True,
            baseline_free_bytes=baseline_free_bytes,
            final_free_bytes=final,
            tolerance_bytes=0,
            observer=observer,
        ),
        session_owned_paths=owned_paths,
        adapter_declared_success=adapter_declared_success,
    )


@dataclass(frozen=True)
class SessionOwnershipRecord:
    """Explicit session ownership and mutation accounting."""

    session_id: str
    owned_paths: tuple[str, ...]
    mutated: bool
    stateful: bool = True
