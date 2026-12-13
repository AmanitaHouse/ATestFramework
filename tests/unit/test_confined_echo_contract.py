"""Offline confined Echo contract. Real contact stays refused."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from atestframework.adapt.amigent.confined_echo_contract import (
    APPLICATION_COMMAND,
    APPROVED_STAGING_SCRIPT,
    FUNCTIONAL_WORKLOAD_DIGEST,
    PHYSICAL_CONFINED_ECHO_OBJECTIVE,
    RETURN_CODE_BLOCK_REASON,
    assess_return_code_capture,
    canonical_permitted_arguments,
    functional_workload_digest,
    health_issues,
    lifecycle_definition_digest,
    shell_readiness_issues,
    staging_absence_issues,
    transmission_allowed,
)
from atestframework.adapt.amigent.physical_authorisation import (
    SessionAuthorisation,
    claim_authorisation_durably,
    issue_simulated_session_approval,
    require_issued_approval_for_nonfictional,
)
from atestframework.adapt.amigent.physical_echo_shell_adapter import (
    PhysicalEchoShellAdapter,
)
from atestframework.adapt.errors import AdapterError
from atestframework.disposition.store import DispositionStore
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_test_file
from atestframework.portable_echo_compatibility import (
    CONFINED_ECHO_REAL_CONTACT_ENABLED,
    seal_portable_echo_offline_simulated_execution,
)
from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
)

ROOT = Path(__file__).resolve().parents[2]


def _auth(tmp_path: Path, **overrides: object) -> SessionAuthorisation:
    fields: dict = {
        "authorisation_id": "echo-contract-1",
        "contact_mode": "physical",
        "framework_target_id": "apollo-v4-sa-phys-1",
        "amigent_roster_id": "amiga-" + "a" * 32,
        "machine_selector": "V4SA",
        "network_endpoint": "10.20.20.199:6801",
        "tls_certificate_fingerprint": "sha256:" + "ab" * 32,
        "operator_hardware_identity": "particular-instance:test",
        "runtime_identity_digest": "d" * 64,
        "runtime_package_file": "amigent",
        "runtime_package_version": "0",
        "runtime_mcp_version": "0",
        "authoritative_root": str(tmp_path),
        "preflight_contract_digest": "p" * 64,
        "registration_contract_digest": "r" * 64,
        "session_id": "sess-echo-contract",
        "fictional": True,
        "permitted_operation": "confined_echo_oracle",
        "permitted_arguments": canonical_permitted_arguments(),
        "operation_class": "confined_echo_execution",
        "objective_id": PHYSICAL_CONFINED_ECHO_OBJECTIVE,
        "test_specification_digest": FUNCTIONAL_WORKLOAD_DIGEST,
        "lifecycle_definition_digest": lifecycle_definition_digest(),
        "residual_host_egress_acknowledged": False,
        "operator_supervision_confirmed": False,
    }
    fields.update(overrides)
    return SessionAuthorisation(**fields)


def _ready_shell() -> dict:
    return {
        "identity": "ATEST-FW",
        "identity_consistent": True,
        "input_focus": True,
        "idle_prompt": True,
        "pending_input": False,
        "current_directory": "RAM:",
        "ambiguous": False,
        "observation_ok": True,
    }


def test_functional_digest_is_the_ratified_value() -> None:
    assert functional_workload_digest() == FUNCTIONAL_WORKLOAD_DIGEST


def test_objective_and_lifecycle_are_inside_the_contract_digest(tmp_path: Path) -> None:
    auth = _auth(tmp_path)
    digest = auth.contract_digest()
    assert auth.objective_id == PHYSICAL_CONFINED_ECHO_OBJECTIVE
    assert "objective_id" in auth.to_dict()
    with pytest.raises(PermissionError, match="objective_id"):
        dataclasses.replace(auth, objective_id="CALLER-LABEL")
    with pytest.raises(PermissionError, match="lifecycle definition"):
        dataclasses.replace(auth, lifecycle_definition_digest="ab" * 32)
    assert digest == auth.contract_digest()


def test_warn_class_is_not_return_code_zero() -> None:
    blocked = assess_return_code_capture(
        {"mechanism": "warn_class", "value": 0}
    )
    assert blocked.status == "BLOCKED"
    assert blocked.value is None
    assert blocked.exact_zero is False
    assert "IF WARN" in RETURN_CODE_BLOCK_REASON
    missing = assess_return_code_capture(None)
    assert missing.status == "BLOCKED"


def test_shell_title_alone_is_not_readiness() -> None:
    issues = shell_readiness_issues({"identity": "ATEST-FW"})
    assert issues
    assert shell_readiness_issues(_ready_shell()) == []
    focused = dict(_ready_shell())
    focused["input_focus"] = False
    assert any("focus" in item for item in shell_readiness_issues(focused))


def test_failed_enumeration_is_not_absence() -> None:
    assert staging_absence_issues({"succeeded": False, "names": []}, name="after")
    assert staging_absence_issues(
        {"succeeded": True, "names": [], "ambiguous": True}, name="after"
    )
    assert staging_absence_issues(
        {"succeeded": True, "names": [], "ambiguous": False}, name="after"
    ) == []


def test_sysinfo_alone_is_not_health() -> None:
    assert health_issues({"responsive": True, "sysinfo_only": True, "failure_requester": False})
    assert health_issues({"responsive": True, "failure_requester": True})


def test_revoked_or_expired_authority_cannot_transmit() -> None:
    ok, _reason = transmission_allowed(
        "claimed", phase="during_execution", elapsed_s=1, operation_limit_s=60
    )
    assert ok
    refused, reason = transmission_allowed(
        "revoked", phase="during_execution", elapsed_s=1, operation_limit_s=60
    )
    assert not refused
    assert "revoked" in reason
    expired, why = transmission_allowed(
        "claimed", phase="during_execution", elapsed_s=61, operation_limit_s=60
    )
    assert not expired
    assert "deadline" in why


def test_simulated_issuance_is_not_real_authority(tmp_path: Path) -> None:
    auth = _auth(tmp_path)
    issued = issue_simulated_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=Path(pytest.__file__),
        dedicated_xdg_config_home=tmp_path / "xdg",
    )
    assert issued.simulated_issuance is True
    assert require_issued_approval_for_nonfictional(
        authoritative_root=tmp_path, authorisation=auth
    ) is None
    real = dataclasses.replace(
        auth,
        fictional=False,
        authorisation_id="echo-real-1",
        residual_host_egress_acknowledged=True,
        operator_supervision_confirmed=False,
        o5_daemon_tls_uncertainty_accepted=True,
        volatile_session_refresh_digest="v" * 64,
    )
    with pytest.raises(PermissionError, match="simulated issuance refuses"):
        issue_simulated_session_approval(
            authoritative_root=tmp_path,
            authorisation=real,
            runtime_interpreter=Path(pytest.__file__),
            dedicated_xdg_config_home=tmp_path / "xdg",
        )


def test_duplicate_claim_is_refused(tmp_path: Path) -> None:
    auth = _auth(tmp_path)
    issue_simulated_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=Path(pytest.__file__),
        dedicated_xdg_config_home=tmp_path / "xdg",
    )
    claim_authorisation_durably(authoritative_root=tmp_path, authorisation=auth)
    with pytest.raises(PermissionError, match="reuse|already"):
        claim_authorisation_durably(authoritative_root=tmp_path, authorisation=auth)


def test_non_loopback_contact_stays_refused(tmp_path: Path) -> None:
    assert CONFINED_ECHO_REAL_CONTACT_ENABLED is False
    auth = _auth(tmp_path)
    adapter = PhysicalEchoShellAdapter(
        host="10.20.20.199",
        port=6801,
        roster="amiga",
        key="k",
        amigent_src=tmp_path,
        confined_echo_authorisation=auth,
    )
    assert adapter.physical_contact_allowed() is False


def test_controlled_lifecycle_blocks_exact_return_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AMIGENT_TESTING", "1")
    auth = _auth(tmp_path)
    issue_simulated_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=Path(pytest.__file__),
        dedicated_xdg_config_home=tmp_path / "xdg",
    )
    claim_authorisation_durably(authoritative_root=tmp_path, authorisation=auth)
    store = DispositionStore(tmp_path / "runs")
    offline = seal_portable_echo_offline_simulated_execution(
        authoritative_root=store.root,
        target_id="apollo-v4-sa-phys-1",
        objective_id=PHYSICAL_CONFINED_ECHO_OBJECTIVE,
        session_id=auth.session_id,
    )

    class _Transport:
        transmissions = 0

        def read_resources(self, *, scratch_used_bytes: int = 0):
            from atestframework.adapt.protocol import ResourceSnapshot

            self.transmissions += 1
            return ResourceSnapshot(
                free_bytes=7_000_000,
                reserve_bytes=1024,
                scratch_used_bytes=scratch_used_bytes,
                verified=True,
            )

    transport = _Transport()
    adapter = PhysicalEchoShellAdapter(
        host="10.20.20.199",
        port=6801,
        roster="amiga",
        key="k",
        amigent_src=tmp_path,
        confined_echo_authorisation=auth,
        offline_simulated_execution=offline,
        controlled_transport=transport,
        controlled_observations={
            "shell": _ready_shell(),
            "ram_before": {
                "succeeded": True,
                "ambiguous": False,
                "names": ["Env", "T"],
            },
            "ram_after": {
                "succeeded": True,
                "ambiguous": False,
                "names": ["Env", "T"],
            },
            "health": {
                "responsive": True,
                "failure_requester": False,
                "sysinfo_only": False,
            },
            "stdout": "ATEST_ORACLE_OK\n",
            "return_code": {"mechanism": "warn_class", "value": 0},
            "script_text": APPROVED_STAGING_SCRIPT,
            "final_free_bytes": 7_000_000,
        },
        authorised_objective_id=PHYSICAL_CONFINED_ECHO_OBJECTIVE,
        application_lifecycle_contract=True,
        tls_peer_identity=auth.tls_certificate_fingerprint,
    )

    def _caps():
        from atestframework.adapt.protocol import CapabilitySet

        return CapabilitySet(
            frozenset(
                {
                    "lifecycle.application",
                    "obs.amiga_dos_command",
                    "sim.baseline",
                    "sim.cleanup",
                }
            ),
            "workbench",
            fictional=True,
        )

    adapter.probe_capabilities = _caps  # type: ignore[method-assign]
    defn = load_test_file(ROOT / "examples/tests/confined_echo_physical_lifecycle.json")
    result = LifecycleRunner(
        store,
        adapter,
        target_id="apollo-v4-sa-phys-1",
        machine_id="apollo-v4-sa-phys-1",
    ).run(defn)
    assert result.functional == FunctionalVerdict.FAIL, result.messages
    assert result.cleanup != CleanupDisposition.CLEANUP_NOT_REQUIRED
    assert adapter.last_output == "ATEST_ORACLE_OK"
    assert adapter.last_rc is None
    assert adapter.return_code_capture is not None
    assert adapter.return_code_capture.status == "BLOCKED"
    assert adapter.physical_contact_allowed() is False
    stage8 = [stage for stage in result.stages if stage.stage == 8]
    assert stage8
    assert stage8[0].status != "skipped"
    execute = json_execute(store, result.run_id)
    assert execute["return_code_capture"]["status"] == "BLOCKED"
    assert "IF WARN" in execute["return_code_capture"]["reason"]
    assert execute["rc"] is None


def test_revocation_during_execution_sends_nothing(tmp_path: Path) -> None:
    auth = _auth(tmp_path)

    class _Transport:
        transmissions = 0

        def read_resources(self, *, scratch_used_bytes: int = 0):
            self.transmissions += 1
            raise AssertionError("revoked authority transmitted")

    adapter = PhysicalEchoShellAdapter(
        host="10.20.20.199",
        port=6801,
        roster="amiga",
        key="k",
        amigent_src=tmp_path,
        confined_echo_authorisation=auth,
        confined_approval_status="revoked",
        controlled_transport=_Transport(),
    )
    with pytest.raises(AdapterError, match="revoked"):
        adapter.read_resources()
    assert adapter.controlled_transport.transmissions == 0


def json_execute(store: DispositionStore, run_id: str) -> dict:
    import json

    found = list((store.runs / run_id).rglob("*execute.json"))
    assert found, f"execute evidence missing under {store.runs / run_id}"
    payload = json.loads(found[0].read_text(encoding="utf-8"))
    inner = payload.get("payload")
    return inner if isinstance(inner, dict) else payload


def test_wrong_command_is_refused(tmp_path: Path) -> None:
    auth = _auth(tmp_path)
    adapter = PhysicalEchoShellAdapter(
        host="127.0.0.1",
        port=6801,
        roster="amiga",
        key="k",
        amigent_src=tmp_path,
        confined_echo_authorisation=auth,
        controlled_observations={"shell": _ready_shell()},
    )
    from atestframework.model.types import Operation

    with pytest.raises(AdapterError, match="unauthorised command"):
        adapter._execute_confined_lifecycle(
            Operation("observe_application_lifecycle", {"command": "C:Avail"})
        )
    assert APPLICATION_COMMAND == "C:Echo ATEST_ORACLE_OK"
    assert adapter.transport_transmissions == 0


def _full_observations(**overrides: object) -> dict:
    observations: dict = {
        "shell": _ready_shell(),
        "ram_before": {
            "succeeded": True,
            "ambiguous": False,
            "names": ["Env", "T"],
        },
        "ram_after": {
            "succeeded": True,
            "ambiguous": False,
            "names": ["Env", "T"],
        },
        "health": {
            "responsive": True,
            "failure_requester": False,
            "sysinfo_only": False,
        },
        "stdout": "ATEST_ORACLE_OK\n",
        "return_code": {"mechanism": "warn_class", "value": 0},
        "script_text": APPROVED_STAGING_SCRIPT,
        "final_free_bytes": 7_000_000,
    }
    observations.update(overrides)
    return observations


class _CountingTransport:
    def __init__(self) -> None:
        self.transmissions = 0

    def read_resources(self, *, scratch_used_bytes: int = 0):
        self.transmissions += 1
        raise AssertionError("unauthorised transport transmission")


def _admitted_adapter(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    **overrides: object,
) -> PhysicalEchoShellAdapter:
    monkeypatch.setenv("AMIGENT_TESTING", "1")
    auth = _auth(tmp_path)
    offline_root = tmp_path / "offline-root"
    offline_root.mkdir(exist_ok=True)
    offline = seal_portable_echo_offline_simulated_execution(
        authoritative_root=offline_root,
        target_id=auth.framework_target_id,
        objective_id=auth.objective_id,
        session_id=auth.session_id,
    )
    fields: dict = {
        "host": "10.20.20.199",
        "port": 6801,
        "roster": "amiga",
        "key": "k",
        "amigent_src": tmp_path,
        "confined_echo_authorisation": auth,
        "offline_simulated_execution": offline,
        "tls_peer_identity": auth.tls_certificate_fingerprint,
        "controlled_transport": _CountingTransport(),
        "controlled_observations": _full_observations(),
    }
    fields.update(overrides)
    return PhysicalEchoShellAdapter(**fields)


def _execute(adapter: PhysicalEchoShellAdapter, command: str = APPLICATION_COMMAND):
    from atestframework.model.types import Operation

    return adapter.execute(
        (Operation("observe_application_lifecycle", {"command": command}),),
        max_scratch_bytes=4096,
    )


def test_direct_execute_outside_admission_transmits_nothing(tmp_path: Path) -> None:
    auth = _auth(tmp_path)
    transport = _CountingTransport()
    adapter = PhysicalEchoShellAdapter(
        host="10.20.20.199",
        port=6801,
        roster="amiga",
        key="k",
        amigent_src=tmp_path,
        confined_echo_authorisation=auth,
        controlled_transport=transport,
        controlled_observations=_full_observations(),
        tls_peer_identity=auth.tls_certificate_fingerprint,
    )
    with pytest.raises(AdapterError, match="genuine physical"):
        _execute(adapter)
    assert transport.transmissions == 0
    assert adapter.transport_transmissions == 0


def test_wrong_endpoint_tls_and_target_refuse_before_transmission(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wrong_endpoint = _admitted_adapter(tmp_path, monkeypatch, host="10.20.20.200")
    with pytest.raises(AdapterError, match="authorised endpoint"):
        _execute(wrong_endpoint)
    assert wrong_endpoint.controlled_transport.transmissions == 0

    wrong_tls = _admitted_adapter(
        tmp_path, monkeypatch, tls_peer_identity="sha256:" + "cd" * 32
    )
    with pytest.raises(AdapterError, match="TLS peer identity"):
        wrong_tls.read_resources()
    assert wrong_tls.controlled_transport.transmissions == 0

    wrong_target = _admitted_adapter(tmp_path, monkeypatch)
    wrong_target.expected_machine_id = "some-other-target"
    with pytest.raises(AdapterError, match="authorised physical target"):
        _execute(wrong_target)
    assert wrong_target.transport_transmissions == 0


def test_script_digest_and_presented_script_must_match(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    args = canonical_permitted_arguments()
    args["script_digest"] = "ab" * 32
    with pytest.raises(PermissionError, match="permitted_arguments"):
        _auth(tmp_path, permitted_arguments=args)
    with pytest.raises(PermissionError, match="functional digest"):
        _auth(tmp_path, test_specification_digest="cd" * 32)
    adapter = _admitted_adapter(tmp_path, monkeypatch)
    adapter.controlled_observations = _full_observations(
        script_text="C:Echo ATEST_ORACLE_OK >RAM:somewhere/else\n"
    )
    with pytest.raises(AdapterError, match="staging script"):
        _execute(adapter)
    assert adapter.transport_transmissions == 0


def test_shell_staging_and_health_refusals_are_specific(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pending = _admitted_adapter(tmp_path, monkeypatch)
    shell = _ready_shell()
    shell["pending_input"] = True
    pending.controlled_observations = _full_observations(shell=shell)
    with pytest.raises(AdapterError, match="pending input"):
        _execute(pending)

    ambiguous = _admitted_adapter(tmp_path, monkeypatch)
    shell = _ready_shell()
    shell["ambiguous"] = True
    ambiguous.controlled_observations = _full_observations(shell=shell)
    with pytest.raises(AdapterError, match="ambiguous"):
        _execute(ambiguous)

    unfocused = _admitted_adapter(tmp_path, monkeypatch)
    shell = _ready_shell()
    shell["input_focus"] = False
    unfocused.controlled_observations = _full_observations(shell=shell)
    with pytest.raises(AdapterError, match="focus"):
        _execute(unfocused)

    staging = _admitted_adapter(tmp_path, monkeypatch)
    staging.controlled_observations = _full_observations(
        ram_before={
            "succeeded": True,
            "ambiguous": False,
            "names": ["Env", "atest-apollo-behav"],
        }
    )
    with pytest.raises(AdapterError, match="staging drawer is present"):
        _execute(staging)

    malformed = _admitted_adapter(tmp_path, monkeypatch)
    malformed.controlled_observations = _full_observations(
        ram_before={"succeeded": True, "ambiguous": False, "names": "Env"}
    )
    with pytest.raises(AdapterError, match="no name list"):
        _execute(malformed)

    requester = _admitted_adapter(tmp_path, monkeypatch)
    requester.controlled_observations = _full_observations(
        health={
            "responsive": True,
            "failure_requester": True,
            "sysinfo_only": False,
        }
    )
    with pytest.raises(AdapterError, match="failure requester"):
        _execute(requester)

    inside = _admitted_adapter(tmp_path, monkeypatch)
    shell = _ready_shell()
    shell["current_directory"] = "RAM:atest-apollo-behav"
    inside.controlled_observations = _full_observations(shell=shell)
    with pytest.raises(AdapterError, match="staging drawer"):
        _execute(inside)


def test_warn_and_malformed_return_codes_are_not_exact_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    warn = _admitted_adapter(tmp_path, monkeypatch)
    payload = _execute(warn)
    assert warn.last_output == "ATEST_ORACLE_OK"
    assert warn.last_rc is None
    assert payload["return_code_capture"]["status"] == "BLOCKED"

    numeric = _admitted_adapter(tmp_path, monkeypatch)
    numeric.controlled_observations = _full_observations(
        stdout="NOT_THE_ORACLE\n",
        return_code={"mechanism": "numeric_command_return_code", "value": 7},
    )
    _execute(numeric)
    assert numeric.last_output == "NOT_THE_ORACLE"
    assert numeric.last_rc == 7

    malformed = _admitted_adapter(tmp_path, monkeypatch)
    malformed.controlled_observations = _full_observations(
        return_code={"mechanism": "numeric_command_return_code", "value": "0"}
    )
    _execute(malformed)
    assert malformed.last_rc is None
    assert malformed.return_code_capture.status == "BLOCKED"


def test_reclamation_shortfall_and_retained_staging_fail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from atestframework.adapt.protocol import BaselineSnapshot

    adapter = _admitted_adapter(tmp_path, monkeypatch)
    baseline = BaselineSnapshot(
        free_bytes=7_000_000,
        paths=(),
        owned_paths=(),
        environment="workbench",
    )
    adapter.controlled_observations = _full_observations(final_free_bytes=7_000_000 - 65)
    ok, issues = adapter.verify_cleanup(baseline)
    assert ok is False
    assert any("exceeds" in item for item in issues)

    retained = _admitted_adapter(tmp_path, monkeypatch)
    retained.controlled_observations = _full_observations(
        ram_after={
            "succeeded": True,
            "ambiguous": False,
            "names": ["atest-apollo-behav"],
        }
    )
    ok, issues = retained.verify_cleanup(baseline)
    assert ok is False
    assert any("staging drawer is present" in item for item in issues)


def test_deadline_and_expired_status_transmit_nothing(tmp_path: Path) -> None:
    auth = _auth(tmp_path)
    transport = _CountingTransport()
    expired = PhysicalEchoShellAdapter(
        host="10.20.20.199",
        port=6801,
        roster="amiga",
        key="k",
        amigent_src=tmp_path,
        confined_echo_authorisation=auth,
        confined_approval_status="expired",
        controlled_transport=transport,
    )
    with pytest.raises(AdapterError, match="expired"):
        expired.read_resources()
    late = PhysicalEchoShellAdapter(
        host="10.20.20.199",
        port=6801,
        roster="amiga",
        key="k",
        amigent_src=tmp_path,
        confined_echo_authorisation=auth,
        confined_elapsed_s=61,
        controlled_transport=transport,
    )
    with pytest.raises(AdapterError, match="deadline"):
        late.read_resources()
    completed = PhysicalEchoShellAdapter(
        host="10.20.20.199",
        port=6801,
        roster="amiga",
        key="k",
        amigent_src=tmp_path,
        confined_echo_authorisation=auth,
        confined_approval_status="completed",
        controlled_transport=transport,
    )
    with pytest.raises(AdapterError, match="completed"):
        completed.read_resources()
    assert transport.transmissions == 0
    assert expired.transport_transmissions == 0


def test_missing_real_approval_is_not_authority(tmp_path: Path) -> None:
    auth = _auth(tmp_path)
    real = dataclasses.replace(
        auth,
        fictional=False,
        authorisation_id="echo-missing-real",
        residual_host_egress_acknowledged=True,
        operator_supervision_confirmed=False,
        o5_daemon_tls_uncertainty_accepted=True,
        volatile_session_refresh_digest="v" * 64,
    )
    with pytest.raises(PermissionError, match="no durable issued approval"):
        require_issued_approval_for_nonfictional(
            authoritative_root=tmp_path, authorisation=real
        )


def test_exclusion_and_launch_consumption(tmp_path: Path) -> None:
    from atestframework.adapt.amigent.physical_authorisation import (
        associate_claim_with_run,
        mark_provider_launch_consumed,
        seal_admitted_execution_ownership,
        verify_admitted_execution_ownership,
    )

    auth = _auth(tmp_path)
    xdg = tmp_path / "xdg"
    issued = issue_simulated_session_approval(
        authoritative_root=tmp_path,
        authorisation=auth,
        runtime_interpreter=Path(pytest.__file__),
        dedicated_xdg_config_home=xdg,
    )
    claim = claim_authorisation_durably(
        authoritative_root=tmp_path, authorisation=auth, issued_approval=issued
    )
    store = DispositionStore(tmp_path)
    with pytest.raises(PermissionError, match="admitted execution ownership"):
        verify_admitted_execution_ownership(
            authorisation=auth, admission_ownership=None
        )
    with pytest.raises(PermissionError, match="genuine AdmittedExecutionOwnership"):
        verify_admitted_execution_ownership(
            authorisation=auth, admission_ownership=object()
        )
    run_id = store.begin_execution(
        auth.framework_target_id, "physical.confined_echo_oracle"
    )
    associate_claim_with_run(claim_path=claim, authorisation=auth, run_id=run_id)
    ownership = seal_admitted_execution_ownership(
        authorisation=auth,
        run_id=run_id,
        claim_path=claim,
        approval=issued,
        runtime_interpreter=Path(pytest.__file__),
        dedicated_xdg_config_home=xdg,
    )
    verify_admitted_execution_ownership(
        authorisation=auth, admission_ownership=ownership
    )
    foreign = dataclasses.replace(auth, runtime_identity_digest="e" * 64)
    with pytest.raises(PermissionError, match="contract_digest mismatch"):
        verify_admitted_execution_ownership(
            authorisation=foreign, admission_ownership=ownership
        )
    other_endpoint = dataclasses.replace(
        auth, network_endpoint="10.9.9.9:6801", authorisation_id=auth.authorisation_id
    )
    with pytest.raises(PermissionError, match="contract_digest mismatch"):
        verify_admitted_execution_ownership(
            authorisation=other_endpoint, admission_ownership=ownership
        )
    mark_provider_launch_consumed(
        claim_path=claim, authorisation=auth, run_id=run_id, approval=issued
    )
    with pytest.raises(PermissionError, match="already consumed"):
        mark_provider_launch_consumed(
            claim_path=claim, authorisation=auth, run_id=run_id, approval=issued
        )
    (store.runs / run_id / "result.json").write_text("{}", encoding="utf-8")
    store.complete_execution(auth.framework_target_id, run_id)
    with pytest.raises(PermissionError, match="exclusion|completed|in_progress"):
        verify_admitted_execution_ownership(
            authorisation=auth, admission_ownership=ownership
        )
