"""Focused tests for Physical Stage 2 preparation helpers (no physical contact)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
from atestframework.adapt.amigent.physical_session import (
    PhysicalSessionLayout,
    inspect_before_session,
    open_authoritative_store,
    refuse_fresh_dir_bypass,
    session_evidence_paths,
)
from atestframework.disposition.store import TargetDisposition

ROOT = Path(__file__).resolve().parents[2]
TLS_TOOL = ROOT / "tools" / "physical_stage2_prep" / "host_tls_assessment.py"
TLS_FIXTURE = (
    ROOT / "docs" / "discovery" / "fixtures" / "physical-stage2-prep" / "host_tls_assessment.json"
)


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


def test_authoritative_disposition_refuses_fresh_dir_bypass(tmp_path: Path) -> None:
    auth = tmp_path / "authoritative"
    layout = PhysicalSessionLayout(
        authoritative_root=auth,
        framework_target_id="apollo-v4-sa-1",
        session_id="sess-1",
    )
    store = open_authoritative_store(layout)
    store.mark_tainted("apollo-v4-sa-1", "prior-taint")
    ok, reason, snap = inspect_before_session(store, "apollo-v4-sa-1")
    assert ok is False
    assert snap["disposition"] == TargetDisposition.TAINTED.value
    assert "TAINTED" in reason

    paths = session_evidence_paths(layout)
    assert Path(paths["evidence_dir"]).is_dir()
    assert layout.to_dict()["policy"]["fresh_session_dir_does_not_bypass_disposition"] is True
    assert layout.to_dict()["policy"]["manual_lock_clear_is_not_recovery"] is True

    with pytest.raises(PermissionError, match="bypass|recovery"):
        refuse_fresh_dir_bypass(
            authoritative_store=store,
            framework_target_id="apollo-v4-sa-1",
            proposed_fresh_root=tmp_path / "fresh-bypass",
        )


def test_clean_disposition_allows_session_inspect(tmp_path: Path) -> None:
    layout = PhysicalSessionLayout(
        authoritative_root=tmp_path / "auth",
        framework_target_id="apollo-v4-sa-2",
        session_id="sess-clean",
    )
    store = open_authoritative_store(layout)
    ok, reason, snap = inspect_before_session(store, "apollo-v4-sa-2")
    assert ok is True
    assert reason == ""
    assert snap["disposition"] == TargetDisposition.CLEAN.value
    refuse_fresh_dir_bypass(
        authoritative_store=store,
        framework_target_id="apollo-v4-sa-2",
        proposed_fresh_root=None,
    )


def _load_tls_assessment_module():
    spec = importlib.util.spec_from_file_location("host_tls_assessment_under_test", TLS_TOOL)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_host_tls_assessment_module_exports_assess() -> None:
    mod = _load_tls_assessment_module()
    assert callable(mod.assess)
    assert mod.PIN.startswith("f3990b6")
    assert callable(mod.require_tls_assessment_isolation)
    assert callable(mod.require_tls_assessment_src_digest)


def test_tls_assessment_source_has_no_admission_bypasses() -> None:
    """Actual harness must not patch digest or invent isolation success."""
    text = TLS_TOOL.read_text(encoding="utf-8")
    assert "set_boundary_assessment_hook" not in text
    assert "compute_src_content_digest =" not in text
    assert "lambda _s: PINNED_CANDIDATE_SRC_DIGEST" not in text
    assert "net:[tls-assessment-fictional]" not in text
    assert "require_live_candidate_digest" in text
    assert "require_tls_assessment_isolation" in text


def test_require_tls_assessment_isolation_refuses_failed_boundary() -> None:
    """Simulated unit input: failed live isolation must refuse (no fictional ok)."""
    from atestframework.adapt.mcp.isolation_boundary import set_boundary_assessment_hook

    mod = _load_tls_assessment_module()
    set_boundary_assessment_hook(
        lambda: {
            "ok": False,
            "error": "simulated_failed_isolation_for_unit_test",
            "confirmation_flag_only": False,
            "windows_cmd_blocked": False,
            "net_ns": None,
        }
    )
    try:
        with pytest.raises(PermissionError, match="isolation boundary not established"):
            mod.require_tls_assessment_isolation()
    finally:
        set_boundary_assessment_hook(None)


def test_require_tls_assessment_src_digest_refuses_mismatch(tmp_path: Path) -> None:
    """Simulated unit input: mismatched/empty candidate src must refuse."""
    mod = _load_tls_assessment_module()
    empty = tmp_path / "empty-candidate"
    (empty / "src").mkdir(parents=True)
    (empty / "src" / "placeholder.txt").write_text("not-the-pinned-tree\n", encoding="utf-8")
    with pytest.raises(PermissionError, match="pinned digest|does not match"):
        mod.require_tls_assessment_src_digest(empty)


def test_tls_fixture_records_actual_tlsfront_outcomes() -> None:
    data = json.loads(TLS_FIXTURE.read_text(encoding="utf-8"))
    assert data["physical_contact"] is False
    assert data["production_secrets_used"] is False
    assert data["actionable_ok"] is True
    assert data["candidate_identity"]["ok"] is True
    assert data.get("admission_integrity", {}).get("digest_patch_used") is False
    assert data.get("admission_integrity", {}).get("fictional_boundary_hook_used") is False
    assert data.get("admission_integrity", {}).get("outer_gates_before_amigent_import") is True
    assert data.get("admission_integrity", {}).get("provider_exit_verified") is True
    assert data.get("candidate_identity", {}).get("live_ok") is True
    cases = {c["case"]: c for c in data["cases"]}
    for name in (
        "authenticated_tls_success",
        "wrong_certificate",
        "invalid_trust_material",
        "plaintext_on_tls_port",
        "connection_handshake_failure",
        "framework_baseline_over_tls_front",
        "no_amigactld_fallback",
        "missing_pin",
    ):
        assert cases[name]["ok"] is True, name
    baseline_detail = json.loads(cases["framework_baseline_over_tls_front"]["detail"])
    assert baseline_detail["admission_bypasses"] is False
    assert baseline_detail["compatible"] is True
    assert baseline_detail["handshakes"] >= 1
    assert baseline_detail["opcodes_permitted"] is True
    assert baseline_detail["persisted_baseline"] is True
    assert baseline_detail["provider_terminated"] is True
    assert baseline_detail["live_digest"] == (
        "26752f2e0d570f35d2ca7f8148d16575afc0034ffb8d061a145b52d5aa0edd1c"
    )
    assert any(g["case"] == "physical_daemon_tls" for g in data["gaps"])
    assert "TlsFront" in data.get("facilities", "")
    # Sanitised published evidence: no raw home paths.
    blob = json.dumps(data)
    assert "/home/ami/" not in blob
    assert "D:/Development" not in blob
    assert "D:\\\\Development" not in blob


def test_readiness_document_exists_and_disclaims_authorisation() -> None:
    path = ROOT / "docs" / "discovery" / "physical-stage2-readiness.md"
    text = path.read_text(encoding="utf-8")
    assert "Does not authorise" in text or "does not authorise" in text.lower()
    assert "amiga_baseline" in text
    assert "AF_VSOCK" in text
    assert "f3990b6" in text
    assert "O1–O11" in text or "O1-O11" in text
    assert (
        "does not implement physical admission" in text.lower()
        or "default physical contact remains prohibited" in text.lower()
        or "default-off" in text.lower()
    )
    assert "TlsFront" in text
    assert "authoritative" in text.lower()
    assert "120 s" in text
    assert "adr-0011" in text.lower() or "ADR-0011" in text


def test_procedure_uses_o1_to_o11() -> None:
    path = ROOT / "docs" / "discovery" / "stage-2-operator-assisted-procedure.md"
    text = path.read_text(encoding="utf-8")
    assert "O1–O11" in text or "O1-O11" in text
    assert "operational reserve" in text.lower()
    assert "manual" in text.lower() and "lock" in text.lower()
    assert "manually clearing a stale exclusion lock is sufficient recovery" in text.lower()
    assert "no implication that manually clearing" in text.lower()
