"""Focused unit tests for restricted physical admission (no physical contact)."""

from __future__ import annotations

from pathlib import Path

import pytest

from atestframework.adapt.amigent.physical_admission import (
    DEFAULT_PHYSICAL_CONTACT_ALLOWED,
    refuse_default_physical_admission,
)
from atestframework.adapt.amigent.physical_authorisation import (
    SessionAuthorisation,
    mint_fictional_host_authorisation,
)
from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_limits import (
    LIMIT_CATALOG,
    SessionDeadline,
)
from atestframework.adapt.amigent.physical_network import NetworkAdmissionContract
from atestframework.adapt.amigent.physical_preflight import (
    PreflightField,
    fictional_complete_preflight,
)
from atestframework.adapt.amigent.physical_registration import (
    PhysicalRegistrationStore,
    require_registration_admissible,
)
from atestframework.disposition.store import DispositionStore


def _binding(**kwargs) -> PhysicalTargetBinding:
    base = dict(
        framework_target_id="fictional-v4-1",
        amigent_roster_id="amiga-ffffffffffffffffffffffffffffffff",
        machine_selector="FictionalBox",
        network_endpoint="127.0.0.1:6801",
        tls_peer_identity="tls-pin:fictional",
        operator_hardware_identity="operator-label:desk-1",
        status="draft",
        notes=("fictional",),
    )
    base.update(kwargs)
    return PhysicalTargetBinding(**base)


def test_default_physical_admission_refused() -> None:
    assert DEFAULT_PHYSICAL_CONTACT_ALLOWED is False
    with pytest.raises(PermissionError, match="refused by default"):
        refuse_default_physical_admission()


def test_authorisation_reuse_refused(tmp_path: Path) -> None:
    binding = _binding()
    pre = fictional_complete_preflight(framework_target_id=binding.framework_target_id)
    auth = mint_fictional_host_authorisation(
        binding=binding,
        preflight=pre,
        runtime_identity_digest="digest",
        authoritative_root=tmp_path,
        session_id="sess-1",
    )
    auth.consume()
    with pytest.raises(PermissionError, match="already consumed"):
        auth.consume()


def test_authorisation_mismatch_refused(tmp_path: Path) -> None:
    binding = _binding()
    other = _binding(network_endpoint="127.0.0.1:9999")
    pre = fictional_complete_preflight(framework_target_id=binding.framework_target_id)
    auth = mint_fictional_host_authorisation(
        binding=binding,
        preflight=pre,
        runtime_identity_digest="digest",
        authoritative_root=tmp_path,
        session_id="sess-1",
    )
    with pytest.raises(PermissionError, match="network_endpoint"):
        auth.assert_matches_binding(other)


def test_physical_contact_mode_cannot_be_minted_nonfictional(tmp_path: Path) -> None:
    with pytest.raises(PermissionError, match="does not mint"):
        SessionAuthorisation(
            authorisation_id="x",
            contact_mode="physical",
            framework_target_id="fictional-v4-1",
            amigent_roster_id="amiga-ffffffffffffffffffffffffffffffff",
            machine_selector="FictionalBox",
            network_endpoint="192.0.2.10:6801",
            tls_peer_identity="tls-pin:x",
            operator_hardware_identity="hw",
            runtime_identity_digest="d",
            authoritative_root=str(tmp_path),
            preflight_record_id="p",
            session_id="s1",
            fictional=False,
        )


def test_tainted_disposition_refuses_fresh_dir(tmp_path: Path) -> None:
    auth_root = tmp_path / "auth"
    reg = PhysicalRegistrationStore(auth_root)
    binding = _binding()
    reg.register(binding)
    store = DispositionStore(auth_root)
    store.mark_tainted(binding.framework_target_id, "prior")
    with pytest.raises(PermissionError, match="bypass|disposition|TAINTED"):
        require_registration_admissible(
            store=reg,
            framework_target_id=binding.framework_target_id,
            proposed_fresh_root=tmp_path / "fresh",
        )


def test_registration_identity_change_blocked_while_tainted(tmp_path: Path) -> None:
    auth_root = tmp_path / "auth"
    reg = PhysicalRegistrationStore(auth_root)
    binding = _binding()
    reg.register(binding)
    DispositionStore(auth_root).mark_tainted(binding.framework_target_id, "taint")
    changed = _binding(tls_peer_identity="tls-pin:other")
    with pytest.raises(PermissionError, match="bypass"):
        reg.register(changed)


def test_network_refuses_non_loopback_for_simulated() -> None:
    contract = NetworkAdmissionContract(
        contact_mode="host_simulated_tls",
        authorised_endpoint="127.0.0.1:6801",
        tls_peer_identity="tls-pin:x",
    )
    contract.assert_host_allowed("127.0.0.1")
    with pytest.raises(PermissionError):
        contract.assert_host_allowed("192.0.2.10")


def test_network_physical_mode_refused() -> None:
    contract = NetworkAdmissionContract(
        contact_mode="physical",
        authorised_endpoint="192.0.2.10:6801",
        tls_peer_identity="tls-pin:x",
    )
    with pytest.raises(PermissionError, match="not authorised in this increment"):
        contract.assert_host_allowed("192.0.2.10")


def test_missing_preflight_reserve_blocks() -> None:
    fields = (
        PreflightField("O7_memory_and_reserve", "unavailable", "", True, True),
    )
    from atestframework.adapt.amigent.physical_preflight import OperatorPreflightRecord

    rec = OperatorPreflightRecord(
        record_id="p",
        framework_target_id="fictional-v4-1",
        fields=fields,
        no_concurrent_amigents_confirmed=True,
        fictional=True,
    )
    with pytest.raises(PermissionError, match="unavailable"):
        rec.assert_admissible()


def test_session_deadline_caps_and_expires() -> None:
    d = SessionDeadline(wall_seconds=0.01)
    import time

    time.sleep(0.02)
    with pytest.raises(TimeoutError, match="wall clock"):
        d.raise_if_expired(phase="test")


def test_limit_catalog_documents_tcp_tls_limitation() -> None:
    by_name = {s.name: s for s in LIMIT_CATALOG}
    assert by_name["provider_process_wall"].enforcement == "hard"
    assert by_name["baseline_operation"].enforcement == "hard"
    assert by_name["tcp_connect"].enforcement == "not_independently_available"
    assert by_name["tls_handshake"].enforcement == "not_independently_available"


def test_concurrent_execution_refused(tmp_path: Path) -> None:
    from atestframework.disposition.store import OverlappingExecutionError

    store = DispositionStore(tmp_path)
    store.begin_execution("fictional-v4-1", "t1")
    with pytest.raises(OverlappingExecutionError, match="in-progress"):
        store.begin_execution("fictional-v4-1", "t2")


def test_stdio_verify_terminated_on_never_started() -> None:
    from atestframework.adapt.mcp.stdio import StdioProcessTransport

    t = StdioProcessTransport(command=["python", "-c", "pass"], env={})
    # Not started — verify_terminated should report no process.
    info = t.verify_terminated()
    assert info["verified_exited"] is True
