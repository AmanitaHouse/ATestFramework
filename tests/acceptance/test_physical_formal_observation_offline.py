"""Offline acceptance matrix for Phase 3 physical formal observation.

Real restricted physical launcher + real subprocess (stdlib ``amigent.server``
stand-in, no network I/O; candidate pins substituted). Path-verification worlds
carry Simulated provenance; genuine worlds exercise non-fictional ownership
wiring against a never-contacted TEST-NET-1 endpoint in temporary directories.
No physical contact, operational mint, daemon, EXEC or Area C.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "physical_stage2_prep"))

from formal_observation_offline_world import (  # noqa: E402
    POPULATED_LISTING,
    RETAINED_RUN,
    TARGET_ID,
    build_offline_world,
    load_smoke_definition,
    substituted_candidate_pins,
)

from atestframework.adapt.amigent.observation_privacy import (  # noqa: E402
    OBSERVATION_PROVIDER_ERROR_CANARY,
    OBSERVATION_SENSITIVE_CANARY,
    observation_canary_files,
)
from atestframework.adapt.amigent.physical_admission import (  # noqa: E402
    open_restricted_physical_admission_session,
)
from atestframework.disposition.store import DispositionStore  # noqa: E402
from atestframework.lifecycle.lease import (  # noqa: E402
    FormalObservationExecutionLease,
)
from atestframework.lifecycle.runner import LifecycleRunner  # noqa: E402
from atestframework.model.load import load_test_definition  # noqa: E402
from atestframework.results.types import (  # noqa: E402
    FunctionalVerdict,
    InfrastructureOutcome,
)

LIST_ARGS = {"machine": "PhysFormal", "path": "RAM:", "recursive": False}


@pytest.fixture(autouse=True)
def _pins():
    with substituted_candidate_pins():
        yield


def _store(world) -> DispositionStore:
    return DispositionStore(world.registration.root)


def _evidence(store: DispositionStore, run_id: str) -> dict[str, dict]:
    ev = store.runs / run_id / "evidence"
    return {p.name: json.loads(p.read_text(encoding="utf-8")) for p in ev.glob("*.json")}


def _runs(store: DispositionStore) -> set[str]:
    if not store.runs.is_dir():
        return set()
    return {p.name for p in store.runs.iterdir() if p.is_dir()}


def _smoke_raw() -> dict:
    _defn, raw = load_smoke_definition()
    return json.loads(json.dumps(raw))


def _variant(**overrides):
    raw = _smoke_raw()
    raw.update(overrides)
    return load_test_definition(raw), raw


def _assert_no_retry_or_recovery(world, final: dict) -> None:
    assert world.provider_starts() <= 1
    rec = final["recovery_actions"]
    assert rec["retries"] == 0 and rec["reconnects"] == 0
    assert rec["recovery_actions"] == 0
    assert final["is_target_recovery"] is False
    assert final["provider_termination"]["is_target_recovery"] is False


def _assert_retained(store: DispositionStore, final: dict) -> None:
    assert final["fully_complete"] is False
    assert final["completion_authorized"] is False
    assert final["exclusion_retained"] is True
    assert store.marker_holder_state(TARGET_ID) is not None


# ---- success paths -----------------------------------------------------------


def test_path_verification_empty_listing_completes(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path, scenario={"list_text": ""})
    session = world.prepare()
    store = _store(world)
    before = _runs(store)
    result, final = session.run()
    assert result.functional == FunctionalVerdict.PASS
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    assert result.run_id == session.lease.run_id == session.run_id
    assert _runs(store) == before
    obs = _evidence(store, result.run_id)["05_directory_listing_observation.json"][
        "payload"
    ]
    assert obs["empty_directory"] is True and obs["entry_count"] == 0
    assert obs["provenance_tier"] == "simulated_verification"
    assert obs["provenance_source"] == "restricted_physical_path_verification"
    assert final["fully_complete"] is True
    assert final["exclusion_retained"] is False
    assert store.marker_holder_state(TARGET_ID) is None
    assert store.is_execution_fully_complete(TARGET_ID, result.run_id)
    _assert_no_retry_or_recovery(world, final)


def test_path_verification_populated_listing_one_dir_no_baseline(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path, scenario={"list_text": POPULATED_LISTING})
    session = world.prepare()
    result, final = session.run()
    assert result.functional == FunctionalVerdict.PASS
    store = _store(world)
    evid = _evidence(store, result.run_id)
    obs = evid["05_directory_listing_observation.json"]["payload"]
    assert obs["empty_directory"] is False and obs["entry_count"] == 1
    assert world.provider_tool_calls() == [{"name": "amiga_list", "arguments": LIST_ARGS}]
    assert session.adapter.ops.tool_calls == ["amiga_list"]
    assert final["tool_calls"] == ["amiga_list"]
    assert final["fresh_baseline_tool_calls"] == 0
    base = evid["03_baseline.json"]["payload"]
    assert base["historical_evidence"] is True
    assert base["current_run_observation"] is False
    assert base["retained_baseline_run_id"] == RETAINED_RUN
    blob = json.dumps(evid, sort_keys=True)
    # Path verification is FakeAmiga-class evidence: never Observed.
    assert '"observed"' not in blob
    assert "restricted_physical_observation" not in blob
    assert '"T"' not in blob and "entry_names" not in blob
    assert session.lease.fictional is True
    assert final["fully_complete"] is True


def test_genuine_ownership_records_observed_provenance(tmp_path: Path) -> None:
    world = build_offline_world(
        tmp_path, genuine=True, scenario={"list_text": POPULATED_LISTING}
    )
    session = world.prepare()
    assert session.lease.fictional is False
    result, final = session.run()
    assert result.functional == FunctionalVerdict.PASS
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    evid = _evidence(_store(world), result.run_id)
    obs = evid["05_directory_listing_observation.json"]["payload"]
    assert obs["provenance_tier"] == "observed"
    assert obs["provenance_source"] == "restricted_physical_observation"
    assert "single_restricted_physical_observation" in obs["interpretation_limits"]
    base = evid["03_baseline.json"]["payload"]
    assert base["retained_observed_baseline"] is True
    assert base["fictional"] is False
    assert world.provider_tool_calls() == [{"name": "amiga_list", "arguments": LIST_ARGS}]
    assert final["fully_complete"] is True
    assert final["genuine_physical"] is True


def test_functional_fail_is_not_infrastructure_uncertainty(tmp_path: Path) -> None:
    defn, raw = _variant(
        assertions=[
            {"kind": "observation_path_equals", "value": "RAM:"},
            {"kind": "observation_entry_count_equals", "value": 99},
        ]
    )
    world = build_offline_world(
        tmp_path, defn=defn, raw=raw, scenario={"list_text": POPULATED_LISTING}
    )
    result, final = world.prepare().run()
    assert result.functional == FunctionalVerdict.FAIL
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    assert final["functional_fail_is_infrastructure_uncertainty"] is False
    assert final["fully_complete"] is True


def test_runner_defers_completion_to_finaliser(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path)
    session = world.prepare()
    store = _store(world)
    runner = LifecycleRunner(store, session.adapter, target_id=TARGET_ID)
    result = runner.run(session.test_definition, execution_lease=session.lease)
    assert result.run_id == session.run_id
    assert (store.runs / result.run_id / "result.json").is_file()
    # No premature release: exclusion still held by the lease run.
    assert store.marker_holder_state(TARGET_ID) == "active"
    marker = json.loads((store.runs / result.run_id / "marker.json").read_text())
    assert marker["status"] == "in_progress"
    assert not store.is_execution_fully_complete(TARGET_ID, result.run_id)
    # Lease is single-use: a second runner invocation is blocked without contact.
    calls_before = list(world.provider_tool_calls())
    again = runner.run(session.test_definition, execution_lease=session.lease)
    assert again.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert again.run_id != session.run_id
    assert world.provider_tool_calls() == calls_before
    final = session.finalise(result)
    assert final["fully_complete"] is True
    assert store.marker_holder_state(TARGET_ID) is None
    assert session.finalise(result) == final


def test_session_runs_once(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path)
    session = world.prepare()
    session.run()
    with pytest.raises(PermissionError, match="already ran"):
        session.run()
    assert world.provider_starts() == 1


# ---- refusals before launch --------------------------------------------------


def _assert_nothing_claimed(world) -> None:
    store = _store(world)
    assert world.provider_starts() == 0
    assert store.marker_holder_state(TARGET_ID) is None
    assert not (
        Path(world.authorisation.authoritative_root)
        / "sessions"
        / world.authorisation.session_id
    ).exists()


def test_mismatched_specification_refused_before_claim(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path)
    defn, raw = _variant(
        assertions=[{"kind": "observation_empty_directory_equals", "value": True}]
    )
    with pytest.raises(PermissionError, match="digest mismatch"):
        world.prepare(test_definition=defn, raw=raw)
    _assert_nothing_claimed(world)


@pytest.mark.parametrize("genuine", [False, True])
def test_discovery_only_contract_cannot_authorise_formal(
    tmp_path: Path, genuine: bool
) -> None:
    world = build_offline_world(
        tmp_path, genuine=genuine, operation_class="readonly_discovery"
    )
    with pytest.raises(PermissionError, match="formal_observation contract"):
        world.prepare()
    _assert_nothing_claimed(world)


def test_formal_contract_cannot_use_single_op_discovery(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path)
    with pytest.raises(PermissionError, match="prepare_physical_formal_observation"):
        open_restricted_physical_admission_session(
            registration=world.registration,
            binding=world.binding,
            authorisation=world.authorisation,
            preflight=world.preflight,
            identity_path=world.identity_path,
            xdg_config_home=world.xdg,
            key="k",
            ctl_port=6900,
        )
    _assert_nothing_claimed(world)


def test_consumed_authorisation_refused(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path)
    world.prepare().run()
    with pytest.raises(PermissionError):
        world.prepare()
    assert world.provider_starts() == 1


def test_genuine_without_real_issuance_refused(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path, genuine=True, issue=False)
    with pytest.raises(PermissionError):
        world.prepare()
    _assert_nothing_claimed(world)


def test_forged_lease_refused() -> None:
    with pytest.raises(PermissionError, match="forged"):
        FormalObservationExecutionLease(
            run_id="r",
            target_id="t",
            test_id="x",
            test_specification_digest="0" * 64,
            authorisation_id="a",
            session_id="s",
            contract_digest="c",
            claim_path="p",
            ownership=None,
        )


def test_observed_refused_without_verified_ownership(tmp_path: Path) -> None:
    """Forged provenance: Observed listing without admitted ownership is refused."""
    world = build_offline_world(
        tmp_path, genuine=True, scenario={"list_text": POPULATED_LISTING}
    )
    session = world.prepare()
    session.adapter.physical_contact_allowed = lambda: False  # type: ignore[method-assign]
    result, final = session.run()
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure != InfrastructureOutcome.COMPLETED
    blob = json.dumps(_evidence(_store(world), result.run_id), sort_keys=True)
    assert '"provenance_tier": "observed"' not in blob
    _assert_retained(_store(world), final)


# ---- failure paths -------------------------------------------------------------


def _assert_public_tree_clean(world, result) -> None:
    store = _store(world)
    assert observation_canary_files(store.runs / result.run_id) == []
    assert OBSERVATION_SENSITIVE_CANARY not in " ".join(result.messages)
    assert OBSERVATION_PROVIDER_ERROR_CANARY not in " ".join(result.messages)


def test_startup_failure_classified_terminated_held(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path, scenario={"mode": "exit_on_start"})
    session = world.prepare()
    result, final = session.run()
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure in {
        InfrastructureOutcome.INTERRUPTED,
        InfrastructureOutcome.SETUP_FAILED,
    }
    assert world.provider_starts() == 1
    assert world.provider_tool_calls() == []
    assert final["provider_termination"]["verified_exited"] is True
    _assert_retained(_store(world), final)
    _assert_no_retry_or_recovery(world, final)
    _assert_public_tree_clean(world, result)


def test_incompatible_provider_refused_and_held(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path, scenario={"mode": "bad_protocol"})
    result, final = world.prepare().run()
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert world.provider_tool_calls() == []
    _assert_retained(_store(world), final)
    _assert_no_retry_or_recovery(world, final)


def test_interruption_during_list_held_no_retry(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path, scenario={"mode": "exit_on_call"})
    session = world.prepare()
    result, final = session.run()
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure in {
        InfrastructureOutcome.INTERRUPTED,
        InfrastructureOutcome.COMMUNICATIONS_LOST,
    }
    assert len(world.provider_tool_calls()) == 1
    with pytest.raises(Exception):
        session.adapter.ops.observe_ram_list()
    assert len(world.provider_tool_calls()) == 1
    _assert_retained(_store(world), final)
    _assert_no_retry_or_recovery(world, final)
    _assert_public_tree_clean(world, result)


@pytest.mark.parametrize(
    "scenario",
    [
        {"list_text": f"NOT A VALID LISTING LINE {OBSERVATION_SENSITIVE_CANARY}"},
        {"mode": "malformed_envelope"},
    ],
)
def test_malformed_observation_tainted_and_private(tmp_path: Path, scenario) -> None:
    world = build_offline_world(tmp_path, scenario=scenario)
    result, final = world.prepare().run()
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure != InfrastructureOutcome.COMPLETED
    _assert_retained(_store(world), final)
    _assert_public_tree_clean(world, result)


def test_provider_tool_error_redacted(tmp_path: Path) -> None:
    world = build_offline_world(
        tmp_path,
        scenario={
            "mode": "tool_error",
            "error_text": f"AMIGENT_TESTING_ERR {OBSERVATION_PROVIDER_ERROR_CANARY}",
        },
    )
    result, final = world.prepare().run()
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    _assert_retained(_store(world), final)
    _assert_public_tree_clean(world, result)


def test_evidence_persistence_failure_retains_exclusion(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path, scenario={"list_text": POPULATED_LISTING})
    session = world.prepare()
    session.adapter.transfer_fail_after = 2  # baseline, prepare; execute fails
    result, final = session.run()
    assert result.infrastructure in {
        InfrastructureOutcome.EVIDENCE_TRANSFER_FAILED,
        InfrastructureOutcome.HOST_PERSISTENCE_FAILED,
    }
    assert result.tainted
    _assert_retained(_store(world), final)
    _assert_public_tree_clean(world, result)


def test_termination_unverified_retains_exclusion(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path, scenario={"list_text": POPULATED_LISTING})
    session = world.prepare()
    transport = session._exchange.transport  # noqa: SLF001
    real_verify = transport.verify_terminated

    def _unverified(*, wait_s=None):
        real_verify(wait_s=wait_s)
        return {"verified_exited": False, "note": "injected"}

    transport.verify_terminated = _unverified
    result, final = session.run()
    assert result.functional == FunctionalVerdict.PASS
    assert final["provider_termination"]["verified_exited"] is False
    _assert_retained(_store(world), final)


def test_finalisation_persist_failure_retains_exclusion(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path, scenario={"list_text": POPULATED_LISTING})
    session = world.prepare()
    session.fail_finalisation_persist = True
    result, final = session.run()
    assert result.functional == FunctionalVerdict.PASS
    assert "finalisation" in (final["finalisation_error"] or "")
    _assert_retained(_store(world), final)
    assert not (session.evidence_dir / "final_disposition.json").exists()


def test_lifetime_expiry_before_launch_interrupts(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path)
    session = world.prepare()
    session.deadline.expired = lambda: True  # type: ignore[method-assign]
    result, final = session.run()
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert world.provider_starts() == 0
    assert final["interrupt_reason"]
    _assert_retained(_store(world), final)


FIXTURES = ROOT / "docs" / "discovery" / "fixtures" / "phase3-physical-formal-observation"


@pytest.mark.parametrize(
    ("name", "substituted"),
    [("offline_rehearsal.json", True), ("isolated_rehearsal.json", False)],
)
def test_committed_rehearsal_fixtures_are_sanitised_and_simulated(
    name: str, substituted: bool
) -> None:
    text = (FIXTURES / name).read_text(encoding="utf-8")
    report = json.loads(text)
    assert report["actionable_ok"] is True
    assert report["physical_contact"] is False
    assert report["operational_mint"] is False
    assert report["path_verification"] is True
    assert report["candidate_pins_substituted"] is substituted
    assert '"observed"' not in text
    assert "restricted_physical_observation" not in text
    for needle in ("/tmp", "/home/", "/mnt/", "\\\\Users", "scratch"):
        assert needle not in text
    cases = {c["case"]: c for c in report["cases"]}
    for case in ("empty_ram_listing_success", "populated_ram_listing_success"):
        out = cases[case]["outcome"]
        assert out["tool_calls"] == ["amiga_list"]
        assert out["fresh_baseline_tool_calls"] == 0
        assert out["observation"]["provenance_tier"] == "simulated_verification"
        if not substituted:
            assert out["dir_opcodes"] == 1
            assert out["opcodes_ok"] is True
            assert out["plaintext_knocks"] == 0


def test_final_disposition_durable_and_reread(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path)
    session = world.prepare()
    result, final = session.run()
    stored = json.loads((session.evidence_dir / "final_disposition.json").read_text())
    assert stored["run_id"] == result.run_id
    assert stored["completion_authorized"] is True
    lease_record = json.loads(
        (_store(world).runs / result.run_id / "execution_lease.json").read_text()
    )
    assert lease_record == session.lease.to_public_dict()
    assert "claim_path" not in lease_record
    spec = json.loads(
        (session.evidence_dir / "approved_test_specification.json").read_text()
    )
    assert spec["test_specification_digest"] == session.lease.test_specification_digest
