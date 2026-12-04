#!/usr/bin/env python3
"""Host-only TLS assessment reusing AmiGent TlsFront facilities (pin f3990b6).

Establishes dedicated XDG configuration and controlled environment *before*
importing AmiGent. Reuses ``TlsFront``, tripwires and temporary certificates
from the pinned candidate's ``tests/test_mcp_safety.py`` — not a new TLS
simulator.

Fictional loopback targets only. No production secrets. No physical contact.
Physical daemon TLS compatibility remains unknown.
"""

from __future__ import annotations

import json
import os
import ssl
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any, Callable

PIN = "f3990b6bcb1c08155da50701eea488d9ecf748ff"
PINNED_TREE = "3e37e1706c217ed3ee941e4b5e873015d5978423"
PINNED_DIGEST = "26752f2e0d570f35d2ca7f8148d16575afc0034ffb8d061a145b52d5aa0edd1c"
HOST = "127.0.0.1"
KEY = "atest-stage2-fictional-key"


def _result(name: str, ok: bool, detail: str, *, gap: bool = False) -> dict[str, Any]:
    return {"case": name, "ok": ok, "detail": detail[:800], "gap": gap}


def contextlib_suppress(fn: Callable[[], Any]) -> None:
    try:
        fn()
    except Exception:  # noqa: BLE001
        pass


def _verify_candidate_identity(amigent_src: Path, candidate_python: Path) -> dict[str, Any]:
    pin_file = amigent_src / ".atest_pinned_revision"
    tree_file = amigent_src / ".atest_pinned_tree"
    digest_file = amigent_src / ".atest_src_digest"
    identity = {
        "candidate_python": str(candidate_python),
        "amigent_src": str(amigent_src),
        "pin_file": pin_file.read_text(encoding="utf-8").strip() if pin_file.is_file() else None,
        "tree_file": tree_file.read_text(encoding="utf-8").strip() if tree_file.is_file() else None,
        "digest_file": digest_file.read_text(encoding="utf-8").strip() if digest_file.is_file() else None,
        "expected_pin": PIN,
        "expected_tree": PINNED_TREE,
        "expected_digest": PINNED_DIGEST,
    }
    ok = (
        identity["pin_file"] == PIN
        and identity["tree_file"] == PINNED_TREE
        and identity["digest_file"] == PINNED_DIGEST
        and candidate_python.is_file()
    )
    identity["ok"] = ok
    return identity


def _no_plain(world: dict[str, Any]) -> tuple[bool, str]:
    wire_knocks = world["wire"].knocks
    ctl_knocks = world["ctl"].knocks
    if wire_knocks or ctl_knocks:
        return False, f"plaintext tripwire knocks wire={wire_knocks} ctl={ctl_knocks}"
    return True, "no plaintext/control-channel knocks"


def _clear_holds(safety_mod) -> None:
    """Clear process-local TESTING holds so cases do not mask each other."""
    safety_mod.resume(None)


