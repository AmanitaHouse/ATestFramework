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
    exe = str((tmp_path / "venv" / "bin" / "python").absolute())
    return {
        "src_content_digest": "digest-abc",
        "package_file": str(tmp_path / "pkg" / "amigent" / "__init__.py"),
        "package_version": "1.5.0",
        "mcp_version": "1.30.0",
        "executable": exe,
        "candidate_python": exe,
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


def test_physical_nonfictional_requires_supervision_and_egress_ack(tmp_path: Path) -> None:
    with pytest.raises(PermissionError, match="operator_supervision"):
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
    auth = SessionAuthorisation(
        authorisation_id="phys-shape-1",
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
        operator_supervision_confirmed=True,
        residual_host_egress_acknowledged=True,
        o5_daemon_tls_uncertainty_accepted=True,
        volatile_session_refresh_digest="a" * 64,
    )
    assert auth.contact_mode == "physical"
    assert DEFAULT_PHYSICAL_CONTACT_ALLOWED is False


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


def test_network_physical_mode_exact_endpoint_and_residual_egress() -> None:
    contract = NetworkAdmissionContract(
        contact_mode="physical",
        authorised_endpoint="192.0.2.10:6801",
        tls_certificate_fingerprint=FP,
    )
    contract.assert_endpoint_match(host="192.0.2.10", base_port=6801, tls_listen_port=6802)
    data = contract.to_dict()
    assert data["residual_host_egress_risk"] is True
    assert data["os_level_network_allow_list"] == "deferred"
    assert data["enforcement_class"] == "application_level"
    with pytest.raises(PermissionError, match="loopback"):
        NetworkAdmissionContract(
            contact_mode="physical",
            authorised_endpoint="127.0.0.1:6801",
            tls_certificate_fingerprint=FP,
        ).assert_endpoint_match(host="127.0.0.1", base_port=6801)
    with pytest.raises(PermissionError):
        contract.assert_endpoint_match(host="192.0.2.11", base_port=6801)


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
    """Controlled short-duration subprocess — not merely SessionDeadline.expired().

    Distinguishes timer/sync races from a termination defect: force_terminate
    signals completion via Event; the process must exit without weakening the
    safety assertion.
    """
    import subprocess
    import sys

    proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"],
    )
    terminated = {"ok": False}
    force_done = threading.Event()

    def force() -> None:
        try:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:  # noqa: BLE001
                proc.kill()
                proc.wait(timeout=5)
            terminated["ok"] = proc.poll() is not None
        finally:
            force_done.set()

    guard = ProviderLifetimeGuard(wall_seconds=0.2, force_terminate=force)
    guard.start()
    assert force_done.wait(timeout=5.0), "force_terminate did not run (timer sync)"
    assert guard.fired is True
    assert terminated["ok"] is True
    assert proc.poll() is not None
    guard.stop()


def test_limit_catalog_ratified_initial_supervised_policy() -> None:
    by_name = {s.name: s for s in LIMIT_CATALOG}
    assert by_name["provider_process_wall"].enforcement == "ratified_maximum"
    assert by_name["baseline_operation"].enforcement == "ratified_maximum"
    assert (
        by_name["tcp_connect"].enforcement
        == "withdrawn_for_initial_supervised_session"
    )
    assert (
        by_name["tls_handshake"].enforcement
        == "withdrawn_for_initial_supervised_session"
    )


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
    # Even when both would be clean — stable physical identity.
    second = _binding(framework_target_id="fictional-v4-alt")
    with pytest.raises(PermissionError, match="duplicate registration|alternate"):
        reg.register(second)
    DispositionStore(auth_root).mark_tainted("fictional-v4-1", "taint")
    with pytest.raises(PermissionError, match="duplicate registration|alternate"):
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
        def __init__(
            self, store: DispositionStore, run_id: str, target: str, evidence_dir: Path
        ) -> None:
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
            self._ev = evidence_dir / "evidence-0001.json"
            self._ev.write_text(
                json.dumps({"run_id": run_id, "kind": "test"}), encoding="utf-8"
            )

        def last_result(self):
            return self._result

        def durable_evidence_paths(self):
            return (str(self._ev),)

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
        _adapter=_FakeAdapter(store, run_id, binding.framework_target_id, evidence),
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
    assert "shutdown_timing" in term
    assert term["shutdown_timing"]["enforced_deadline_s"] == float(auth.process_wall_s)


