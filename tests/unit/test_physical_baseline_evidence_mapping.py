"""Physical Observed baseline mapping + offline replay regressions (fictional)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from atestframework.adapt.amigent.baseline_map import (
    ADMITTED_PHYSICAL_OBSERVATION_SOURCES,
    BaselineMappingError,
    map_amiga_baseline,
    resolve_baseline_provenance_tier,
)
from atestframework.adapt.amigent.binding import TargetBinding
from atestframework.adapt.amigent.failures import (
    FrameworkFailureKind,
    host_baseline_processing_failure,
    identity_uncertainty,
)
from atestframework.adapt.mcp.simulated import default_baseline_payload
from atestframework.capability.classification import CapabilityTier


FICTIONAL_PHYSICAL_SOURCE = "restricted_physical_observation"
FICTIONAL_OBSERVED_AT = "2026-12-04T05:27:19.548215+00:00"


def _fictional_physical_payload(
    *,
    roster_id: str = "amiga-fictional-phys-1",
    name: str = "FakePhys",
) -> dict:
    payload = default_baseline_payload()
    payload["target"] = {
        "id": roster_id,
        "name": name,
        "address": "192.0.2.10",
        "runtime": {"uptime_seconds": 120},
        "note": (
            "Roster id/name/address are host-side; they are not OS or daemon identity."
        ),
    }
    return payload


def test_admitted_physical_source_constant() -> None:
    assert FICTIONAL_PHYSICAL_SOURCE in ADMITTED_PHYSICAL_OBSERVATION_SOURCES


def test_legitimate_physical_observed_mapping() -> None:
    baseline = map_amiga_baseline(
        _fictional_physical_payload(),
        provenance_tier=CapabilityTier.OBSERVED,
        provenance_source=FICTIONAL_PHYSICAL_SOURCE,
    )
    assert baseline.provenance_tier == CapabilityTier.OBSERVED.value
    assert baseline.provenance_source == FICTIONAL_PHYSICAL_SOURCE
    assert baseline.target.target_id == "amiga-fictional-phys-1"
    assert baseline.os.fields.get("os") is not None
    # Host roster metadata remains distinct from OS/daemon identity.
    assert "host-side" in (baseline.target.note or "")


def test_simulated_evidence_cannot_be_promoted_to_observed() -> None:
    for source in (
        "offline_simulated_mcp",
        "isolated_amigent_fakeamiga",
        "restricted_physical_path_verification",
        "restricted_mcp_exchange",
    ):
        with pytest.raises(BaselineMappingError, match="not an admitted physical"):
            map_amiga_baseline(
                default_baseline_payload(),
                provenance_tier=CapabilityTier.OBSERVED,
                provenance_source=source,
            )
        assert (
            resolve_baseline_provenance_tier(
                provenance_tier=CapabilityTier.SIMULATED_VERIFICATION,
                provenance_source=source,
            )
            is CapabilityTier.SIMULATED_VERIFICATION
        )


def test_exposed_tier_refused_for_baseline() -> None:
    with pytest.raises(BaselineMappingError, match="exposed"):
        resolve_baseline_provenance_tier(
            provenance_tier=CapabilityTier.EXPOSED,
            provenance_source=FICTIONAL_PHYSICAL_SOURCE,
        )


def test_host_processing_failure_distinct_from_identity() -> None:
    host = host_baseline_processing_failure("provenance restriction")
    ident = identity_uncertainty("roster mismatch")
    assert host.kind is FrameworkFailureKind.HOST_PROCESSING_FAILED
    assert host.is_uncertain_target_state is False
    assert ident.kind is FrameworkFailureKind.IDENTITY_UNCERTAIN
    assert ident.is_uncertain_target_state is True


def test_genuine_roster_mismatch_detected_after_mapping() -> None:
    baseline = map_amiga_baseline(
        _fictional_physical_payload(roster_id="amiga-other"),
        provenance_tier=CapabilityTier.OBSERVED,
        provenance_source=FICTIONAL_PHYSICAL_SOURCE,
    )
    binding = TargetBinding(
        framework_target_id="fictional-phys-1",
        machine_selector="FakePhys",
        expected_roster_id="amiga-fictional-phys-1",
    )
    assert baseline.target.target_id != binding.expected_roster_id


def test_offline_replay_preserves_observation_time_and_does_not_mutate_original(
    tmp_path: Path,
) -> None:
    """Offline correction derives Observed evidence linked to original run."""
    run_id = "fictional-run-offline-1"
    original_dir = tmp_path / "original"
    original_dir.mkdir()
    raw_path = original_dir / "evidence-0002.json"
    payload = _fictional_physical_payload()
    original = {
        "kind": "raw_baseline_response",
        "raw": {
            "value": {
                "content": [{"type": "text", "text": json.dumps(payload)}],
                "isError": False,
            },
            "truncated": False,
            "original_size": 1,
            "retained_size": 1,
            "note": "",
        },
        "sources_used": ["content[0].text"],
        "durable": True,
        "run_id": run_id,
    }
    raw_path.write_text(json.dumps(original), encoding="utf-8")
    original_bytes = raw_path.read_bytes()

    result_path = original_dir / "result.json"
    result_path.write_text(
        json.dumps(
            {
                "run_id": run_id,
                "infrastructure": "SETUP_FAILED",
                "tainted": True,
                "taint_reason": "identity_uncertain",
                "messages": ["historical host mapping defect"],
            }
        ),
        encoding="utf-8",
    )
    historical_result = result_path.read_text(encoding="utf-8")

    # Offline replay (fictional) — same logic as local operational correction.
    text = original["raw"]["value"]["content"][0]["text"]
    baseline = map_amiga_baseline(
        json.loads(text),
        provenance_tier=CapabilityTier.OBSERVED,
        provenance_source=FICTIONAL_PHYSICAL_SOURCE,
    )
    correction_dir = tmp_path / "corrections" / "rev1"
    correction_dir.mkdir(parents=True)
    derived = {
        "kind": "offline_mapped_baseline_correction",
        "epistemic_label": "offline_host_reprocessing",
        "not_a_new_physical_observation": True,
        "linked_original_run_id": run_id,
        "original_raw_evidence_path": str(raw_path),
        "original_observation_at_utc": FICTIONAL_OBSERVED_AT,
        "correction_revision": "rev1",
        "provenance_tier": baseline.provenance_tier,
        "provenance_source": baseline.provenance_source,
        "baseline": baseline.to_dict(),
        "roster_expected": "amiga-fictional-phys-1",
        "roster_returned": baseline.target.target_id,
        "roster_match": baseline.target.target_id == "amiga-fictional-phys-1",
    }
    (correction_dir / "mapped_baseline.json").write_text(
        json.dumps(derived, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    assert raw_path.read_bytes() == original_bytes
    assert result_path.read_text(encoding="utf-8") == historical_result
    assert derived["not_a_new_physical_observation"] is True
    assert derived["original_observation_at_utc"] == FICTIONAL_OBSERVED_AT
    assert derived["provenance_tier"] == "observed"
    assert derived["roster_match"] is True
