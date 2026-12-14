"""Controlled-transport coverage for the confined physical application lifecycle."""

from __future__ import annotations

from dataclasses import replace
import hashlib
import json
from pathlib import Path

import pytest

from atestframework.adapt.amigent.echo_shell_route_admission import (
    INVOKE_EXECUTE,
    STAGING_DIR,
)
from atestframework.adapt.amigent.physical_echo_shell_adapter import (
    PhysicalEchoShellAdapter,
)
from atestframework.adapt.errors import AdapterError
from atestframework.adapt.amigent.physical_application_lifecycle import (
    PHYSICAL_APPLICATION_LIVE_CONTACT_ENABLED,
    ApplicationWorkload,
    PhysicalApplicationBlocked,
    application_workload_digest,
    assess_physical_application_op,
    run_physical_application,
    read_installed_search_identity,
    seal_physical_application_authorisation,
    search_unterminated_line_workload,
)
from atestframework.adapt.amigent.physical_authorisation import (
    CONFINED_APPLICATION_OPERATION,
    SessionAuthorisation,
    associate_claim_with_run,
    claim_authorisation_durably,
    issue_real_session_approval,
    registration_contract_digest,
    seal_admitted_execution_ownership,
)
from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_network import (
    assert_connected_peer_certificate,
    tls_fingerprint,
)
from atestframework.adapt.amigent.physical_operator_approval import (
    build_session_approval_proposal,
    persist_session_approval_proposal,
    record_operator_approval_response,
)
from atestframework.adapt.amigent.physical_preflight import (
    SessionVolatileRefresh,
    build_operator_preflight_from_console_package,
    persist_session_volatile_refresh,
)
from atestframework.adapt.protocol import ResourceSnapshot
from atestframework.disposition.store import DispositionStore, TargetDisposition
from atestframework.lifecycle.application_lifecycle import (
    ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
)

FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "discovery"
    / "fixtures"
    / "apolloos-search-unterminated-line"
    / "expected.json"
)
APPROVED_BINARY = b"hunk $VER: Search 42.4 (6.4.2008)"
VERSION_ONLY_BINARY = b"hunk $VER: Search 42.4 (6.4.2008) OTHER"
PIN_MATERIAL = b"-----BEGIN CERTIFICATE-----\nTEST\n-----END CERTIFICATE-----\n"
FICTIONAL_O7 = (
    "chip_free=2097152 B; fast_free=16777216 B; total_free=18874368 B; "
    "operator_reserve=adequate_for_single_baseline"
)
DIGEST = hashlib.sha256(APPROVED_BINARY).hexdigest()


@pytest.fixture(autouse=True)
def _amigent_testing(monkeypatch):
    monkeypatch.setenv("AMIGENT_TESTING", "1")


def test_live_contact_stays_disabled_and_invalid_authority_makes_no_call():
    assert PHYSICAL_APPLICATION_LIVE_CONTACT_ENABLED is False
    transport = _CountingTransport()
    auth = seal_physical_application_authorisation(
        session_id="phys-app-session-1",
        workload=search_unterminated_line_workload(identity_sha256=DIGEST),
    )
    with pytest.raises(PhysicalApplicationBlocked, match="not authority"):
        run_physical_application(
            authorisation=auth,
            admission_ownership=object(),
            binding=object(),
            transport=transport,
        )
    assert transport.transmissions == 0


