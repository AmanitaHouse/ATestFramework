"""Reference offline evidence chain for DAEMON_LIFECYCLE_ACCEPTANCE_CONTRACT.

Actual observation → retained artefact → verified content digest →
framework validation → durable acceptance.

Negative substitutions (nonexistent artefact, incorrect digest, stale
observation, unowned path) must refuse success.

Non-fictional lifecycle execution remains disabled.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from atestframework.disposition.store import DispositionStore, TargetDisposition
from atestframework.lifecycle.application_lifecycle import (
    seal_lifecycle_objective_authorisation,
)
from atestframework.lifecycle.reference_fixture import (
    REFERENCE_SESSION_PATH,
    ReferenceLifecycleFixture,
)
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.results.types import (
    CleanupDisposition,
    FunctionalVerdict,
    InfrastructureOutcome,
)
from conftest import make_test


def _ref_def(**overrides):
    base = dict(
        id="lifecycle.reference.chain",
        description="offline reference lifecycle evidence chain",
        required_capabilities=[
            "lifecycle.application",
            "sim.echo",
            "sim.baseline",
            "sim.cleanup",
            "sim.filesystem",
        ],
        safety={"write_scope": "ram_volatile"},
        resources={"min_free_bytes": 100, "max_scratch_bytes": 65536},
        prepare=[{"op": "mkdir", "path": REFERENCE_SESSION_PATH}],
        execute=[{"op": "observe_application_lifecycle"}],
        assertions=[{"kind": "output_equals", "value": "LIFECYCLE_PROTOCOL_OK"}],
        evidence=[
            {"kind": "stdout"},
            {"kind": "application_lifecycle"},
            {"kind": "baseline"},
        ],
        cleanup=[{"op": "rmdir", "path": REFERENCE_SESSION_PATH}],
        cleanup_verify=[
            {"kind": "path_absent", "path": REFERENCE_SESSION_PATH},
            {"kind": "memory_restored"},
        ],
    )
    base.update(overrides)
    return make_test(**base)


def _auth_for(defn):
    return seal_lifecycle_objective_authorisation(
        objective_id="objective.lifecycle.reference",
        target_id="sim-target",
        session_id="session.lifecycle.reference",
        test_id=defn.id,
        permitted_prepare=[
            {"op": op.op, "args": dict(op.args)} for op in defn.prepare
        ],
        permitted_execute=[
            {"op": op.op, "args": dict(op.args)} for op in defn.execute
        ],
        permitted_cleanup=[
            {"op": op.op, "args": dict(op.args)} for op in defn.cleanup
        ],
        fictional=True,
    )


def _haystack(result) -> str:
    return " ".join(
        [result.taint_reason or "", *(s.detail or "" for s in result.stages), *result.messages]
    ).lower()


def test_reference_evidence_chain_durable_pass(store):
    adapter = ReferenceLifecycleFixture()
    defn = _ref_def()
    runner = LifecycleRunner(store, adapter)
    result = runner.run(defn, lifecycle_authorisation=_auth_for(defn))
    assert result.functional == FunctionalVerdict.PASS
    assert result.infrastructure == InfrastructureOutcome.COMPLETED
    assert result.cleanup == CleanupDisposition.CLEAN
    assert not result.tainted
    assert store.load_target("sim-target").disposition == TargetDisposition.CLEAN
    # Retained artefacts exist with digests that re-verify.
    assert adapter.artefact_store.current_seq >= 4
    for record in adapter.artefact_store._records.values():
        assert adapter.artefact_store.verify(
            artefact_id=record.artefact_id,
            expected_digest=record.content_digest,
            domain=record.domain,
        ) == []


@pytest.mark.parametrize(
    "fault,expect",
    [
        ("nonexistent", "nonexistent"),
        ("wrong_digest", "digest mismatch"),
        ("stale", "stale observation"),
        ("unowned", "unowned"),
    ],
)
def test_reference_negative_substitutions_refuse_success(store, fault, expect):
    kwargs: dict = {}
    if fault == "nonexistent":
        kwargs["inject_nonexistent_artefact"] = True
    elif fault == "wrong_digest":
        kwargs["inject_wrong_digest"] = True
    elif fault == "stale":
        kwargs["inject_stale_observation"] = True
        kwargs["lifecycle_max_artefact_staleness_seq"] = 0
    elif fault == "unowned":
        kwargs["inject_unowned_cleanup_path"] = "RAM:atest/not-owned/"

    adapter = ReferenceLifecycleFixture(**kwargs)
    defn = _ref_def()
    auth = _auth_for(defn)
    # Unowned path is injected only at cleanup time (not authorised / not acquired).
    runner = LifecycleRunner(store, adapter)
    result = runner.run(defn, lifecycle_authorisation=auth)
    success = (
        result.functional == FunctionalVerdict.PASS
        and not result.tainted
        and result.cleanup == CleanupDisposition.CLEAN
    )
    assert not success
    if fault == "unowned":
        assert result.cleanup == CleanupDisposition.CLEANUP_FAILED or result.tainted
    else:
        assert result.functional == FunctionalVerdict.FAIL
    assert expect in _haystack(result)


def test_non_fictional_lifecycle_blocked_without_disposable_marker(tmp_path):
    from atestframework.adapt.protocol import CapabilitySet
    from atestframework.adapt.simulated import SimulatedAdapter
    from dataclasses import dataclass

    @dataclass
    class NF(SimulatedAdapter):
        def probe_capabilities(self):
            base = super().probe_capabilities()
            return CapabilitySet(
                capabilities=base.capabilities,
                environment=base.environment,
                fictional=False,
            )

        def physical_contact_allowed(self) -> bool:
            return True

        def read_resources(self):
            snap = super().read_resources()
            snap.verified = True
            return snap

    store = DispositionStore(tmp_path / "nf")
    adapter = NF()
    auth = seal_lifecycle_objective_authorisation(
        objective_id="o",
        target_id="sim-target",
        session_id="s",
        test_id="lifecycle.reference.chain",
        permitted_execute=[{"op": "observe_application_lifecycle", "args": {}}],
        fictional=False,
    )
    runner = LifecycleRunner(store, adapter)
    result = runner.run(_ref_def(), lifecycle_authorisation=auth)
    assert result.functional == FunctionalVerdict.NOT_EXECUTED
    assert result.infrastructure == InfrastructureOutcome.PREREQUISITE_BLOCKED
    assert "disposable" in _haystack(result)
