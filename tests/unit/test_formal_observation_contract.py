"""Phase 3 formal observation: digest binding, contract, ownership and lease gates.

Offline; ``prepare`` uses ``start=False`` so no provider subprocess is launched.
"""

from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "physical_stage2_prep"))

from formal_observation_offline_world import (  # noqa: E402
    TARGET_ID,
    build_offline_world,
    load_smoke_definition,
    substituted_candidate_pins,
)

from atestframework.adapt.amigent.binding import TargetBinding  # noqa: E402
from atestframework.adapt.amigent.observation_privacy import (  # noqa: E402
    OBSERVATION_PROVIDER_ERROR_CANARY,
)
from atestframework.adapt.amigent.physical_authorisation import (  # noqa: E402
    revalidate_issued_approval_associations,
    verify_admitted_execution_ownership,
)
from atestframework.adapt.amigent.physical_formal_observation_adapter import (  # noqa: E402
    PhysicalFormalObservationAdapter,
    validate_formal_observation_scope,
)
from atestframework.adapt.amigent.physical_operator_approval import (  # noqa: E402
    build_session_approval_proposal,
)
from atestframework.adapt.amigent.lifecycle_bridge import (  # noqa: E402
    LifecycleBridgeError,
)
from atestframework.adapt.mcp.simulated import (  # noqa: E402
    SimulatedMcpExchange,
    SimulatedScenario,
)
from atestframework.adapt.observation import ObservationError  # noqa: E402
from atestframework.adapt.protocol import CapabilitySet  # noqa: E402
from atestframework.admit.gates import AdmissionError, admit_capabilities  # noqa: E402
from atestframework.disposition.store import DispositionStore  # noqa: E402
from atestframework.lifecycle.runner import LifecycleRunner  # noqa: E402
from atestframework.model.digest import (  # noqa: E402
    canonical_test_specification_bytes,
    test_specification_digest,
)
from atestframework.model.load import load_test_definition  # noqa: E402
from atestframework.results.types import InfrastructureOutcome  # noqa: E402


def _raw() -> dict:
    _d, raw = load_smoke_definition()
    return json.loads(json.dumps(raw))


def _defn(**overrides):
    raw = _raw()
    raw.update(overrides)
    return load_test_definition(raw)


# ---- digest ------------------------------------------------------------------


def test_digest_is_canonical_and_key_order_independent() -> None:
    raw = _raw()
    reordered = dict(reversed(list(raw.items())))
    a = load_test_definition(raw)
    b = load_test_definition(reordered)
    assert canonical_test_specification_bytes(a) == canonical_test_specification_bytes(b)
    assert test_specification_digest(a) == test_specification_digest(b)
    assert len(test_specification_digest(a)) == 64


@pytest.mark.parametrize(
    "overrides",
    [
        {"assertions": [{"kind": "observation_path_equals", "value": "RAM:"}]},
        {"evidence": [{"kind": "directory_listing_observation"}]},
        {"resources": {"min_free_bytes": 1, "max_scratch_bytes": 0}},
        {"environment": "cli_without_workbench"},
        {"description": "substituted description"},
        {"id": "example.physical.other"},
    ],
)
def test_digest_changes_with_any_specification_field(overrides) -> None:
    assert test_specification_digest(_defn(**overrides)) != test_specification_digest(
        _defn()
    )


# ---- contract ----------------------------------------------------------------


def test_formal_contract_binds_digest(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path)
    auth = world.authorisation
    assert auth.is_formal_observation()
    assert auth.test_specification_digest == test_specification_digest(world.defn)
    assert auth.to_dict()["test_specification_digest"] == auth.test_specification_digest
    other = dataclasses.replace(auth, test_specification_digest="a" * 64)
    assert other.contract_digest() != auth.contract_digest()


def test_formal_contract_requires_valid_digest_and_list_only(tmp_path: Path) -> None:
    auth = build_offline_world(tmp_path).authorisation
    with pytest.raises(PermissionError, match="test_specification_digest"):
        dataclasses.replace(auth, test_specification_digest="")
    with pytest.raises(PermissionError, match="test_specification_digest"):
        dataclasses.replace(auth, test_specification_digest="XYZ")
    with pytest.raises(PermissionError):
        dataclasses.replace(
            auth, permitted_operation="amiga_baseline", permitted_arguments={}
        )


def test_discovery_contract_refuses_digest_and_stays_backward_compatible(
    tmp_path: Path,
) -> None:
    auth = build_offline_world(tmp_path, operation_class="readonly_discovery").authorisation
    assert not auth.is_formal_observation()
    assert "test_specification_digest" not in auth.to_dict()
    with pytest.raises(PermissionError, match="bound only to formal_observation"):
        dataclasses.replace(auth, test_specification_digest="a" * 64)


