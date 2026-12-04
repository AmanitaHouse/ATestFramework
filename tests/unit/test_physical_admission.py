"""Focused unit tests for restricted physical admission (no physical contact)."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest

from atestframework.adapt.amigent.physical_admission import (
    DEFAULT_PHYSICAL_CONTACT_ALLOWED,
    refuse_default_physical_admission,
)
from atestframework.adapt.amigent.physical_authorisation import (
    SessionAuthorisation,
    claim_authorisation_durably,
    mint_fictional_host_authorisation,
    _tls_fingerprint,
)
from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_limits import (
    LIMIT_CATALOG,
    ProviderLifetimeGuard,
    SessionDeadline,
)
from atestframework.adapt.amigent.physical_network import NetworkAdmissionContract
from atestframework.adapt.amigent.physical_preflight import (
    OperatorPreflightRecord,
    PreflightField,
    REQUIRED_FIELD_NAMES,
    fictional_complete_preflight,
)
from atestframework.adapt.amigent.physical_registration import (
    PhysicalRegistrationStore,
    require_registration_admissible,
)
from atestframework.disposition.store import DispositionStore

PIN_MATERIAL = b"fictional-tls-certificate-material"
FP = _tls_fingerprint(PIN_MATERIAL)


def _runtime_identity(tmp_path: Path) -> dict:
    return {
        "src_content_digest": "digest-abc",
        "package_file": str(tmp_path / "pkg" / "amigent" / "__init__.py"),
        "package_version": "1.5.0",
        "mcp_version": "1.30.0",
    }


def _binding(**kwargs) -> PhysicalTargetBinding:
    base = dict(
        framework_target_id="fictional-v4-1",
        amigent_roster_id="amiga-ffffffffffffffffffffffffffffffff",
        machine_selector="FictionalBox",
        network_endpoint="127.0.0.1:6801",
        tls_peer_identity=FP,
        operator_hardware_identity="operator-label:desk-1",
        status="draft",
        notes=("fictional",),
    )
    base.update(kwargs)
    return PhysicalTargetBinding(**base)


def _mint(tmp_path: Path, binding: PhysicalTargetBinding | None = None, **kwargs):
    binding = binding or _binding()
    pre = fictional_complete_preflight(framework_target_id=binding.framework_target_id)
    auth = mint_fictional_host_authorisation(
        binding=binding,
        preflight=pre,
        runtime_identity=_runtime_identity(tmp_path),
        authoritative_root=tmp_path,
        session_id=kwargs.pop("session_id", "sess-1"),
        tls_pin_material=PIN_MATERIAL,
        **kwargs,
    )
    return auth, pre, binding


def test_default_physical_admission_refused() -> None:
    assert DEFAULT_PHYSICAL_CONTACT_ALLOWED is False
    with pytest.raises(PermissionError, match="refused by default"):
        refuse_default_physical_admission()


def test_durable_authorisation_claim_refuses_reuse(tmp_path: Path) -> None:
    auth, _pre, _binding = _mint(tmp_path)
    claim_authorisation_durably(authoritative_root=tmp_path, authorisation=auth)
    with pytest.raises(PermissionError, match="already claimed|already exists"):
        claim_authorisation_durably(authoritative_root=tmp_path, authorisation=auth)


def test_durable_claim_refuses_existing_session_dir(tmp_path: Path) -> None:
    auth, _pre, _binding = _mint(tmp_path, session_id="sess-exist")
    (tmp_path / "sessions" / "sess-exist").mkdir(parents=True)
    with pytest.raises(PermissionError, match="already exists"):
        claim_authorisation_durably(authoritative_root=tmp_path, authorisation=auth)


def test_authorisation_mismatch_refused(tmp_path: Path) -> None:
    binding = _binding()
    other = _binding(network_endpoint="127.0.0.1:9999")
    auth, _pre, _ = _mint(tmp_path, binding=binding)
    with pytest.raises(PermissionError, match="network_endpoint"):
        auth.assert_matches_binding(other)


def test_authorisation_binds_full_preflight_digest(tmp_path: Path) -> None:
    auth, pre, binding = _mint(tmp_path)
    # Mutate a copy with same record_id but different content.
    fields = list(pre.fields)
    changed = []
    for f in fields:
        if f.name == "O1_session_header":
            changed.append(PreflightField(f.name, f.availability, "different-header"))
        else:
            changed.append(f)
    other = OperatorPreflightRecord(
        record_id=pre.record_id,
        framework_target_id=pre.framework_target_id,
        fields=tuple(changed),
        no_concurrent_amigents_confirmed=True,
        fictional=True,
    )
    with pytest.raises(PermissionError, match="preflight_contract_digest"):
        auth.assert_matches_preflight(other)


def test_physical_contact_mode_cannot_be_minted_nonfictional(tmp_path: Path) -> None:
    with pytest.raises(PermissionError, match="does not mint"):
        SessionAuthorisation(
            authorisation_id="x",
            contact_mode="physical",
            framework_target_id="fictional-v4-1",
            amigent_roster_id="amiga-ffffffffffffffffffffffffffffffff",
            machine_selector="FictionalBox",
            network_endpoint="192.0.2.10:6801",
            tls_certificate_fingerprint=FP,
            operator_hardware_identity="hw",
            runtime_identity_digest="d",
            runtime_package_file="p",
            runtime_package_version="1",
            runtime_mcp_version="1",
            authoritative_root=str(tmp_path),
            preflight_contract_digest="p",
            registration_contract_digest="r",
            session_id="s1",
            fictional=False,
        )


def test_frozen_authorisation_refuses_mutation(tmp_path: Path) -> None:
    auth, _pre, _ = _mint(tmp_path)
    with pytest.raises(Exception):
        auth.process_wall_s = 1.0  # type: ignore[misc]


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
    changed = _binding(tls_peer_identity=_tls_fingerprint(b"other-cert"))
    with pytest.raises(PermissionError, match="bypass"):
        reg.register(changed)


def test_network_refuses_non_loopback_for_simulated() -> None:
    contract = NetworkAdmissionContract(
        contact_mode="host_simulated_tls",
        authorised_endpoint="127.0.0.1:6801",
        tls_certificate_fingerprint=FP,
    )
    contract.assert_endpoint_match(host="127.0.0.1", base_port=6801, tls_listen_port=6802)
    with pytest.raises(PermissionError):
        contract.assert_endpoint_match(host="192.0.2.10", base_port=6801)


def test_network_physical_mode_refused() -> None:
    contract = NetworkAdmissionContract(
        contact_mode="physical",
        authorised_endpoint="192.0.2.10:6801",
        tls_certificate_fingerprint=FP,
    )
    with pytest.raises(PermissionError, match="not authorised in this increment"):
        contract.assert_endpoint_match(host="192.0.2.10", base_port=6801)


def test_network_distinguishes_tls_port() -> None:
    contract = NetworkAdmissionContract(
        contact_mode="host_simulated_tls",
        authorised_endpoint="127.0.0.1:6801",
        tls_certificate_fingerprint=FP,
    )
    data = contract.to_dict()
    assert data["amigentd_base_port"] == 6801
    assert data["amigent_tls_port"] == 6802
    with pytest.raises(PermissionError, match="TLS listen port"):
        contract.assert_endpoint_match(
            host="127.0.0.1", base_port=6801, tls_listen_port=6801
        )


def test_missing_preflight_reserve_blocks() -> None:
    rebuilt = []
    for n in REQUIRED_FIELD_NAMES:
        if n == "O7_memory_and_reserve":
            rebuilt.append(PreflightField(n, "unavailable", ""))
        elif n in {"O4_T_assign", "O5_daemon_flags"}:
            rebuilt.append(PreflightField(n, "unavailable", ""))
        elif n == "O2_environment":
            rebuilt.append(PreflightField(n, "confirmed", "Workbench"))
        elif n == "O8_responsiveness_and_ram":
            rebuilt.append(PreflightField(n, "confirmed", "responsive=yes; ram_usable=yes"))
        elif n == "O9_physical_recovery":
            rebuilt.append(PreflightField(n, "confirmed", "recovery_available=yes"))
        else:
            rebuilt.append(PreflightField(n, "confirmed", "ok"))
    rec = OperatorPreflightRecord(
        record_id="p",
        framework_target_id="fictional-v4-1",
        fields=tuple(rebuilt),
        no_concurrent_amigents_confirmed=True,
        fictional=True,
    )
    with pytest.raises(PermissionError, match="unavailable"):
        rec.assert_admissible()


def test_preflight_refuses_negative_judgements() -> None:
    fields = []
    for n in REQUIRED_FIELD_NAMES:
        if n in {"O4_T_assign", "O5_daemon_flags"}:
            fields.append(PreflightField(n, "unavailable", ""))
        elif n == "O2_environment":
            fields.append(PreflightField(n, "confirmed", "Workbench"))
        elif n == "O7_memory_and_reserve":
            fields.append(PreflightField(n, "confirmed", "operator_reserve=inadequate"))
        elif n == "O8_responsiveness_and_ram":
            fields.append(PreflightField(n, "confirmed", "responsive=yes; ram_usable=yes"))
        elif n == "O9_physical_recovery":
            fields.append(PreflightField(n, "confirmed", "recovery_available=yes"))
        else:
            fields.append(PreflightField(n, "confirmed", "ok"))
    with pytest.raises(PermissionError, match="negative|affirmative|O7"):
        OperatorPreflightRecord(
            record_id="p",
            framework_target_id="fictional-v4-1",
            fields=tuple(fields),
            no_concurrent_amigents_confirmed=True,
        ).assert_admissible()


def test_preflight_refuses_missing_concurrent_confirmation() -> None:
    pre = fictional_complete_preflight(framework_target_id="fictional-v4-1")
    bad = OperatorPreflightRecord(
        record_id=pre.record_id,
        framework_target_id=pre.framework_target_id,
        fields=pre.fields,
        no_concurrent_amigents_confirmed=False,
        fictional=True,
    )
    with pytest.raises(PermissionError, match="concurrent"):
        bad.assert_admissible()


def test_preflight_refuses_optional_note_on_indispensable() -> None:
    fields = []
    for f in fictional_complete_preflight(framework_target_id="fictional-v4-1").fields:
        if f.name == "O7_memory_and_reserve":
            fields.append(
                PreflightField(
                    f.name,
                    f.availability,
                    f.value,
                    notes="optional for this run",
                )
            )
        else:
            fields.append(f)
    with pytest.raises(PermissionError, match="optional"):
        OperatorPreflightRecord(
            record_id="p",
            framework_target_id="fictional-v4-1",
            fields=tuple(fields),
            no_concurrent_amigents_confirmed=True,
        )


def test_session_deadline_caps_and_expires() -> None:
    d = SessionDeadline(wall_seconds=0.01)
    time.sleep(0.02)
    with pytest.raises(TimeoutError, match="wall clock"):
        d.raise_if_expired(phase="test")
    assert d.to_dict()["terminates_process"] is False


def test_provider_lifetime_guard_terminates_subprocess() -> None:
    """Controlled short-duration subprocess — not merely SessionDeadline.expired()."""
    import subprocess
    import sys

    proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"],
    )
    terminated = {"ok": False}

    def force() -> None:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:  # noqa: BLE001
            proc.kill()
            proc.wait(timeout=5)
        terminated["ok"] = proc.poll() is not None

    guard = ProviderLifetimeGuard(wall_seconds=0.2, force_terminate=force)
    guard.start()
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline and proc.poll() is None:
        time.sleep(0.05)
    guard.stop()
    assert guard.fired is True
    assert terminated["ok"] is True
    assert proc.poll() is not None


def test_limit_catalog_does_not_claim_hard_until_verified() -> None:
    by_name = {s.name: s for s in LIMIT_CATALOG}
    assert by_name["provider_process_wall"].enforcement == "intended_pending_verification"
    assert by_name["baseline_operation"].enforcement == "intended_pending_verification"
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
    info = t.verify_terminated()
    assert info["verified_exited"] is True


def test_roster_resolution_required(tmp_path: Path) -> None:
    xdg = tmp_path / "xdg"
    cfg = xdg / "amigent"
    cfg.mkdir(parents=True)
    (cfg / "amigas.json").write_text(
        json.dumps(
            [
                {
                    "id": "amiga-ffffffffffffffffffffffffffffffff",
                    "name": "FictionalBox",
                    "host": "127.0.0.1",
                }
            ]
        ),
        encoding="utf-8",
    )
    contract = NetworkAdmissionContract(
        contact_mode="host_simulated_tls",
        authorised_endpoint="127.0.0.1:6801",
        tls_certificate_fingerprint=FP,
    )
    entry = contract.assert_roster_resolves(
        xdg_config_home=xdg,
        machine_selector="FictionalBox",
        roster_id="amiga-ffffffffffffffffffffffffffffffff",
    )
    assert entry["host"] == "127.0.0.1"
    with pytest.raises(
        PermissionError, match="unexpected roster|do not both match|does not resolve"
    ):
        contract.assert_roster_resolves(
            xdg_config_home=xdg,
            machine_selector="Other",
            roster_id="amiga-ffffffffffffffffffffffffffffffff",
        )


def test_o7_requires_memory_measurement_and_units() -> None:
    fields = []
    for f in fictional_complete_preflight(framework_target_id="fictional-v4-1").fields:
        if f.name == "O7_memory_and_reserve":
            fields.append(
                PreflightField(
                    f.name,
                    "confirmed",
                    "operator_reserve=adequate_for_single_baseline",
                )
            )
        else:
            fields.append(f)
    with pytest.raises(PermissionError, match="affirmative|O7"):
        OperatorPreflightRecord(
            record_id="p",
            framework_target_id="fictional-v4-1",
            fields=tuple(fields),
            no_concurrent_amigents_confirmed=True,
        ).assert_admissible()


def test_authorisation_refuses_over_limit_wall(tmp_path: Path) -> None:
    binding = _binding()
    pre = fictional_complete_preflight(framework_target_id=binding.framework_target_id)
    with pytest.raises(PermissionError, match="exceeds approved maximum"):
        mint_fictional_host_authorisation(
            binding=binding,
            preflight=pre,
            runtime_identity=_runtime_identity(tmp_path),
            authoritative_root=tmp_path,
            session_id="sess-over",
            tls_pin_material=PIN_MATERIAL,
            process_wall_s=121.0,
        )


def test_registration_contract_digest_enforced(tmp_path: Path) -> None:
    auth, _pre, binding = _mint(tmp_path)
    other = _binding(notes=("changed",))
    with pytest.raises(PermissionError, match="registration_contract_digest|mismatch"):
        auth.assert_matches_binding(other)


def test_alternate_framework_identity_for_same_hardware_blocked(tmp_path: Path) -> None:
    auth_root = tmp_path / "auth"
    reg = PhysicalRegistrationStore(auth_root)
    first = _binding(framework_target_id="fictional-v4-1")
    reg.register(first)
    DispositionStore(auth_root).mark_tainted("fictional-v4-1", "taint")
    second = _binding(framework_target_id="fictional-v4-alt")
    with pytest.raises(PermissionError, match="alternate framework identity"):
        reg.register(second)


def test_selected_tls_pin_resolved_from_dedicated_config(tmp_path: Path) -> None:
    xdg = tmp_path / "xdg"
    cfg = xdg / "amigent"
    cfg.mkdir(parents=True)
    roster_id = "amiga-ffffffffffffffffffffffffffffffff"
    (cfg / "amigas.json").write_text(
        json.dumps([{"id": roster_id, "name": "FictionalBox", "host": "127.0.0.1"}]),
        encoding="utf-8",
    )
    (cfg / f"tls-{roster_id}.pem").write_bytes(PIN_MATERIAL)
    contract = NetworkAdmissionContract(
        contact_mode="host_simulated_tls",
        authorised_endpoint="127.0.0.1:6801",
        tls_certificate_fingerprint=FP,
    )
    entry = contract.assert_roster_resolves(
        xdg_config_home=xdg,
        machine_selector="FictionalBox",
        roster_id=roster_id,
    )
    selected = contract.assert_selected_pin(
        xdg_config_home=xdg,
        machine_selector="FictionalBox",
        roster_id=roster_id,
        roster_entry=entry,
    )
    assert selected["tls_certificate_fingerprint"] == FP
    (cfg / f"tls-{roster_id}.pem").write_bytes(b"other-material")
    with pytest.raises(PermissionError, match="fingerprint"):
        contract.assert_selected_pin(
            xdg_config_home=xdg,
            machine_selector="FictionalBox",
            roster_id=roster_id,
            roster_entry=entry,
        )


def test_complete_execution_refuses_other_run(tmp_path: Path) -> None:
    store = DispositionStore(tmp_path)
    run_a = store.begin_execution("fictional-v4-1", "t1")
    (store.runs / run_a / "result.json").write_text("{}", encoding="utf-8")
    other = "not-the-holder"
    (store.runs / other).mkdir(parents=True, exist_ok=True)
    (store.runs / other / "result.json").write_text("{}", encoding="utf-8")
    with pytest.raises(RuntimeError, match="other run|without matching"):
        store.complete_execution("fictional-v4-1", other)


def test_finalisation_persist_failure_retains_exclusion(tmp_path: Path) -> None:
    """Admission-session finalisation owns completion; persist failure retains exclusion."""
    from atestframework.adapt.amigent.physical_admission import PhysicalAdmissionSession
    from atestframework.adapt.amigent.physical_limits import (
        ProviderLifetimeGuard,
        SessionDeadline,
    )
    from atestframework.adapt.amigent.physical_network import NetworkAdmissionContract
    from atestframework.results.types import (
        EvidenceCompleteness,
        FunctionalVerdict,
        InfrastructureOutcome,
        RunResult,
    )

    class _FakeExchange:
        def close(self) -> None:
            return None

        @property
        def transport(self):
            return self

        def verify_terminated(self, *, wait_s=None):
            return {"verified_exited": True, "returncode": 0}

        def force_terminate(self) -> None:
            return None

    class _FakeAdapter:
        def __init__(self, store: DispositionStore, run_id: str, target: str) -> None:
            self.store = store
            self._result = RunResult(
                run_id=run_id,
                test_id="physical:restricted_admission",
                target_id=target,
                functional=FunctionalVerdict.NOT_EXECUTED,
                infrastructure=InfrastructureOutcome.COMPLETED,
                evidence_completeness=EvidenceCompleteness.COMPLETE,
                messages=["ok"],
            )
            self.store.runs.mkdir(parents=True, exist_ok=True)
            (self.store.runs / run_id).mkdir(parents=True, exist_ok=True)
            (self.store.runs / run_id / "result.json").write_text(
                json.dumps(self._result.to_dict()), encoding="utf-8"
            )

        def last_result(self):
            return self._result

        def durable_evidence_paths(self):
            return ()

        def automatic_recovery_action_counts(self):
            return {
                "retries": 0,
                "reconnects": 0,
                "fallback_transports": 0,
                "post_loss_probes": 0,
                "ordinary_requests_after_hold": 0,
            }

    auth, _pre, binding = _mint(tmp_path)
    claim_authorisation_durably(authoritative_root=tmp_path, authorisation=auth)
    store = DispositionStore(tmp_path)
    run_id = store.begin_execution(binding.framework_target_id, "physical:restricted_admission")
    evidence = tmp_path / "sessions" / auth.session_id / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    network = NetworkAdmissionContract(
        contact_mode="host_simulated_tls",
        authorised_endpoint=binding.network_endpoint,
        tls_certificate_fingerprint=FP,
    )
    session = PhysicalAdmissionSession(
        authorisation=auth,
        binding=binding,
        store=store,
        evidence_dir=evidence,
        network=network,
        deadline=SessionDeadline(wall_seconds=30.0),
        run_id=run_id,
        pin_selection={"tls_certificate_fingerprint": FP},
        runtime_identity=_runtime_identity(tmp_path),
        _exchange=_FakeExchange(),
        _adapter=_FakeAdapter(store, run_id, binding.framework_target_id),
        _lifetime=ProviderLifetimeGuard(
            wall_seconds=30.0, force_terminate=lambda: None
        ),
        fail_finalisation_persist=True,
    )
    session._lifetime.start()
    term = session.close()
    assert term["final_disposition"]["fully_complete"] is False
    assert term["final_disposition"]["exclusion_retained"] is True
    assert store.marker_holder_state(binding.framework_target_id) == "active"
    assert "injected finalisation" in (
        term["final_disposition"].get("finalisation_error") or ""
    )
