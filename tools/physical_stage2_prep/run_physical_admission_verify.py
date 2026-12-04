#!/usr/bin/env python3
"""Host-simulated restricted physical admission against TlsFront (no physical contact).

Must run inside Increment 4 isolation. Exercises the admission entry point with
structured outcome records (classification, disposition, evidence, opcodes,
process exit, further-request refusal). Physical contact remains prohibited.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

HOST = "127.0.0.1"
KEY = "atest-stage2-fictional-key"


def _fp(material: bytes) -> str:
    return "sha256:" + hashlib.sha256(material).hexdigest()


def main() -> int:
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--amigent-src", type=Path, required=True)
    p.add_argument("--python", type=Path, required=True)
    p.add_argument("--atest-src", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()

    amigent_src = args.amigent_src.absolute()
    candidate_python = args.python.absolute()
    atest_src = args.atest_src.absolute()
    sys.path[:0] = [str(atest_src)]

    tools = Path(__file__).resolve().parent
    sys.path[:0] = [str(tools)]
    from host_tls_assessment import (  # noqa: E402
        PINNED_DIGEST,
        probe_candidate_for_tls_assessment,
        require_tls_assessment_isolation,
        sanitise_tls_report,
    )

    report: dict = {
        "physical_contact": False,
        "contact_mode": "host_simulated_tls",
        "admission_path": True,
        "cases": [],
    }

    def add(name: str, ok: bool, outcome: dict) -> None:
        report["cases"].append(
            {
                "case": name,
                "ok": ok,
                "outcome": outcome,
            }
        )

    with tempfile.TemporaryDirectory(prefix="atest-phys-adm-") as tmp:
        root = Path(tmp)
        xdg = root / "xdg"
        xdg.mkdir(parents=True)
        os.environ["XDG_CONFIG_HOME"] = str(xdg)
        os.environ["AMIGENT_TESTING"] = "1"
        os.environ["AMIGENT_READ_ONLY"] = "1"
        os.environ["AMIGENT_REQUIRE_TLS"] = "1"
        os.environ["AMIGENT_KEY"] = KEY
        os.environ["AMIGENT_HOST"] = HOST
        os.environ["AMIGENT_NO_UPDATE_CHECK"] = "1"
        os.environ.pop("AMIGENT_TLS", None)
        os.environ.pop("ATEST_ALLOW_PRODUCTION_ROSTER", None)

        try:
            boundary = require_tls_assessment_isolation()
            identity = probe_candidate_for_tls_assessment(
                candidate_python=candidate_python,
                amigent_src=amigent_src,
                xdg_config_home=xdg,
                atest_src=atest_src,
            )
            add(
                "outer_gates",
                True,
                {
                    "net_ns": boundary.get("net_ns"),
                    "digest": identity.get("src_content_digest"),
                },
            )
        except Exception as e:  # noqa: BLE001
            add("outer_gates", False, {"error": f"{type(e).__name__}: {e}"})
            report["actionable_ok"] = False
            args.out.write_text(
                json.dumps(sanitise_tls_report(report), indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            print(json.dumps(report, indent=2))
            return 1

        sys.path[:0] = [str(amigent_src / "src"), str(amigent_src / "tests"), str(tools)]
        from tls_front_reuse import managed_stage  # noqa: E402

        from atestframework.adapt.amigent.physical_admission import (
            open_restricted_physical_admission_session,
            refuse_default_physical_admission,
        )
        from atestframework.adapt.amigent.physical_authorisation import (
            SessionAuthorisation,
            claim_authorisation_durably,
            mint_fictional_host_authorisation,
            mint_simulated_physical_path_authorisation,
        )
        from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
        from atestframework.adapt.amigent.physical_preflight import (
            fictional_complete_preflight,
        )
        from atestframework.adapt.amigent.physical_registration import (
            PhysicalRegistrationStore,
        )
        from atestframework.adapt.mcp.isolated_amigent import validate_candidate_identity
        from atestframework.persist import atomic_write_json

        try:
            refuse_default_physical_admission()
            add("default_refused", False, {"error": "expected refusal"})
        except PermissionError as e:
            add("default_refused", True, {"detail": str(e)})

        def _prepare_xdg(cert: bytes, roster_id: str, name: str = "PhysSim") -> None:
            cfg = xdg / "amigent"
            cfg.mkdir(parents=True, exist_ok=True)
            (cfg / f"key-{HOST}").write_text(KEY + "\n", encoding="utf-8")
            (cfg / f"key-{roster_id}").write_text(KEY + "\n", encoding="utf-8")
            entry = {
                "id": roster_id,
                "name": name,
                "host": HOST,
                "seen": [HOST],
                "default": True,
            }
            (cfg / "amigas.json").write_text(
                json.dumps([entry], indent=2) + "\n", encoding="utf-8"
            )
            for stem in (HOST, roster_id, name):
                (cfg / f"tls-{stem}.pem").write_bytes(cert)

        def _session_outcome(session, world, *, error=None, label=None) -> dict:
            term = {}
            if session is not None and not session._closed:
                try:
                    term = session.close()
                except Exception as e:  # noqa: BLE001
                    term = {"close_error": f"{type(e).__name__}: {e}"}
            elif session is not None:
                term = dict(session.provider_termination)
            further_refused = None
            if session is not None:
                try:
                    session.discover_baseline_once()
                    further_refused = False
                except PermissionError:
                    further_refused = True
                except Exception as e:  # noqa: BLE001
                    further_refused = f"{type(e).__name__}: {e}"
            last = None
            if session is not None:
                try:
                    last = session._adapter.last_result()
                except Exception:  # noqa: BLE001
                    last = None
            fd = term.get("final_disposition") or {}
            return {
                "label": label,
                "error": error,
                "classification": {
                    "functional": getattr(getattr(last, "functional", None), "value", None),
                    "infrastructure": getattr(
                        getattr(last, "infrastructure", None), "value", None
                    ),
                    "tainted": getattr(last, "tainted", None),
                    "messages": list(getattr(last, "messages", []) or []),
                }
                if last is not None
                else fd.get("classification"),
                "disposition": {
                    "fully_complete": fd.get("fully_complete"),
                    "exclusion_retained": fd.get("exclusion_retained"),
                    "exclusion_holder_after": fd.get("exclusion_holder_after"),
                    "interrupt_reason": fd.get("interrupt_reason"),
                    "result_present": fd.get("result_present"),
                    "evidence_associated": fd.get("evidence_associated"),
                },
                "opcodes": dict(getattr(world.get("fake"), "counts", {}) or {}),
                "handshakes": getattr(world.get("front"), "handshakes", None),
                "plaintext_knocks": getattr(world.get("wire"), "knocks", None),
                "control_knocks": getattr(world.get("ctl"), "knocks", None),
                "provider_termination": {
                    "verified_exited": term.get("verified_exited"),
                    "returncode": term.get("returncode"),
                    "is_target_recovery": term.get("is_target_recovery"),
                    "lifetime_fired": (term.get("lifetime") or {}).get("fired"),
                },
                "further_request_refused": further_refused,
                "recovery_actions": fd.get("recovery_actions"),
            }

        def _open_session(
            *,
            auth_root: Path,
            world: dict,
            identity: dict,
            session_id: str,
            authorisation_id: str,
            cert: bytes,
            process_wall_s: float | None = None,
            baseline_operation_s: float | None = None,
        ):
            validate_candidate_identity(identity)
            id_path = auth_root.parent / f"identity-{session_id}.json"
            iso_path = auth_root.parent / f"isolation-{session_id}.json"
            id_path.write_text(json.dumps(identity), encoding="utf-8")
            iso_path.write_text(
                json.dumps(
                    {
                        "enforced_non_loopback_block": True,
                        "gate_result": "pass",
                        "confirmation_flag_only": False,
                        "runtime_boundary_check": boundary,
                    }
                ),
                encoding="utf-8",
            )
            roster_id = "amiga-" + "f" * 32
            fp = _fp(cert)
            reg = PhysicalRegistrationStore(auth_root)
            binding = PhysicalTargetBinding(
                framework_target_id="fictional-phys-1",
                amigent_roster_id=roster_id,
                machine_selector="PhysSim",
                network_endpoint=f"{HOST}:{world['port']}",
                tls_peer_identity=fp,
                operator_hardware_identity="operator-label:fictional-desk",
                status="host_verified",
                notes=("host_simulated_tls only",),
            )
            atomic_write_json(
                auth_root / "registration" / f"{binding.framework_target_id}.json",
                binding.to_dict(),
            )
            preflight = fictional_complete_preflight(
                framework_target_id=binding.framework_target_id
            )
            auth = mint_fictional_host_authorisation(
                binding=binding,
                preflight=preflight,
                runtime_identity=identity,
                authoritative_root=auth_root,
                session_id=session_id,
                authorisation_id=authorisation_id,
                tls_pin_material=cert,
                process_wall_s=process_wall_s,
                baseline_operation_s=baseline_operation_s,
            )
            session = open_restricted_physical_admission_session(
                registration=reg,
                binding=binding,
                authorisation=auth,
                preflight=preflight,
                identity_path=id_path,
                isolation_path=iso_path,
                xdg_config_home=xdg,
                key=KEY,
                ctl_port=world["ctl"].port,
            )
            return session, world

        roster_id = "amiga-" + "f" * 32
        rich_info = {
            "ver": "47.30",
            "wb": "3.2",
            "cpu": "68080",
            "chip_total": "2097152",
            "chip_free": "1048576",
            "fast_total": "16777216",
            "fast_free": "8388608",
            "total_free": "9437184",
            "uptime": "120",
            "daemon_uptime": "60",
            "self": "SYS:WBStartup/amigentd",
        }

        with managed_stage(root / "stage") as build:
            # --- Successful baseline ---
            world = build()
            world["fake"].info = dict(rich_info)
            world["fake"].volume_lines = ["RAM Disk:\t1024\t2048\t3072\t512"]
            _prepare_xdg(world["certificate"], roster_id)
            auth_root = root / "authoritative"
            session = None
            try:
                session, world = _open_session(
                    auth_root=auth_root,
                    world=world,
                    identity=identity,
                    session_id="sess-sim-1",
                    authorisation_id="auth-sim-1",
                    cert=world["certificate"],
                )
                try:
                    _ = session.adapter
                    add("adapter_not_exposed", False, {"error": "adapter accessible"})
                except PermissionError:
                    add("adapter_not_exposed", True, {"detail": "refused"})
                baseline = session.discover_baseline_once()
                second_refused = False
                try:
                    session.discover_baseline_once()
                except PermissionError:
                    second_refused = True
                outcome = _session_outcome(session, world, label="success")
                outcome["provenance_tier"] = baseline.provenance_tier
                outcome["second_baseline_refused"] = second_refused
                add(
                    "authenticated_baseline_success",
                    baseline.provenance_tier == "simulated_verification"
                    and outcome["handshakes"] >= 1
                    and outcome["provider_termination"]["verified_exited"] is True
                    and outcome["plaintext_knocks"] == 0
                    and outcome["control_knocks"] == 0
                    and outcome["disposition"]["fully_complete"] is True
                    and second_refused,
                    outcome,
                )
                add(
                    "second_baseline_refused",
                    second_refused,
                    {"second_baseline_refused": second_refused},
                )
            except Exception as e:  # noqa: BLE001
                add(
                    "authenticated_baseline_success",
                    False,
                    _session_outcome(
                        session,
                        world,
                        error=f"{type(e).__name__}: {e}\n{traceback.format_exc()[-500:]}",
                    ),
                )

            # --- Sparse ---
            try:
                world_s = build()
                world_s["fake"].info = {
                    **rich_info,
                    "wb": "",
                    "chip_total": "0",
                    "chip_free": "0",
                    "fast_total": "0",
                    "fast_free": "0",
                    "total_free": "0",
                }
                world_s["fake"].volume_lines = []
                _prepare_xdg(world_s["certificate"], roster_id)
                sess_s, world_s = _open_session(
                    auth_root=root / "authoritative-sparse",
                    world=world_s,
                    identity=identity,
                    session_id="sess-sparse",
                    authorisation_id="auth-sparse",
                    cert=world_s["certificate"],
                )
                base_s = sess_s.discover_baseline_once()
                outcome = _session_outcome(sess_s, world_s, label="sparse")
                outcome["provenance_tier"] = getattr(base_s, "provenance_tier", None)
                add(
                    "sparse_baseline",
                    base_s is not None
                    and outcome["provider_termination"]["verified_exited"] is True
                    and outcome["plaintext_knocks"] == 0,
                    outcome,
                )
            except Exception as e:  # noqa: BLE001
                add("sparse_baseline", False, {"error": f"{type(e).__name__}: {e}"})

            # --- Wrong certificate ---
            try:
                world_ok = build()
                world_bad = build(pin="other")
                _prepare_xdg(world_ok["certificate"], roster_id)
                sess_w = None
                try:
                    sess_w, _ = _open_session(
                        auth_root=root / "authoritative-wrongcert",
                        world={
                            "port": world_bad["port"],
                            "ctl": world_bad["ctl"],
                            "fake": world_bad["fake"],
                            "front": world_bad["front"],
                            "wire": world_bad["wire"],
                            "certificate": world_ok["certificate"],
                        },
                        identity=identity,
                        session_id="sess-wrongcert",
                        authorisation_id="auth-wrongcert",
                        cert=world_ok["certificate"],
                    )
                    err = None
                    try:
                        sess_w.discover_baseline_once()
                        err = "unexpected baseline success"
                    except Exception as e:  # noqa: BLE001
                        err = f"{type(e).__name__}: {e}"
                    outcome = _session_outcome(
                        sess_w, world_bad, error=err, label="wrong_certificate"
                    )
                    infra = (outcome.get("classification") or {}).get("infrastructure")
                    add(
                        "wrong_certificate",
                        err is not None
                        and "unexpected" not in err
                        and outcome["provider_termination"]["verified_exited"] is True
                        and outcome["plaintext_knocks"] == 0
                        and infra is not None
                        and outcome["disposition"]["result_present"] is True,
                        outcome,
                    )
                finally:
                    if sess_w is not None and not sess_w._closed:
                        sess_w.close()
            except Exception as e:  # noqa: BLE001
                add("wrong_certificate", False, {"error": f"{type(e).__name__}: {e}"})

            # --- Connection failure ---
            try:
                import socket

                world_c = build()
                s = socket.socket()
                s.bind((HOST, 0))
                unused = s.getsockname()[1]
                s.close()
                _prepare_xdg(world_c["certificate"], roster_id)
                fake_world = {
                    "port": unused,
                    "ctl": world_c["ctl"],
                    "fake": world_c["fake"],
                    "front": world_c["front"],
                    "wire": world_c["wire"],
                    "certificate": world_c["certificate"],
                }
                sess_c = None
                try:
                    sess_c, _ = _open_session(
                        auth_root=root / "authoritative-connfail",
                        world=fake_world,
                        identity=identity,
                        session_id="sess-connfail",
                        authorisation_id="auth-connfail",
                        cert=world_c["certificate"],
                    )
                    err = None
                    try:
                        sess_c.discover_baseline_once()
                        err = "unexpected success"
                    except Exception as e:  # noqa: BLE001
                        err = f"{type(e).__name__}: {e}"
                    outcome = _session_outcome(
                        sess_c, fake_world, error=err, label="connection_failure"
                    )
                    infra = (outcome.get("classification") or {}).get("infrastructure")
                    add(
                        "connection_failure",
                        err is not None
                        and "unexpected" not in err
                        and outcome["provider_termination"]["verified_exited"] is True
                        and infra is not None
                        and outcome["disposition"]["result_present"] is True,
                        outcome,
                    )
                finally:
                    if sess_c is not None and not sess_c._closed:
                        sess_c.close()
            except Exception as e:  # noqa: BLE001
                add("connection_failure", False, {"error": f"{type(e).__name__}: {e}"})

            # --- Pre-operation expiry (lifetime before baseline send) ---
            try:
                world_i = build()
                world_i["fake"].info = dict(rich_info)
                world_i["fake"].volume_lines = ["RAM Disk:\t1024\t2048\t3072\t512"]
                _prepare_xdg(world_i["certificate"], roster_id)
                sess_i, world_i = _open_session(
                    auth_root=root / "authoritative-preop",
                    world=world_i,
                    identity=identity,
                    session_id="sess-preop",
                    authorisation_id="auth-preop",
                    cert=world_i["certificate"],
                    process_wall_s=1.5,
                )
                time.sleep(2.0)
                err = None
                try:
                    sess_i.discover_baseline_once()
                    err = "unexpected success after pre-operation expiry"
                except Exception as e:  # noqa: BLE001
                    err = f"{type(e).__name__}: {e}"
                outcome = _session_outcome(
                    sess_i, world_i, error=err, label="pre_operation_expiry"
                )
                outcome["scenario_kind"] = "pre_operation_expiry"
                add(
                    "pre_operation_expiry",
                    err is not None
                    and "unexpected" not in err
                    and outcome["provider_termination"]["verified_exited"] is True
                    and outcome["provider_termination"]["lifetime_fired"] is True
                    and outcome["opcodes"] == {},
                    outcome,
                )
                # Retain prior case name as alias for readiness continuity.
                add(
                    "interrupted_baseline",
                    report["cases"][-1]["ok"],
                    {
                        **outcome,
                        "note": "labelled accurately as pre_operation_expiry; "
                        "see in_flight_baseline_deadline for active exchange",
                    },
                )
            except Exception as e:  # noqa: BLE001
                add(
                    "pre_operation_expiry",
                    False,
                    {"error": f"{type(e).__name__}: {e}"},
                )
                add("interrupted_baseline", False, {"error": f"{type(e).__name__}: {e}"})

            # --- Deadline expiry before send (retained, labelled) ---
            try:
                world_d = build()
                world_d["fake"].info = dict(rich_info)
                world_d["fake"].volume_lines = ["RAM Disk:\t1024\t2048\t3072\t512"]
                _prepare_xdg(world_d["certificate"], roster_id)
                sess_d, world_d = _open_session(
                    auth_root=root / "authoritative-deadline-pre",
                    world=world_d,
                    identity=identity,
                    session_id="sess-deadline-pre",
                    authorisation_id="auth-deadline-pre",
                    cert=world_d["certificate"],
                    process_wall_s=1.5,
                    baseline_operation_s=0.5,
                )
                time.sleep(2.0)
                err = None
                try:
                    sess_d.discover_baseline_once()
                    err = "unexpected success"
                except Exception as e:  # noqa: BLE001
                    err = f"{type(e).__name__}: {e}"
                outcome = _session_outcome(
                    sess_d, world_d, error=err, label="deadline_expiry_pre_operation"
                )
                outcome["scenario_kind"] = "pre_operation_expiry"
                add(
                    "deadline_expiry",
                    err is not None
                    and "unexpected" not in err
                    and outcome["provider_termination"]["verified_exited"] is True
                    and outcome["further_request_refused"] is True,
                    outcome,
                )
            except Exception as e:  # noqa: BLE001
                add("deadline_expiry", False, {"error": f"{type(e).__name__}: {e}"})

            # --- In-flight baseline deadline (command received, response delayed) ---
            try:
                world_f = build()
                world_f["fake"].info = dict(rich_info)
                world_f["fake"].volume_lines = ["RAM Disk:\t1024\t2048\t3072\t512"]
                world_f["fake"].response_delay = 8.0
                _prepare_xdg(world_f["certificate"], roster_id)
                started = time.monotonic()
                sess_f, world_f = _open_session(
                    auth_root=root / "authoritative-inflight",
                    world=world_f,
                    identity=identity,
                    session_id="sess-inflight",
                    authorisation_id="auth-inflight",
                    cert=world_f["certificate"],
                    process_wall_s=30.0,
                    baseline_operation_s=1.5,
                )
                err = None
                try:
                    sess_f.discover_baseline_once()
                    err = "unexpected in-flight success"
                except Exception as e:  # noqa: BLE001
                    err = f"{type(e).__name__}: {e}"
                elapsed = time.monotonic() - started
                outcome = _session_outcome(
                    sess_f, world_f, error=err, label="in_flight_baseline_deadline"
                )
                outcome["scenario_kind"] = "in_flight"
                outcome["elapsed_s"] = elapsed
                outcome["daemon_command_received"] = any(
                    int(k) in {20, 30, 31, 34} or k in {20, 30, 31, 34}
                    for k in (outcome["opcodes"] or {})
                )
                # Reconstruct: exclusion / disposition must survive object discard.
                holder_after = outcome["disposition"].get("exclusion_holder_after")
                tainted_or_retained = (
                    holder_after is not None
                    or outcome["disposition"].get("exclusion_retained") is True
                    or (outcome.get("classification") or {}).get("tainted") is True
                )
                no_retry = (outcome.get("recovery_actions") or {}).get("retries", 0) == 0
                add(
                    "in_flight_baseline_deadline",
                    err is not None
                    and "unexpected" not in err
                    and outcome["daemon_command_received"] is True
                    and outcome["provider_termination"]["verified_exited"] is True
                    and outcome["provider_termination"]["is_target_recovery"] is False
                    and tainted_or_retained
                    and no_retry
                    and outcome["further_request_refused"] is True
                    and elapsed < 25.0,
                    outcome,
                )
            except Exception as e:  # noqa: BLE001
                add(
                    "in_flight_baseline_deadline",
                    False,
                    {
                        "error": f"{type(e).__name__}: {e}",
                        "trace": traceback.format_exc()[-500:],
                    },
                )

            # Fictional physical without path_verification — refuse.
            try:
                from atestframework.adapt.amigent.physical_authorisation import (
                    mint_simulated_physical_path_authorisation,
                    registration_contract_digest,
                )

                phys_root = root / "phys-refuse-auth"
                phys_reg = PhysicalRegistrationStore(phys_root)
                phys_binding = PhysicalTargetBinding(
                    framework_target_id="fictional-phys-gate",
                    amigent_roster_id="amiga-ffffffffffffffffffffffffffffffff",
                    machine_selector="PhysGate",
                    network_endpoint="192.0.2.10:6801",
                    tls_peer_identity=_fp(b"phys-gate-pin"),
                    operator_hardware_identity="operator-label:phys-gate",
                    status="draft",
                    notes=("physical-gate-refuse",),
                )
                phys_reg.register(phys_binding)
                pre_shape = fictional_complete_preflight(
                    framework_target_id=phys_binding.framework_target_id
                )
                phys_auth = SessionAuthorisation(
                    authorisation_id="phys-gate-auth-1",
                    contact_mode="physical",
                    framework_target_id=phys_binding.framework_target_id,
                    amigent_roster_id=phys_binding.amigent_roster_id,
                    machine_selector=phys_binding.machine_selector,
                    network_endpoint=phys_binding.network_endpoint,
                    tls_certificate_fingerprint=phys_binding.tls_peer_identity,
                    operator_hardware_identity=phys_binding.operator_hardware_identity,
                    runtime_identity_digest=str(identity["src_content_digest"]),
                    runtime_package_file=str(identity["package_file"]),
                    runtime_package_version=str(identity["package_version"]),
                    runtime_mcp_version=str(identity["mcp_version"]),
                    authoritative_root=str(phys_root.resolve()),
                    preflight_contract_digest=pre_shape.contract_digest(),
                    registration_contract_digest=registration_contract_digest(
                        phys_binding
                    ),
                    session_id="sess-phys-gate-refuse",
                    fictional=True,
                )
                gate_id = phys_root / "identity-phys-gate.json"
                gate_id.write_text(json.dumps(identity), encoding="utf-8")
                refused = False
                detail = ""
                try:
                    open_restricted_physical_admission_session(
                        registration=phys_reg,
                        binding=phys_binding,
                        authorisation=phys_auth,
                        preflight=pre_shape,
                        identity_path=gate_id,
                        xdg_config_home=xdg,
                        key=KEY,
                        ctl_port=1,
                    )
                    detail = "fictional physical open unexpectedly allowed"
                except PermissionError as e:
                    refused = True
                    detail = str(e)
                add(
                    "fictional_physical_without_path_verification_refused",
                    refused,
                    {"refused": refused, "detail": detail},
                )
            except Exception as e:  # noqa: BLE001
                add(
                    "fictional_physical_without_path_verification_refused",
                    False,
                    {"error": f"{type(e).__name__}: {e}"},
                )

            # Positive: simulated physical path authorisation launches via
            # open_restricted_physical_stdio_exchange (not isolated launcher).
            try:
                from atestframework.adapt.mcp.physical_launch import (
                    is_authorised_restricted_physical_exchange,
                )

                world_p = build()
                world_p["fake"].info = dict(rich_info)
                world_p["fake"].volume_lines = ["RAM Disk:\t1024\t2048\t3072\t512"]
                cert = world_p["certificate"]
                _prepare_xdg(cert, roster_id, name="PhysPath")
                path_root = root / "phys-path-auth"
                path_reg = PhysicalRegistrationStore(path_root)
                fp = _fp(cert)
                path_binding = PhysicalTargetBinding(
                    framework_target_id="fictional-phys-path-1",
                    amigent_roster_id=roster_id,
                    machine_selector="PhysPath",
                    network_endpoint=f"{HOST}:{world_p['port']}",
                    tls_peer_identity=fp,
                    operator_hardware_identity="operator-label:phys-path",
                    status="host_verified",
                    notes=("path_verification only",),
                )
                path_reg.register(path_binding)
                preflight = fictional_complete_preflight(
                    framework_target_id=path_binding.framework_target_id
                )
                path_auth = mint_simulated_physical_path_authorisation(
                    binding=path_binding,
                    preflight=preflight,
                    runtime_identity=identity,
                    authoritative_root=path_root,
                    session_id="sess-phys-path-1",
                    authorisation_id="auth-phys-path-1",
                    tls_pin_material=cert,
                )
                id_path = path_root / "identity-path.json"
                id_path.write_text(json.dumps(identity), encoding="utf-8")
                session_p = open_restricted_physical_admission_session(
                    registration=path_reg,
                    binding=path_binding,
                    authorisation=path_auth,
                    preflight=preflight,
                    identity_path=id_path,
                    xdg_config_home=xdg,
                    key=KEY,
                    ctl_port=world_p["ctl"].port,
                )
                is_phys = is_authorised_restricted_physical_exchange(
                    session_p._exchange  # noqa: SLF001 — verify launch class
                )
                baseline_p = session_p.discover_baseline_once()
                term_p = session_p.close()
                fd = term_p.get("final_disposition") or {}
                add(
                    "physical_path_verification_launch",
                    bool(
                        is_phys
                        and path_auth.path_verification
                        and fd.get("successful_baseline_collection") is True
                        and fd.get("is_verified_operational_baseline") is False
                        and fd.get("operator_operational_baseline_confirmed") is False
                        and term_p.get("verified_exited") is True
                        and baseline_p.provenance_tier == "simulated_verification"
                    ),
                    {
                        "restricted_physical_exchange": is_phys,
                        "path_verification": path_auth.path_verification,
                        "provenance_tier": baseline_p.provenance_tier,
                        "successful_baseline_collection": fd.get(
                            "successful_baseline_collection"
                        ),
                        "operator_operational_baseline_confirmed": fd.get(
                            "operator_operational_baseline_confirmed"
                        ),
                        "is_verified_operational_baseline": fd.get(
                            "is_verified_operational_baseline"
                        ),
                        "fully_complete": fd.get("fully_complete"),
                        "provider_termination": {
                            "verified_exited": term_p.get("verified_exited"),
                            "is_target_recovery": term_p.get("is_target_recovery"),
                        },
                        "opcodes": dict(
                            getattr(world_p.get("fake"), "counts", {}) or {}
                        ),
                        "handshakes": getattr(world_p.get("front"), "handshakes", None),
                    },
                )
            except Exception as e:  # noqa: BLE001
                add(
                    "physical_path_verification_launch",
                    False,
                    {
                        "error": f"{type(e).__name__}: {e}",
                        "trace": traceback.format_exc()[-800:],
                    },
                )

            # Durable claim reuse
            try:
                reg = PhysicalRegistrationStore(auth_root)
                registered = reg.load("fictional-phys-1")
                preflight = fictional_complete_preflight(
                    framework_target_id="fictional-phys-1"
                )
                auth_reuse = SessionAuthorisation(
                    authorisation_id="auth-sim-1",
                    contact_mode="host_simulated_tls",
                    framework_target_id=registered.binding.framework_target_id,
                    amigent_roster_id=registered.binding.amigent_roster_id,
                    machine_selector=registered.binding.machine_selector,
                    network_endpoint=registered.binding.network_endpoint,
                    tls_certificate_fingerprint=registered.binding.tls_peer_identity,
                    operator_hardware_identity=registered.binding.operator_hardware_identity,
                    runtime_identity_digest=str(identity["src_content_digest"]),
                    runtime_package_file=str(identity["package_file"]),
                    runtime_package_version=str(identity["package_version"]),
                    runtime_mcp_version=str(identity["mcp_version"]),
                    authoritative_root=str(auth_root.resolve()),
                    preflight_contract_digest=preflight.contract_digest(),
                    registration_contract_digest="x",
                    session_id="sess-reuse-attempt",
                    fictional=True,
                )
                refused = False
                detail = ""
                try:
                    claim_authorisation_durably(
                        authoritative_root=auth_root, authorisation=auth_reuse
                    )
                    detail = "reuse unexpectedly allowed"
                except PermissionError as e:
                    refused = True
                    detail = str(e)
                add(
                    "durable_claim_reuse_refused",
                    refused,
                    {"refused": refused, "detail": detail},
                )
            except Exception as e:  # noqa: BLE001
                add(
                    "durable_claim_reuse_refused",
                    False,
                    {"error": f"{type(e).__name__}: {e}"},
                )

    report["actionable_ok"] = all(c["ok"] for c in report["cases"])
    report["expected_digest"] = PINNED_DIGEST
    out = sanitise_tls_report(report)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0 if out["actionable_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
