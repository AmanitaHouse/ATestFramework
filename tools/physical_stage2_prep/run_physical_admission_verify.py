#!/usr/bin/env python3
"""Host-simulated restricted physical admission against TlsFront (no physical contact).

Must run inside Increment 4 isolation. Exercises the admission entry point for
representative TLS end-to-end scenarios (R58). Uses fictional registration,
preflight and durable authorisation. Corrects outer TLS gates and verifies
provider process exit and refusal of further requests.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

HOST = "127.0.0.1"
# Must match tls_front_reuse.KEY / KeyedFake.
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

    def add(name: str, ok: bool, detail: str) -> None:
        report["cases"].append({"case": name, "ok": ok, "detail": detail[:1200]})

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
                f"net_ns={boundary.get('net_ns')} digest={identity.get('src_content_digest')}",
            )
        except Exception as e:  # noqa: BLE001
            add("outer_gates", False, f"{type(e).__name__}: {e}")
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
            mint_fictional_host_authorisation,
        )
        from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
        from atestframework.adapt.amigent.physical_preflight import (
            fictional_complete_preflight,
        )
        from atestframework.adapt.amigent.physical_registration import (
            PhysicalRegistrationStore,
        )
        from atestframework.adapt.mcp.isolated_amigent import validate_candidate_identity

        try:
            refuse_default_physical_admission()
            add("default_refused", False, "expected refusal")
        except PermissionError as e:
            add("default_refused", True, str(e))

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
            sparse: bool = False,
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
            # Re-register same identity is OK when disposition admits.
            try:
                reg.register(binding)
            except PermissionError:
                pass
            # Ensure registration file matches current binding/port.
            from atestframework.persist import atomic_write_json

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
            )
            if process_wall_s is not None or baseline_operation_s is not None:
                # Frozen dataclass — rebuild with short deadlines for expiry case.
                from atestframework.adapt.amigent.physical_authorisation import (
                    SessionAuthorisation,
                )

                auth = SessionAuthorisation(
                    authorisation_id=auth.authorisation_id,
                    contact_mode=auth.contact_mode,
                    framework_target_id=auth.framework_target_id,
                    amigent_roster_id=auth.amigent_roster_id,
                    machine_selector=auth.machine_selector,
                    network_endpoint=auth.network_endpoint,
                    tls_certificate_fingerprint=auth.tls_certificate_fingerprint,
                    operator_hardware_identity=auth.operator_hardware_identity,
                    runtime_identity_digest=auth.runtime_identity_digest,
                    runtime_package_file=auth.runtime_package_file,
                    runtime_package_version=auth.runtime_package_version,
                    runtime_mcp_version=auth.runtime_mcp_version,
                    authoritative_root=auth.authoritative_root,
                    preflight_contract_digest=auth.preflight_contract_digest,
                    registration_contract_digest=auth.registration_contract_digest,
                    session_id=auth.session_id,
                    process_wall_s=process_wall_s or auth.process_wall_s,
                    baseline_operation_s=baseline_operation_s
                    or auth.baseline_operation_s,
                    fictional=True,
                    secret=auth.secret,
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
                tls_certificate_material=cert,
            )
            del sparse  # reserved for future sparse fake.info shaping at call site
            return session, world

        with managed_stage(root / "stage") as build:
            # --- Successful baseline via admission path ---
            world = build()
            fake = world["fake"]
            fake.info = {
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
            fake.volume_lines = ["RAM Disk:\t1024\t2048\t3072\t512"]
            roster_id = "amiga-" + "f" * 32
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
                # Adapter/exchange must not be exposed.
                try:
                    _ = session.adapter
                    add("adapter_not_exposed", False, "adapter property accessible")
                except PermissionError:
                    add("adapter_not_exposed", True, "refused")
                baseline = session.discover_baseline_once()
                try:
                    session.discover_baseline_once()
                    add("second_baseline_refused", False, "second call allowed")
                except PermissionError as e:
                    add("second_baseline_refused", True, str(e))
                term = session.close()
                add(
                    "authenticated_baseline_success",
                    baseline.provenance_tier == "simulated_verification"
                    and world["front"].handshakes >= 1
                    and term.get("verified_exited") is True
                    and world["wire"].knocks == 0
                    and world["ctl"].knocks == 0
                    and term.get("final_disposition", {}).get("fully_complete") is True,
                    (
                        f"handshakes={world['front'].handshakes} "
                        f"tier={baseline.provenance_tier} term={term} "
                        f"opcodes={getattr(fake, 'counts', {})}"
                    ),
                )
            except Exception as e:  # noqa: BLE001
                if session is not None:
                    try:
                        session.close()
                    except Exception:  # noqa: BLE001
                        pass
                add(
                    "authenticated_baseline_success",
                    False,
                    f"{type(e).__name__}: {e}\n{traceback.format_exc()[-500:]}",
                )

            # --- Sparse baseline ---
            try:
                world_s = build()
                world_s["fake"].info = {
                    "ver": "47.30",
                    "wb": "",
                    "cpu": "68080",
                    "chip_total": "0",
                    "chip_free": "0",
                    "fast_total": "0",
                    "fast_free": "0",
                    "total_free": "0",
                    "uptime": "1",
                    "daemon_uptime": "1",
                    "self": "SYS:WBStartup/amigentd",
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
                    sparse=True,
                )
                base_s = sess_s.discover_baseline_once()
                term_s = sess_s.close()
                add(
                    "sparse_baseline",
                    base_s is not None
                    and term_s.get("verified_exited") is True
                    and world_s["wire"].knocks == 0,
                    f"tier={getattr(base_s, 'provenance_tier', None)} term={term_s}",
                )
            except Exception as e:  # noqa: BLE001
                add("sparse_baseline", False, f"{type(e).__name__}: {e}")

            # --- Wrong certificate via admission path ---
            try:
                world_ok = build()
                world_bad = build(pin="other")
                _prepare_xdg(world_ok["certificate"], roster_id)
                # Point roster/TLS pins at good cert but front uses other pin —
                # actually: register fingerprint of good cert, but TlsFront serves other.
                # Use bad front port with good cert fingerprint → TLS fail on contact.
                sess_w = None
                try:
                    # Authorise against good cert fingerprint but connect to bad stage
                    # by using bad world's port while fingerprint is good cert —
                    # AmiGent will present/verify against xdg pin (good) vs server (bad).
                    _prepare_xdg(world_ok["certificate"], roster_id)
                    # Overwrite: listen is bad world's ports; pins remain good cert.
                    bad_world = dict(world_bad)
                    # Keep ctl/fake from bad; certificate fingerprint from good.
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
                    failed = False
                    detail = ""
                    try:
                        sess_w.discover_baseline_once()
                        detail = "unexpected baseline success"
                    except Exception as e:  # noqa: BLE001
                        failed = True
                        detail = f"{type(e).__name__}: {e}"
                    term_w = sess_w.close()
                    add(
                        "wrong_certificate",
                        failed
                        and term_w.get("verified_exited") is True
                        and world_bad["wire"].knocks == 0,
                        detail,
                    )
                finally:
                    if sess_w is not None and not sess_w._closed:
                        try:
                            sess_w.close()
                        except Exception:  # noqa: BLE001
                            pass
            except Exception as e:  # noqa: BLE001
                add("wrong_certificate", False, f"{type(e).__name__}: {e}")

            # --- Connection failure (nothing listening on authorised port) ---
            try:
                world_c = build()
                dead_port = world_c["port"]
                # Shut down stage by leaving managed context's world but use a closed port:
                # bind auth to an unused loopback port.
                import socket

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
                    failed = False
                    detail = ""
                    try:
                        sess_c.discover_baseline_once()
                        detail = "unexpected success"
                    except Exception as e:  # noqa: BLE001
                        failed = True
                        detail = f"{type(e).__name__}: {e}"
                    term_c = sess_c.close()
                    add(
                        "connection_failure",
                        failed and term_c.get("verified_exited") is True,
                        f"dead_port_ref={dead_port} unused={unused} {detail}",
                    )
                finally:
                    if sess_c is not None and not sess_c._closed:
                        try:
                            sess_c.close()
                        except Exception:  # noqa: BLE001
                            pass
            except Exception as e:  # noqa: BLE001
                add("connection_failure", False, f"{type(e).__name__}: {e}")

            # --- Interrupted baseline (lifetime guard fires after open) ---
            # Wall must exceed open/assess (~1s) then expire before baseline.
            try:
                import time

                world_i = build()
                world_i["fake"].info = dict(fake.info)
                world_i["fake"].volume_lines = list(fake.volume_lines)
                _prepare_xdg(world_i["certificate"], roster_id)
                sess_i, world_i = _open_session(
                    auth_root=root / "authoritative-interrupt",
                    world=world_i,
                    identity=identity,
                    session_id="sess-interrupt",
                    authorisation_id="auth-interrupt",
                    cert=world_i["certificate"],
                    process_wall_s=1.5,
                )
                time.sleep(2.0)
                interrupted = False
                detail = ""
                try:
                    sess_i.discover_baseline_once()
                    detail = "baseline unexpectedly succeeded after expiry"
                except Exception as e:  # noqa: BLE001
                    interrupted = True
                    detail = f"{type(e).__name__}: {e}"
                term_i = sess_i.close()
                held = term_i.get("final_disposition", {}).get("exclusion_holder")
                fired = bool(term_i.get("lifetime", {}).get("fired"))
                add(
                    "interrupted_baseline",
                    interrupted
                    and term_i.get("verified_exited") is True
                    and fired,
                    f"{detail}; fired={fired}; hold={held}",
                )
            except Exception as e:  # noqa: BLE001
                add(
                    "interrupted_baseline",
                    False,
                    f"{type(e).__name__}: {e}\n{traceback.format_exc()[-400:]}",
                )

            # --- Deadline expiry (short overall wall after successful open) ---
            try:
                import time

                world_d = build()
                world_d["fake"].info = dict(fake.info)
                world_d["fake"].volume_lines = list(fake.volume_lines)
                _prepare_xdg(world_d["certificate"], roster_id)
                sess_d, world_d = _open_session(
                    auth_root=root / "authoritative-deadline",
                    world=world_d,
                    identity=identity,
                    session_id="sess-deadline",
                    authorisation_id="auth-deadline",
                    cert=world_d["certificate"],
                    process_wall_s=1.5,
                    baseline_operation_s=0.5,
                )
                time.sleep(2.0)
                expired = False
                detail = ""
                try:
                    sess_d.discover_baseline_once()
                    detail = "unexpected success after deadline"
                except Exception as e:  # noqa: BLE001
                    expired = True
                    detail = f"{type(e).__name__}: {e}"
                term_d = sess_d.close()
                further_refused = False
                try:
                    sess_d.discover_baseline_once()
                except PermissionError:
                    further_refused = True
                add(
                    "deadline_expiry",
                    expired
                    and term_d.get("verified_exited") is True
                    and further_refused,
                    f"{detail}; fired={term_d.get('lifetime', {}).get('fired')}",
                )
            except Exception as e:  # noqa: BLE001
                add(
                    "deadline_expiry",
                    False,
                    f"{type(e).__name__}: {e}\n{traceback.format_exc()[-400:]}",
                )

            # Durable claim reuse refused (same authorisation_id under same root).
            try:
                from atestframework.adapt.amigent.physical_authorisation import (
                    SessionAuthorisation,
                    claim_authorisation_durably,
                )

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
                add("durable_claim_reuse_refused", refused, detail)
            except Exception as e:  # noqa: BLE001
                add(
                    "durable_claim_reuse_refused",
                    False,
                    f"{type(e).__name__}: {e}",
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