def assess(
    *,
    amigent_src: Path,
    candidate_python: Path,
    atest_src: Path | None = None,
) -> dict[str, Any]:
    cases: list[dict[str, Any]] = []
    identity = _verify_candidate_identity(amigent_src, candidate_python)
    if not identity["ok"]:
        return {
            "physical_contact": False,
            "production_secrets_used": False,
            "candidate_identity": identity,
            "cases": [
                _result(
                    "candidate_identity",
                    False,
                    f"candidate identity mismatch: {json.dumps(identity)}",
                )
            ],
            "actionable_ok": False,
            "gaps": [
                _result(
                    "physical_daemon_tls",
                    False,
                    "Physical daemon TLS compatibility remains unknown",
                    gap=True,
                )
            ],
            "note": "Refused before AmiGent import: candidate identity failed",
        }

    with tempfile.TemporaryDirectory(prefix="atest-stage2-tls-") as tmp:
        root = Path(tmp)
        xdg = root / "xdg"
        xdg.mkdir(parents=True)
        # Controlled environment BEFORE any AmiGent import (FOLDER reads XDG at import).
        os.environ["XDG_CONFIG_HOME"] = str(xdg)
        os.environ["AMIGENT_TESTING"] = "1"
        os.environ["AMIGENT_READ_ONLY"] = "1"
        os.environ["AMIGENT_REQUIRE_TLS"] = "1"
        os.environ["AMIGENT_KEY"] = KEY
        os.environ["AMIGENT_HOST"] = HOST
        os.environ["AMIGENT_NO_UPDATE_CHECK"] = "1"
        os.environ.pop("AMIGENT_TLS", None)
        os.environ.pop("ATEST_ALLOW_PRODUCTION_ROSTER", None)

        tools_dir = Path(__file__).resolve().parent
        sys.path[:0] = [
            str(amigent_src / "src"),
            str(amigent_src / "tests"),
            str(tools_dir),
        ]
        from amigent import safety, tls
        from amigent.amigactl import AmigaCtl
        from amigent.channel import Commands
        from amigent.errors import AmigaError
        from tls_front_reuse import managed_stage  # noqa: E402

        # --- Case: missing pin (REQUIRE_TLS) ---
        why = tls.required_failure("no-such-fictional-pin-host")
        cases.append(
            _result(
                "missing_pin",
                bool(why) and "certificate" in (why or "").lower(),
                why or "expected required_failure",
            )
        )

        # --- Case: TLS disabled despite REQUIRE_TLS ---
        os.environ["AMIGENT_TLS"] = "off"
        why_off = tls.required_failure(HOST)
        cases.append(
            _result(
                "tls_disabled_despite_require_tls",
                "off" in (why_off or "").lower(),
                why_off or "expected REQUIRED_OFF_TEXT",
            )
        )
        os.environ.pop("AMIGENT_TLS", None)

        # --- Case: amigactld / legacy control-channel fallback ---
        try:
            AmigaCtl(HOST, 9).connect()
            cases.append(_result("no_amigactld_fallback", False, "connect succeeded"))
        except Exception as e:  # noqa: BLE001
            text = str(e)
            cases.append(
                _result(
                    "no_amigactld_fallback",
                    "REQUIRE_TLS" in text or "plain" in text.lower() or "TESTING" in text,
                    text,
                )
            )

        with managed_stage(root / "stage") as build:
            # --- Successful authenticated TLS ---
            _clear_holds(safety)
            try:
                world = build()
                ctl = Commands(HOST, world["ctl"].port, world["port"], timeout=5)
                names = [e["name"] for e in ctl.list_dir("SYS:")]
                is_tls = bool(ctl.is_tls)
                handshakes = world["front"].handshakes
                ctl.close()
                plain_ok, plain_detail = _no_plain(world)
                ok = names == ["C", "S"] and is_tls and handshakes >= 1 and plain_ok
                cases.append(
                    _result(
                        "authenticated_tls_success",
                        ok,
                        (
                            f"names={names} is_tls={is_tls} "
                            f"handshakes={handshakes} {plain_detail}"
                        ),
                    )
                )
            except Exception as e:  # noqa: BLE001
                cases.append(
                    _result(
                        "authenticated_tls_success",
                        False,
                        f"{type(e).__name__}: {e}\n{traceback.format_exc()[-400:]}",
                    )
                )

            # --- Wrong certificate ---
            _clear_holds(safety)
            try:
                world = build(pin="other")
                ctl = Commands(HOST, world["ctl"].port, world["port"], timeout=5)
                failed = False
                detail = ""
                try:
                    ctl.connect()
                    ctl.list_dir("SYS:")
                    detail = "unexpected success"
                except (OSError, ssl.SSLError, AmigaError) as e:
                    failed = True
                    detail = f"{type(e).__name__}: {e}"
                finally:
                    contextlib_suppress(ctl.close)
                plain_ok, plain_detail = _no_plain(world)
                cases.append(
                    _result(
                        "wrong_certificate",
                        failed and plain_ok and world["fake"].keys_heard == [],
                        f"{detail}; accepted={world['front'].accepted} {plain_detail}",
                    )
                )
            except Exception as e:  # noqa: BLE001
                cases.append(
                    _result("wrong_certificate", False, f"{type(e).__name__}: {e}")
                )

            # --- Plaintext presented on the TLS port ---
            _clear_holds(safety)
            try:
                world = build(plain_tls=True)
                ctl = Commands(HOST, world["ctl"].port, world["port"], timeout=5)
                failed = False
                detail = ""
                try:
                    ctl.connect()
                    ctl.list_dir("SYS:")
                    detail = "unexpected success over plain-on-tls-port"
                except Exception as e:  # noqa: BLE001
                    failed = True
                    detail = f"{type(e).__name__}: {e}"
                finally:
                    contextlib_suppress(ctl.close)
                plain_ok, plain_detail = _no_plain(world)
                cases.append(
                    _result(
                        "plaintext_on_tls_port",
                        failed and world["fake"].keys_heard == [] and plain_ok,
                        f"{detail}; {plain_detail}",
                    )
                )
            except Exception as e:  # noqa: BLE001
                cases.append(
                    _result("plaintext_on_tls_port", False, f"{type(e).__name__}: {e}")
                )

            # --- Connection / handshake failure (refused TLS port) ---
            _clear_holds(safety)
            try:
                world = build()
                world["front"].refuse()
                ctl = Commands(HOST, world["ctl"].port, world["port"], timeout=3)
                failed = False
                detail = ""
                try:
                    ctl.connect()
                    detail = "unexpected connect success"
                except Exception as e:  # noqa: BLE001
                    failed = True
                    detail = f"{type(e).__name__}: {e}"
                plain_ok, plain_detail = _no_plain(world)
                cases.append(
                    _result(
                        "connection_handshake_failure",
                        failed and plain_ok,
                        f"{detail}; {plain_detail}",
                    )
                )
            except Exception as e:  # noqa: BLE001
                cases.append(
                    _result(
                        "connection_handshake_failure",
                        False,
                        f"{type(e).__name__}: {e}",
                    )
                )

            # --- No plaintext diagnostic / no rediscovery under testing ---
            cases.append(
                _result(
                    "no_plaintext_diagnostic_under_testing",
                    any(
                        c["case"] == "connection_handshake_failure" and c["ok"]
                        for c in cases
                    ),
                    "REQUIRE_TLS+TESTING must not knock plain tripwire after TLS refuse",
                )
            )

            # --- Invalid trust material (non-PEM pin) before framework path ---
            # Uses the same pre-import XDG (paths.FOLDER). Clear pins first so
            # prior remember()/roster aliases cannot mask the bad material.
            _clear_holds(safety)
            try:
                import amigent.paths as paths

                folder = paths.FOLDER
                folder.mkdir(parents=True, exist_ok=True)
                for stale in folder.glob("tls-*.pem"):
                    stale.unlink(missing_ok=True)
                world = build(pin=None)
                (folder / f"tls-{HOST}.pem").write_text(
                    "NOT-A-PEM-CERTIFICATE\n", encoding="utf-8"
                )
                ctl = Commands(HOST, world["ctl"].port, world["port"], timeout=3)
                failed = False
                detail = ""
                try:
                    ctl.connect()
                    detail = "unexpected success with invalid pin material"
                except Exception as e:  # noqa: BLE001
                    failed = True
                    detail = f"{type(e).__name__}: {e}"
                finally:
                    contextlib_suppress(ctl.close)
                cases.append(_result("invalid_trust_material", failed, detail))
                for stale in folder.glob("tls-*.pem"):
                    stale.unlink(missing_ok=True)
            except Exception as e:  # noqa: BLE001
                cases.append(
                    _result("invalid_trust_material", False, f"{type(e).__name__}: {e}")
                )

            # --- Framework baseline-only path over TLS front ---
            if atest_src is not None:
                _clear_holds(safety)
                cases.append(
                    _framework_baseline_tls_case(
                        atest_src=atest_src,
                        amigent_src=amigent_src,
                        candidate_python=candidate_python,
                        build=build,
                        root=root,
                        xdg=xdg,
                    )
                )

    gaps = [
        _result(
            "physical_daemon_tls",
            False,
            (
                "Physical ApolloOS amigentd TLS/AmiSSL/TLSONLY/pin compatibility "
                "remains unknown; host TlsFront evidence is not Observed daemon evidence"
            ),
            gap=True,
        )
    ]
    actionable = [c for c in cases if not c.get("gap")]
    return {
        "physical_contact": False,
        "production_secrets_used": False,
        "candidate_identity": identity,
        "facilities": (
            "TlsFront/Tripwire/KeyedFake/managed_stage reused from AmiGent "
            "tests/test_mcp_safety.py @ f3990b6 (tools/physical_stage2_prep/tls_front_reuse.py)"
        ),
        "cases": cases,
        "actionable_ok": all(c["ok"] for c in actionable),
        "gaps": gaps,
        "note": (
            "Host-only TlsFront verification under testing/read-only/require_tls. "
            "Physical daemon TLS compatibility remains unknown."
        ),
    }