def test_association_mismatch_retains_exclusion(tmp_path: Path) -> None:
    """Mandatory evidence association failure retains exclusion (admission entry)."""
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

    class _BadAssocAdapter:
        def __init__(self, store: DispositionStore, run_id: str, target: str) -> None:
            self._result = RunResult(
                run_id=run_id,
                test_id="physical:restricted_admission",
                target_id=target,
                functional=FunctionalVerdict.NOT_EXECUTED,
                infrastructure=InfrastructureOutcome.COMPLETED,
                evidence_completeness=EvidenceCompleteness.COMPLETE,
                messages=["ok"],
            )
            self.store = store
            self.store.runs.mkdir(parents=True, exist_ok=True)
            (self.store.runs / run_id).mkdir(parents=True, exist_ok=True)
            # Wrong run_id association inside result payload.
            bad = self._result.to_dict()
            bad["run_id"] = "wrong-run"
            (self.store.runs / run_id / "result.json").write_text(
                json.dumps(bad), encoding="utf-8"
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

    auth, _pre, binding = _mint(tmp_path, session_id="sess-assoc")
    claim_authorisation_durably(authoritative_root=tmp_path, authorisation=auth)
    store = DispositionStore(tmp_path)
    run_id = store.begin_execution(binding.framework_target_id, "physical:restricted_admission")
    evidence = tmp_path / "sessions" / auth.session_id / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    session = PhysicalAdmissionSession(
        authorisation=auth,
        binding=binding,
        store=store,
        evidence_dir=evidence,
        network=NetworkAdmissionContract(
            contact_mode="host_simulated_tls",
            authorised_endpoint=binding.network_endpoint,
            tls_certificate_fingerprint=FP,
        ),
        deadline=SessionDeadline(wall_seconds=30.0),
        run_id=run_id,
        pin_selection={"tls_certificate_fingerprint": FP},
        runtime_identity=_runtime_identity(tmp_path),
        _exchange=_FakeExchange(),
        _adapter=_BadAssocAdapter(store, run_id, binding.framework_target_id),
        _lifetime=ProviderLifetimeGuard(wall_seconds=30.0, force_terminate=lambda: None),
    )
    session._lifetime.start()
    term = session.close()
    assert term["final_disposition"]["exclusion_retained"] is True
    assert term["final_disposition"]["fully_complete"] is False
    assert "run_id" in (term["final_disposition"].get("finalisation_error") or "")
    assert store.marker_holder_state(binding.framework_target_id) == "active"


def test_lifetime_remains_armed_until_after_terminate(tmp_path: Path) -> None:
    """Watchdog must not stop before provider termination during close()."""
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

    order: list[str] = []

    class _FakeExchange:
        def close(self) -> None:
            order.append("terminate")

        @property
        def transport(self):
            return self

        def verify_terminated(self, *, wait_s=None):
            order.append("verified")
            return {"verified_exited": True, "returncode": 0}

        def force_terminate(self) -> None:
            order.append("force")

    class _Adapter:
        def __init__(self, store: DispositionStore, run_id: str, target: str, ev: Path):
            self._result = RunResult(
                run_id=run_id,
                test_id="physical:restricted_admission",
                target_id=target,
                functional=FunctionalVerdict.NOT_EXECUTED,
                infrastructure=InfrastructureOutcome.COMPLETED,
                evidence_completeness=EvidenceCompleteness.COMPLETE,
                messages=["ok"],
            )
            store.runs.mkdir(parents=True, exist_ok=True)
            (store.runs / run_id).mkdir(parents=True, exist_ok=True)
            (store.runs / run_id / "result.json").write_text(
                json.dumps(self._result.to_dict()), encoding="utf-8"
            )
            self._ev = ev / "evidence-0001.json"
            self._ev.write_text(
                json.dumps({"run_id": run_id, "kind": "test"}), encoding="utf-8"
            )

        def last_result(self):
            return self._result

        def durable_evidence_paths(self):
            return (str(self._ev),)

        def automatic_recovery_action_counts(self):
            return {
                "retries": 0,
                "reconnects": 0,
                "fallback_transports": 0,
                "post_loss_probes": 0,
                "ordinary_requests_after_hold": 0,
            }

    auth, _pre, binding = _mint(tmp_path, session_id="sess-life")
    claim_authorisation_durably(authoritative_root=tmp_path, authorisation=auth)
    store = DispositionStore(tmp_path)
    run_id = store.begin_execution(binding.framework_target_id, "physical:restricted_admission")
    evidence = tmp_path / "sessions" / auth.session_id / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)

    lifetime = ProviderLifetimeGuard(wall_seconds=30.0, force_terminate=lambda: None)
    real_stop = lifetime.stop

    def tracking_stop() -> None:
        order.append("lifetime_stop")
        real_stop()

    lifetime.stop = tracking_stop  # type: ignore[method-assign]
    session = PhysicalAdmissionSession(
        authorisation=auth,
        binding=binding,
        store=store,
        evidence_dir=evidence,
        network=NetworkAdmissionContract(
            contact_mode="host_simulated_tls",
            authorised_endpoint=binding.network_endpoint,
            tls_certificate_fingerprint=FP,
        ),
        deadline=SessionDeadline(wall_seconds=30.0),
        run_id=run_id,
        pin_selection={"tls_certificate_fingerprint": FP},
        runtime_identity=_runtime_identity(tmp_path),
        _exchange=_FakeExchange(),
        _adapter=_Adapter(store, run_id, binding.framework_target_id, evidence),
        _lifetime=lifetime,
    )
    lifetime.start()
    term = session.close()
    assert order.index("terminate") < order.index("lifetime_stop")
    assert order.index("verified") < order.index("lifetime_stop")
    assert term["verified_exited"] is True
    assert "operation_timing" in term or term.get("shutdown_timing")


