"""Focused negatives for disposable lifecycle evidence-quality hardening."""

from __future__ import annotations

from pathlib import Path

import pytest

from atestframework.adapt.amigent.disposable_endpoint import (
    DISPOSABLE_MACHINE_ID,
    require_disposable_endpoint,
)
from atestframework.adapt.errors import AdapterError
from atestframework.lifecycle.application_lifecycle import (
    ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
    ApplicationLifecycleEvidence,
    EvidenceProvenance,
    FilesystemCleanupObservation,
    ObservationArtefact,
    ProcessTerminationObservation,
    ResourceReclaimObservation,
    TargetHealthObservation,
    TerminationClass,
    VerificationStage,
    ok_phase,
)
from atestframework.lifecycle.durable_artefacts import semantic_issues_for_artefact


def _bind(stage: str = "post_cleanup") -> dict:
    return {
        "run_id": "run-neg",
        "objective_id": "obj-neg",
        "target_id": DISPOSABLE_MACHINE_ID,
        "session_id": "sess-neg",
        "verification_stage": stage,
    }


def _evidence(
    *,
    healthy: bool = True,
    classification: TerminationClass = TerminationClass.ORDERLY,
    orderly: bool = True,
    still_present: tuple[str, ...] = (),
    owned: tuple[str, ...] = ("RAM:atest/lifecycle-disposable/",),
) -> ApplicationLifecycleEvidence:
    return ApplicationLifecycleEvidence(
        startup=ok_phase("neg"),
        readiness=ok_phase("neg"),
        execution=ok_phase("neg"),
        shutdown=ok_phase("neg") if orderly else ok_phase("neg"),
        reclamation=ok_phase("neg"),
        target_health=TargetHealthObservation(
            observed=True,
            healthy=healthy,
            software_failure_detected=not healthy,
            observer="neg",
        ),
        termination=ProcessTerminationObservation(
            observed=True,
            classification=classification,
            listen_port_open=False,
            orderly_shutdown_acknowledged=orderly,
            observer="neg",
        ),
        filesystem=FilesystemCleanupObservation(
            observed=True,
            owned_paths=owned,
            still_present=still_present,
            observer="neg",
        ),
        resources=ResourceReclaimObservation(
            observed=True,
            baseline_free_bytes=1000,
            final_free_bytes=1000,
            observer="neg",
        ),
        provenance=EvidenceProvenance.OBSERVED,
        verification_stage=VerificationStage.POST_CLEANUP,
        run_id="run-neg",
        objective_id="obj-neg",
        target_id=DISPOSABLE_MACHINE_ID,
        session_id="sess-neg",
        session_owned_paths=owned,
        observation_artefacts=(),
        adapter_declared_success=True,
    )


def test_tasks_observation_failure_refuses_orderly():
    payload = {
        "binding": _bind(),
        "raw": {
            "rc": 0,
            "oracle_ok": True,
            "outcome": "PASS",
            "tasks_observation_ok": False,
            "echo_task_present": False,
            "tasks_error": "channel timeout",
            "fresh_final_observation": True,
        },
        "semantic": {
            "classification": "ORDERLY",
            "orderly_shutdown_acknowledged": True,
            "listen_port_open": False,
        },
    }
    issues = semantic_issues_for_artefact(
        domain="process_termination",
        payload=payload,
        evidence=_evidence(),
        binding_run_id="run-neg",
        binding_target_id=DISPOSABLE_MACHINE_ID,
        verification_stage="post_cleanup",
    )
    assert any("tasks observation not ok" in i for i in issues)


def test_stale_termination_observation_refuses_orderly():
    payload = {
        "binding": _bind(),
        "raw": {
            "rc": 0,
            "oracle_ok": True,
            "outcome": "PASS",
            "tasks_observation_ok": True,
            "echo_task_present": False,
            "fresh_final_observation": False,
        },
        "semantic": {
            "classification": "ORDERLY",
            "orderly_shutdown_acknowledged": True,
            "listen_port_open": False,
        },
    }
    issues = semantic_issues_for_artefact(
        domain="process_termination",
        payload=payload,
        evidence=_evidence(),
        binding_run_id="run-neg",
        binding_target_id=DISPOSABLE_MACHINE_ID,
        verification_stage="post_cleanup",
    )
    assert any("fresh final" in i.lower() for i in issues)


def test_empty_health_observation_not_verified_healthy():
    payload = {
        "binding": _bind(),
        "raw": {
            "observation_quality": "empty",
            "screen_text_excerpt": "",
            "software_failure_tokens_present": False,
        },
        "semantic": {"healthy": True, "software_failure_detected": False},
    }
    issues = semantic_issues_for_artefact(
        domain="target_health",
        payload=payload,
        evidence=_evidence(healthy=True),
        binding_run_id="run-neg",
        binding_target_id=DISPOSABLE_MACHINE_ID,
        verification_stage="post_cleanup",
    )
    assert any("observation_quality" in i for i in issues)


