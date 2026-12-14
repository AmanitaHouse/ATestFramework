"""Confined physical application lifecycle.

One sealed ``confined_application`` operation, one identity read, one owned
``RAM:`` fixture and the existing dedicated ``ATEST-FW`` Shell. ``amiga_exec``
stays refused. A baseline session is not authority. Search execution stays
disabled. The identity read uses the same channel admission and does not
execute the command.

The captured return code is the confined script's ``IF WARN`` classification
(``0`` or ``10``). It is not a numeric ``$RC``.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from atestframework.adapt.amigent.echo_shell_route_admission import (
    RC_PATH,
    SCRIPT_PATH,
    STAGING_DIR,
    STDOUT_PATH,
    build_if_warn_capture_script,
)
from atestframework.adapt.amigent.physical_authorisation import (
    CONFINED_APPLICATION_OPERATION,
    AdmittedExecutionOwnership,
    SessionAuthorisation,
    mark_provider_launch_consumed,
    require_issued_approval_for_nonfictional,
    requires_issued_approval,
    verify_admitted_execution_ownership,
)
from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_network import parse_endpoint, tls_fingerprint
from atestframework.adapt.protocol import ResourceSnapshot
from atestframework.disposition.store import DispositionStore, TargetDisposition
from atestframework.lifecycle.application_lifecycle import (
    ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
)
from atestframework.persist import atomic_write_json

# Search execution stays off. A controlled transport on the real adapter is
# the regression path. A socket is refused until this flag is enabled.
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
    identity_sha256: str

    def __post_init__(self) -> None:
        if "\n" in self.command or "NewShell" in self.command or "EndShell" in self.command:
            raise ValueError("application command must be one line and must not open a Shell")
        if not self.fixture_path.startswith(STAGING_DIR + "/"):
            raise ValueError("fixture path must sit in the owned staging directory")
        if self.identity_path == self.fixture_path or "*" in self.identity_path:
            raise ValueError("identity path must be one exact file")
        if len(self.identity_sha256) != 64:
            raise ValueError("approved binary digest must be 64 hex characters")


SEARCH_WORKLOAD_ID = "apolloos.search.unterminated_final_line"
SEARCH_IDENTITY_PATH = "C:Search"
SEARCH_VERSION = b"$VER: Search 42.4 (6.4.2008)"
SEARCH_FIXTURE_PATH = f"{STAGING_DIR}/hay.txt"
SEARCH_FIXTURE_BYTES = b"needle"
SEARCH_COMMAND = f"C:Search FROM {SEARCH_FIXTURE_PATH} SEARCH needle"
SEARCH_EXPECTED_STDOUT = b"     1 needle\n"


def application_workload_digest(workload: ApplicationWorkload) -> str:
    """Digest of the exact command, script, fixture and permitted paths."""
    payload = {
        "workload_id": workload.workload_id,
        "command": workload.command,
        "script": build_if_warn_capture_script(workload.command),
        "fixture_path": workload.fixture_path,
        "fixture_sha256": hashlib.sha256(workload.fixture_bytes).hexdigest(),
        "expected_stdout_sha256": hashlib.sha256(workload.expected_stdout).hexdigest(),
        "identity_path": workload.identity_path,
        "identity_sha256": workload.identity_sha256,
        "staging_dir": STAGING_DIR,
        "script_path": SCRIPT_PATH,
        "stdout_path": STDOUT_PATH,
        "rc_path": RC_PATH,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def search_unterminated_line_workload(*, identity_sha256: str) -> ApplicationWorkload:
    """ApolloOS C:Search, final line with no terminating newline."""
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
        identity_sha256=identity_sha256,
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
    disposition: str
    blocked_reason: str = ""


def _result_payload(result: PhysicalApplicationResult, *, run_id: str) -> dict:
    return {
        "run_id": run_id,
        "functional": result.functional,
        "cleanup": result.cleanup,
        "tainted": result.tainted,
        "disposition": result.disposition,
        "route_outcome": result.route_outcome,
        "blocked_reason": result.blocked_reason,
        "identity_sha256": result.identity_sha256,
    }


def _finish(
    store: DispositionStore,
    *,
    target_id: str,
    run_id: str,
    result: PhysicalApplicationResult,
    hold: TargetDisposition | None,
    reason: str,
) -> PhysicalApplicationResult:
    atomic_write_json(store.runs / run_id / "result.json", _result_payload(result, run_id=run_id))
    if hold is not None:
        store.mark_tainted(target_id, reason, hold, run_id=run_id)
    store.complete_execution(target_id, run_id)
    return result


def _persist(
    store: DispositionStore,
    *,
    target_id: str,
    run_id: str,
    result: PhysicalApplicationResult,
    hold: TargetDisposition | None,
    reason: str,
) -> PhysicalApplicationResult:
    """Write the result, then the hold. A failed write still records the hold."""
    try:
        return _finish(
            store,
            target_id=target_id,
            run_id=run_id,
            result=result,
            hold=hold,
            reason=reason,
        )
    except Exception as exc:
        try:
            store.mark_tainted(
                target_id,
                f"result persistence failed: {type(exc).__name__}",
                TargetDisposition.RECOVERY_REQUIRED,
                run_id=run_id,
            )
        except Exception:
            pass
        raise


def _capture_initial_screen(screen, directory: Path) -> Path | None:
    """Save a screen bitmap as supplementary evidence.

    Shell identity and an idle command line are established separately. A
    capture failure, or a transport without ``screens`` and ``capture_screen``,
    does not decide the run. The capture reads a bitmap; it does not open a
    Shell and it does not call AmiGent setup.
    """
    directory.mkdir(parents=True, exist_ok=True)
    note = directory / "initial-screen-capture.json"
    screens = getattr(screen, "screens", None)
    capture = getattr(screen, "capture_screen", None)

    def record(captured: bool, error: str, path: Path | None) -> Path | None:
        atomic_write_json(
            note,
            {"role": "supplementary", "captured": captured, "error": error},
        )
        return path

    if not callable(screens) or not callable(capture):
        return record(False, "", None)
    try:
        listed = list(screens())
        chosen = next((row for row in listed if row.get("display")), None)
        if chosen is None and listed:
            chosen = listed[0]
        if not isinstance(chosen, dict):
            return record(False, "initial screen capture found no screen", None)
        image = capture(chosen)
        dest = directory / "initial-screen.png"
        image.save(dest)
    except Exception as exc:
        return record(False, f"{type(exc).__name__}: {exc}", None)
    return record(True, "", dest)


def _shell_command_line_is_idle(screen_text) -> bool:
    """True when the dedicated Shell prompt has no pending command."""
    from atestframework.adapt.amigent.shell_command_delivery import (
        is_command_line_empty,
    )

    if not callable(screen_text):
        return False
    try:
        text = screen_text()
    except Exception:
        return False
    return is_command_line_empty(str(text))


def _channel_transport(adapter):
    """Existing AmiGent channel helpers. Contact happens only when this is called."""
    helpers = adapter._bind_channel_helpers()

    class _ChannelTransport:
        transmissions = 0

        def get_bytes(self, path: str) -> bytes:
            self.transmissions += 1
            return bytes(helpers["get_bytes"](path))

        def put_bytes(self, data: bytes, path: str) -> None:
            self.transmissions += 1
            helpers["put_bytes"](data, path)

        def read_free_bytes(self) -> int:
            self.transmissions += 1
            snap = adapter.read_resources()
            if not isinstance(snap, ResourceSnapshot) or not snap.verified:
                raise RuntimeError("memory measurement is unverified")
            return int(snap.free_bytes)

        def helpers(self) -> dict:
            return helpers

    return _ChannelTransport()


def _require_channel_endpoint(authorisation: SessionAuthorisation, adapter) -> None:
    host, port = parse_endpoint(authorisation.network_endpoint)
    if str(getattr(adapter, "host", "")) != host or int(getattr(adapter, "port", -1)) != int(port):
        raise PhysicalApplicationBlocked(
            "channel endpoint does not match the authorised endpoint"
        )


def _require_authorised_pin(
    authorisation: SessionAuthorisation, authorised_tls_pin: bytes | None
) -> bytes:
    if not isinstance(authorised_tls_pin, (bytes, bytearray)) or not bytes(authorised_tls_pin):
        raise PhysicalApplicationBlocked("authorised TLS pin is required")
    pin = bytes(authorised_tls_pin)
    if tls_fingerprint(pin) != authorisation.tls_certificate_fingerprint:
        raise PhysicalApplicationBlocked(
            "pin fingerprint does not match the authorised endpoint"
        )
    return pin


def read_installed_search_identity(
    *,
    adapter,
    authorisation: SessionAuthorisation,
    authorised_tls_pin: bytes,
) -> dict[str, str | int]:
    """Read exactly ``C:Search``. No write, no command, and no execution authority.

    The identity permit is revoked before return. It does not admit the Shell route.
    """
    if not isinstance(authorisation, SessionAuthorisation):
        raise PhysicalApplicationBlocked("a caller-supplied session id is not authority")
    if authorisation.permitted_operation != CONFINED_APPLICATION_OPERATION:
        raise PhysicalApplicationBlocked(
            "the identity read requires confined_application authority"
        )
    pin = _require_authorised_pin(authorisation, authorised_tls_pin)
    _require_channel_endpoint(authorisation, adapter)
    adapter.grant_identity_read(pin)
    try:
        if adapter.physical_contact_allowed():
            raise PhysicalApplicationBlocked(
                "identity read conferred application execution authority"
            )
        data = adapter.read_exact_file("C:Search")
    finally:
        adapter.revoke_confined_application_authority()
    if not isinstance(data, (bytes, bytearray)):
        raise PhysicalApplicationBlocked("C:Search read did not return bytes")
    raw = bytes(data)
    marker = raw.find(b"$VER:")
    version = ""
    if marker >= 0:
        end = marker
        while end < len(raw) and raw[end] not in (0, 10, 13):
            end += 1
        version = raw[marker:end].decode("latin-1")
    return {
        "path": "C:Search",
        "byte_length": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "version_string": version,
    }


def run_physical_application(
    *,
    authorisation: SessionAuthorisation,
    admission_ownership: AdmittedExecutionOwnership,
    binding: PhysicalTargetBinding,
    transport=None,
    channel_adapter=None,
    authorised_tls_pin: bytes | None = None,
    enable_live_contact: bool = False,
) -> PhysicalApplicationResult:
    """Run Search after a confined_application approval on the authorised endpoint.

    A baseline session is not authority. A real socket opens only when
    ``enable_live_contact`` is set for this call. Issued approval and active
    ownership are required, and that authority is revoked when the call ends.
    """
    if not isinstance(authorisation, SessionAuthorisation):
        raise PhysicalApplicationBlocked("a caller-supplied session id is not authority")
    if authorisation.permitted_operation != CONFINED_APPLICATION_OPERATION:
        raise PhysicalApplicationBlocked(
            "the approved operation must be confined_application; "
            "baseline authority does not cover this lifecycle"
        )
    if not isinstance(admission_ownership, AdmittedExecutionOwnership):
        raise PhysicalApplicationBlocked("exclusive ownership is required")
    if not isinstance(binding, PhysicalTargetBinding):
        raise PhysicalApplicationBlocked("registered endpoint identity is required")
    authorisation.assert_matches_binding(binding)
    if channel_adapter is not None and transport is not None:
        raise PhysicalApplicationBlocked(
            "pass either the physical channel or a controlled transport"
        )
    if not requires_issued_approval(authorisation) or not authorisation.application_workload_digest:
        raise PhysicalApplicationBlocked(
            "fictional, simulated or unsealed authority is not sufficient"
        )
    approval = require_issued_approval_for_nonfictional(
        authoritative_root=authorisation.authoritative_root,
        authorisation=authorisation,
    )
    verify_admitted_execution_ownership(
        authorisation=authorisation,
        admission_ownership=admission_ownership,
    )
    if channel_adapter is not None:
        pin = _require_authorised_pin(authorisation, authorised_tls_pin)
        _require_channel_endpoint(authorisation, channel_adapter)
        channel_adapter.grant_confined_application_contact(
            authorisation=authorisation,
            ownership=admission_ownership,
            authorised_tls_pin=pin,
        )
    if channel_adapter is not None:
        try:
            if getattr(channel_adapter, "controlled_transport", None) is not None:
                try:
                    channel_adapter._require_contact_admission()
                    preview = channel_adapter.controlled_transport.helpers()
                    channel_adapter._assert_screen_control_peer(preview.get("screen"))
                except PhysicalApplicationBlocked:
                    raise
                except Exception as exc:
                    raise PhysicalApplicationBlocked(str(exc)) from exc
            elif not enable_live_contact or not PHYSICAL_APPLICATION_LIVE_CONTACT_ENABLED:
                raise PhysicalApplicationBlocked(
                    "live physical application contact is not enabled"
                )
        except Exception:
            channel_adapter.revoke_confined_application_authority()
            raise
    elif transport is None:
        raise PhysicalApplicationBlocked("no application transport")
    store = DispositionStore(authorisation.authoritative_root)
    target_id = authorisation.framework_target_id
    run_id = admission_ownership.run_id

    def refuse_before_write(result: PhysicalApplicationResult) -> PhysicalApplicationResult:
        return _persist(
            store,
            target_id=target_id,
            run_id=run_id,
            result=result,
            hold=None,
            reason="",
        )

    try:
        mark_provider_launch_consumed(
            claim_path=admission_ownership.claim_path,
            authorisation=authorisation,
            run_id=admission_ownership.run_id,
            approval=approval,
        )
        if channel_adapter is not None:
            transport = _channel_transport(channel_adapter)
        identity = bytes(transport.get_bytes("C:Search"))
        digest = hashlib.sha256(identity).hexdigest()
        workload = search_unterminated_line_workload(identity_sha256=digest)
        approved = (
            application_workload_digest(workload) == authorisation.application_workload_digest
            and workload.identity_version in identity
        )
        if not approved:
            return refuse_before_write(
                PhysicalApplicationResult(
                    functional="NOT_EXECUTED",
                    cleanup="CLEANUP_NOT_REQUIRED",
                    tainted=False,
                    stdout_matches=False,
                    return_code_capture="",
                    if_warn=None,
                    recorded_classification=None,
                    identity_sha256=digest,
                    version_matched=workload.identity_version in identity,
                    reclamation_shortfall_bytes=None,
                    tolerance_bytes=ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
                    route_outcome="NOT_EXECUTED",
                    disposition=TargetDisposition.CLEAN.value,
                    blocked_reason="retrieved binary does not match the approved digest",
                )
            )
        baseline = int(transport.read_free_bytes())
        screen = transport.helpers()["screen"]
        _capture_initial_screen(screen, store.runs / run_id)
        from atestframework.adapt.amigent.echo_shell_route_runner import (
            EchoShellRouteHalt,
            _find_dedicated_framework_shell,
        )

        try:
            dedicated = _find_dedicated_framework_shell(screen.ui_tree())
        except EchoShellRouteHalt as halt:
            return _persist(
                store,
                target_id=target_id,
                run_id=run_id,
                result=PhysicalApplicationResult(
                    functional="FAIL",
                    cleanup="CLEANUP_FAILED",
                    tainted=True,
                    stdout_matches=False,
                    return_code_capture="",
                    if_warn=None,
                    recorded_classification=None,
                    identity_sha256=digest,
                    version_matched=True,
                    reclamation_shortfall_bytes=None,
                    tolerance_bytes=ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
                    route_outcome=halt.outcome,
                    disposition=TargetDisposition.RECOVERY_REQUIRED.value,
                    blocked_reason=halt.reason,
                ),
                hold=TargetDisposition.RECOVERY_REQUIRED,
                reason=halt.reason,
            )
        if dedicated is None:
            return _persist(
                store,
                target_id=target_id,
                run_id=run_id,
                result=PhysicalApplicationResult(
                    functional="FAIL",
                    cleanup="CLEANUP_FAILED",
                    tainted=True,
                    stdout_matches=False,
                    return_code_capture="",
                    if_warn=None,
                    recorded_classification=None,
                    identity_sha256=digest,
                    version_matched=True,
                    reclamation_shortfall_bytes=None,
                    tolerance_bytes=ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
                    route_outcome="ADMISSION_REFUSED",
                    disposition=TargetDisposition.RECOVERY_REQUIRED.value,
                    blocked_reason=(
                        "dedicated ATEST-FW Shell absent; refusing to stage"
                    ),
                ),
                hold=TargetDisposition.RECOVERY_REQUIRED,
                reason="dedicated ATEST-FW Shell absent; refusing to stage",
            )
        if not _shell_command_line_is_idle(transport.helpers().get("screen_text")):
            return _persist(
                store,
                target_id=target_id,
                run_id=run_id,
                result=PhysicalApplicationResult(
                    functional="FAIL",
                    cleanup="CLEANUP_FAILED",
                    tainted=True,
                    stdout_matches=False,
                    return_code_capture="",
                    if_warn=None,
                    recorded_classification=None,
                    identity_sha256=digest,
                    version_matched=True,
                    reclamation_shortfall_bytes=None,
                    tolerance_bytes=ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
                    route_outcome="ADMISSION_REFUSED",
                    disposition=TargetDisposition.RECOVERY_REQUIRED.value,
                    blocked_reason=(
                        "dedicated ATEST-FW Shell is not quiescent; refusing to stage"
                    ),
                ),
                hold=TargetDisposition.RECOVERY_REQUIRED,
                reason="dedicated ATEST-FW Shell is not quiescent; refusing to stage",
            )

        def prepare_owned_files() -> None:
            transport.put_bytes(workload.fixture_bytes, workload.fixture_path)
            staged = bytes(transport.get_bytes(workload.fixture_path))
            if staged != workload.fixture_bytes:
                raise PhysicalApplicationBlocked("staged fixture bytes do not match")
            script = bytes(transport.get_bytes(SCRIPT_PATH))
            expected_script = build_if_warn_capture_script(workload.command).encode("iso-8859-1")
            if script != expected_script:
                raise PhysicalApplicationBlocked("staged script bytes do not match")

        from atestframework.adapt.amigent.echo_shell_route_runner import (
            run_echo_shell_route,
        )
        from atestframework.adapt.amigent.physical_echo_shell_adapter import (
            production_shell_bindings,
        )

        pace = transport
        if channel_adapter is not None:
            pace = getattr(channel_adapter, "controlled_transport", None) or transport
        poll = float(getattr(pace, "poll_seconds", 60.0) or 60.0)
        route = run_echo_shell_route(
            command=workload.command,
            dedicated_framework_shell_only=True,
            evaluate_oracle=False,
            sealed_application=SEALED_APPLICATION_ROUTE,
            prepare_owned_files=prepare_owned_files,
            owned_file_paths=(workload.fixture_path,),
            poll_seconds=poll,
            **production_shell_bindings(transport.helpers()),
        )
        stdout = route.stdout_bytes
        matches = stdout == workload.expected_stdout
        classification = route.rc if route.rc in (0, 10) else None
        if_warn = None if classification is None else classification == 10
        final = int(transport.read_free_bytes())
        shortfall = baseline - final
        reclamation_ok = 0 <= shortfall <= ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES
        route_ok = route.outcome == "PASS" and stdout is not None
        functional = "PASS" if route_ok and matches and if_warn is False else "FAIL"
        uncertain = route.outcome in {"ADMISSION_REFUSED", "UNCERTAIN-HALT", "TIMEOUT", "ENV"}
        if uncertain or stdout is None:
            disposition = TargetDisposition.RECOVERY_REQUIRED
            cleanup = "CLEANUP_FAILED"
        elif route.outcome == "CLEANUP-FAIL" or not reclamation_ok:
            disposition = TargetDisposition.TAINTED
            cleanup = "CLEANUP_FAILED"
        else:
            disposition = None
            cleanup = "COMPLETED"
        result = PhysicalApplicationResult(
            functional=functional,
            cleanup=cleanup,
            tainted=disposition is not None,
            stdout_matches=matches,
            return_code_capture="if_warn" if classification is not None else "unrecognised",
            if_warn=if_warn,
            recorded_classification=classification,
            identity_sha256=digest,
            version_matched=True,
            reclamation_shortfall_bytes=shortfall,
            tolerance_bytes=ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
            route_outcome=route.outcome,
            disposition=(disposition or TargetDisposition.CLEAN).value,
            blocked_reason="" if route_ok and reclamation_ok and not uncertain else (
                route.reason or "reclamation shortfall exceeds tolerance"
            ),
        )
        return _persist(
            store,
            target_id=target_id,
            run_id=run_id,
            result=result,
            hold=disposition,
            reason=result.blocked_reason or route.outcome,
        )
    except PhysicalApplicationBlocked as exc:
        held = PhysicalApplicationResult(
            functional="FAIL",
            cleanup="CLEANUP_FAILED",
            tainted=True,
            stdout_matches=False,
            return_code_capture="",
            if_warn=None,
            recorded_classification=None,
            identity_sha256="",
            version_matched=False,
            reclamation_shortfall_bytes=None,
            tolerance_bytes=ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
            route_outcome="STAGING",
            disposition=TargetDisposition.TAINTED.value,
            blocked_reason=str(exc),
        )
        _persist(
            store,
            target_id=target_id,
            run_id=run_id,
            result=held,
            hold=TargetDisposition.TAINTED,
            reason=str(exc),
        )
        raise
    except Exception as exc:
        held = PhysicalApplicationResult(
            functional="FAIL",
            cleanup="CLEANUP_FAILED",
            tainted=True,
            stdout_matches=False,
            return_code_capture="",
            if_warn=None,
            recorded_classification=None,
            identity_sha256="",
            version_matched=False,
            reclamation_shortfall_bytes=None,
            tolerance_bytes=ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
            route_outcome="UNHANDLED",
            disposition=TargetDisposition.RECOVERY_REQUIRED.value,
            blocked_reason=type(exc).__name__,
        )
        _persist(
            store,
            target_id=target_id,
            run_id=run_id,
            result=held,
            hold=TargetDisposition.RECOVERY_REQUIRED,
            reason=f"application route raised {type(exc).__name__}",
        )
        raise
    finally:
        if channel_adapter is not None:
            channel_adapter.revoke_confined_application_authority()