def test_unsigned_default_and_fictional_physical_refused(tmp_path: Path) -> None:
    """Enablement is the issued authorisation — not a Boolean flag flip."""
    from atestframework.adapt.amigent.physical_admission import (
        open_restricted_physical_admission_session,
    )
    from atestframework.adapt.amigent.physical_authorisation import (
        mint_simulated_physical_path_authorisation,
        registration_contract_digest,
    )
    from atestframework.adapt.amigent.physical_registration import (
        PhysicalRegistrationStore,
    )

    assert DEFAULT_PHYSICAL_CONTACT_ALLOWED is False
    with pytest.raises(PermissionError, match="refused by default"):
        refuse_default_physical_admission()

    binding = _binding(network_endpoint="192.0.2.10:6801")
    pre = fictional_complete_preflight(framework_target_id=binding.framework_target_id)
    auth_root = tmp_path / "auth"
    reg = PhysicalRegistrationStore(auth_root)
    reg.register(binding)
    identity = _runtime_identity(tmp_path)
    auth = SessionAuthorisation(
        authorisation_id="fictional-phys-1",
        contact_mode="physical",
        framework_target_id=binding.framework_target_id,
        amigent_roster_id=binding.amigent_roster_id,
        machine_selector=binding.machine_selector,
        network_endpoint=binding.network_endpoint,
        tls_certificate_fingerprint=binding.tls_peer_identity,
        operator_hardware_identity=binding.operator_hardware_identity,
        runtime_identity_digest=str(identity["src_content_digest"]),
        runtime_package_file=str(identity["package_file"]),
        runtime_package_version=str(identity["package_version"]),
        runtime_mcp_version=str(identity["mcp_version"]),
        authoritative_root=str(auth_root.resolve()),
        preflight_contract_digest=pre.contract_digest(),
        registration_contract_digest=registration_contract_digest(binding),
        session_id="sess-fictional-phys",
        fictional=True,
    )
    identity_path = tmp_path / "identity.json"
    identity_path.write_text(json.dumps(identity), encoding="utf-8")
    with pytest.raises(PermissionError, match="fictional authorisation cannot enable"):
        open_restricted_physical_admission_session(
            registration=reg,
            binding=binding,
            authorisation=auth,
            preflight=pre,
            identity_path=identity_path,
            xdg_config_home=tmp_path / "xdg",
            key="unused",
            ctl_port=1,
        )

    # Path-verification mint requires loopback binding.
    loop = _binding()
    path_auth = mint_simulated_physical_path_authorisation(
        binding=loop,
        preflight=fictional_complete_preflight(
            framework_target_id=loop.framework_target_id
        ),
        runtime_identity=identity,
        authoritative_root=tmp_path / "auth2",
        session_id="sess-path-ver",
        tls_pin_material=PIN_MATERIAL,
    )
    assert path_auth.path_verification is True
    assert path_auth.fictional is True
    assert path_auth.contact_mode == "physical"


def test_network_path_verification_allows_loopback() -> None:
    contract = NetworkAdmissionContract(
        contact_mode="physical",
        authorised_endpoint="127.0.0.1:6801",
        tls_certificate_fingerprint=FP,
        path_verification=True,
    )
    contract.assert_endpoint_match(host="127.0.0.1", base_port=6801, tls_listen_port=6802)


def _nonfictional_preflight(framework_target_id: str) -> OperatorPreflightRecord:
    base = fictional_complete_preflight(framework_target_id=framework_target_id)
    return OperatorPreflightRecord(
        record_id=base.record_id + "-nf",
        framework_target_id=framework_target_id,
        fields=base.fields,
        no_concurrent_amigents_confirmed=True,
        fictional=False,
        notes=("simulated non-fictional preflight shape for issuance tests",),
    )


def _nonfictional_auth(tmp_path: Path, **kwargs):
    from atestframework.adapt.amigent.physical_authorisation import (
        registration_contract_digest,
    )
    from atestframework.adapt.amigent.physical_preflight import SessionVolatileRefresh

    binding = kwargs.pop("binding", None) or _binding(
        network_endpoint="192.0.2.10:6801", notes=("shape-only",)
    )
    pre = _nonfictional_preflight(binding.framework_target_id)
    identity = _runtime_identity(tmp_path)
    refresh = kwargs.pop("volatile_refresh", None) or SessionVolatileRefresh(
        # Explicitly fictional Avail figures (not physical target measurements).
        o7_memory_and_reserve=(
            "chip_free=2097152 B; fast_free=16777216 B; total_free=18874368 B; "
            "operator_reserve=adequate_for_single_baseline"
        ),
        o8_responsiveness_and_ram="responsive=yes; ram_usable=yes",
        continued_supervision=True,
        no_competing_clients=True,
        stable_conditions_unchanged=True,
        o5_daemon_tls_uncertainty_accepted=True,
        recorded_at_utc="2026-12-04T04:00:00Z",
    )
    auth = SessionAuthorisation(
        authorisation_id=kwargs.pop("authorisation_id", "phys-issued-1"),
        contact_mode="physical",
        framework_target_id=binding.framework_target_id,
        amigent_roster_id=binding.amigent_roster_id,
        machine_selector=binding.machine_selector,
        network_endpoint=binding.network_endpoint,
        tls_certificate_fingerprint=binding.tls_peer_identity,
        operator_hardware_identity=binding.operator_hardware_identity,
        runtime_identity_digest=str(identity["src_content_digest"]),
        runtime_package_file=str(identity["package_file"]),
        runtime_package_version=str(identity["package_version"]),
        runtime_mcp_version=str(identity["mcp_version"]),
        authoritative_root=str(Path(tmp_path).resolve()),
        preflight_contract_digest=pre.contract_digest(),
        registration_contract_digest=registration_contract_digest(binding),
        session_id=kwargs.pop("session_id", "sess-phys-issued-1"),
        fictional=False,
        operator_supervision_confirmed=True,
        residual_host_egress_acknowledged=True,
        volatile_session_refresh_digest=refresh.contract_digest(),
        o5_daemon_tls_uncertainty_accepted=True,
        **kwargs,
    )
    return auth, pre, binding, identity


