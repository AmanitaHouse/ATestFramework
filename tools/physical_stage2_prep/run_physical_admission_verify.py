#!/usr/bin/env python3
"""Host-simulated restricted physical admission against TlsFront (no physical contact).

Must run inside Increment 4 isolation. Uses fictional registration, preflight and
authorisation. Corrects outer TLS gates and verifies provider process exit.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

HOST = "127.0.0.1"
# Must match tls_front_reuse.KEY / KeyedFake.
KEY = "atest-stage2-fictional-key"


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

    # Import assessment helpers (outer gates) before AmiGent.
    tools = Path(__file__).resolve().parent
    sys.path[:0] = [str(tools)]
    from host_tls_assessment import (  # noqa: E402
        PIN,
        PINNED_DIGEST,
        probe_candidate_for_tls_assessment,
        require_tls_assessment_isolation,
        sanitise_tls_report,
    )

    report: dict = {
        "physical_contact": False,
        "contact_mode": "host_simulated_tls",
        "cases": [],
    }

    def add(name: str, ok: bool, detail: str) -> None:
        report["cases"].append({"case": name, "ok": ok, "detail": detail[:1000]})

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

        # AmiGent/TlsFront only after outer gates.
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

        with managed_stage(root / "stage") as build:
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
            cfg = xdg / "amigent"
            cfg.mkdir(parents=True, exist_ok=True)
            (cfg / f"key-{HOST}").write_text(KEY + "\n", encoding="utf-8")
            (cfg / f"key-{roster_id}").write_text(KEY + "\n", encoding="utf-8")
            entry = {
                "id": roster_id,
                "name": "PhysSim",
                "host": HOST,
                "seen": [HOST],
                "default": True,
            }
            (cfg / "amigas.json").write_text(
                json.dumps([entry], indent=2) + "\n", encoding="utf-8"
            )
            for stem in (HOST, roster_id, "PhysSim"):
                (cfg / f"tls-{stem}.pem").write_bytes(world["certificate"])

            validate_candidate_identity(identity)
            id_path = root / "identity.json"
            iso_path = root / "isolation.json"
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

            auth_root = root / "authoritative"
            reg = PhysicalRegistrationStore(auth_root)
            binding = PhysicalTargetBinding(
                framework_target_id="fictional-phys-1",
                amigent_roster_id=roster_id,
                machine_selector="PhysSim",
                network_endpoint=f"{HOST}:{world['port']}",
                tls_peer_identity=f"tls-pin:{PIN[:12]}",
                operator_hardware_identity="operator-label:fictional-desk",
                status="host_verified",
                notes=("host_simulated_tls only",),
            )
            reg.register(binding)
            preflight = fictional_complete_preflight(
                framework_target_id=binding.framework_target_id
            )
            digest = str(identity["src_content_digest"])
            auth = mint_fictional_host_authorisation(
                binding=binding,
                preflight=preflight,
                runtime_identity_digest=digest,
                authoritative_root=auth_root,
                session_id="sess-sim-1",
            )

            session = None
            try:
                session = open_restricted_physical_admission_session(
                    registration=reg,
                    binding=binding,
                    authorisation=auth,
                    preflight=preflight,
                    identity_path=id_path,
                    isolation_path=iso_path,
                    xdg_config_home=xdg,
                    screen_port=world["port"],
                    ctl_port=world["ctl"].port,
                    key=KEY,
                    runtime_identity_digest=digest,
                )
                baseline = session.discover_baseline_once()
                try:
                    session.discover_baseline_once()
                    add("second_baseline_refused", False, "second call unexpectedly allowed")
                except PermissionError as e:
                    add("second_baseline_refused", True, str(e))
                term = session.close()
                add(
                    "authenticated_baseline_success",
                    baseline.provenance_tier == "simulated_verification"
                    and world["front"].handshakes >= 1
                    and term.get("verified_exited") is True
                    and world["wire"].knocks == 0
                    and world["ctl"].knocks == 0,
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
                    f"{type(e).__name__}: {e}\n{traceback.format_exc()[-400:]}",
                )

            # Wrong certificate case (separate stage).
            try:
                world2 = build(pin="other")
                # Expect provider/tools failure — open a Commands-level check via
                # a second auth would be heavy; record TlsFront wrong-pin refusal
                # using AmiGent Commands under REQUIRE_TLS.
                from amigent.channel import Commands
                from amigent.errors import AmigaError

                ctl = Commands(HOST, world2["ctl"].port, world2["port"], timeout=5)
                failed = False
                detail = ""
                try:
                    ctl.connect()
                    ctl.list_dir("SYS:")
                    detail = "unexpected success"
                except (OSError, AmigaError) as e:
                    failed = True
                    detail = str(e)
                finally:
                    try:
                        ctl.close()
                    except Exception:  # noqa: BLE001
                        pass
                add(
                    "wrong_certificate",
                    failed and world2["wire"].knocks == 0,
                    detail,
                )
            except Exception as e:  # noqa: BLE001
                add("wrong_certificate", False, f"{type(e).__name__}: {e}")

    report["actionable_ok"] = all(c["ok"] for c in report["cases"])
    report["pin"] = PIN
    report["expected_digest"] = PINNED_DIGEST
    out = sanitise_tls_report(report)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0 if out["actionable_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