def test_unissued_session_is_refused_before_transport(tmp_path: Path):
    auth, identity, xdg, binding = _session(tmp_path)
    ownership = seal_admitted_execution_ownership(
        authorisation=auth,
        run_id="run-unissued-1",
        claim_path=tmp_path / "missing-claim",
        approval=None,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    transport = _CountingTransport()
    with pytest.raises(PermissionError, match="issued approval"):
        run_physical_application(
            authorisation=auth,
            admission_ownership=ownership,
            binding=binding,
            transport=transport,
        )
    assert transport.transmissions == 0


def test_baseline_authority_is_refused_before_transport(tmp_path: Path):
    auth, _identity, _xdg, binding = _session(tmp_path)
    baseline = replace(
        auth,
        permitted_operation="amiga_baseline",
        application_workload_digest="",
    )
    transport = _CountingTransport()
    with pytest.raises(PhysicalApplicationBlocked, match="confined_application"):
        run_physical_application(
            authorisation=baseline,
            admission_ownership=object(),
            binding=binding,
            transport=transport,
        )
    assert transport.transmissions == 0


def test_admission_binds_command_path_and_fixture_bytes():
    workload = search_unterminated_line_workload(identity_sha256=DIGEST)
    auth = seal_physical_application_authorisation(
        session_id="phys-app-session-1", workload=workload
    )
    assert assess_physical_application_op(
        auth, "amiga_get_bytes", {"path": workload.identity_path}
    ).admitted
    assert assess_physical_application_op(
        auth,
        "amiga_put",
        {"amiga_path": workload.fixture_path, "data": workload.fixture_bytes},
    ).admitted
    assert (
        assess_physical_application_op(
            auth,
            "amiga_put",
            {"amiga_path": workload.fixture_path, "data": b"needle\n"},
        ).admitted
        is False
    )
    assert (
        assess_physical_application_op(
            auth, "amiga_get_bytes", {"path": "C:Copy"}
        ).admitted
        is False
    )
    assert assess_physical_application_op(auth, "amiga_exec", {"command": "Search"}).admitted is False
    other = ApplicationWorkload(
        workload_id="example.other",
        command=f"C:Echo FROM {STAGING_DIR}/hay.txt",
        identity_path="C:Echo",
        identity_version=b"$VER: Echo 1",
        fixture_path=workload.fixture_path,
        fixture_bytes=b"x",
        expected_stdout=b"x\n",
        identity_sha256=DIGEST,
    )
    sealed = seal_physical_application_authorisation(
        session_id="phys-app-session-1", workload=other
    )
    assert sealed.permits_command(workload.command) is False


def test_version_string_without_the_approved_digest_stops_before_staging(tmp_path: Path):
    auth, ownership, _binding = _issued(tmp_path)
    state = _target(binary=VERSION_ONLY_BINARY)
    transport = _BoundTransport(state)
    result = run_physical_application(
        authorisation=auth,
        admission_ownership=ownership,
        binding=_binding,
        transport=transport,
    )
    assert result.version_matched is True
    assert result.functional == "NOT_EXECUTED"
    assert result.tainted is False
    assert result.disposition == TargetDisposition.CLEAN.value
    assert state["puts"] == []
    assert state["typed"] == []


def test_search_controlled_transport_matches_the_fixture(tmp_path: Path):
    record = json.loads(FIXTURE.read_text(encoding="utf-8"))
    workload = search_unterminated_line_workload(identity_sha256=DIGEST)
    assert workload.fixture_bytes == bytes.fromhex(record["haystack_hex"])
    assert workload.expected_stdout == bytes.fromhex(record["expected_stdout_hex"])
    assert application_workload_digest(workload) == _session(tmp_path)[0].application_workload_digest
    auth, ownership, binding = _issued(tmp_path)
    state = _target(expected=workload.expected_stdout)
    transport = _BoundTransport(state)
    result = run_physical_application(
        authorisation=auth,
        admission_ownership=ownership,
        binding=binding,
        transport=transport,
    )
    assert result.functional == "PASS"
    assert result.stdout_matches is True
    assert result.return_code_capture == "if_warn"
    assert result.if_warn is False
    assert result.recorded_classification == 0
    assert result.cleanup == "COMPLETED"
    assert result.tainted is False
    assert result.disposition == TargetDisposition.CLEAN.value
    assert result.reclamation_shortfall_bytes == 0
    assert result.tolerance_bytes == ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES
    typed = " ".join(state["typed"])
    assert "NewShell" not in typed
    assert "EndShell" not in typed
    assert INVOKE_EXECUTE in typed
    assert workload.fixture_path not in state["files"]
    assert "IF WARN" in state["script"]
    assert state["captured"]["handle"] == 1
    image = next((tmp_path / "runs").rglob("initial-screen.png"))
    assert image.read_bytes().startswith(b"\x89PNG")
    store = DispositionStore(tmp_path)
    assert store.load_target(auth.framework_target_id).disposition == TargetDisposition.CLEAN


def test_reclamation_beyond_tolerance_is_an_authoritative_hold(tmp_path: Path):
    auth, ownership, binding = _issued(tmp_path)
    state = _target(final_free=1_000_000 - 65)
    result = run_physical_application(
        authorisation=auth,
        admission_ownership=ownership,
        binding=binding,
        transport=_BoundTransport(state),
    )
    assert result.stdout_matches is True
    assert result.functional == "PASS"
    assert result.reclamation_shortfall_bytes == 65
    assert result.cleanup == "CLEANUP_FAILED"
    assert result.tainted is True
    assert result.disposition == TargetDisposition.TAINTED.value
    store = DispositionStore(tmp_path)
    assert store.load_target(auth.framework_target_id).disposition == TargetDisposition.TAINTED


def test_absent_dedicated_shell_requires_recovery(tmp_path: Path):
    auth, ownership, binding = _issued(tmp_path)
    state = _target(shell=False)
    result = run_physical_application(
        authorisation=auth,
        admission_ownership=ownership,
        binding=binding,
        transport=_BoundTransport(state),
    )
    assert result.route_outcome == "ADMISSION_REFUSED"
    assert result.functional == "FAIL"
    assert result.disposition == TargetDisposition.RECOVERY_REQUIRED.value
    assert state["puts"] == []
    assert state["captured"]["handle"] == 1
    store = DispositionStore(tmp_path)
    held = store.load_target(auth.framework_target_id)
    assert held.disposition == TargetDisposition.RECOVERY_REQUIRED


def test_failed_screen_capture_is_supplementary_when_shell_is_idle(tmp_path: Path):
    auth, ownership, binding = _issued(tmp_path)
    state = _target()
    state["capture_raises"] = True
    result = run_physical_application(
        authorisation=auth,
        admission_ownership=ownership,
        binding=binding,
        transport=_BoundTransport(state),
    )
    assert result.functional == "PASS"
    assert result.disposition == TargetDisposition.CLEAN.value
    assert state["puts"]
    note = json.loads(
        next((tmp_path / "runs").rglob("initial-screen-capture.json")).read_text(
            encoding="utf-8"
        )
    )
    assert note["role"] == "supplementary"
    assert note["captured"] is False
    assert "front screen" in note["error"]
    assert list((tmp_path / "runs").rglob("initial-screen.png")) == []


def test_failed_screen_capture_still_refuses_an_absent_shell(tmp_path: Path):
    auth, ownership, binding = _issued(tmp_path)
    state = _target(shell=False)
    state["capture_raises"] = True
    result = run_physical_application(
        authorisation=auth,
        admission_ownership=ownership,
        binding=binding,
        transport=_BoundTransport(state),
    )
    assert result.route_outcome == "ADMISSION_REFUSED"
    assert result.functional == "FAIL"
    assert state["puts"] == []
    assert "absent" in result.blocked_reason


def test_pending_command_refuses_staging_without_a_screenshot(tmp_path: Path):
    auth, ownership, binding = _issued(tmp_path)
    state = _target()
    state["lines"][-1] = "  (4,30) 3.Ram Disk:> leftover"
    state["capture_raises"] = True
    result = run_physical_application(
        authorisation=auth,
        admission_ownership=ownership,
        binding=binding,
        transport=_BoundTransport(state),
    )
    assert result.route_outcome == "ADMISSION_REFUSED"
    assert result.functional == "FAIL"
    assert state["puts"] == []
    assert "not quiescent" in result.blocked_reason


def test_transport_exception_holds_recovery_required(tmp_path: Path):
    auth, ownership, binding = _issued(tmp_path)
    transport = _CountingTransport()

    def fail(_path: str) -> bytes:
        transport.transmissions += 1
        raise RuntimeError("transport failed")

    transport.get_bytes = fail
    with pytest.raises(RuntimeError, match="transport failed"):
        run_physical_application(
            authorisation=auth,
            admission_ownership=ownership,
            binding=binding,
            transport=transport,
        )
    store = DispositionStore(tmp_path)
    held = store.load_target(auth.framework_target_id)
    assert held.disposition == TargetDisposition.RECOVERY_REQUIRED


def test_consumed_approval_cannot_run_again(tmp_path: Path):
    auth, ownership, binding = _issued(tmp_path)
    first = _BoundTransport(_target())
    result = run_physical_application(
        authorisation=auth,
        admission_ownership=ownership,
        binding=binding,
        transport=first,
    )
    assert result.functional == "PASS"
    second = _CountingTransport()
    with pytest.raises(PermissionError):
        run_physical_application(
            authorisation=auth,
            admission_ownership=ownership,
            binding=binding,
            transport=second,
        )
    assert second.transmissions == 0


def test_real_adapter_without_a_controlled_transport_stays_closed(tmp_path: Path):
    assert PHYSICAL_APPLICATION_LIVE_CONTACT_ENABLED is False
    auth, ownership, binding = _issued(tmp_path)
    adapter = _real_adapter(tmp_path, binding)
    with pytest.raises(PhysicalApplicationBlocked, match="not enabled"):
        run_physical_application(
            authorisation=auth,
            admission_ownership=ownership,
            binding=binding,
            channel_adapter=adapter,
            authorised_tls_pin=PIN_MATERIAL,
        )
    assert adapter.transport_transmissions == 0


def test_channel_endpoint_mismatch_is_refused(tmp_path: Path):
    auth, ownership, binding = _issued(tmp_path)
    adapter = _real_adapter(tmp_path, binding, host="192.0.2.99")
    with pytest.raises(PhysicalApplicationBlocked, match="endpoint"):
        run_physical_application(
            authorisation=auth,
            admission_ownership=ownership,
            binding=binding,
            channel_adapter=adapter,
            authorised_tls_pin=PIN_MATERIAL,
        )
    assert adapter.transport_transmissions == 0


def test_peer_mismatch_is_refused_by_the_real_adapter(tmp_path: Path):
    auth, ownership, binding = _issued(tmp_path)
    state = _target()
    adapter, transport = _real_adapter(
        tmp_path, binding, state=state, peer=b"other-certificate"
    )
    with pytest.raises(PhysicalApplicationBlocked, match="certificate"):
        run_physical_application(
            authorisation=auth,
            admission_ownership=ownership,
            binding=binding,
            channel_adapter=adapter,
            authorised_tls_pin=PIN_MATERIAL,
        )
    assert transport.transmissions == 0


def test_screen_peer_mismatch_is_refused_before_the_shell(tmp_path: Path):
    auth, ownership, binding = _issued(tmp_path)
    state = _target()
    adapter, transport = _real_adapter(tmp_path, binding, state=state)
    state["screen_peer"] = b"other-certificate"
    with pytest.raises(PhysicalApplicationBlocked, match="certificate"):
        run_physical_application(
            authorisation=auth,
            admission_ownership=ownership,
            binding=binding,
            channel_adapter=adapter,
            authorised_tls_pin=PIN_MATERIAL,
        )
    assert transport.transmissions == 0
    assert state["typed"] == []
    assert adapter.physical_contact_allowed() is False


def test_execution_contact_follows_active_ownership(tmp_path: Path):
    auth, ownership, binding = _issued(tmp_path)
    adapter = _real_adapter(tmp_path, binding)
    adapter.confined_application_authorisation = auth
    assert adapter.physical_contact_allowed() is False
    adapter.grant_confined_application_contact(
        authorisation=auth,
        ownership=ownership,
        authorised_tls_pin=PIN_MATERIAL,
    )
    assert adapter.physical_contact_allowed() is True
    adapter.revoke_confined_application_authority()
    assert adapter.physical_contact_allowed() is False
    assert adapter.confined_application_ownership is None


def test_confined_application_uses_the_real_adapter_admission_path(tmp_path: Path):
    assert PHYSICAL_APPLICATION_LIVE_CONTACT_ENABLED is False
    auth, ownership, binding = _issued(tmp_path)
    bare = PhysicalEchoShellAdapter(
        host="10.20.20.199",
        port=6801,
        roster="amiga",
        key="k",
        amigent_src=tmp_path,
        objective_authorised=True,
    )
    assert bare.physical_contact_allowed() is False
    state = _target()
    adapter, transport = _real_adapter(tmp_path, binding, state=state)
    result = run_physical_application(
        authorisation=auth,
        admission_ownership=ownership,
        binding=binding,
        channel_adapter=adapter,
        authorised_tls_pin=PIN_MATERIAL,
    )
    assert result.functional == "PASS"
    assert result.disposition == TargetDisposition.CLEAN.value
    assert adapter.physical_contact_allowed() is False
    assert adapter.confined_application_authorisation is None
    assert state["typed"]
    assert transport.transmissions > 0


def test_safety_hold_is_not_cleared(tmp_path: Path):
    adapter = PhysicalEchoShellAdapter(
        host="192.0.2.10",
        port=6801,
        roster="amiga-test-1",
        key="k",
        amigent_src=tmp_path,
    )

    class _Held:
        def held(self, _host: str) -> bool:
            return True

    with pytest.raises(AdapterError, match="automatic clearance"):
        adapter._refuse_automatic_hold_clearance(_Held())


def test_identity_read_uses_the_real_adapter_and_does_not_write(tmp_path: Path):
    auth, _ownership, binding = _issued(tmp_path)
    state = _target()
    adapter, _transport = _real_adapter(tmp_path, binding, state=state)
    found = read_installed_search_identity(
        adapter=adapter,
        authorisation=auth,
        authorised_tls_pin=PIN_MATERIAL,
    )
    assert found["path"] == "C:Search"
    assert found["sha256"] == hashlib.sha256(APPROVED_BINARY).hexdigest()
    assert str(found["version_string"]).startswith("$VER: Search 42.4")
    assert state["puts"] == []
    assert state["typed"] == []
    assert adapter.physical_contact_allowed() is False
    assert adapter.confined_application_authorisation is None
    assert PHYSICAL_APPLICATION_LIVE_CONTACT_ENABLED is False
    with pytest.raises(AdapterError, match="only C:Search"):
        adapter.read_exact_file("C:Sort")
    with pytest.raises(AdapterError, match="identity read authority"):
        adapter.read_exact_file("C:Search")


def test_connected_peer_certificate_is_the_socket_der():
    import ssl

    pem = """-----BEGIN CERTIFICATE-----
MIIClzCCAX+gAwIBAgIBATANBgkqhkiG9w0BAQsFADAPMQ0wCwYDVQQDDARwZWVy
MB4XDTI2MTIxNDAxMjQzN1oXDTM2MTIxMTAxMjQzN1owDzENMAsGA1UEAwwEcGVl
cjCCASIwDQYJKoZIhvcNAQEBBQADggEPADCCAQoCggEBALWSvPQclIRDaolYvyvN
2VBA+PLJa1w9v47I2bn3UoaBdlRj/E2Sw/D+peALn3Uqve74H2abLlhNDBn0z+gF
0ZlV1XOoBSCeZd5W8p38VYmpdhiAhtm4l/nBS4iP2RiAnFUgEP726tx858kVZfXd
dEZdpYMwydNN1pQKhkOFToH1uqvnQiw4nzNdS6YBsaqqdJOL4UOm6lsVRtfYLAJ4
/ftrC4ZYhlz8DKF+j+ClIMYzL6gzoebC4ka8+YrBuJH+5jfkoKMQzx89qmDv0t1B
zpTs33NiAOaPh5QmqNbNWjXoOwBC4Djw9jxYXAm7Q/oqFJZ8D2GRlSwRdi70DhUQ
w58CAwEAATANBgkqhkiG9w0BAQsFAAOCAQEAnapN0XvLX0cgyM2jTnW+5YxTbVIq
FELxGxf/MHl4Ke4OQjqkWCB8cvB42HNCGXGLTb52X/jcp2Eyn3pMM+yxDy2OALrO
fWOXtqh9WNqnwWR8fQtuhdz06zxv1YQn1E3dB1ReZ9d6Hm62gNVux6gqCgChLno5
3Z+UkVhSQ7lAolD2nPH7OiFvLcwE9nDOYcwUesMLGi/pY8FeoQjSpzXKXSwO1RqQ
EUxuNrq/f3iqAGNLvICzNukuyrBqNMJEiNfcGkF5XEu49SIli0HVaovKccN4pWPS
GOuR6aD6whI+r9WFqt0V41fuM6aZ3ikA4OJuN36lqf1gPCx9diM4OHXaWw==
-----END CERTIFICATE-----
"""
    der = ssl.PEM_cert_to_DER_cert(pem)
    assert_connected_peer_certificate(der, pem.encode("ascii"))
    with pytest.raises(PermissionError, match="does not match"):
        assert_connected_peer_certificate(b"\x30\x03\x01\x01\xff", pem.encode("ascii"))


def test_final_memory_failure_records_recovery(tmp_path: Path):
    auth, ownership, binding = _issued(tmp_path)
    state = _target()
    original = state["read_free_bytes"]

    def fail_final() -> int:
        value = original()
        if state["reads"] > 1:
            raise RuntimeError("final memory")
        return value

    state["read_free_bytes"] = fail_final
    with pytest.raises(RuntimeError, match="final memory"):
        run_physical_application(
            authorisation=auth,
            admission_ownership=ownership,
            binding=binding,
            transport=_BoundTransport(state),
        )
    held = DispositionStore(tmp_path).load_target(auth.framework_target_id)
    assert held.disposition == TargetDisposition.RECOVERY_REQUIRED


def test_result_persistence_failure_still_records_recovery(tmp_path: Path, monkeypatch):
    auth, ownership, binding = _issued(tmp_path)
    import atestframework.adapt.amigent.physical_application_lifecycle as lifecycle

    real = lifecycle.atomic_write_json

    def fail_result(path, payload):
        if str(path).endswith("result.json"):
            raise OSError("result persist")
        return real(path, payload)

    monkeypatch.setattr(lifecycle, "atomic_write_json", fail_result)
    with pytest.raises(OSError, match="result persist"):
        run_physical_application(
            authorisation=auth,
            admission_ownership=ownership,
            binding=binding,
            transport=_BoundTransport(_target()),
        )
    held = DispositionStore(tmp_path).load_target(auth.framework_target_id)
    assert held.disposition == TargetDisposition.RECOVERY_REQUIRED


class _CountingTransport:
    def __init__(self) -> None:
        self.transmissions = 0

    def get_bytes(self, _path: str) -> bytes:
        self.transmissions += 1
        raise AssertionError("transport")

    def put_bytes(self, _data: bytes, _path: str) -> None:
        self.transmissions += 1
        raise AssertionError("transport")

    def read_free_bytes(self) -> int:
        self.transmissions += 1
        raise AssertionError("transport")

    def helpers(self) -> dict:
        self.transmissions += 1
        raise AssertionError("transport")


class _BoundTransport:
    def __init__(self, state: dict, peer: bytes = PIN_MATERIAL) -> None:
        self.state = state
        self.transmissions = 0
        self.peer = peer
        self.poll_seconds = 3.0
        state["peer"] = peer

    def get_bytes(self, path: str) -> bytes:
        self.transmissions += 1
        return self.state["get_bytes"](path)

    def put_bytes(self, data: bytes, path: str) -> None:
        self.transmissions += 1
        self.state["put_bytes"](data, path)

    def read_free_bytes(self) -> int:
        self.transmissions += 1
        return self.state["read_free_bytes"]()

    def read_resources(self, *, scratch_used_bytes: int = 0) -> ResourceSnapshot:
        self.transmissions += 1
        return ResourceSnapshot(
            free_bytes=self.state["read_free_bytes"](),
            reserve_bytes=0,
            scratch_used_bytes=scratch_used_bytes,
            verified=True,
        )

    def connected_peer_certificate(self) -> bytes:
        return self.peer

    def helpers(self) -> dict:
        return self.state["route_kwargs"]


def _refresh() -> SessionVolatileRefresh:
    return SessionVolatileRefresh(
        o7_memory_and_reserve=FICTIONAL_O7,
        o8_responsiveness_and_ram="responsive=yes; ram_usable=yes",
        continued_supervision=True,
        no_competing_clients=True,
        stable_conditions_unchanged=True,
        o5_daemon_tls_uncertainty_accepted=True,
        recorded_at_utc="2026-12-04T05:00:00Z",
    )


def _session(tmp_path: Path):
    binding = PhysicalTargetBinding(
        framework_target_id="apollo-v4-sa-phys-test",
        amigent_roster_id="amiga-test-1",
        machine_selector="V4SA-test",
        network_endpoint="192.0.2.10:6801",
        tls_peer_identity=tls_fingerprint(PIN_MATERIAL),
        operator_hardware_identity="particular-instance:test-board-1",
        status="operator_confirmed",
    )
    pre = build_operator_preflight_from_console_package(
        framework_target_id=binding.framework_target_id,
        record_id="preflight-app-1",
        o1_session_header="operator-assisted Stage 2; target V4SA-test",
        o2_environment="Workbench",
        o3_os_identity="ApolloOS release 9.5; Kickstart 51.51; Workbench 40.0",
        o6_host_runtime="dedicated f3990b6 / amigent 1.5.0 / mcp 1.30.0",
        o7_memory_and_reserve=FICTIONAL_O7,
        o8_responsiveness_and_ram="responsive=yes; ram_usable=yes",
        o9_physical_recovery="recovery_available=yes; console+power",
        o10_binding=binding.framework_target_id,
        o11_package_seal="manifest sealed; O4/O5 unavailable baseline-only",
        no_concurrent_amigents_confirmed=True,
    )
    exe = tmp_path / "python"
    exe.write_text("", encoding="utf-8")
    pkg = tmp_path / "pkg" / "amigent" / "__init__.py"
    pkg.parent.mkdir(parents=True, exist_ok=True)
    pkg.write_text("", encoding="utf-8")
    identity = {
        "executable": str(exe),
        "candidate_python": str(exe),
        "package_file": str(pkg),
        "package_version": "1.5.0",
        "mcp_version": "1.30.0",
        "src_content_digest": "digest-test-1",
    }
    refresh = _refresh()
    workload = search_unterminated_line_workload(identity_sha256=DIGEST)
    auth = SessionAuthorisation(
        authorisation_id="auth-app-search-1",
        contact_mode="physical",
        framework_target_id=binding.framework_target_id,
        amigent_roster_id=binding.amigent_roster_id,
        machine_selector=binding.machine_selector,
        network_endpoint=binding.network_endpoint,
        tls_certificate_fingerprint=binding.tls_peer_identity,
        operator_hardware_identity=binding.operator_hardware_identity,
        runtime_identity_digest=identity["src_content_digest"],
        runtime_package_file=identity["package_file"],
        runtime_package_version=identity["package_version"],
        runtime_mcp_version=identity["mcp_version"],
        authoritative_root=str(Path(tmp_path).resolve()),
        preflight_contract_digest=pre.contract_digest(),
        registration_contract_digest=registration_contract_digest(binding),
        session_id="sess-app-search-1",
        fictional=False,
        operator_supervision_confirmed=True,
        residual_host_egress_acknowledged=True,
        volatile_session_refresh_digest=refresh.contract_digest(),
        o5_daemon_tls_uncertainty_accepted=True,
        permitted_operation=CONFINED_APPLICATION_OPERATION,
        application_workload_digest=application_workload_digest(workload),
    )
    xdg = tmp_path / "xdg"
    xdg.mkdir(exist_ok=True)
    return auth, identity, xdg, binding


def _issued(tmp_path: Path):
    auth, identity, xdg, binding = _session(tmp_path)
    refresh = _refresh()
    persist_session_volatile_refresh(
        authoritative_root=Path(auth.authoritative_root),
        session_id=auth.session_id,
        refresh=refresh,
    )
    proposal = build_session_approval_proposal(
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    persist_session_approval_proposal(
        authoritative_root=Path(auth.authoritative_root), proposal=proposal
    )
    attestation = record_operator_approval_response(
        proposal=proposal,
        operator_response_text=f"I approve session contract {proposal.proposal_digest}",
    )
    issued = issue_real_session_approval(
        authoritative_root=Path(auth.authoritative_root),
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
        operator_approval_attestation=attestation,
    )
    claim_path = claim_authorisation_durably(
        authoritative_root=Path(auth.authoritative_root),
        authorisation=auth,
        issued_approval=issued,
    )
    store = DispositionStore(tmp_path)
    run_id = store.begin_execution(auth.framework_target_id, "physical:application")
    associate_claim_with_run(claim_path=claim_path, authorisation=auth, run_id=run_id)
    ownership = seal_admitted_execution_ownership(
        authorisation=auth,
        run_id=run_id,
        claim_path=claim_path,
        approval=issued,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    return auth, ownership, binding


def _real_adapter(
    tmp_path: Path,
    binding,
    *,
    host: str | None = None,
    state: dict | None = None,
    peer: bytes = PIN_MATERIAL,
):
    transport = None
    if state is not None:
        transport = _BoundTransport(state, peer=peer)
    endpoint = binding.network_endpoint
    adapter = PhysicalEchoShellAdapter(
        host=host or endpoint.rsplit(":", 1)[0],
        port=int(endpoint.rsplit(":", 1)[1]),
        roster=binding.amigent_roster_id,
        key="not-used-by-controlled-transport",
        amigent_src=tmp_path,
        controlled_transport=transport,
    )
    if state is None:
        return adapter
    return adapter, transport


def _target(
    *,
    expected: bytes | None = None,
    final_free: int = 1_000_000,
    binary: bytes = APPROVED_BINARY,
    shell: bool = True,
):
    if expected is None:
        expected = search_unterminated_line_workload(identity_sha256=DIGEST).expected_stdout
    state = {
        "files": {},
        "typed": [],
        "puts": [],
        "lines": ["window 'ATEST-FW' 1 (0,11 640x100) active", "  (4,30) 3.Ram Disk:> "],
        "dir_present": False,
        "reads": 0,
        "script": "",
    }

    def list_dir(path: str):
        if path.rstrip("/") == "RAM:":
            if state["dir_present"]:
                return [{"name": "atest-apollo-behav"}]
            return []
        if path.rstrip("/") == STAGING_DIR.rstrip("/"):
            return [{"name": key.rsplit("/", 1)[-1]} for key in state["files"]]
        return []

    def mkdir(path: str):
        if path.rstrip("/") == STAGING_DIR.rstrip("/"):
            state["dir_present"] = True

    def put_bytes(data: bytes, path: str):
        state["puts"].append(path)
        state["files"][path] = data
        if path.endswith("/run"):
            state["script"] = data.decode("iso-8859-1")
        state["dir_present"] = True

    def delete(path: str):
        state["files"].pop(path, None)
        prefix = path.rstrip("/")
        for key in list(state["files"]):
            if key == prefix or key.startswith(prefix + "/"):
                state["files"].pop(key, None)
        if prefix == STAGING_DIR.rstrip("/"):
            state["dir_present"] = False

    def read_text(path: str) -> str:
        data = state["files"][path]
        return data.decode("iso-8859-1") if isinstance(data, bytes) else data

    def screen_text() -> str:
        return "\n".join(state["lines"]) + "\n"

    def type_text(text: str) -> None:
        state["typed"].append(text)
        head = state["lines"][-1].split(">", 1)[0] + "> "
        state["lines"][-1] = head + text

    def key(combo: str) -> None:
        if combo != "return":
            return
        cmd = state["lines"][-1].split(">", 1)[1].strip()
        if cmd == "cd RAM:":
            state["lines"].append("  (4,38) 3.Ram Disk:> ")
        elif cmd == INVOKE_EXECUTE:
            from atestframework.adapt.amigent.echo_shell_route_admission import (
                RC_PATH,
                STDOUT_PATH,
            )

            state["files"][STDOUT_PATH] = expected
            state["files"][RC_PATH] = b"0\n"
            state["lines"].append("  (4,46) 3.Ram Disk:> ")

    def ui_tree():
        if not shell:
            return []
        return [
            {
                "kind": "window",
                "title": "ATEST-FW",
                "active": True,
                "x": 0,
                "y": 11,
                "w": 640,
                "h": 100,
            }
        ]

    def get_bytes(path: str) -> bytes:
        if path == "C:Search":
            return binary
        data = state["files"][path]
        return data if isinstance(data, bytes) else data.encode("iso-8859-1")

    class _Sock:
        def getpeercert(self, binary_form: bool = False):
            if not binary_form:
                return {}
            return state.get("screen_peer", state.get("peer", PIN_MATERIAL))

    class _Screen:
        def __init__(self) -> None:
            self._sock = _Sock()
            self.ui_tree = ui_tree
            self.type_text = type_text
            self.press = key
            self.menus = lambda: []
            self.move = lambda *a, **k: None
            self.button = lambda *a, **k: None
            self.click = lambda *a, **k: None

        def screens(self):
            return [{"display": True, "width": 4, "height": 4, "handle": 1, "front": True}]

        def capture_screen(self, screen: dict):
            if state.get("capture_raises"):
                raise RuntimeError(
                    "amigentd on the Amiga can only picture the front screen"
                )
            state["captured"] = dict(screen)

            class _Image:
                def save(self, path) -> None:
                    from pathlib import Path

                    Path(path).write_bytes(b"\x89PNG\r\n")

            return _Image()

        def close(self) -> None:
            return None

    def read_free_bytes() -> int:
        state["reads"] += 1
        if state["reads"] == 1:
            return 1_000_000
        return final_free

    state["get_bytes"] = get_bytes
    state["put_bytes"] = put_bytes
    state["read_free_bytes"] = read_free_bytes
    state["route_kwargs"] = {
        "list_dir": list_dir,
        "mkdir": mkdir,
        "put_bytes": put_bytes,
        "delete": delete,
        "read_text": read_text,
        "get_bytes": get_bytes,
        "screen_text": screen_text,
        "screen": _Screen(),
    }
    return state
