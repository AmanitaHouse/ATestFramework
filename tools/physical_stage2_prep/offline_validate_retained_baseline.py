#!/usr/bin/env python3
"""Offline, read-only validation of a retained Observed physical baseline.

Does not mint authorisation, contact the target, rewrite evidence, or collect a
fresh baseline. Intended for local gate checks against the authoritative
disposition root (for example run 44d9f78a-9d54-4207-80fe-9aabf564eee6).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--authoritative-root",
        type=Path,
        required=True,
        help="Authoritative disposition root (local evidence store)",
    )
    parser.add_argument(
        "--run-id",
        required=True,
        help="Retained Observed baseline run id",
    )
    parser.add_argument(
        "--session-id",
        required=True,
        help="Session id that owns the retained evidence",
    )
    parser.add_argument(
        "--framework-target-id",
        required=True,
        help="Registered framework target id",
    )
    args = parser.parse_args()

    root = Path(args.authoritative_root).resolve()
    sys.path[:0] = [str(Path(__file__).resolve().parents[2] / "src")]

    from atestframework.adapt.amigent.physical_authorisation import (
        SessionAuthorisation,
        registration_contract_digest,
    )
    from atestframework.adapt.amigent.physical_preflight import (
        OBSERVATION_TIME_EXACT,
        OBSERVATION_TIME_RECORDED_RUN_START,
        ReadonlyDiscoveryPreEvidence,
        validate_readonly_discovery_pre_evidence_for_authorisation,
    )
    from atestframework.adapt.amigent.physical_registration import (
        PhysicalRegistrationStore,
    )

    marker_path = root / "runs" / args.run_id / "marker.json"
    marker = json.loads(marker_path.read_text(encoding="utf-8"))
    started = marker.get("started_at")
    if not isinstance(started, str) or not started.strip():
        raise SystemExit(
            "run marker missing started_at; cannot associate observation time"
        )

    registered = PhysicalRegistrationStore(root).load(args.framework_target_id)
    binding = registered.binding
    evidence_ref = f"sessions/{args.session_id}/evidence/baseline_result.json"
    baseline_path = root / evidence_ref
    evidence = ReadonlyDiscoveryPreEvidence(
        retained_observed_baseline_run_id=args.run_id,
        retained_baseline_observed_at_utc=started,
        retained_baseline_provenance_tier="observed",
        retained_baseline_evidence_ref=evidence_ref,
        unattended_readonly_discovery_accepted=True,
        no_competing_clients_policy=True,
        residual_host_egress_accepted_for_readonly_discovery=True,
        o5_daemon_tls_uncertainty_accepted=True,
        limited_resource_effects_acknowledged=True,
        physical_recovery_known_available=True,
        no_fresh_console_telemetry_required=True,
        no_rebootstrap_required=True,
        recorded_at_utc=started,
    )
    # Minimal authorisation surface for association checks only (not issued).
    auth = SessionAuthorisation(
        authorisation_id="offline-validate-retained",
        contact_mode="physical",
        framework_target_id=binding.framework_target_id,
        amigent_roster_id=binding.amigent_roster_id,
        machine_selector=binding.machine_selector,
        network_endpoint=binding.network_endpoint,
        tls_certificate_fingerprint=binding.tls_peer_identity,
        operator_hardware_identity=binding.operator_hardware_identity,
        runtime_identity_digest="offline-validate",
        runtime_package_file=str(root / "offline-validate-pkg"),
        runtime_package_version="0",
        runtime_mcp_version="0",
        authoritative_root=str(root),
        preflight_contract_digest="0" * 64,
        registration_contract_digest=registration_contract_digest(binding),
        session_id="offline-validate-ro",
        fictional=False,
        permitted_operation="amiga_list",
        permitted_arguments={"path": "RAM:", "recursive": False},
        operation_class="readonly_discovery",
        operator_supervision_confirmed=False,
        residual_host_egress_acknowledged=True,
        volatile_session_refresh_digest=evidence.contract_digest(),
        o5_daemon_tls_uncertainty_accepted=True,
    )

    validate_readonly_discovery_pre_evidence_for_authorisation(
        evidence,
        authorisation_volatile_digest=evidence.contract_digest(),
        authoritative_root=root,
        authorisation=auth,
    )

    exact_stamp = None
    if baseline_path.is_file():
        exact_stamp = json.loads(baseline_path.read_text(encoding="utf-8")).get(
            "observed_at_utc"
        )
    kind = (
        OBSERVATION_TIME_EXACT
        if isinstance(exact_stamp, str) and exact_stamp.strip()
        else OBSERVATION_TIME_RECORDED_RUN_START
    )
    report = {
        "ok": True,
        "run_id": args.run_id,
        "session_id": args.session_id,
        "framework_target_id": args.framework_target_id,
        "baseline_result_present": baseline_path.is_file(),
        "observation_time_kind": kind,
        "retained_baseline_observed_at_utc": started,
        "marker_status": marker.get("status"),
        "physical_contact": False,
        "minted": False,
        "note": (
            "Offline validation only. Does not mint authorisation or permit "
            "target contact."
        ),
    }
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except PermissionError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
        raise SystemExit(1) from exc
