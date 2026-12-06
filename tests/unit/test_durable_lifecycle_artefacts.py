"""Durable artefact retention and semantic validation (host-only)."""

from __future__ import annotations

from pathlib import Path

from atestframework.lifecycle.application_lifecycle import (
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
    validate_application_lifecycle_evidence,
)
from atestframework.lifecycle.application_lifecycle import LifecycleEvidenceBinding
from atestframework.lifecycle.durable_artefacts import (
    DurableRetainedArtefactStore,
    semantic_issues_for_artefact,
)


def _evidence_with(store: DurableRetainedArtefactStore) -> ApplicationLifecycleEvidence:
    bind = {
        "run_id": "run-1",
        "objective_id": "obj-1",
        "target_id": "tgt-1",
        "session_id": "sess-1",
        "verification_stage": "execute",
    }
    arts = []
    for domain, semantic, raw in (
        (
            "target_health",
            {"healthy": True, "software_failure_detected": False},
            {
                "observation_quality": "verified_healthy",
                "screen_text_excerpt": "Workbench screen",
                "software_failure_tokens_present": False,
            },
        ),
        (
            "process_termination",
            {
                "classification": "ORDERLY",
                "orderly_shutdown_acknowledged": True,
                "listen_port_open": False,
            },
            {
                "rc": 0,
                "oracle_ok": True,
                "outcome": "PASS",
                "tasks_observation_ok": True,
                "echo_task_present": False,
                "fresh_final_observation": True,
            },
        ),
        (
            "filesystem",
            {"owned_paths": ["RAM:atest/x/"], "still_present": ["RAM:atest/x/"]},
            {"presence_status": "present", "listing": ["owned-marker"], "entry_count": 1},
        ),
        (
            "resources",
            {"baseline_free_bytes": 1000, "final_free_bytes": 1000},
            {
                "baseline_free_bytes": 1000,
                "final_free_bytes": 1000,
                "source": "sysinfo",
            },
        ),
    ):
        rec = store.retain(
            domain=domain,
            payload={"binding": bind, "raw": raw, "semantic": semantic},
        )
        arts.append(
            ObservationArtefact(
                domain=domain,
                artefact_id=rec.artefact_id,
                content_digest=rec.content_digest,
                captured_seq=rec.captured_seq,
            )
        )
    return ApplicationLifecycleEvidence(
        startup=ok_phase("t"),
        readiness=ok_phase("t"),
        execution=ok_phase("t"),
        shutdown=ok_phase("t"),
        reclamation=ok_phase("t"),
        target_health=TargetHealthObservation(
            observed=True,
            healthy=True,
            software_failure_detected=False,
            observer="t",
        ),
        termination=ProcessTerminationObservation(
            observed=True,
            classification=TerminationClass.ORDERLY,
            listen_port_open=False,
            orderly_shutdown_acknowledged=True,
            observer="t",
        ),
        filesystem=FilesystemCleanupObservation(
            observed=True,
            owned_paths=("RAM:atest/x/",),
            still_present=("RAM:atest/x/",),
            observer="t",
        ),
        resources=ResourceReclaimObservation(
            observed=True,
            baseline_free_bytes=1000,
            final_free_bytes=1000,
            observer="t",
        ),
        provenance=EvidenceProvenance.OBSERVED,
        verification_stage=VerificationStage.EXECUTE,
        run_id="run-1",
        objective_id="obj-1",
        target_id="tgt-1",
        session_id="sess-1",
        session_owned_paths=("RAM:atest/x/",),
        observation_artefacts=tuple(arts),
        adapter_declared_success=True,
    )


def test_durable_store_survives_reload(tmp_path: Path):
    root = tmp_path / "arts"
    store = DurableRetainedArtefactStore(root=root)
    setattr(store, "require_semantic_payloads", True)
    evidence = _evidence_with(store)
    assert store.root is not None
    assert (store.root / "index.json").is_file()

    reloaded = DurableRetainedArtefactStore.load(root)
    for art in evidence.observation_artefacts:
        assert (
            reloaded.verify(
                artefact_id=art.artefact_id,
                expected_digest=art.content_digest,
                domain=art.domain,
            )
            == []
        )


def test_semantic_mismatch_refuses(tmp_path: Path):
    store = DurableRetainedArtefactStore(root=tmp_path / "arts")
    setattr(store, "require_semantic_payloads", True)
    evidence = _evidence_with(store)
    # Claim unhealthy while retained artefact semantics say healthy.
    from dataclasses import replace

    evidence = replace(
        evidence,
        target_health=replace(
            evidence.target_health,
            healthy=False,
            software_failure_detected=True,
        ),
    )
    binding = LifecycleEvidenceBinding(
        run_id="run-1",
        objective_id="obj-1",
        target_id="tgt-1",
        session_id="sess-1",
        allow_simulated=False,
        require_retained_artefact_verification=True,
        max_artefact_staleness_seq=32,
    )
    issues = validate_application_lifecycle_evidence(
        evidence,
        binding=binding,
        verification_stage=VerificationStage.EXECUTE,
        authoritative_owned_paths=("RAM:atest/x/",),
        framework_baseline_free_bytes=1000,
        max_tolerance_bytes=0,
        require_filesystem_clean=False,
        require_resource_reclaim=False,
        artefact_store=store,
    )
    assert any("healthy" in i for i in issues)


def test_semantic_helper_detects_run_binding_mismatch():
    payload = {
        "binding": {"run_id": "other", "target_id": "tgt-1", "verification_stage": "execute"},
        "raw": {
            "observation_quality": "verified_healthy",
            "screen_text_excerpt": "Workbench",
            "software_failure_tokens_present": False,
        },
        "semantic": {"healthy": True, "software_failure_detected": False},
    }
    evidence = _evidence_with(DurableRetainedArtefactStore())
    issues = semantic_issues_for_artefact(
        domain="target_health",
        payload=payload,
        evidence=evidence,
        binding_run_id="run-1",
        binding_target_id="tgt-1",
        verification_stage="execute",
    )
    assert any("run_id" in i for i in issues)