def test_proposal_and_issued_approval_bind_digest(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path, genuine=True)
    auth = world.authorisation
    proposal = build_session_approval_proposal(
        authorisation=auth,
        runtime_interpreter=world.identity["executable"],
        dedicated_xdg_config_home=world.xdg,
    )
    assert proposal.test_specification_digest == auth.test_specification_digest
    substituted = dataclasses.replace(auth, test_specification_digest="b" * 64)
    other = build_session_approval_proposal(
        authorisation=substituted,
        runtime_interpreter=world.identity["executable"],
        dedicated_xdg_config_home=world.xdg,
    )
    assert other.proposal_digest != proposal.proposal_digest
    revalidate_issued_approval_associations(
        authoritative_root=world.registration.root,
        authorisation=auth,
        runtime_interpreter=world.identity["executable"],
        dedicated_xdg_config_home=world.xdg,
    )
    with pytest.raises(PermissionError):
        revalidate_issued_approval_associations(
            authoritative_root=world.registration.root,
            authorisation=substituted,
            runtime_interpreter=world.identity["executable"],
            dedicated_xdg_config_home=world.xdg,
        )


# ---- scope -------------------------------------------------------------------


@pytest.mark.parametrize(
    "overrides",
    [
        {"resources": {"min_free_bytes": 4096, "max_scratch_bytes": 0}},
        {"environment": "cli_without_workbench"},
    ],
)
def test_scope_refuses_valid_but_unapproved_shapes(tmp_path: Path, overrides) -> None:
    """Shapes the generic validator admits are still refused by digest/scope."""
    defn = _defn(**overrides)
    world = build_offline_world(tmp_path, defn=defn)
    with pytest.raises((LifecycleBridgeError, ObservationError), match="formal observation"):
        validate_formal_observation_scope(
            defn, authorisation=world.authorisation, environment="workbench"
        )


def test_scope_accepts_approved_smoke(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path)
    validate_formal_observation_scope(
        world.defn, authorisation=world.authorisation, environment="workbench"
    )


# ---- ownership / lease / gates -----------------------------------------------


@pytest.fixture
def prepared(tmp_path: Path):
    with substituted_candidate_pins():
        world = build_offline_world(tmp_path, genuine=True)
        session = world.prepare()
        try:
            yield world, session
        finally:
            session.finalise(None)


def test_prepare_does_not_launch_and_holds_one_run(prepared) -> None:
    world, session = prepared
    store = DispositionStore(world.registration.root)
    assert world.provider_starts() == 0
    assert store.marker_holder_state(TARGET_ID) == "active"
    marker = store._read_marker(TARGET_ID)
    assert marker["run_id"] == session.run_id == session.lease.run_id
    assert marker["test_id"] == world.defn.id
    claim = json.loads(Path(session.lease.claim_path).read_text(encoding="utf-8"))
    assert claim["run_id"] == session.run_id
    assert claim["test_specification_digest"] == session.lease.test_specification_digest


def test_claim_digest_tamper_breaks_ownership(prepared) -> None:
    world, session = prepared
    claim_path = Path(session.lease.claim_path)
    claim = json.loads(claim_path.read_text(encoding="utf-8"))
    claim["test_specification_digest"] = "c" * 64
    claim_path.write_text(json.dumps(claim), encoding="utf-8")
    with pytest.raises(PermissionError, match="test_specification_digest"):
        verify_admitted_execution_ownership(
            authorisation=world.authorisation,
            admission_ownership=session.lease.ownership,
        )
    assert session.adapter.physical_contact_allowed() is False


def test_runner_refuses_lease_for_other_target_or_spec(prepared) -> None:
    world, session = prepared
    store = DispositionStore(world.registration.root)
    other_target = LifecycleRunner(store, session.adapter, target_id="other-target")
    blocked = other_target.run(world.defn, execution_lease=session.lease)
    assert blocked.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert not session.lease.consumed
    runner = LifecycleRunner(store, session.adapter, target_id=TARGET_ID)
    substituted = _defn(
        assertions=[{"kind": "observation_path_equals", "value": "RAM:"}]
    )
    blocked = runner.run(substituted, execution_lease=session.lease)
    assert blocked.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert any("digest mismatch" in m for m in blocked.messages)
    assert not session.lease.consumed
    assert world.provider_starts() == 0


def test_runner_refuses_non_lease_object(prepared) -> None:
    world, session = prepared
    store = DispositionStore(world.registration.root)
    runner = LifecycleRunner(store, session.adapter, target_id=TARGET_ID)
    blocked = runner.run(world.defn, execution_lease=object())
    assert blocked.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert world.provider_starts() == 0


def test_gate_refuses_nonfictional_caps_without_verified_lease(prepared) -> None:
    world, session = prepared
    caps = CapabilitySet(
        capabilities=frozenset({"obs.directory_listing", "sim.baseline"}),
        environment="workbench",
        fictional=False,
    )
    with pytest.raises(AdmissionError, match="formal-observation ownership"):
        admit_capabilities(world.defn, caps)
    with pytest.raises(AdmissionError, match="formal-observation ownership"):
        admit_capabilities(world.defn, caps, adapter=session.adapter)
    # The gate itself verifies the lease against the adapter's sealed ownership.
    admit_capabilities(
        world.defn, caps, adapter=session.adapter, execution_lease=session.lease
    )
    claim_path = Path(session.lease.claim_path)
    claim = json.loads(claim_path.read_text(encoding="utf-8"))
    claim["run_id"] = "forged-run"
    claim_path.write_text(json.dumps(claim), encoding="utf-8")
    with pytest.raises(AdmissionError, match="formal-observation ownership"):
        admit_capabilities(
            world.defn, caps, adapter=session.adapter, execution_lease=session.lease
        )