def test_failed_health_observation_not_verified_healthy():
    payload = {
        "binding": _bind(),
        "raw": {
            "observation_quality": "failed",
            "error": "screen socket closed",
            "screen_text_excerpt": "",
            "software_failure_tokens_present": False,
        },
        "semantic": {"healthy": True, "software_failure_detected": False},
    }
    issues = semantic_issues_for_artefact(
        domain="target_health",
        payload=payload,
        evidence=_evidence(healthy=True),
        binding_run_id="run-neg",
        binding_target_id=DISPOSABLE_MACHINE_ID,
        verification_stage="post_cleanup",
    )
    assert any("failed" in i for i in issues)


def test_empty_listing_not_confirmed_absent():
    payload = {
        "binding": _bind(),
        "raw": {
            "presence_status": "empty_listing_ambiguous",
            "listing": [],
            "entry_count": 0,
        },
        "semantic": {
            "owned_paths": ["RAM:atest/lifecycle-disposable/"],
            "still_present": [],
        },
    }
    issues = semantic_issues_for_artefact(
        domain="filesystem",
        payload=payload,
        evidence=_evidence(still_present=()),
        binding_run_id="run-neg",
        binding_target_id=DISPOSABLE_MACHINE_ID,
        verification_stage="post_cleanup",
    )
    assert any("confirmed_absent" in i for i in issues)


def test_list_failed_not_confirmed_absent():
    payload = {
        "binding": _bind(),
        "raw": {
            "presence_status": "list_failed",
            "listing": None,
            "error": "communications error",
        },
        "semantic": {
            "owned_paths": ["RAM:atest/lifecycle-disposable/"],
            "still_present": [],
        },
    }
    issues = semantic_issues_for_artefact(
        domain="filesystem",
        payload=payload,
        evidence=_evidence(still_present=()),
        binding_run_id="run-neg",
        binding_target_id=DISPOSABLE_MACHINE_ID,
        verification_stage="post_cleanup",
    )
    assert any("confirmed_absent" in i for i in issues)


def test_semantic_healthy_not_entailed_by_mismatched_raw_excerpt():
    """Matching semantic declarations alone are insufficient without raw entailment."""
    payload = {
        "binding": _bind(),
        "raw": {
            "observation_quality": "verified_healthy",
            "screen_text_excerpt": "",
            "software_failure_tokens_present": False,
        },
        "semantic": {"healthy": True, "software_failure_detected": False},
    }
    issues = semantic_issues_for_artefact(
        domain="target_health",
        payload=payload,
        evidence=_evidence(healthy=True),
        binding_run_id="run-neg",
        binding_target_id=DISPOSABLE_MACHINE_ID,
        verification_stage="post_cleanup",
    )
    assert any("screen_text_excerpt" in i for i in issues)


def test_reclaim_clamp_not_globally_relaxed():
    assert ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES == 64


def test_non_loopback_endpoint_refused():
    with pytest.raises(AdapterError, match="loopback"):
        require_disposable_endpoint(
            host="192.168.1.10",
            port=16801,
            machine_id=DISPOSABLE_MACHINE_ID,
        )


def test_wrong_port_refused():
    with pytest.raises(AdapterError, match="port"):
        require_disposable_endpoint(
            host="127.0.0.1",
            port=16802,
            machine_id=DISPOSABLE_MACHINE_ID,
        )


def test_wrong_machine_id_refused():
    with pytest.raises(AdapterError, match="machine_id"):
        require_disposable_endpoint(
            host="127.0.0.1",
            port=16801,
            machine_id="physical-apolloos",
        )


def test_disposition_history_preserved_across_harness_roots(tmp_path: Path):
    """Harness must never delete disposition to enable another run."""
    from atestframework.disposition.store import (
        DispositionStore,
        TargetDisposition,
        TargetRecord,
    )

    root = tmp_path / "disposition"
    store = DispositionStore(root)
    store.save_target(
        TargetRecord(
            target_id=DISPOSABLE_MACHINE_ID,
            disposition=TargetDisposition.TAINTED,
            reason="prior run retained",
        )
    )
    # Second store instance on same root must still see history.
    reloaded = DispositionStore(root)
    rec = reloaded.load_target(DISPOSABLE_MACHINE_ID)
    assert rec.disposition == TargetDisposition.TAINTED
    assert (root / "targets" / f"{DISPOSABLE_MACHINE_ID}.json").is_file()


def test_confirmed_absent_entails_clean_filesystem():
    payload = {
        "binding": _bind(),
        "raw": {
            "presence_status": "confirmed_absent",
            "listing": None,
            "error": "object not found",
        },
        "semantic": {
            "owned_paths": ["RAM:atest/lifecycle-disposable/"],
            "still_present": [],
        },
    }
    issues = semantic_issues_for_artefact(
        domain="filesystem",
        payload=payload,
        evidence=_evidence(still_present=()),
        binding_run_id="run-neg",
        binding_target_id=DISPOSABLE_MACHINE_ID,
        verification_stage="post_cleanup",
    )
    assert issues == []