def test_nonfictional_physical_requires_real_issued_approval(tmp_path: Path) -> None:
    """Non-fictional physical admission refuses missing separate real issuance."""
    from atestframework.adapt.amigent.physical_admission import (
        open_restricted_physical_admission_session,
    )
    from atestframework.adapt.amigent.physical_authorisation import (
        REAL_PHYSICAL_EXECUTION_AVAILABLE,
        requires_issued_approval,
    )
    from atestframework.adapt.amigent.physical_registration import (
        PhysicalRegistrationStore,
    )
    from atestframework.capability.classification import CapabilityTier

    # Informational flag remains False (no operational session declared); gate is issuance.
    assert REAL_PHYSICAL_EXECUTION_AVAILABLE is False
    auth_root = tmp_path / "auth"
    auth, pre, binding, identity = _nonfictional_auth(auth_root)
    assert requires_issued_approval(auth) is True
    reg = PhysicalRegistrationStore(auth_root)
    reg.register(binding)
    identity_path = tmp_path / "identity.json"
    identity_path.write_text(json.dumps(identity), encoding="utf-8")
    with pytest.raises(
        PermissionError,
        match="no durable issued approval|real physical admission refuses",
    ):
        open_restricted_physical_admission_session(
            registration=reg,
            binding=binding,
            authorisation=auth,
            preflight=pre,
            identity_path=identity_path,
            xdg_config_home=tmp_path / "xdg",
            key="unused",
            ctl_port=1,
            claim_tier=CapabilityTier.OBSERVED,
        )


def test_direct_launcher_without_admission_ownership_refused(tmp_path: Path) -> None:
    from atestframework.adapt.mcp.physical_launch import (
        open_restricted_physical_stdio_exchange,
        validate_physical_launch,
    )

    auth, _pre, _binding, identity = _nonfictional_auth(tmp_path)
    identity_path = tmp_path / "identity.json"
    identity_path.write_text(json.dumps(identity), encoding="utf-8")
    with pytest.raises(PermissionError, match="admitted execution ownership"):
        open_restricted_physical_stdio_exchange(
            authorisation=auth,
            identity_path=identity_path,
            xdg_config_home=tmp_path / "xdg",
            screen_port=6801,
            ctl_port=1,
            key="k",
            host="192.0.2.10",
            admission_ownership=None,
            start=False,
        )
    with pytest.raises(PermissionError, match="admitted execution ownership"):
        validate_physical_launch(
            [identity["executable"], "-m", "amigent.server"],
            {"AMIGENT_TESTING": "1"},
            identity=identity,
            authorisation=auth,
            admission_ownership=None,
        )


