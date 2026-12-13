"""Generic application-lifecycle acceptance contract (post-0.1.0rc1 development).

Independent of any one consumer application. The runner validates structured
lifecycle evidence bound to a verified objective, target, session and run.
Adapter-declared success flags and opt-in booleans are never sufficient alone.

Trusted consumer extensions remain outside any sandbox guarantee: registration
is a trust boundary, not an isolation mechanism.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Mapping, Sequence


LIFECYCLE_CAPABILITY = "lifecycle.application"
_AUTH_SEAL = object()

# Maximum reclaim tolerance the framework will ever honour (fail-closed clamp).
# Unexplained disposable free_bytes jitter must not be concealed by raising this.
ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES = 64


class TerminationClass(str, Enum):
    ORDERLY = "ORDERLY"
    CRASH = "CRASH"
    PORT_CLOSED_WITHOUT_ORDERLY = "PORT_CLOSED_WITHOUT_ORDERLY"
    STILL_RUNNING = "STILL_RUNNING"
    UNKNOWN = "UNKNOWN"


class EvidenceProvenance(str, Enum):
    """Distinguishes harness builders from claimed target observations."""

    SIMULATED = "simulated"
    OBSERVED = "observed"


class VerificationStage(str, Enum):
    EXECUTE = "execute"
    POST_CLEANUP = "post_cleanup"


class LifecyclePhase(str, Enum):
    STARTUP = "startup"
    READINESS = "readiness"
    EXECUTION = "execution"
    SHUTDOWN = "shutdown"
    RECLAMATION = "reclamation"


@dataclass(frozen=True)
class PermittedOperation:
    """One operation admitted under a sealed lifecycle objective (by stage)."""

    op: str
    # Every listed arg must match exactly; extra args on the test op are refused.
    args: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if type(self.op) is not str or not self.op.strip():  # noqa: E721
            raise PermissionError("permitted operation name must be a non-empty str")
        if not isinstance(self.args, Mapping):
            raise PermissionError("permitted operation args must be a mapping")


def _coerce_permitted_ops(
    items: Sequence[PermittedOperation | Mapping[str, Any]] | None,
) -> tuple[PermittedOperation, ...]:
    ops: list[PermittedOperation] = []
    for item in items or ():
        if isinstance(item, PermittedOperation):
            ops.append(item)
        else:
            ops.append(
                PermittedOperation(
                    op=str(item["op"]),
                    args=dict(item.get("args") or {}),
                )
            )
    return tuple(ops)


@dataclass(frozen=True)
class LifecycleObjectiveAuthorisation:
    """Sealed objective binding: target, session, test and permitted ops/args.

    Adapter opt-in flags alone cannot mint this object. Construction requires
    ``seal_lifecycle_objective_authorisation``. Non-fictional runs must receive
    this object from an external caller — adapters must not authorise themselves.
    """

    objective_id: str
    target_id: str
    session_id: str
    test_id: str
    permitted_execute: tuple[PermittedOperation, ...]
    permitted_prepare: tuple[PermittedOperation, ...] = ()
    permitted_cleanup: tuple[PermittedOperation, ...] = ()
    max_reclaim_tolerance_bytes: int = 0
    fictional: bool = True
    _seal: object = field(default=None, repr=False, compare=False)
    _state: dict = field(default_factory=dict, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self._seal is not _AUTH_SEAL:
            raise PermissionError(
                "LifecycleObjectiveAuthorisation requires "
                "seal_lifecycle_objective_authorisation; forged construction refused"
            )
        for name in ("objective_id", "target_id", "session_id", "test_id"):
            value = getattr(self, name)
            if type(value) is not str or not value.strip():  # noqa: E721
                raise PermissionError(f"lifecycle authorisation {name} must be non-empty")
        if type(self.fictional) is not bool:  # noqa: E721
            raise PermissionError("lifecycle authorisation fictional must be a Boolean")
        if type(self.max_reclaim_tolerance_bytes) is not int:  # noqa: E721
            raise PermissionError("max_reclaim_tolerance_bytes must be int")
        if (
            self.max_reclaim_tolerance_bytes < 0
            or self.max_reclaim_tolerance_bytes > ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES
        ):
            raise PermissionError(
                "max_reclaim_tolerance_bytes out of admitted range "
                f"[0, {ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES}]"
            )
        if not self.permitted_execute:
            raise PermissionError(
                "lifecycle authorisation requires permitted execute operations"
            )

    def is_genuine(self) -> bool:
        return self._seal is _AUTH_SEAL

    @property
    def run_id(self) -> str | None:
        value = self._state.get("run_id")
        return value if isinstance(value, str) and value.strip() else None

    def bind_run(self, run_id: str) -> None:
        if type(run_id) is not str or not run_id.strip():  # noqa: E721
            raise PermissionError("run_id must be a non-empty str")
        if self._state.get("run_id"):
            raise PermissionError("lifecycle authorisation already bound to a run")
        self._state["run_id"] = run_id

    def permits(
        self, op_name: str, args: Mapping[str, Any], *, stage: str,
    ) -> bool:
        stage_key = stage.strip().lower()
        if stage_key == "prepare":
            bucket = self.permitted_prepare
        elif stage_key == "execute":
            bucket = self.permitted_execute
        elif stage_key == "cleanup":
            bucket = self.permitted_cleanup
        else:
            return False
        key = op_name.strip().lower()
        # Each authorised operation is matched on its own. An earlier write
        # with the same operation name does not decide a later write.
        for permitted in bucket:
            if permitted.op.strip().lower() != key:
                continue
            if set(args.keys()) != set(permitted.args.keys()):
                continue
            if all(args.get(k) == v for k, v in permitted.args.items()):
                return True
        return False

    def to_public_dict(self) -> dict[str, Any]:
        def _ops(items: tuple[PermittedOperation, ...]) -> list[dict[str, Any]]:
            return [{"op": p.op, "args": dict(p.args)} for p in items]

        return {
            "objective_id": self.objective_id,
            "target_id": self.target_id,
            "session_id": self.session_id,
            "test_id": self.test_id,
            "run_id": self.run_id,
            "fictional": self.fictional,
            "max_reclaim_tolerance_bytes": self.max_reclaim_tolerance_bytes,
            "permitted_prepare": _ops(self.permitted_prepare),
            "permitted_execute": _ops(self.permitted_execute),
            "permitted_cleanup": _ops(self.permitted_cleanup),
        }


def seal_lifecycle_objective_authorisation(
    *,
    objective_id: str,
    target_id: str,
    session_id: str,
    test_id: str,
    permitted_execute: Sequence[PermittedOperation | Mapping[str, Any]] | None = None,
    permitted_prepare: Sequence[PermittedOperation | Mapping[str, Any]] | None = None,
    permitted_cleanup: Sequence[PermittedOperation | Mapping[str, Any]] | None = None,
    # Back-compat alias for permitted_execute.
    permitted_operations: Sequence[PermittedOperation | Mapping[str, Any]] | None = None,
    max_reclaim_tolerance_bytes: int = 0,
    fictional: bool = True,
) -> LifecycleObjectiveAuthorisation:
    execute = _coerce_permitted_ops(permitted_execute or permitted_operations)
    return LifecycleObjectiveAuthorisation(
        objective_id=objective_id,
        target_id=target_id,
        session_id=session_id,
        test_id=test_id,
        permitted_execute=execute,
        permitted_prepare=_coerce_permitted_ops(permitted_prepare),
        permitted_cleanup=_coerce_permitted_ops(permitted_cleanup),
        max_reclaim_tolerance_bytes=max_reclaim_tolerance_bytes,
        fictional=fictional,
        _seal=_AUTH_SEAL,
    )


@dataclass(frozen=True)
class VerifiedAcquisition:
    """Independently verified ownership acquisition for one path."""

    path: str
    artefact_id: str
    content_digest: str
    authorised_op: str


@dataclass
class SessionOwnershipLedger:
    """Runner-controlled session ownership via verified authorised acquisition.

    Adapter-reported owned paths are never trusted alone. Acquisition requires an
    authorised mutation op plus a retained observation artefact whose digest
    verifies against host-retained content.
    """

    session_id: str
    run_id: str
    _owned: dict[str, VerifiedAcquisition] = field(default_factory=dict)

    def acquire_verified(self, acquisition: VerifiedAcquisition) -> None:
        if type(acquisition.path) is not str or not acquisition.path.strip():  # noqa: E721
            raise ValueError("acquisition path must be non-empty str")
        self._owned[acquisition.path] = acquisition

    def release(self, path: str) -> None:
        self._owned.pop(path, None)

    def is_owned(self, path: str) -> bool:
        return path in self._owned

    @property
    def owned_paths(self) -> tuple[str, ...]:
        return tuple(sorted(self._owned))

    def acquisition(self, path: str) -> VerifiedAcquisition | None:
        return self._owned.get(path)


REQUIRED_OBSERVED_ARTEFACT_DOMAINS = frozenset({
    "target_health",
    "process_termination",
    "filesystem",
    "resources",
})


@dataclass(frozen=True)
class ObservationArtefact:
    """Retained observation artefact with a content digest of the actual bytes.

    Identifiers and provenance labels alone are insufficient: validation must
    re-read retained content and verify the digest.
    """

    domain: str
    artefact_id: str
    content_digest: str
    captured_seq: int = 0

    def __post_init__(self) -> None:
        if type(self.domain) is not str or not self.domain.strip():  # noqa: E721
            raise ValueError("observation artefact domain must be non-empty str")
        if type(self.artefact_id) is not str or not self.artefact_id.strip():  # noqa: E721
            raise ValueError("observation artefact_id must be non-empty str")
        if type(self.content_digest) is not str or not self.content_digest.strip():  # noqa: E721
            raise ValueError("observation artefact content_digest must be non-empty str")
        if type(self.captured_seq) is not int or isinstance(self.captured_seq, bool):  # noqa: E721
            raise ValueError("observation artefact captured_seq must be int")
        if self.captured_seq < 0:
            raise ValueError("observation artefact captured_seq must be >= 0")



def is_genuine_lifecycle_authorisation(auth: Any) -> bool:
    return isinstance(auth, LifecycleObjectiveAuthorisation) and auth.is_genuine()


@dataclass(frozen=True)
class LifecycleEvidenceBinding:
    """Expected binding for evidence belonging to the current run."""

    run_id: str
    objective_id: str
    target_id: str
    session_id: str
    allow_simulated: bool
    # When True, OBSERVED artefacts must verify against a retained artefact store.
    require_retained_artefact_verification: bool = False
    # Maximum allowed (store.current_seq - artefact.captured_seq); 0 = current only.
    max_artefact_staleness_seq: int = 0


@dataclass(frozen=True)
class PhaseRecord:
    """One mandatory lifecycle phase with independently checkable fields."""

    completed: bool
    observer: str
    detail: str = ""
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
    provenance: EvidenceProvenance
    verification_stage: VerificationStage
    run_id: str = ""
    objective_id: str = ""
    target_id: str = ""
    session_id: str = ""
    session_owned_paths: tuple[str, ...] = ()
    observation_artefacts: tuple[ObservationArtefact, ...] = ()
    adapter_declared_success: bool = False
    notes: str = ""

    def to_public_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["provenance"] = self.provenance.value
        data["verification_stage"] = self.verification_stage.value
        classification = self.termination.classification
        data["termination"]["classification"] = (
            classification.value
            if isinstance(classification, TerminationClass)
            else str(classification)
        )
        data["observation_artefacts"] = [
            {
                "domain": a.domain,
                "artefact_id": a.artefact_id,
                "content_digest": a.content_digest,
                "captured_seq": a.captured_seq,
            }
            for a in self.observation_artefacts
        ]
        return data


def lifecycle_required(defn: object) -> bool:
    caps = getattr(defn, "required_capabilities", ()) or ()
    return LIFECYCLE_CAPABILITY in set(caps)


def _require_bool(value: Any, field: str) -> bool:
    if type(value) is not bool:  # noqa: E721
        raise TypeError(f"{field} must be bool")
    return value


def _require_int(value: Any, field: str) -> int:
    if type(value) is not int:  # noqa: E721
        raise TypeError(f"{field} must be int")
    return value


def _require_str(value: Any, field: str, *, allow_empty: bool = False) -> str:
    if type(value) is not str:  # noqa: E721
        raise TypeError(f"{field} must be str")
    if not allow_empty and not value.strip():
        raise ValueError(f"{field} must be non-empty")
    return value


def validate_application_lifecycle_evidence(
    evidence: ApplicationLifecycleEvidence | Mapping[str, Any] | None,
    *,
    binding: LifecycleEvidenceBinding | None = None,
    verification_stage: VerificationStage | str = VerificationStage.EXECUTE,
    authoritative_owned_paths: Sequence[str] | None = None,
    framework_baseline_free_bytes: int | None = None,
    max_tolerance_bytes: int = 0,
    require_filesystem_clean: bool | None = None,
    require_resource_reclaim: bool | None = None,
    artefact_store: Any | None = None,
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

    if isinstance(verification_stage, VerificationStage):
        stage = verification_stage
    else:
        stage = VerificationStage(str(verification_stage))
    if evidence.verification_stage != stage:
        issues.append(
            f"verification_stage mismatch: evidence={evidence.verification_stage.value}, "
            f"expected={stage.value}"
        )

    if binding is not None:
        for attr, expected in (
            ("run_id", binding.run_id),
            ("objective_id", binding.objective_id),
            ("target_id", binding.target_id),
            ("session_id", binding.session_id),
        ):
            actual = getattr(evidence, attr)
            if not actual:
                issues.append(f"lifecycle evidence unbound: missing {attr}")
            elif actual != expected:
                issues.append(
                    f"lifecycle evidence {attr} mismatch: "
                    f"evidence={actual!r}, expected={expected!r}"
                )
        if evidence.provenance == EvidenceProvenance.SIMULATED and not binding.allow_simulated:
            issues.append(
                "simulated lifecycle evidence refused for non-fictional objective"
            )
        # OBSERVED under plain fictional auth is refused unless this is an
        # offline reference fixture that requires retained-artefact verification.
        if (
            evidence.provenance == EvidenceProvenance.OBSERVED
            and binding.allow_simulated
            and not binding.require_retained_artefact_verification
        ):
            issues.append(
                "observed provenance refused under fictional/simulated authorisation"
            )
    else:
        issues.append("lifecycle evidence binding missing")

    if evidence.provenance == EvidenceProvenance.OBSERVED:
        require_store = bool(
            binding is not None and binding.require_retained_artefact_verification
        ) or (artefact_store is not None)
        issues.extend(
            _validate_observation_artefacts(
                evidence.observation_artefacts,
                artefact_store=artefact_store,
                require_store_verification=require_store,
                max_staleness_seq=(
                    binding.max_artefact_staleness_seq if binding is not None else 0
                ),
                evidence=evidence,
                binding_run_id=evidence.run_id,
                binding_target_id=evidence.target_id,
                verification_stage=evidence.verification_stage.value,
            )
        )
    elif evidence.observation_artefacts:
        issues.append(
            "observation artefacts present under non-observed provenance"
        )

    if evidence.adapter_declared_success and not (
        evidence.startup.completed
        and evidence.readiness.completed
        and evidence.execution.completed
    ):
        issues.append(
            "adapter_declared_success is insufficient without completed phase records"
        )

    # Execute-stage mandatory phases.
    execute_phases = (
        ("startup", evidence.startup),
        ("readiness", evidence.readiness),
        ("execution", evidence.execution),
    )
    for phase_name, phase in execute_phases:
        if not phase.completed:
            issues.append(f"lifecycle phase not completed: {phase_name}")
        if not str(phase.observer).strip():
            issues.append(f"lifecycle phase missing observer: {phase_name}")

    if stage == VerificationStage.POST_CLEANUP:
        for phase_name, phase in (
            ("shutdown", evidence.shutdown),
            ("reclamation", evidence.reclamation),
        ):
            if not phase.completed:
                issues.append(f"lifecycle phase not completed: {phase_name}")
            if not str(phase.observer).strip():
                issues.append(f"lifecycle phase missing observer: {phase_name}")
    else:
        # Mid-run: incomplete shutdown/reclamation is allowed only when not yet
        # claiming orderly post-cleanup success; crash/SF still fail below.
        if evidence.shutdown.completed and not str(evidence.shutdown.observer).strip():
            issues.append("lifecycle phase missing observer: shutdown")
        if evidence.reclamation.completed and not str(evidence.reclamation.observer).strip():
            issues.append("lifecycle phase missing observer: reclamation")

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

    fs_required = (
        require_filesystem_clean
        if require_filesystem_clean is not None
        else stage == VerificationStage.POST_CLEANUP
    )
    res_required = (
        require_resource_reclaim
        if require_resource_reclaim is not None
        else stage == VerificationStage.POST_CLEANUP
    )

    fs = evidence.filesystem
    # Authoritative ownership comes from the runner ledger, not evidence claims.
    auth_paths = tuple(authoritative_owned_paths or ())
    if authoritative_owned_paths is not None:
        claimed = set(fs.owned_paths)
        missing = [p for p in auth_paths if p not in claimed]
        if missing:
            issues.append(
                "session-owned paths omitted from lifecycle evidence: "
                + ", ".join(missing)
            )
        # Evidence may also list session_owned_paths; those cannot substitute for
        # filesystem.owned_paths reconciliation against the runner ledger.
        ledger_missing_from_session_claim = [
            p for p in auth_paths if p not in set(evidence.session_owned_paths)
        ]
        if ledger_missing_from_session_claim:
            issues.append(
                "session-owned paths omitted from evidence session_owned_paths: "
                + ", ".join(ledger_missing_from_session_claim)
            )
        extra = sorted(p for p in fs.owned_paths if p not in set(auth_paths))
        if extra and stage == VerificationStage.POST_CLEANUP:
            issues.append(
                "filesystem owned_paths contradict authoritative session ownership: "
                + ", ".join(extra)
            )

    if fs_required:
        if not fs.observed:
            issues.append("filesystem cleanup observation missing")
        elif fs.still_present:
            issues.append(
                "session-owned paths still present: "
                + ", ".join(fs.still_present)
            )

    res = evidence.resources
    if type(res.tolerance_bytes) is not int or res.tolerance_bytes < 0:  # noqa: E721
        issues.append("resources.tolerance_bytes malformed")
    elif res.tolerance_bytes > max_tolerance_bytes:
        issues.append(
            "excessive reclaim tolerance: "
            f"evidence={res.tolerance_bytes}, allowed={max_tolerance_bytes}"
        )

    if framework_baseline_free_bytes is not None:
        if res.baseline_free_bytes is None:
            issues.append("resources.baseline_free_bytes missing")
        elif res.baseline_free_bytes != framework_baseline_free_bytes:
            issues.append(
                "resources.baseline_free_bytes does not match framework-captured "
                f"baseline: evidence={res.baseline_free_bytes}, "
                f"framework={framework_baseline_free_bytes}"
            )

    if res_required:
        if not res.observed:
            issues.append("baseline-relative resource reclaim observation missing")
        elif not res.restored:
            issues.append(
                "free memory not restored to baseline "
                f"(baseline={res.baseline_free_bytes}, final={res.final_free_bytes})"
            )

    return issues


def _validate_observation_artefacts(
    artefacts: Sequence[ObservationArtefact],
    *,
    artefact_store: Any | None = None,
    require_store_verification: bool = False,
    max_staleness_seq: int = 0,
    evidence: ApplicationLifecycleEvidence | None = None,
    binding_run_id: str = "",
    binding_target_id: str = "",
    verification_stage: str = "",
) -> list[str]:
    issues: list[str] = []
    if not artefacts:
        return [
            "observed provenance requires observation artefacts for target health, "
            "process termination, filesystem and resources"
        ]
    domains = {a.domain for a in artefacts}
    missing = sorted(REQUIRED_OBSERVED_ARTEFACT_DOMAINS - domains)
    if missing:
        issues.append(
            "observed provenance missing artefacts for domains: " + ", ".join(missing)
        )
    if require_store_verification and artefact_store is None:
        issues.append(
            "observed provenance requires retained artefact store verification"
        )
        return issues
    for artefact in artefacts:
        if artefact.domain not in REQUIRED_OBSERVED_ARTEFACT_DOMAINS:
            issues.append(
                f"unsupported observation artefact domain: {artefact.domain!r}"
            )
        if not artefact.artefact_id.strip() or not artefact.content_digest.strip():
            issues.append(
                f"observation artefact for {artefact.domain!r} missing id or digest"
            )
            continue
        if artefact_store is not None:
            issues.extend(
                artefact_store.verify(
                    artefact_id=artefact.artefact_id,
                    expected_digest=artefact.content_digest,
                    domain=artefact.domain,
                    max_staleness_seq=max_staleness_seq,
                )
            )
            if evidence is not None:
                record = artefact_store.get(artefact.artefact_id)
                if record is not None:
                    from atestframework.lifecycle.durable_artefacts import (
                        decode_observation_payload,
                        semantic_issues_for_artefact,
                    )

                    try:
                        payload = decode_observation_payload(record.content)
                    except (UnicodeDecodeError, ValueError, json.JSONDecodeError) as exc:
                        issues.append(
                            f"observation artefact {artefact.artefact_id!r} "
                            f"not decodable for semantic validation: {exc}"
                        )
                        continue
                    # Offline/reference harness payloads may omit semantic wrappers;
                    # require semantic validation only when binding/raw/semantic present
                    # or when the store declares durable genuine mode.
                    if (
                        isinstance(payload.get("semantic"), dict)
                        or getattr(artefact_store, "require_semantic_payloads", False)
                        is True
                    ):
                        issues.extend(
                            semantic_issues_for_artefact(
                                domain=artefact.domain,
                                payload=payload,
                                evidence=evidence,
                                binding_run_id=binding_run_id,
                                binding_target_id=binding_target_id,
                                verification_stage=verification_stage,
                            )
                        )
    return issues


def _from_mapping(data: Mapping[str, Any]) -> ApplicationLifecycleEvidence:
    unknown = set(data.keys()) - {
        "startup",
        "readiness",
        "execution",
        "shutdown",
        "reclamation",
        "target_health",
        "termination",
        "filesystem",
        "resources",
        "provenance",
        "verification_stage",
        "run_id",
        "objective_id",
        "target_id",
        "session_id",
        "session_owned_paths",
        "observation_artefacts",
        "adapter_declared_success",
        "notes",
    }
    if unknown:
        raise ValueError(f"unknown evidence fields: {sorted(unknown)}")

    def phase_strict(key: str) -> PhaseRecord:
        raw = data[key]
        if not isinstance(raw, Mapping):
            raise TypeError(f"{key} must be an object")
        detail = raw.get("detail", "")
        if detail is None:
            detail = ""
        claimed = raw.get("adapter_claimed_ok", False)
        return PhaseRecord(
            completed=_require_bool(raw["completed"], f"{key}.completed"),
            observer=_require_str(
                raw.get("observer", ""), f"{key}.observer", allow_empty=True
            ),
            detail=_require_str(detail, f"{key}.detail", allow_empty=True),
            adapter_claimed_ok=_require_bool(claimed, f"{key}.adapter_claimed_ok"),
        )

    th = data["target_health"]
    if not isinstance(th, Mapping):
        raise TypeError("target_health must be an object")
    term = data["termination"]
    if not isinstance(term, Mapping):
        raise TypeError("termination must be an object")
    fs = data["filesystem"]
    if not isinstance(fs, Mapping):
        raise TypeError("filesystem must be an object")
    res = data["resources"]
    if not isinstance(res, Mapping):
        raise TypeError("resources must be an object")

    classification_raw = term["classification"]
    if type(classification_raw) is not str:  # noqa: E721
        raise TypeError("termination.classification must be str")
    try:
        classification = TerminationClass(classification_raw)
    except ValueError as exc:
        raise ValueError(f"invalid termination.classification: {classification_raw!r}") from exc

    provenance = EvidenceProvenance(_require_str(data["provenance"], "provenance"))
    verification_stage = VerificationStage(
        _require_str(data["verification_stage"], "verification_stage")
    )

    baseline = res.get("baseline_free_bytes")
    final = res.get("final_free_bytes")
    if baseline is not None:
        baseline = _require_int(baseline, "resources.baseline_free_bytes")
    if final is not None:
        final = _require_int(final, "resources.final_free_bytes")
    tolerance = res.get("tolerance_bytes", 0)
    tolerance = _require_int(tolerance, "resources.tolerance_bytes")

    sf_code = th.get("software_failure_code")
    if sf_code is not None:
        sf_code = _require_str(sf_code, "target_health.software_failure_code")

    listen_port = term.get("listen_port_open")
    if listen_port is not None:
        listen_port = _require_bool(listen_port, "termination.listen_port_open")

    owned = tuple(
        _require_str(p, "filesystem.owned_paths[]")
        for p in (fs.get("owned_paths") or ())
    )
    still = tuple(
        _require_str(p, "filesystem.still_present[]")
        for p in (fs.get("still_present") or ())
    )
    session_paths = tuple(
        _require_str(p, "session_owned_paths[]")
        for p in (data.get("session_owned_paths") or ())
    )
    raw_artefacts = data.get("observation_artefacts") or ()
    artefacts: list[ObservationArtefact] = []
    for idx, raw in enumerate(raw_artefacts):
        if not isinstance(raw, Mapping):
            raise TypeError(f"observation_artefacts[{idx}] must be an object")
        seq = raw.get("captured_seq", 0)
        artefacts.append(
            ObservationArtefact(
                domain=_require_str(raw["domain"], f"observation_artefacts[{idx}].domain"),
                artefact_id=_require_str(
                    raw["artefact_id"], f"observation_artefacts[{idx}].artefact_id"
                ),
                content_digest=_require_str(
                    raw["content_digest"],
                    f"observation_artefacts[{idx}].content_digest",
                ),
                captured_seq=_require_int(seq, f"observation_artefacts[{idx}].captured_seq"),
            )
        )

    return ApplicationLifecycleEvidence(
        startup=phase_strict("startup"),
        readiness=phase_strict("readiness"),
        execution=phase_strict("execution"),
        shutdown=phase_strict("shutdown"),
        reclamation=phase_strict("reclamation"),
        target_health=TargetHealthObservation(
            observed=_require_bool(th["observed"], "target_health.observed"),
            healthy=_require_bool(th["healthy"], "target_health.healthy"),
            software_failure_detected=_require_bool(
                th["software_failure_detected"],
                "target_health.software_failure_detected",
            ),
            software_failure_code=sf_code,
            alert_text=_require_str(
                th.get("alert_text", ""), "target_health.alert_text", allow_empty=True
            ),
            observer=_require_str(
                th.get("observer", "unspecified"), "target_health.observer"
            ),
        ),
        termination=ProcessTerminationObservation(
            observed=_require_bool(term["observed"], "termination.observed"),
            classification=classification,
            listen_port_open=listen_port,
            orderly_shutdown_acknowledged=_require_bool(
                term.get("orderly_shutdown_acknowledged", False),
                "termination.orderly_shutdown_acknowledged",
            ),
            observer=_require_str(
                term.get("observer", "unspecified"), "termination.observer"
            ),
            detail=_require_str(
                term.get("detail", ""), "termination.detail", allow_empty=True
            ),
        ),
        filesystem=FilesystemCleanupObservation(
            observed=_require_bool(fs["observed"], "filesystem.observed"),
            owned_paths=owned,
            still_present=still,
            observer=_require_str(
                fs.get("observer", "unspecified"), "filesystem.observer"
            ),
        ),
        resources=ResourceReclaimObservation(
            observed=_require_bool(res["observed"], "resources.observed"),
            baseline_free_bytes=baseline,
            final_free_bytes=final,
            tolerance_bytes=tolerance,
            observer=_require_str(
                res.get("observer", "unspecified"), "resources.observer"
            ),
        ),
        provenance=provenance,
        verification_stage=verification_stage,
        run_id=_require_str(data.get("run_id", ""), "run_id", allow_empty=True),
        objective_id=_require_str(
            data.get("objective_id", ""), "objective_id", allow_empty=True
        ),
        target_id=_require_str(data.get("target_id", ""), "target_id", allow_empty=True),
        session_id=_require_str(
            data.get("session_id", ""), "session_id", allow_empty=True
        ),
        session_owned_paths=session_paths,
        observation_artefacts=tuple(artefacts),
        adapter_declared_success=_require_bool(
            data.get("adapter_declared_success", False), "adapter_declared_success"
        ),
        notes=_require_str(data.get("notes", ""), "notes", allow_empty=True),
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
        "unbound",
        "mismatch",
        "omitted",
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
    provenance: EvidenceProvenance = EvidenceProvenance.SIMULATED,
    verification_stage: VerificationStage = VerificationStage.EXECUTE,
    run_id: str = "",
    objective_id: str = "",
    target_id: str = "",
    session_id: str = "",
    still_present: tuple[str, ...] = (),
    shutdown_completed: bool = True,
    reclamation_completed: bool = True,
    tolerance_bytes: int = 0,
    observation_artefacts: tuple[ObservationArtefact, ...] = (),
) -> ApplicationLifecycleEvidence:
    """Evidence bundle helper (still subject to independent validation).

    Does not invent observation digests. OBSERVED provenance requires the
    caller to supply artefacts retained with verified content digests.
    """
    final = baseline_free_bytes if final_free_bytes is None else final_free_bytes
    return ApplicationLifecycleEvidence(
        startup=ok_phase(observer, "started"),
        readiness=ok_phase(observer, "ready"),
        execution=ok_phase(observer, "protocol executed"),
        shutdown=ok_phase(observer, "orderly shutdown")
        if shutdown_completed
        else missing_phase(observer),
        reclamation=ok_phase(observer, "resources reclaimed")
        if reclamation_completed
        else missing_phase(observer),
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
            still_present=still_present,
            observer=observer,
        ),
        resources=ResourceReclaimObservation(
            observed=True,
            baseline_free_bytes=baseline_free_bytes,
            final_free_bytes=final,
            tolerance_bytes=tolerance_bytes,
            observer=observer,
        ),
        provenance=provenance,
        verification_stage=verification_stage,
        run_id=run_id,
        objective_id=objective_id,
        target_id=target_id,
        session_id=session_id,
        session_owned_paths=owned_paths,
        observation_artefacts=observation_artefacts,
        adapter_declared_success=adapter_declared_success,
    )


@dataclass(frozen=True)
class SessionOwnershipRecord:
    """Explicit session ownership and mutation accounting."""

    session_id: str
    owned_paths: tuple[str, ...]
    mutated: bool
    stateful: bool = True
