"""Focused tests for Physical Stage 2 preparation helpers (no physical contact)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding

ROOT = Path(__file__).resolve().parents[2]
TLS_TOOL = ROOT / "tools" / "physical_stage2_prep" / "host_tls_assessment.py"


def test_physical_binding_separates_identity_layers() -> None:
    binding = PhysicalTargetBinding(
        framework_target_id="apollo-v4-sa-1",
        amigent_roster_id="amiga-fictional-roster",
        machine_selector="PhysicalBox",
        network_endpoint="192.0.2.10:6801",
        tls_peer_identity="tls-pin:fictional-fingerprint",
        operator_hardware_identity="operator-label:V4-SA-desk",
        status="draft",
        notes=("preparation only",),
    )
    data = binding.to_dict()
    assert data["physical_admission_enabled"] is False
    assert data["identity_separations"]["roster_is_not_hardware"] is True
    binding.assert_not_roster_only_hardware_claim()


def test_physical_binding_rejects_roster_as_hardware() -> None:
    binding = PhysicalTargetBinding(
        framework_target_id="apollo-v4-sa-1",
        amigent_roster_id="same-id",
        machine_selector="PhysicalBox",
        network_endpoint="192.0.2.10:6801",
        tls_peer_identity="tls-pin:x",
        operator_hardware_identity="same-id",
    )
    with pytest.raises(ValueError, match="hardware"):
        binding.assert_not_roster_only_hardware_claim()


def test_host_tls_assessment_records_gap_without_amigent() -> None:
    """Gap semantics: authenticated TLS simulation may fail without failing actionable cases."""
    spec = importlib.util.spec_from_file_location("host_tls_assessment_under_test", TLS_TOOL)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    summary = mod._summary(
        [
            {"case": "require_tls_missing_pin", "ok": True, "detail": "ok", "gap": False},
            {
                "case": "authenticated_tls_simulated_amigentd",
                "ok": False,
                "detail": "gap",
                "gap": True,
            },
        ]
    )
    assert summary["actionable_ok"] is True
    assert summary["physical_contact"] is False
    assert summary["gaps"] and summary["gaps"][0]["case"].startswith("authenticated_tls")


def test_readiness_document_exists_and_disclaims_authorisation() -> None:
    path = ROOT / "docs" / "discovery" / "physical-stage2-readiness.md"
    text = path.read_text(encoding="utf-8")
    assert "Does not authorise" in text or "does not authorise" in text.lower()
    assert "amiga_baseline" in text
    assert "AF_VSOCK" in text
    assert "f3990b6" in text