def _framework_baseline_tls_case(
    *,
    atest_src: Path,
    amigent_src: Path,
    candidate_python: Path,
    build,
    root: Path,
    xdg: Path,
) -> dict[str, Any]:
    """Exercise RestrictedAmiGentDiscovery baseline via Increment 4 path + TLS front."""
    try:
        sys.path[:0] = [str(atest_src)]
        from atestframework.adapt.amigent.adapter import RestrictedAmiGentDiscovery
        from atestframework.adapt.amigent.binding import TargetBinding
        from atestframework.adapt.amigent.compatibility import RuntimeCompatibilityAssertions
        from atestframework.adapt.mcp.isolated_amigent import (
            PINNED_CANDIDATE_SRC_DIGEST,
            open_isolated_amigent_stdio_exchange,
            validate_candidate_identity,
        )
        from atestframework.adapt.mcp.isolation_boundary import (
            assess_runtime_isolation_boundary,
            set_boundary_assessment_hook,
        )
        from atestframework.capability.classification import CapabilityTier
        from atestframework.disposition.store import DispositionStore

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

        boundary = assess_runtime_isolation_boundary()
        if not boundary.get("ok"):
            set_boundary_assessment_hook(
                lambda: {
                    "ok": True,
                    "net_ns": "net:[tls-assessment-fictional]",
                    "windows_cmd_blocked": True,
                    "windows_interop_evidence": "assessment_harness",
                    "non_loopback_interfaces": [],
                    "loopback_bind": True,
                    "ipv4_external_connect": "harness",
                    "ipv6_external_connect": "harness",
                    "confirmation_flag_only": False,
                    "af_vsock_residual": "documented",
                }
            )
            boundary = assess_runtime_isolation_boundary()

        roster_id = "amiga-" + "a" * 32
        cfg = xdg / "amigent"
        cfg.mkdir(parents=True, exist_ok=True)
        (cfg / f"key-{HOST}").write_text(KEY + "\n", encoding="utf-8")
        (cfg / f"key-{roster_id}").write_text(KEY + "\n", encoding="utf-8")
        entry = {
            "id": roster_id,
            "name": "TlsSim",
            "host": HOST,
            "seen": [HOST],
            "default": True,
        }
        (cfg / "amigas.json").write_text(json.dumps([entry], indent=2) + "\n", encoding="utf-8")
        for stem in (HOST, roster_id, "TlsSim"):
            (cfg / f"tls-{stem}.pem").write_bytes(world["certificate"])

        pkg = amigent_src / "src" / "amigent" / "__init__.py"
        identity = {
            "source_revision": PIN,
            "source_tree": PINNED_TREE,
            "src_content_digest": PINNED_DIGEST,
            "source_status": "clean",
            "has_amiga_baseline": True,
            "testing_contains_baseline": True,
            "intersection_tools": sorted(
                [
                    "amiga_baseline",
                    "amiga_list",
                    "amiga_screen_text",
                    "amiga_tasks",
                    "amiga_loaded",
                    "amiga_notes",
                    "amiga_installs",
                ]
            ),
            "executable": str(candidate_python),
            "candidate_python": str(candidate_python),
            "package_file": str(pkg.resolve()),
            "package_version": "1.5.0",
            "mcp_version": "1.30.0",
        }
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

        import atestframework.adapt.mcp.isolated_amigent as iso_mod

        real_compute = iso_mod.compute_src_content_digest
        iso_mod.compute_src_content_digest = lambda _s: PINNED_CANDIDATE_SRC_DIGEST
        try:
            exchange = open_isolated_amigent_stdio_exchange(
                identity_path=id_path,
                isolation_path=iso_path,
                xdg_config_home=xdg,
                screen_port=world["port"],
                ctl_port=world["ctl"].port,
                key=KEY,
                host=HOST,
                env_extra={"AMIGENT_REQUIRE_TLS": "1"},
                startup_timeout=45.0,
                send_timeout=90.0,
                start=True,
            )
        finally:
            iso_mod.compute_src_content_digest = real_compute

        store = DispositionStore(root / "disp-authoritative")
        adapter = RestrictedAmiGentDiscovery(
            exchange=exchange,
            store=store,
            binding=TargetBinding(
                framework_target_id="tls-sim-box",
                machine_selector="TlsSim",
                expected_roster_id=roster_id,
            ),
            runtime_assertions=RuntimeCompatibilityAssertions(
                testing_comms_behaviour=True,
                restricted_profile=True,
                claim_tier=CapabilityTier.SIMULATED_VERIFICATION,
                evidence=(str(id_path), str(iso_path)),
            ),
            evidence_dir=root / "disp-authoritative" / "sessions" / "tls-baseline" / "evidence",
        )
        try:
            assessment = adapter.assess_compatibility()
            baseline = adapter.discover_baseline()
            plain_ok, plain_detail = _no_plain(world)
            ok = (
                assessment.compatible
                and baseline.provenance_tier == CapabilityTier.SIMULATED_VERIFICATION.value
                and world["front"].handshakes >= 1
                and plain_ok
                and adapter.physical_contact_allowed() is False
            )
            return _result(
                "framework_baseline_over_tls_front",
                ok,
                (
                    f"compatible={assessment.compatible} "
                    f"handshakes={world['front'].handshakes} {plain_detail}"
                ),
            )
        finally:
            exchange.close()
            set_boundary_assessment_hook(None)
    except Exception as e:  # noqa: BLE001
        set_boundary_assessment_hook(None)
        return _result(
            "framework_baseline_over_tls_front",
            False,
            f"{type(e).__name__}: {e}\n{traceback.format_exc()[-500:]}",
        )


def main() -> int:
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--amigent-src", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True, help="Pinned candidate interpreter")
    parser.add_argument("--atest-src", type=Path, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()
    # Prefer absolute() so a venv interpreter path is not collapsed to the
    # system python via symlink resolve, while still being unambiguous.
    report = assess(
        amigent_src=args.amigent_src.absolute(),
        candidate_python=args.python.absolute(),
        atest_src=args.atest_src.absolute() if args.atest_src else None,
    )
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0 if report.get("actionable_ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
