"""Confined physical application lifecycle.

One sealed command, one identity read, one owned ``RAM:`` fixture and the
existing dedicated ``ATEST-FW`` Shell. ``amiga_exec`` stays refused. Live
contact stays disabled: this module can be exercised offline only.

The captured return code is the confined script's ``IF WARN`` classification
(``0`` or ``10``). It is not a numeric ``$RC``.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from atestframework.adapt.amigent.echo_shell_route_admission import STAGING_DIR
from atestframework.lifecycle.application_lifecycle import (
    ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
)

# Live execution authority is intentionally off. Offline regression is the
# only path this module will run.
PHYSICAL_APPLICATION_LIVE_CONTACT_ENABLED = False

# Private token. The Shell route accepts a sealed application only when the
# caller passes this same object.
SEALED_APPLICATION_ROUTE = object()

_REFUSED_OPS = frozenset(
    {
        "amiga_exec",
        "amiga_run",
        "amiga_start",
        "amiga_job",
        "amiga_status",
        "amiga_put_tree",
        "amiga_delete",
        "amiga_write_text",
    }
)


class PhysicalApplicationBlocked(PermissionError):
    """The lifecycle stopped before command execution."""


@dataclass(frozen=True)
class ApplicationWorkload:
    """One admitted application. The lifecycle is not specific to Search."""

    workload_id: str
    command: str
    identity_path: str
    identity_version: bytes
    fixture_path: str
    fixture_bytes: bytes
    expected_stdout: bytes

    def __post_init__(self) -> None:
        if "\n" in self.command or "NewShell" in self.command or "EndShell" in self.command:
            raise ValueError("application command must be one line and must not open a Shell")
        if not self.fixture_path.startswith(STAGING_DIR + "/"):
            raise ValueError("fixture path must sit in the owned staging directory")
        if self.identity_path == self.fixture_path or "*" in self.identity_path:
            raise ValueError("identity path must be one exact file")


SEARCH_WORKLOAD_ID = "apolloos.search.unterminated_final_line"
SEARCH_IDENTITY_PATH = "C:Search"
SEARCH_VERSION = b"$VER: Search 42.4 (6.4.2008)"
SEARCH_FIXTURE_PATH = f"{STAGING_DIR}/hay.txt"
SEARCH_FIXTURE_BYTES = b"needle"
SEARCH_COMMAND = f"C:Search FROM {SEARCH_FIXTURE_PATH} SEARCH needle"
SEARCH_EXPECTED_STDOUT = b"     1 needle\n"


def search_unterminated_line_workload() -> ApplicationWorkload:
    """First supported workload. The same seal accepts any other command."""
    if b"\n" in SEARCH_FIXTURE_BYTES:
        raise ValueError("Search haystack must not contain a newline")
    return ApplicationWorkload(
        workload_id=SEARCH_WORKLOAD_ID,
        command=SEARCH_COMMAND,
        identity_path=SEARCH_IDENTITY_PATH,
        identity_version=SEARCH_VERSION,
        fixture_path=SEARCH_FIXTURE_PATH,
        fixture_bytes=SEARCH_FIXTURE_BYTES,
        expected_stdout=SEARCH_EXPECTED_STDOUT,
    )


@dataclass(frozen=True)
class PhysicalApplicationAuthorisation:
    session_id: str
    workload: ApplicationWorkload

    def permits_command(self, command: str) -> bool:
        return command == self.workload.command


@dataclass(frozen=True)
class AdmissionDecision:
    admitted: bool
    reason: str


def seal_physical_application_authorisation(
    *,
    session_id: str,
    workload: ApplicationWorkload,
) -> PhysicalApplicationAuthorisation:
    if not session_id.strip():
        raise PhysicalApplicationBlocked("managed session id is required")
    return PhysicalApplicationAuthorisation(session_id=session_id, workload=workload)


def assess_physical_application_op(
    authorisation: PhysicalApplicationAuthorisation,
    operation: str,
    arguments: dict | None = None,
) -> AdmissionDecision:
    """Admit identity read and the exact fixture write. Refuse everything else."""
    args = dict(arguments or {})
    op = (operation or "").strip()
    blob = " ".join(str(v) for v in args.values())
    if op in _REFUSED_OPS or "NewShell" in blob or "EndShell" in blob:
        return AdmissionDecision(False, f"{op or 'empty'} refused")
    workload = authorisation.workload
    if op in {"amiga_get", "amiga_get_bytes"} and args.get("path") == workload.identity_path:
        if set(args) != {"path"}:
            return AdmissionDecision(False, "identity read accepts only the sealed path")
        return AdmissionDecision(True, "identity read")
    if op == "amiga_put":
        if args.get("amiga_path") != workload.fixture_path:
            return AdmissionDecision(False, "fixture path is not sealed")
        if args.get("data") != workload.fixture_bytes:
            return AdmissionDecision(False, "fixture contents are not sealed")
        return AdmissionDecision(True, "fixture write")
    return AdmissionDecision(False, f"{op or 'empty'} is outside the application lifecycle")


@dataclass
class PhysicalApplicationResult:
    functional: str
    cleanup: str
    tainted: bool
    stdout_matches: bool
    return_code_capture: str
    if_warn: bool | None
    recorded_classification: int | None
    identity_sha256: str
    version_matched: bool
    reclamation_shortfall_bytes: int | None
    tolerance_bytes: int
    route_outcome: str
    blocked_reason: str = ""


def run_physical_application(
    *,
    authorisation: PhysicalApplicationAuthorisation,
    managed_session_id: str,
    contact_mode: str,
    get_bytes,
    put_bytes,
    read_free_bytes,
    route_kwargs: dict,
) -> PhysicalApplicationResult:
    """Run one sealed application offline on the dedicated Shell.

    ``contact_mode`` other than ``offline`` is refused. No target call is made
    on that refusal.
    """
    if contact_mode != "offline" or PHYSICAL_APPLICATION_LIVE_CONTACT_ENABLED:
        raise PhysicalApplicationBlocked(
            "live physical application contact is not enabled"
        )
    if managed_session_id != authorisation.session_id:
        raise PhysicalApplicationBlocked("managed session does not match the authorisation")

    identity_decision = assess_physical_application_op(
        authorisation,
        "amiga_get_bytes",
        {"path": authorisation.workload.identity_path},
    )
    if not identity_decision.admitted:
        raise PhysicalApplicationBlocked(identity_decision.reason)
    identity = bytes(get_bytes(authorisation.workload.identity_path))
    version_matched = authorisation.workload.identity_version in identity
    digest = hashlib.sha256(identity).hexdigest()
    if not version_matched:
        return PhysicalApplicationResult(
            functional="NOT_EXECUTED",
            cleanup="CLEANUP_NOT_REQUIRED",
            tainted=False,
            stdout_matches=False,
            return_code_capture="",
            if_warn=None,
            recorded_classification=None,
            identity_sha256=digest,
            version_matched=False,
            reclamation_shortfall_bytes=None,
            tolerance_bytes=ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
            route_outcome="NOT_EXECUTED",
            blocked_reason="installed binary version string does not match",
        )

    baseline = int(read_free_bytes())
    fixture = authorisation.workload.fixture_bytes
    write_decision = assess_physical_application_op(
        authorisation,
        "amiga_put",
        {"amiga_path": authorisation.workload.fixture_path, "data": fixture},
    )
    if not write_decision.admitted:
        raise PhysicalApplicationBlocked(write_decision.reason)

    def prepare_owned_files() -> None:
        put_bytes(fixture, authorisation.workload.fixture_path)

    from atestframework.adapt.amigent.echo_shell_route_runner import (
        run_echo_shell_route,
    )

    route = run_echo_shell_route(
        command=authorisation.workload.command,
        dedicated_framework_shell_only=True,
        evaluate_oracle=False,
        sealed_application=SEALED_APPLICATION_ROUTE,
        prepare_owned_files=prepare_owned_files,
        owned_file_paths=(authorisation.workload.fixture_path,),
        **route_kwargs,
    )
    stdout = route.stdout_bytes
    if stdout is None and route.stdout_raw:
        stdout = route.stdout_raw.encode("iso-8859-1", errors="replace")
    matches = stdout == authorisation.workload.expected_stdout
    classification = route.rc if route.rc in (0, 10) else None
    if_warn = None if classification is None else classification == 10
    final = int(read_free_bytes())
    shortfall = baseline - final
    reclamation_ok = 0 <= shortfall <= ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES
    route_ok = route.outcome == "PASS"
    functional = "PASS" if route_ok and matches and if_warn is False else "FAIL"
    if not route_ok:
        functional = "FAIL"
    cleanup = "COMPLETED" if route_ok and reclamation_ok else "CLEANUP_FAILED"
    return PhysicalApplicationResult(
        functional=functional,
        cleanup=cleanup,
        tainted=cleanup == "CLEANUP_FAILED",
        stdout_matches=matches,
        return_code_capture="if_warn" if classification is not None else "unrecognised",
        if_warn=if_warn,
        recorded_classification=classification,
        identity_sha256=digest,
        version_matched=True,
        reclamation_shortfall_bytes=shortfall,
        tolerance_bytes=ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
        route_outcome=route.outcome,
        blocked_reason="" if route_ok else route.reason,
    )