def test_simulated_issuance_refuses_nonfictional_physical(tmp_path: Path) -> None:
    from atestframework.adapt.amigent.physical_authorisation import (
        IssuedSessionApproval,
        approval_path,
        issue_simulated_session_approval,
        require_issued_approval_for_nonfictional,
    )

    auth, _pre, _binding, identity = _nonfictional_auth(tmp_path)
    exe = identity["executable"]
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    with pytest.raises(PermissionError, match="simulated issuance refuses non-fictional"):
        issue_simulated_session_approval(
            authoritative_root=tmp_path,
            authorisation=auth,
            runtime_interpreter=exe,
            dedicated_xdg_config_home=xdg,
        )
    # Planted simulated record refused independently of freeze.
    path = approval_path(tmp_path, auth.authorisation_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    planted = IssuedSessionApproval(
        authorisation_id=auth.authorisation_id,
        session_id=auth.session_id,
        contract_digest=auth.contract_digest(),
        framework_target_id=auth.framework_target_id,
        contact_mode=auth.contact_mode,
        fictional=False,
        path_verification=False,
        runtime_interpreter=exe,
        dedicated_xdg_config_home=str(xdg.resolve()),
        runtime_identity_digest=auth.runtime_identity_digest,
        simulated_issuance=True,
        issued_at="2026-01-01T00:00:00+00:00",
        status="issued",
    )
    path.write_text(json.dumps(planted.to_dict()), encoding="utf-8")
    with pytest.raises(PermissionError, match="refuses simulated issuance"):
        require_issued_approval_for_nonfictional(
            authoritative_root=tmp_path, authorisation=auth
        )


def test_nominal_test_approval_cannot_admit_real_physical(tmp_path: Path) -> None:
    """Tests-only nominal approval records are refused by production admission."""
    from atestframework.adapt.amigent.physical_admission import (
        open_restricted_physical_admission_session,
    )
    from atestframework.adapt.amigent.physical_authorisation import (
        claim_authorisation_durably,
        require_issued_approval_for_nonfictional,
    )
    from atestframework.adapt.amigent.physical_registration import (
        PhysicalRegistrationStore,
    )
    from atestframework.capability.classification import CapabilityTier
    from tests.unit._physical_approval_testutil import plant_nominal_test_approval_record

    auth_root = tmp_path / "auth"
    auth, pre, binding, identity = _nonfictional_auth(auth_root)
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    planted = plant_nominal_test_approval_record(
        authoritative_root=auth_root,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    assert planted.unit_test_nominal_only is True
    assert planted.simulated_issuance is False
    with pytest.raises(PermissionError, match="unit-test nominal"):
        require_issued_approval_for_nonfictional(
            authoritative_root=auth_root, authorisation=auth
        )
    with pytest.raises(PermissionError, match="unit-test nominal"):
        claim_authorisation_durably(
            authoritative_root=auth_root,
            authorisation=auth,
            issued_approval=planted,
        )
    reg = PhysicalRegistrationStore(auth_root)
    reg.register(binding)
    identity_path = tmp_path / "identity.json"
    identity_path.write_text(json.dumps(identity), encoding="utf-8")
    with pytest.raises(PermissionError, match="unit-test nominal"):
        open_restricted_physical_admission_session(
            registration=reg,
            binding=binding,
            authorisation=auth,
            preflight=pre,
            identity_path=identity_path,
            xdg_config_home=xdg,
            key="unused",
            ctl_port=1,
            claim_tier=CapabilityTier.OBSERVED,
        )


def test_issued_authorisation_reuse_refused(tmp_path: Path) -> None:
    """Simulated (fictional) issuance/claim reuse is refused."""
    from atestframework.adapt.amigent.physical_authorisation import (
        claim_authorisation_durably,
        issue_simulated_session_approval,
        load_issued_approval,
        mint_simulated_physical_path_authorisation,
        registration_contract_digest,
    )

    binding = _binding()
    pre = fictional_complete_preflight(framework_target_id=binding.framework_target_id)
    identity = _runtime_identity(tmp_path)
    auth = mint_simulated_physical_path_authorisation(
        binding=binding,
        preflight=pre,
        runtime_identity=identity,
        authoritative_root=tmp_path,
        session_id="sess-reuse-sim",
        authorisation_id="auth-reuse-sim",
        tls_pin_material=PIN_MATERIAL,
    )
    assert registration_contract_digest(binding) == auth.registration_contract_digest
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    issued = issue_simulated_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    claim_authorisation_durably(
        authoritative_root=tmp_path,
        authorisation=auth,
        issued_approval=issued,
    )
    with pytest.raises(PermissionError, match="already issued"):
        issue_simulated_session_approval(
            authoritative_root=tmp_path,
            authorisation=auth,
            runtime_interpreter=identity["executable"],
            dedicated_xdg_config_home=xdg,
        )
    with pytest.raises(PermissionError, match="already claimed|already exists"):
        claim_authorisation_durably(
            authoritative_root=tmp_path,
            authorisation=auth,
            issued_approval=load_issued_approval(
                authoritative_root=tmp_path, authorisation=auth
            ),
        )


def _success_session_harness(
    tmp_path: Path,
    *,
    auth: SessionAuthorisation,
    binding: PhysicalTargetBinding,
    write_baseline: bool = True,
):
    """Unit harness for pending-confirmation / finalisation without real launch.

    Does not call production claim/issuance for non-fictional shapes without real approval.
    Constructs ``PhysicalAdmissionSession`` directly to exercise close() logic.
    """
    from atestframework.adapt.amigent.physical_admission import PhysicalAdmissionSession
    from atestframework.adapt.amigent.physical_limits import (
        ProviderLifetimeGuard,
        SessionDeadline,
    )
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

    class _Adapter:
        def __init__(self, store: DispositionStore, run_id: str, target: str, ev: Path):
            self._result = RunResult(
                run_id=run_id,
                test_id="physical:restricted_admission",
                target_id=target,
                functional=FunctionalVerdict.NOT_EXECUTED,
                infrastructure=InfrastructureOutcome.COMPLETED,
                evidence_completeness=EvidenceCompleteness.COMPLETE,
                messages=["ok"],
            )
            store.runs.mkdir(parents=True, exist_ok=True)
            (store.runs / run_id).mkdir(parents=True, exist_ok=True)
            (store.runs / run_id / "result.json").write_text(
                json.dumps(self._result.to_dict()), encoding="utf-8"
            )
            self._ev = ev / "evidence-0001.json"
            self._ev.write_text(
                json.dumps({"run_id": run_id, "kind": "test"}), encoding="utf-8"
            )

        def last_result(self):
            return self._result

        def durable_evidence_paths(self):
            return (str(self._ev),)

        def automatic_recovery_action_counts(self):
            return {
                "retries": 0,
                "reconnects": 0,
                "fallback_transports": 0,
                "post_loss_probes": 0,
                "ordinary_requests_after_hold": 0,
            }

    identity = _runtime_identity(tmp_path)
    # Session evidence dirs only — no production approval/claim for frozen shapes.
    session_dir = tmp_path / "sessions" / auth.session_id
    evidence = session_dir / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    (session_dir / "authorisation.json").write_text(
        json.dumps(auth.to_dict()), encoding="utf-8"
    )
    store = DispositionStore(tmp_path)
    run_id = store.begin_execution(
        binding.framework_target_id, "physical:restricted_admission"
    )
    if write_baseline:
        (evidence / "baseline_result.json").write_text(
            json.dumps(
                {
                    "run_id": run_id,
                    "session_id": auth.session_id,
                    "framework_target_id": auth.framework_target_id,
                    "baseline": {"ok": True},
                }
            ),
            encoding="utf-8",
        )
    session = PhysicalAdmissionSession(
        authorisation=auth,
        binding=binding,
        store=store,
        evidence_dir=evidence,
        network=NetworkAdmissionContract(
            contact_mode=auth.contact_mode,
            authorised_endpoint=auth.network_endpoint,
            tls_certificate_fingerprint=auth.tls_certificate_fingerprint,
            path_verification=bool(auth.path_verification),
        ),
        deadline=SessionDeadline(wall_seconds=30.0),
        run_id=run_id,
        pin_selection={"tls_certificate_fingerprint": auth.tls_certificate_fingerprint},
        runtime_identity=identity,
        _exchange=_FakeExchange(),
        _adapter=_Adapter(store, run_id, binding.framework_target_id, evidence),
        _lifetime=ProviderLifetimeGuard(wall_seconds=30.0, force_terminate=lambda: None),
    )
    session._lifetime.start()
    session._baseline_used = True
    return session, store, evidence


def test_successful_collection_pending_operator_confirmation(tmp_path: Path) -> None:
    from atestframework.disposition.store import TargetDisposition

    auth, _pre, binding, _identity = _nonfictional_auth(
        tmp_path, session_id="sess-pending-1", authorisation_id="auth-pending-1"
    )
    session, store, _ev = _success_session_harness(
        tmp_path, auth=auth, binding=binding
    )
    term = session.close()
    fd = term["final_disposition"]
    assert fd["successful_baseline_collection"] is True
    assert fd["awaiting_physical_confirmation"] is True
    assert fd["fully_complete"] is False
    assert fd["operator_operational_baseline_confirmed"] is False
    assert fd["is_verified_operational_baseline"] is False
    assert store.marker_holder_state(binding.framework_target_id) is None
    rec = store.load_target(binding.framework_target_id)
    assert rec.disposition is TargetDisposition.PENDING_OPERATOR_CONFIRMATION
    ok, reason = store.is_admissible(binding.framework_target_id)
    assert ok is False
    assert "PENDING_OPERATOR_CONFIRMATION" in reason


def test_reconstruction_refuses_while_confirmation_outstanding(tmp_path: Path) -> None:
    from atestframework.adapt.amigent.physical_session import inspect_before_session
    from atestframework.disposition.store import TargetDisposition

    auth, _pre, binding, _identity = _nonfictional_auth(
        tmp_path, session_id="sess-recon-1", authorisation_id="auth-recon-1"
    )
    session, store, _ev = _success_session_harness(
        tmp_path, auth=auth, binding=binding
    )
    session.close()
    # Reconstruct store from the same root.
    store2 = DispositionStore(tmp_path)
    ok, reason, snap = inspect_before_session(store2, binding.framework_target_id)
    assert ok is False
    assert snap["disposition"] == TargetDisposition.PENDING_OPERATOR_CONFIRMATION.value
    assert "PENDING_OPERATOR_CONFIRMATION" in reason
    with pytest.raises(PermissionError):
        from atestframework.adapt.amigent.physical_session import refuse_fresh_dir_bypass

        refuse_fresh_dir_bypass(
            authoritative_store=store2,
            framework_target_id=binding.framework_target_id,
            proposed_fresh_root=None,
        )


def test_negative_post_session_confirmation_retains_hold(tmp_path: Path) -> None:
    from atestframework.adapt.amigent.physical_admission import (
        POST_SESSION_OBSERVATION_NAMES,
        finalize_physical_session_confirmation,
    )
    from atestframework.disposition.store import TargetDisposition

    auth, _pre, binding, _identity = _nonfictional_auth(
        tmp_path, session_id="sess-neg-1", authorisation_id="auth-neg-1"
    )
    session, store, evidence = _success_session_harness(
        tmp_path, auth=auth, binding=binding
    )
    term = session.close()
    run_id = term["final_disposition"]["run_id"]
    observations = {
        name: {
            "availability": "confirmed",
            "assessment": "adequate",
            "value": f"operator recorded {name} detail for session",
        }
        for name in POST_SESSION_OBSERVATION_NAMES
    }
    observations["responsiveness_and_ram"] = {
        "availability": "unavailable",
        "assessment": "uncertain",
        "value": "",
    }
    result = finalize_physical_session_confirmation(
        store=store,
        framework_target_id=binding.framework_target_id,
        session_id=auth.session_id,
        run_id=run_id,
        observations=observations,
        evidence_dir=evidence,
    )
    assert result["observations_ok"] is False
    assert result["is_verified_operational_baseline"] is False
    rec = store.load_target(binding.framework_target_id)
    assert rec.disposition is TargetDisposition.UNKNOWN
    ok, _ = store.is_admissible(binding.framework_target_id)
    assert ok is False

    # Pre-existing taint cannot be cleared by a later favourable observation.
    store.mark_tainted(binding.framework_target_id, "prior taint")
    favourable = {
        name: {
            "availability": "confirmed",
            "assessment": "adequate",
            "value": f"operator recorded {name} after recovery attempt",
        }
        for name in POST_SESSION_OBSERVATION_NAMES
    }
    with pytest.raises(PermissionError, match="pre-existing taint|recovery"):
        finalize_physical_session_confirmation(
            store=store,
            framework_target_id=binding.framework_target_id,
            session_id=auth.session_id,
            run_id=run_id,
            observations=favourable,
            evidence_dir=evidence,
        )


def _path_verification_auth(tmp_path: Path, **kwargs):
    from atestframework.adapt.amigent.physical_authorisation import (
        mint_simulated_physical_path_authorisation,
    )

    binding = kwargs.pop("binding", None) or _binding()
    pre = fictional_complete_preflight(framework_target_id=binding.framework_target_id)
    identity = _runtime_identity(tmp_path)
    auth = mint_simulated_physical_path_authorisation(
        binding=binding,
        preflight=pre,
        runtime_identity=identity,
        authoritative_root=tmp_path,
        session_id=kwargs.pop("session_id", "sess-path-own"),
        authorisation_id=kwargs.pop("authorisation_id", "auth-path-own"),
        tls_pin_material=PIN_MATERIAL,
        **kwargs,
    )
    return auth, pre, binding, identity


def test_forged_or_stale_ownership_cannot_launch(tmp_path: Path) -> None:
    from atestframework.adapt.amigent.physical_authorisation import (
        associate_claim_with_run,
        claim_authorisation_durably,
        issue_simulated_session_approval,
        seal_admitted_execution_ownership,
        verify_admitted_execution_ownership,
    )
    from atestframework.adapt.mcp.physical_launch import validate_physical_launch

    auth, _pre, binding, identity = _path_verification_auth(
        tmp_path, session_id="sess-forge-1", authorisation_id="auth-forge-1"
    )
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    issued = issue_simulated_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    claim_path = claim_authorisation_durably(
        authoritative_root=tmp_path, authorisation=auth, issued_approval=issued
    )
    store = DispositionStore(tmp_path)
    run_id = store.begin_execution(binding.framework_target_id, "physical:restricted_admission")
    associate_claim_with_run(claim_path=claim_path, authorisation=auth, run_id=run_id)

    # Duck-typed / forged object with claim file present — refused.
    forged = type(
        "ForgedOwnership",
        (),
        {
            "authorisation_id": auth.authorisation_id,
            "session_id": auth.session_id,
            "run_id": run_id,
            "contract_digest": auth.contract_digest(),
            "claim_path": str(claim_path),
            "authoritative_root": str(tmp_path.resolve()),
            "framework_target_id": auth.framework_target_id,
            "runtime_interpreter": identity["executable"],
            "dedicated_xdg_config_home": str(xdg.resolve()),
            "approval_path": "",
        },
    )()

    with pytest.raises(PermissionError, match="genuine AdmittedExecutionOwnership|forged"):
        verify_admitted_execution_ownership(
            authorisation=auth, admission_ownership=forged, identity=identity
        )

    # Claim file alone (no ownership seal) — refused.
    with pytest.raises(PermissionError, match="genuine|ownership"):
        validate_physical_launch(
            [identity["executable"], "-m", "amigent.server"],
            {"AMIGENT_TESTING": "1"},
            identity=identity,
            authorisation=auth,
            admission_ownership=forged,
        )

    ownership = seal_admitted_execution_ownership(
        authorisation=auth,
        run_id=run_id,
        claim_path=claim_path,
        approval=issued,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    assert ownership.is_genuine()
    verify_admitted_execution_ownership(
        authorisation=auth,
        admission_ownership=ownership,
        identity=identity,
        expected_xdg_config_home=xdg,
    )

    # Completed / stale run ownership refused.
    (store.runs / run_id / "result.json").write_text("{}", encoding="utf-8")
    store.complete_execution(binding.framework_target_id, run_id)
    with pytest.raises(PermissionError, match="in_progress|completed|stale|exclusion"):
        verify_admitted_execution_ownership(
            authorisation=auth,
            admission_ownership=ownership,
            identity=identity,
            expected_xdg_config_home=xdg,
        )


def test_claim_file_alone_does_not_establish_ownership(tmp_path: Path) -> None:
    from atestframework.adapt.amigent.physical_authorisation import (
        claim_authorisation_durably,
        issue_simulated_session_approval,
        verify_admitted_execution_ownership,
    )

    auth, _pre, _binding, identity = _path_verification_auth(
        tmp_path, session_id="sess-claim-only", authorisation_id="auth-claim-only"
    )
    xdg = tmp_path / "xdg"
    xdg.mkdir()
    issued = issue_simulated_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=identity["executable"],
        dedicated_xdg_config_home=xdg,
    )
    claim_path = claim_authorisation_durably(
        authoritative_root=tmp_path, authorisation=auth, issued_approval=issued
    )
    assert claim_path.is_file()
    # No exclusion / no sealed ownership — claim file alone insufficient.
    with pytest.raises(PermissionError, match="ownership|genuine"):
        verify_admitted_execution_ownership(
            authorisation=auth,
            admission_ownership=None,
            identity=identity,
        )


def test_pending_disposition_persist_failure_retains_exclusion(tmp_path: Path) -> None:
    from atestframework.disposition.store import TargetDisposition

    auth, _pre, binding, _identity = _nonfictional_auth(
        tmp_path, session_id="sess-pend-fail", authorisation_id="auth-pend-fail"
    )
    session, store, _ev = _success_session_harness(
        tmp_path, auth=auth, binding=binding
    )
    store.fail_pending_disposition_persist = True
    term = session.close()
    assert term["final_disposition"]["exclusion_retained"] is True
    assert store.marker_holder_state(binding.framework_target_id) == "active"
    # Persistence failed before PENDING write / release — not admissible CLEAN.
    ok, reason = store.is_admissible(binding.framework_target_id)
    assert ok is False
    assert "in-progress" in reason or "active" in reason
    assert term["final_disposition"].get("awaiting_physical_confirmation") is not True
    # Must not have released into an admissible CLEAN window.
    assert store.load_target(binding.framework_target_id).disposition in {
        TargetDisposition.CLEAN,  # never transitioned to PENDING
        TargetDisposition.PENDING_OPERATOR_CONFIRMATION,
        TargetDisposition.UNKNOWN,
        TargetDisposition.TAINTED,
    }
    # With active exclusion, even CLEAN record is not admissible.
    assert store.marker_holder_state(binding.framework_target_id) is not None


def test_reconstruction_refuses_intermediate_and_pending_states(tmp_path: Path) -> None:
    from atestframework.adapt.amigent.physical_session import inspect_before_session
    from atestframework.disposition.store import TargetDisposition

    auth, _pre, binding, _identity = _nonfictional_auth(
        tmp_path, session_id="sess-mid-1", authorisation_id="auth-mid-1"
    )
    session, store, _ev = _success_session_harness(
        tmp_path, auth=auth, binding=binding
    )
    # Intermediate: exclusion still active before close.
    ok_mid, reason_mid, snap_mid = inspect_before_session(
        store, binding.framework_target_id
    )
    assert ok_mid is False
    assert snap_mid["exclusion_holder"] == "active"
    assert "in-progress" in reason_mid or "active" in reason_mid

    session.close()
    store2 = DispositionStore(tmp_path)
    ok, reason, snap = inspect_before_session(store2, binding.framework_target_id)
    assert ok is False
    assert snap["disposition"] == TargetDisposition.PENDING_OPERATOR_CONFIRMATION.value
    assert "PENDING_OPERATOR_CONFIRMATION" in reason


def test_affirmative_confirmation_completes_eligible_pending_session(
    tmp_path: Path,
) -> None:
    from atestframework.adapt.amigent.physical_admission import (
        POST_SESSION_OBSERVATION_NAMES,
        finalize_physical_session_confirmation,
    )
    from atestframework.disposition.store import TargetDisposition

    auth, _pre, binding, _identity = _nonfictional_auth(
        tmp_path, session_id="sess-ok-1", authorisation_id="auth-ok-1"
    )
    session, store, evidence = _success_session_harness(
        tmp_path, auth=auth, binding=binding
    )
    term = session.close()
    run_id = term["final_disposition"]["run_id"]
    assert store.load_target(binding.framework_target_id).disposition is (
        TargetDisposition.PENDING_OPERATOR_CONFIRMATION
    )
    # Token-only labels refused (and retain non-CLEAN hold).
    empty = {
        name: {"availability": "confirmed", "assessment": "adequate", "value": "ok"}
        for name in POST_SESSION_OBSERVATION_NAMES
    }
    bad = finalize_physical_session_confirmation(
        store=store,
        framework_target_id=binding.framework_target_id,
        session_id=auth.session_id,
        run_id=run_id,
        observations=empty,
        evidence_dir=evidence,
    )
    assert bad["observations_ok"] is False
    assert store.load_target(binding.framework_target_id).disposition is (
        TargetDisposition.UNKNOWN
    )

    # Separate eligible pending session with meaningful observations → CLEAN.
    root2 = tmp_path / "ok2"
    root2.mkdir(parents=True, exist_ok=True)
    binding2 = _binding(
        framework_target_id="fictional-v4-ok2",
        network_endpoint="192.0.2.11:6801",
        operator_hardware_identity="operator-label:ok2",
    )
    auth2, _pre2, binding2, _id2 = _nonfictional_auth(
        root2,
        session_id="sess-ok-2",
        authorisation_id="auth-ok-2",
        binding=binding2,
    )
    session2, store2, evidence2 = _success_session_harness(
        root2, auth=auth2, binding=binding2
    )
    term2 = session2.close()
    run2 = term2["final_disposition"]["run_id"]
    meaningful = {
        name: {
            "availability": "confirmed",
            "assessment": "adequate",
            "value": f"console observation of {name}: stable after baseline",
        }
        for name in POST_SESSION_OBSERVATION_NAMES
    }
    result = finalize_physical_session_confirmation(
        store=store2,
        framework_target_id=binding2.framework_target_id,
        session_id=auth2.session_id,
        run_id=run2,
        observations=meaningful,
        evidence_dir=evidence2,
    )
    assert result["observations_ok"] is True
    assert result["disposition"] == TargetDisposition.CLEAN.value
    assert result["is_verified_operational_baseline"] is True
    ok, _ = store2.is_admissible(binding2.framework_target_id)
    assert ok is True


def test_force_terminate_on_expiry_skips_blocking_close() -> None:
    from atestframework.adapt.amigent.physical_admission import _force_terminate_exchange

    order: list[str] = []

    class _Transport:
        def force_terminate(self) -> None:
            order.append("force")

        def verify_terminated(self, *, wait_s=None):
            order.append("verified")
            return {"verified_exited": True}

    class _Exchange:
        def close(self) -> None:
            order.append("close")

        @property
        def transport(self):
            return _Transport()

    _force_terminate_exchange(_Exchange())
    assert order == ["force", "verified"]
    assert "close" not in order