def test_offline_exchange_cannot_own_formal_lease(prepared) -> None:
    world, session = prepared
    adapter = PhysicalFormalObservationAdapter(
        exchange=SimulatedMcpExchange(SimulatedScenario(require_machine_selector="PhysFormal")),
        binding=TargetBinding(
            framework_target_id=TARGET_ID,
            machine_selector=world.binding.machine_selector,
            expected_roster_id=world.binding.amigent_roster_id,
        ),
        authorisation=world.authorisation,
        retained_baseline=world.retained,
        admission_ownership=session.lease.ownership,
    )
    with pytest.raises(PermissionError, match="offline"):
        adapter.verify_execution_lease(session.lease, world.defn)
    assert adapter.physical_contact_allowed() is False
    # Genuine authorisation without verified ownership: no fictional fallback.
    with pytest.raises(AdmissionError, match="fictional capability fallback refused"):
        adapter.probe_capabilities()


def _retained_markers(*, observed: bool) -> dict:
    return {
        "retained_observed_baseline": observed,
        "historical_evidence": True,
        "current_run_observation": False,
        "retained_baseline_provenance_tier": (
            "observed" if observed else "simulated_verification"
        ),
        "retained_baseline_provenance_source": (
            "restricted_physical_observation"
            if observed
            else "restricted_physical_path_verification"
        ),
        "retained_baseline_run_id": "run-1",
        "retained_baseline_observed_at_utc": "2026-12-04T06:00:00Z",
    }


def _baseline_payload(**kw):
    from atestframework.adapt.observation import build_public_baseline_payload

    base = dict(free_bytes=0, paths=[], owned_paths=[], environment="workbench")
    base.update(kw)
    return build_public_baseline_payload(**base)


def test_public_baseline_observed_requires_verified_ownership() -> None:
    with pytest.raises(ObservationError):
        _baseline_payload(fictional=False, retained=_retained_markers(observed=True))
    with pytest.raises(ObservationError):
        _baseline_payload(
            fictional=True,
            retained=_retained_markers(observed=True),
            allow_observed_retained=True,
        )
    payload = _baseline_payload(
        fictional=False,
        retained=_retained_markers(observed=True),
        allow_observed_retained=True,
    )
    assert payload["retained_observed_baseline"] is True
    assert payload["current_run_observation"] is False


def test_public_baseline_retained_markers_cannot_claim_current_run() -> None:
    markers = _retained_markers(observed=False)
    markers["current_run_observation"] = True
    with pytest.raises(ObservationError):
        _baseline_payload(fictional=True, retained=markers)
    with pytest.raises(ObservationError):
        _baseline_payload(
            fictional=True, retained=_retained_markers(observed=False), free_bytes=1
        )


def test_bridge_startup_failure_terminates_once_and_holds() -> None:
    from atestframework.adapt.amigent.lifecycle_bridge import (
        AdmittedLifecycleObservationOps,
    )
    from atestframework.adapt.errors import ClassifiedLifecycleError

    terminations: list[int] = []

    class _FailingStart(SimulatedMcpExchange):
        def initialize(self):
            raise RuntimeError(f"spawn failed {OBSERVATION_PROVIDER_ERROR_CANARY}")

    ops = AdmittedLifecycleObservationOps(
        exchange=_FailingStart(SimulatedScenario(require_machine_selector="Box")),
        binding=TargetBinding(
            framework_target_id="sim-target",
            machine_selector="Box",
            expected_roster_id="id-box",
        ),
        on_startup_failure=lambda: terminations.append(1) or {"verified_exited": True},
    )
    with pytest.raises(ClassifiedLifecycleError) as exc:
        ops.capture_baseline()
    assert OBSERVATION_PROVIDER_ERROR_CANARY not in str(exc.value)
    assert terminations == [1]
    assert ops.startup_termination is not None
    with pytest.raises(Exception):
        ops.capture_baseline()
    assert terminations == [1]
    assert ops.tool_calls == []


def test_discovery_contract_refused_by_formal_adapter(tmp_path: Path) -> None:
    world = build_offline_world(tmp_path, operation_class="readonly_discovery")
    with pytest.raises(LifecycleBridgeError, match="discovery-only"):
        PhysicalFormalObservationAdapter(
            exchange=SimulatedMcpExchange(SimulatedScenario()),
            binding=TargetBinding(
                framework_target_id=TARGET_ID,
                machine_selector=world.binding.machine_selector,
                expected_roster_id=world.binding.amigent_roster_id,
            ),
            authorisation=world.authorisation,
            retained_baseline=world.retained,
        )
