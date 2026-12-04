"""R89-R91 integrity regressions for Phase 3 physical formal observation.

Offline only: real restricted physical launcher + stdlib stand-in provider
(candidate pins substituted). Covers execution-lease enforcement at provider
start and list transmission, the frozen specification, deferred launch
revalidation (drift after prepare refused before provider contact) and durable
finalisation integrity. No physical contact, operational mint, daemon, EXEC or
Area C.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import MappingProxyType

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "physical_stage2_prep"))

from formal_observation_offline_world import (  # noqa: E402
    POPULATED_LISTING,
    RETAINED_SESSION,
    TARGET_ID,
    build_offline_world,
    substituted_candidate_pins,
)

from atestframework.adapt.amigent import physical_formal_observation as pfo  # noqa: E402
from atestframework.adapt.amigent.lifecycle_bridge import (  # noqa: E402
    LifecycleBridgeError,
)
from atestframework.adapt.amigent.observation_privacy import (  # noqa: E402
    OBSERVATION_SENSITIVE_CANARY,
)
from atestframework.adapt.amigent.physical_authorisation import (  # noqa: E402
    approval_path,
)
from atestframework.adapt.observation import ObservationError  # noqa: E402
from atestframework.disposition.store import DispositionStore  # noqa: E402
from atestframework.lifecycle.runner import LifecycleRunner  # noqa: E402
from atestframework.model.digest import (  # noqa: E402
    freeze_test_specification,
    test_specification_digest,
)
from atestframework.results.types import (  # noqa: E402
    FunctionalVerdict,
    InfrastructureOutcome,
)


@pytest.fixture(autouse=True)
def _pins():
    with substituted_candidate_pins():
        yield


def _store(world) -> DispositionStore:
    return DispositionStore(world.registration.root)


def _assert_held(world, final: dict) -> None:
    assert final["fully_complete"] is False
    assert final["completion_authorized"] is False
    assert final["authoritative_completion"] is False
    assert final["physical_session_success"] is False
    assert final["exclusion_retained"] is True
    assert _store(world).marker_holder_state(TARGET_ID) is not None


def _assert_refused_before_contact(world, result, final) -> None:
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure != InfrastructureOutcome.COMPLETED
    assert world.provider_starts() == 0
    assert world.provider_tool_calls() == []
    _assert_held(world, final)


# ---- frozen specification ----------------------------------------------------


def test_frozen_specification_is_deep_and_digest_identical(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path)
    spec = freeze_test_specification(world.defn)
    assert spec.digest == test_specification_digest(world.defn)
    assert spec.definition is not world.defn
    assert isinstance(spec.definition.execute[0].args, MappingProxyType)
    with pytest.raises(TypeError):
        spec.definition.execute[0].args["path"] = "DF0:"  # type: ignore[index]
    with pytest.raises(TypeError):
        spec.definition.assertions[0].args["value"] = "X"  # type: ignore[index]


# ---- R89: execution lease enforced at provider start and list ------------------


def test_direct_adapter_execute_refused_before_admission(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path, scenario={"list_text": POPULATED_LISTING})
    session = world.prepare()
    with pytest.raises(ObservationError, match="before provider contact"):
        session.adapter.execute(session.test_definition.execute, max_scratch_bytes=0)
    with pytest.raises(LifecycleBridgeError, match="provider_start"):
        session.adapter.ops.observe_ram_list()
    assert world.provider_starts() == 0
    assert world.provider_tool_calls() == []
    final = session.finalise(None)
    assert final["finalisation_failure"]["code"] == "result_missing"
    _assert_held(world, final)


def test_unbound_lease_guard_refused_before_provider_start(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path)
    session = world.prepare()
    session.adapter.ops.lease_guard = None
    result, final = session.run()
    _assert_refused_before_contact(world, result, final)


def test_missing_lease_runner_cannot_execute(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path)
    session = world.prepare()
    store = _store(world)
    result = LifecycleRunner(store, session.adapter, target_id=TARGET_ID).run(
        session.test_definition
    )
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert world.provider_starts() == 0
    assert session.lease.consumed is False
    final = session.finalise(None)
    _assert_held(world, final)


def test_wrong_store_lease_refused_then_session_still_runs(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path / "w")
    session = world.prepare()
    other = DispositionStore(tmp_path / "other-store")
    result = LifecycleRunner(other, session.adapter, target_id=TARGET_ID).run(
        session.test_definition, execution_lease=session.lease
    )
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert any("different disposition store" in m for m in result.messages)
    assert session.lease.consumed is False
    assert world.provider_starts() == 0
    result, final = session.run()
    assert result.functional == FunctionalVerdict.PASS
    assert final["completion_state"] == "completed"


def test_completed_lease_cannot_drive_provider_again(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path)
    session = world.prepare()
    _result, final = session.run()
    assert final["fully_complete"] is True
    with pytest.raises(LifecycleBridgeError):
        session.adapter.ops.observe_ram_list()
    with pytest.raises(LifecycleBridgeError, match="already finalised"):
        session._lease_guard("list")  # noqa: SLF001
    assert world.provider_starts() == 1
    assert len(world.provider_tool_calls()) == 1


def test_caller_mutation_of_original_definition_has_no_effect(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path, scenario={"list_text": POPULATED_LISTING})
    session = world.prepare()
    world.defn.execute[0].args["path"] = "DF0:"
    world.defn.assertions[-1].args["value"] = 99
    result, final = session.run()
    assert result.functional == FunctionalVerdict.PASS
    assert final["completion_state"] == "completed"
    assert world.provider_tool_calls()[0]["arguments"]["path"] == "RAM:"


def test_forced_spec_mutation_after_admission_refused_before_contact(
    tmp_path: Path,
) -> None:
    world = build_offline_world(tmp_path)
    session = world.prepare()
    real = session.adapter.capture_baseline

    def _mutate_then_capture():
        object.__setattr__(session.test_definition, "description", "substituted")
        return real()

    session.adapter.capture_baseline = _mutate_then_capture  # type: ignore[method-assign]
    result, final = session.run()
    _assert_refused_before_contact(world, result, final)
    refusal = final["launch_revalidation"][0]
    assert refusal["phase"] == "provider_start" and refusal["ok"] is False
    assert "frozen specification" in refusal["reason"]


def test_claim_change_after_admission_refused_at_provider_start(
    tmp_path: Path,
) -> None:
    world = build_offline_world(tmp_path)
    session = world.prepare()
    real = session.adapter.capture_baseline

    def _tamper_then_capture():
        path = Path(session.lease.claim_path)
        claim = json.loads(path.read_text(encoding="utf-8"))
        claim["note"] = "tampered after admission"
        path.write_text(json.dumps(claim), encoding="utf-8")
        return real()

    session.adapter.capture_baseline = _tamper_then_capture  # type: ignore[method-assign]
    result, final = session.run()
    _assert_refused_before_contact(world, result, final)
    assert "claim changed" in final["launch_revalidation"][0]["reason"]


# ---- R90: deferred launch revalidation -----------------------------------------


def _drift_roster(world) -> None:
    path = world.xdg / "amigent" / "amigas.json"
    roster = json.loads(path.read_text(encoding="utf-8"))
    roster.append({"id": "amiga-" + "e" * 32, "name": "Other", "host": "192.0.2.99"})
    path.write_text(json.dumps(roster), encoding="utf-8")


def _drift_pin(world) -> None:
    for pem in (world.xdg / "amigent").glob("tls-*.pem"):
        pem.write_bytes(
            b"-----BEGIN CERTIFICATE-----\nDRIFTED\n-----END CERTIFICATE-----\n"
        )


def _drift_config(world) -> None:
    (world.xdg / "amigent" / "extra.json").write_text("{}\n", encoding="utf-8")


def _drift_retained(world) -> None:
    path = (
        world.registration.root
        / "sessions"
        / RETAINED_SESSION
        / "evidence"
        / "baseline_result.json"
    )
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")


def _drift_identity(world) -> None:
    data = json.loads(world.identity_path.read_text(encoding="utf-8"))
    data["source_status"] = "dirty"
    world.identity_path.write_text(json.dumps(data), encoding="utf-8")


def _drift_approval(world) -> None:
    path = approval_path(
        Path(world.authorisation.authoritative_root),
        world.authorisation.authorisation_id,
    )
    data = json.loads(path.read_text(encoding="utf-8"))
    data["status"] = "issued"
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.mark.parametrize(
    ("genuine", "drift", "reason"),
    [
        (False, _drift_roster, "unexpected"),
        (False, _drift_pin, "fingerprint"),
        (False, _drift_config, "dedicated AmiGent config drifted"),
        (False, _drift_retained, "retained baseline evidence changed"),
        (False, _drift_identity, "runtime identity changed"),
        (True, _drift_approval, "issued approval changed"),
    ],
    ids=["roster", "pin", "config", "retained", "identity", "approval"],
)
def test_drift_after_prepare_refused_before_provider_contact(
    tmp_path: Path, genuine: bool, drift, reason: str
) -> None:
    world = build_offline_world(
        tmp_path, genuine=genuine, scenario={"list_text": POPULATED_LISTING}
    )
    session = world.prepare()
    drift(world)
    result, final = session.run()
    _assert_refused_before_contact(world, result, final)
    refusal = final["launch_revalidation"][0]
    assert refusal["phase"] == "provider_start" and refusal["ok"] is False
    assert reason in refusal["reason"]


def test_drift_between_startup_and_list_refused_before_transmission(
    tmp_path: Path,
) -> None:
    world = build_offline_world(tmp_path, scenario={"list_text": POPULATED_LISTING})
    session = world.prepare()
    ops = session.adapter.ops
    real_guard = ops.lease_guard

    def _drift_before_list(phase: str) -> None:
        if phase == "list":
            _drift_config(world)
        real_guard(phase)

    ops.lease_guard = _drift_before_list
    result, final = session.run()
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert world.provider_starts() == 1
    assert world.provider_tool_calls() == []
    phases = [(r["phase"], r["ok"]) for r in final["launch_revalidation"]]
    assert phases == [("provider_start", True), ("list", False)]
    assert final["provider_termination"]["verified_exited"] is True
    _assert_held(world, final)


def test_non_canonical_xdg_path_is_not_mistaken_for_drift(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path)
    alias = world.xdg.parent / "alias" / ".." / world.xdg.name
    (world.xdg.parent / "alias").mkdir()
    session = world.prepare(xdg_config_home=alias)
    _result, final = session.run()
    assert final["completion_state"] == "completed"


def test_successful_run_records_both_launch_revalidations(tmp_path: Path) -> None:
    world = build_offline_world(
        tmp_path, genuine=True, scenario={"list_text": POPULATED_LISTING}
    )
    session = world.prepare()
    _result, final = session.run()
    assert [(r["phase"], r["ok"]) for r in final["launch_revalidation"]] == [
        ("provider_start", True),
        ("list", True),
    ]
    assert "approval_associations" in final["launch_revalidation"][0]["checks"]


# ---- declared context and local listing retention --------------------------------


def test_declared_context_and_local_only_listing(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path, scenario={"list_text": POPULATED_LISTING})
    session = world.prepare()
    opened = json.loads(
        (session.evidence_dir / "formal_observation_opened.json").read_text()
    )
    assert opened["declared_test_context"]["workbench_state_verified"] is False
    result, final = session.run()
    ctx = final["declared_test_context"]
    assert ctx["environment_basis"] == "declared_test_context"
    assert ctx["workbench_state_verified"] is False
    assert ctx["current_telemetry_collected"] is False
    assert ctx["resource_values"] == "zero_means_no_current_telemetry"
    assert final["completion_state"] == "completed"
    assert final["physical_session_success"] is True
    local = json.loads(session.local_listing_path.read_text(encoding="utf-8"))
    assert local["public_run_tree"] == "never"
    assert local["run_id"] == result.run_id
    assert [e["name"] for e in local["listing"]["entries"]] == ["T"]
    run_tree = _store(world).runs / result.run_id
    assert not list(run_tree.rglob(pfo.LOCAL_LISTING_FILE))
    blob = "".join(p.read_text(encoding="utf-8") for p in run_tree.rglob("*.json"))
    assert POPULATED_LISTING not in blob and "formatted_listing" not in blob
    base = json.loads((run_tree / "evidence" / "03_baseline.json").read_text())
    assert base["payload"]["free_bytes"] == 0


def test_local_listing_retention_failure_blocks_success(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path, scenario={"list_text": POPULATED_LISTING})
    session = world.prepare()

    def _fail(_listing):
        raise OSError("injected local listing failure")

    session.adapter.retain_local_listing = _fail
    result, final = session.run()
    assert result.functional == FunctionalVerdict.PASS
    assert final["functional_verdict"] == "PASS"
    assert final["finalisation_failure"]["code"] in {
        "evidence_missing",
        "local_listing_missing",
    }
    _assert_held(world, final)


# ---- R91: durable finalisation integrity -----------------------------------------


def _run_then_finalise(world, mutate):
    session = world.prepare()
    store = _store(world)
    result = LifecycleRunner(store, session.adapter, target_id=TARGET_ID).run(
        session.test_definition, execution_lease=session.lease
    )
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    mutate(session, store.runs / result.run_id)
    return session, result, session.finalise(result)


def _rewrite_payload(run_dir: Path, name: str, change) -> None:
    path = run_dir / "evidence" / name
    data = json.loads(path.read_text(encoding="utf-8"))
    change(data["payload"])
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _set(key, value):
    def change(payload):
        payload[key] = value

    return change


def _retrieved_count(payload):
    payload["directory_listing_observation"]["entry_count"] = 7


def _execute_count(payload):
    payload["observation"]["entry_count"] = 7


def _truncate(name):
    def mutate(_session, run_dir):
        path = run_dir / "evidence" / name
        text = path.read_text(encoding="utf-8")
        path.write_text(text[: len(text) // 2], encoding="utf-8")

    return mutate


def _payload(name, change):
    return lambda _session, run_dir: _rewrite_payload(run_dir, name, change)


def _result_field(key, value):
    def mutate(_session, run_dir):
        path = run_dir / "result.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data[key] = value
        path.write_text(json.dumps(data), encoding="utf-8")

    return mutate


def _stray_partial(_session, run_dir):
    (run_dir / "evidence" / "07_retrieved.json.tmp").write_text("{", encoding="utf-8")


def _delete_result(_session, run_dir):
    (run_dir / "result.json").unlink()


def _delete_local_listing(session, _run_dir):
    session.local_listing_path.unlink()


def _canary_in_public_tree(_session, run_dir):
    (run_dir / "note.txt").write_text(OBSERVATION_SENSITIVE_CANARY, encoding="utf-8")


def _tamper_spec_record(session, _run_dir):
    path = session.evidence_dir / "approved_test_specification.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["canonical_test_specification"]["description"] = "substituted"
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (_payload("07_retrieved.json", _retrieved_count), "observation_mismatch"),
        (_payload("05_execute.json", _execute_count), "observation_mismatch"),
        (_payload("06_assertions.json", _set("passed", False)), "assertion_mismatch"),
        (
            _payload(
                "03_baseline.json",
                _set("retained_baseline_observed_at_utc", "2026-12-05T00:00:00Z"),
            ),
            "baseline_mismatch",
        ),
        (
            _payload("05_directory_listing_observation.json", _set("extra", 1)),
            "evidence_malformed",
        ),
        (_truncate("07_retrieved.json"), "evidence_unreadable"),
        (_stray_partial, "evidence_incomplete"),
        (_result_field("functional", "FAIL"), "result_mismatch"),
        (_delete_result, "result_missing"),
        (_delete_local_listing, "evidence_missing"),
        (_canary_in_public_tree, "privacy_canary_present"),
        (_tamper_spec_record, "spec_mismatch"),
    ],
    ids=[
        "retrieved-observation",
        "execute-observation",
        "assertion-record",
        "baseline-timestamp",
        "observation-unknown-field",
        "truncated-retrieved",
        "stray-partial-write",
        "result-dimension",
        "result-missing",
        "local-listing-missing",
        "public-canary",
        "spec-record",
    ],
)
def test_finaliser_rejects_corrupt_durable_evidence(
    tmp_path: Path, mutate, code: str
) -> None:
    world = build_offline_world(tmp_path, scenario={"list_text": POPULATED_LISTING})
    session, result, final = _run_then_finalise(world, mutate)
    assert result.functional == FunctionalVerdict.PASS
    assert final["functional_verdict"] == "PASS"
    # Evidence verified intact; only the public-tree privacy scan failed.
    assert final["functional_verdict_verified"] is (code == "privacy_canary_present")
    assert final["finalisation_failure"]["code"] == code
    assert final["completion_state"] == "not_eligible"
    _assert_held(world, final)
    stored = json.loads((session.evidence_dir / "final_disposition.json").read_text())
    assert stored["completion_authorized"] is False
    assert stored["fully_complete"] is False


def test_privacy_scan_failure_is_conservative(tmp_path: Path, monkeypatch) -> None:
    world = build_offline_world(tmp_path, scenario={"list_text": POPULATED_LISTING})

    def _boom(_root):
        raise OSError("scan failed")

    monkeypatch.setattr(pfo, "observation_canary_files", _boom)
    result, final = world.prepare().run()
    assert result.functional == FunctionalVerdict.PASS
    assert final["finalisation_failure"]["code"] == "privacy_scan_failed"
    _assert_held(world, final)


def test_completion_record_failure_never_claims_completion(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path, scenario={"list_text": POPULATED_LISTING})
    session = world.prepare()
    session.store.fail_completion_record = True
    result, final = session.run()
    assert result.functional == FunctionalVerdict.PASS
    assert final["completion_eligible"] is True
    assert final["completion_state"] == "completion_failed"
    assert final["finalisation_failure"]["code"] == "completion_record_failed"
    assert final["authoritative_completion"] is False
    assert final["fully_complete"] is False
    assert final["physical_session_success"] is False
    assert final["exclusion_retained"] is True
    stored = json.loads((session.evidence_dir / "final_disposition.json").read_text())
    assert stored["completion_state"] == "completion_failed"
    assert stored["fully_complete"] is False
    assert stored["authoritative_completion"] is False
    assert not session.store.is_execution_fully_complete(TARGET_ID, result.run_id)


def test_release_failure_never_claims_release(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path, scenario={"list_text": POPULATED_LISTING})
    session = world.prepare()

    def _no_release(_target, _run):
        raise RuntimeError("injected exclusion release failure")

    session.store._release_exclusion_for_run = _no_release  # type: ignore[method-assign]
    result, final = session.run()
    assert result.functional == FunctionalVerdict.PASS
    assert final["completion_state"] == "completion_failed"
    assert final["exclusion_retained"] is True
    assert final["exclusion_holder_after"] is not None
    stored = json.loads((session.evidence_dir / "final_disposition.json").read_text())
    assert stored["fully_complete"] is False
    assert stored["exclusion_retained"] is True


def test_amend_failure_leaves_conservative_durable_record(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path, scenario={"list_text": POPULATED_LISTING})
    session = world.prepare()
    real = session._persist_final_record  # noqa: SLF001
    calls = {"n": 0}

    def _second_fails(record):
        calls["n"] += 1
        if calls["n"] > 1:
            raise OSError("injected amend failure")
        real(record)

    session._persist_final_record = _second_fails  # type: ignore[method-assign]
    result, final = session.run()
    assert result.functional == FunctionalVerdict.PASS
    assert final["authoritative_completion"] is True
    assert final["physical_session_success"] is False
    assert final["finalisation_failure"]["code"] == "final_record_amend_failed"
    stored = json.loads((session.evidence_dir / "final_disposition.json").read_text())
    assert stored["completion_state"] == "eligible_pending_completion"
    assert stored["fully_complete"] is False
    assert stored["physical_session_success"] is False


def test_success_record_distinguishes_eligibility_and_completion(
    tmp_path: Path,
) -> None:
    world = build_offline_world(tmp_path, scenario={"list_text": POPULATED_LISTING})
    session = world.prepare()
    result, final = session.run()
    assert final["completion_eligible"] is True
    assert final["authoritative_completion"] is True
    assert final["completion_state"] == "completed"
    assert final["functional_verdict_verified"] is True
    assert final["evidence_validation"]["observation_equal_across_stages"] is True
    assert final["finalisation_failure"] is None
    stored = json.loads((session.evidence_dir / "final_disposition.json").read_text())
    assert stored == json.loads(json.dumps(final))
    assert session.store.is_execution_fully_complete(TARGET_ID, result.run_id)
