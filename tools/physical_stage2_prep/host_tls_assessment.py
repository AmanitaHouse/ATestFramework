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
import subprocess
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
EXPECTED_PACKAGE_VERSION = "1.5.0"
EXPECTED_MCP_VERSION = "1.30.0"
EXPECTED_TOOLS = {
    "amiga_baseline",
    "amiga_list",
    "amiga_screen_text",
    "amiga_tasks",
    "amiga_loaded",
    "amiga_notes",
    "amiga_installs",
}
OP_CMD_CHANNEL = 20
OP_EXEC = 21
OP_SYSINFO = 30
OP_VOLUMES = 31
OP_COMPRESS = 34
OP_NOTE = 37
PERMITTED_BASELINE_OPS = {OP_CMD_CHANNEL, OP_SYSINFO, OP_VOLUMES, OP_COMPRESS}


def _result(name: str, ok: bool, detail: str, *, gap: bool = False) -> dict[str, Any]:
    return {"case": name, "ok": ok, "detail": detail[:1200], "gap": gap}


def contextlib_suppress(fn: Callable[[], Any]) -> None:
    try:
        fn()
    except Exception:  # noqa: BLE001
        pass


def sanitise_tls_report(obj: Any) -> Any:
    """Strip host-local paths from published TLS evidence."""
    text = json.dumps(obj)
    # Longest / most specific markers first.
    for old, new in (
        ("D:\\\\Development\\\\per\\\\ATestFramework", "<REPO>"),
        ("D:/Development/per/ATestFramework", "<REPO>"),
        ("/mnt/d/Development/per/ATestFramework", "<REPO>"),
        ("/home/ami/atestframework-inc4-venv/bin/python", "<CANDIDATE_PYTHON>"),
        ("/home/ami/atestframework-inc4-venv", "<CANDIDATE_VENV>"),
        ("/home/ami/atestframework-inc4-candidate", "<CANDIDATE_SRC>"),
        ("/home/ami/", "<HOST>/"),
    ):
        text = text.replace(old, new)
    text = text.replace("D:\\\\", "<HOST>\\\\").replace("D:/", "<HOST>/")
    try:
        text = text.replace(str(Path.home()).replace("\\", "/"), "<HOST>")
    except OSError:
        pass
    return json.loads(text)


def require_tls_assessment_isolation() -> dict[str, Any]:
    """Require a live Increment 4 isolation boundary. Never invent success.

    Refuses when the current process is not inside a verified boundary.
    Does not install fictional boundary hooks.
    """
    from atestframework.adapt.mcp.isolation_boundary import (
        assess_runtime_isolation_boundary,
        require_current_isolation,
    )

    boundary = assess_runtime_isolation_boundary()
    if not boundary.get("ok"):
        raise PermissionError(
            "TLS assessment refused: current isolation boundary not established "
            f"({boundary.get('error') or boundary})"
        )
    return require_current_isolation()


def require_tls_assessment_src_digest(amigent_src: Path) -> str:
    """Recompute live candidate src digest; pin files alone are insufficient."""
    from atestframework.adapt.mcp.isolated_amigent import require_live_candidate_digest

    return require_live_candidate_digest(amigent_src)


def probe_candidate_for_tls_assessment(
    *,
    candidate_python: Path,
    amigent_src: Path,
    xdg_config_home: Path,
    atest_src: Path,
) -> dict[str, Any]:
    """Probe via the actual candidate interpreter under verified isolation.

    Mirrors Increment 4 ``probe_identity``: live isolation, live src digest,
    interpreter-imported package path/version and MCP version.
    """
    sys.path[:0] = [str(atest_src)]
    from atestframework.adapt.mcp.isolated_amigent import PINNED_CANDIDATE_TREE

    require_tls_assessment_isolation()
    digest = require_tls_assessment_src_digest(amigent_src)
    tree_file = amigent_src / ".atest_pinned_tree"
    tree = (
        tree_file.read_text(encoding="utf-8").strip()
        if tree_file.is_file()
        else PINNED_CANDIDATE_TREE
    )
    if tree != PINNED_TREE:
        raise PermissionError(f"source_tree mismatch: {tree}")

    src_pkg = amigent_src / "src"
    script = r"""
import importlib.metadata, json, sys
from pathlib import Path
print(json.dumps({
    "package_version": __import__("amigent").__version__,
    "package_file": str(Path(__import__("amigent").__file__).resolve()),
    "mcp_version": importlib.metadata.version("mcp"),
    "python": sys.version,
    "has_amiga_baseline": hasattr(__import__("amigent.server", fromlist=["amiga_baseline"]), "amiga_baseline"),
    "intersection_tools": sorted(
        __import__("amigent.server", fromlist=["READ_ONLY_TOOLS"]).READ_ONLY_TOOLS
        & __import__("amigent.server", fromlist=["TESTING_TOOLS"]).TESTING_TOOLS
    ),
    "testing_contains_baseline": "amiga_baseline" in __import__(
        "amigent.server", fromlist=["TESTING_TOOLS"]
    ).TESTING_TOOLS,
}))
"""
    env = {k: v for k, v in os.environ.items() if not k.startswith("AMIGENT_")}
    env["PYTHONPATH"] = str(src_pkg)
    env["XDG_CONFIG_HOME"] = str(xdg_config_home)
    env["AMIGENT_TESTING"] = "1"
    env["AMIGENT_READ_ONLY"] = "1"
    env["AMIGENT_HOST"] = HOST
    env["AMIGENT_NO_UPDATE_CHECK"] = "1"
    invoke = str(Path(candidate_python).absolute())
    proc = subprocess.run(
        [invoke, "-c", script],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"identity probe failed: {proc.stderr or proc.stdout}")
    data = json.loads(proc.stdout.strip().splitlines()[-1])
    tools = set(data.get("intersection_tools") or [])
    if tools != EXPECTED_TOOLS:
        raise PermissionError(f"intersection tools mismatch: {sorted(tools)}")
    if data.get("package_version") != EXPECTED_PACKAGE_VERSION:
        raise PermissionError(
            f"package_version {data.get('package_version')!r} != {EXPECTED_PACKAGE_VERSION!r}"
        )
    if data.get("mcp_version") != EXPECTED_MCP_VERSION:
        raise PermissionError(
            f"mcp_version {data.get('mcp_version')!r} != {EXPECTED_MCP_VERSION!r}"
        )
    pkg = Path(data["package_file"]).resolve()
    if not str(pkg).startswith(str((amigent_src / "src").resolve())):
        raise PermissionError(f"imported package not from candidate src: {pkg}")
    data.update(
        {
            "source_revision": PIN,
            "source_tree": tree,
            "src_content_digest": digest,
            "source_status": "clean",
            "executable": invoke,
            "candidate_python": invoke,
            "independently_probed_via_candidate_interpreter_subprocess": True,
            "live_src_digest_recomputed": True,
            "live_isolation_required": True,
        }
    )
    return data


def _verify_candidate_identity(amigent_src: Path, candidate_python: Path) -> dict[str, Any]:
    """Preliminary pin-file check. Live digest/interpreter probe is separate."""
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
        "note": (
            "Pin/tree/digest files are preliminary only; framework TLS path "
            "recomputes live src digest and probes the candidate interpreter"
        ),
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

    if atest_src is None:
        return {
            "physical_contact": False,
            "production_secrets_used": False,
            "candidate_identity": identity,
            "cases": [
                _result(
                    "atest_src_required",
                    False,
                    "atest_src required so outer isolation/digest gates run before AmiGent import",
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
            "note": "Refused before AmiGent import: atest_src missing",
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

        # Outer gates: live isolation + live candidate identity BEFORE AmiGent import.
        sys.path[:0] = [str(atest_src)]
        try:
            outer_boundary = require_tls_assessment_isolation()
            live_probe = probe_candidate_for_tls_assessment(
                candidate_python=candidate_python,
                amigent_src=amigent_src,
                xdg_config_home=xdg,
                atest_src=atest_src,
            )
            identity["live_probe"] = {
                "src_content_digest": live_probe.get("src_content_digest"),
                "package_version": live_probe.get("package_version"),
                "mcp_version": live_probe.get("mcp_version"),
                "package_file": live_probe.get("package_file"),
                "live_src_digest_recomputed": True,
                "live_isolation_required": True,
                "outer_net_ns": outer_boundary.get("net_ns"),
            }
            identity["live_ok"] = True
        except Exception as e:  # noqa: BLE001
            return {
                "physical_contact": False,
                "production_secrets_used": False,
                "candidate_identity": identity,
                "cases": [
                    _result(
                        "outer_isolation_or_identity",
                        False,
                        f"{type(e).__name__}: {e}",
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
                "note": "Refused before AmiGent import: outer isolation/identity failed",
            }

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
            "Framework baseline path uses intact Increment 4 admission "
            "(live isolation + live src digest; no fictional boundary or digest patch). "
            "Physical daemon TLS compatibility remains unknown."
        ),
        "admission_integrity": {
            "digest_patch_used": False,
            "fictional_boundary_hook_used": False,
            "live_isolation_required": True,
            "live_src_digest_required": True,
            "outer_gates_before_amigent_import": True,
            "provider_exit_verified": True,
        },
    }


def _opcode_ok(counts: dict[int, int]) -> bool:
    if any(op in counts for op in (OP_EXEC, OP_NOTE)):
        return False
    return set(counts).issubset(PERMITTED_BASELINE_OPS) if counts else True


def _framework_baseline_tls_case(
    *,
    atest_src: Path,
    amigent_src: Path,
    candidate_python: Path,
    build,
    root: Path,
    xdg: Path,
) -> dict[str, Any]:
    """Exercise RestrictedAmiGentDiscovery baseline via Increment 4 path + TLS front.

    Uses intact admission: live isolation and live src digest. Does not patch
    ``compute_src_content_digest`` or install fictional boundary hooks.
    """
    exchange = None
    try:
        sys.path[:0] = [str(atest_src)]
        from atestframework.adapt.amigent.adapter import RestrictedAmiGentDiscovery
        from atestframework.adapt.amigent.binding import TargetBinding
        from atestframework.adapt.amigent.compatibility import RuntimeCompatibilityAssertions
        from atestframework.adapt.mcp.isolated_amigent import (
            open_isolated_amigent_stdio_exchange,
            validate_candidate_identity,
        )
        from atestframework.capability.classification import CapabilityTier
        from atestframework.disposition.store import DispositionStore

        # Live isolation before any provider import/execution.
        boundary = require_tls_assessment_isolation()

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

        identity = probe_candidate_for_tls_assessment(
            candidate_python=candidate_python,
            amigent_src=amigent_src,
            xdg_config_home=xdg,
            atest_src=atest_src,
        )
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

        # Intact admission — open_isolated_amigent_stdio_exchange recomputes digest.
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

        store = DispositionStore(root / "disp-authoritative")
        binding = TargetBinding(
            framework_target_id="tls-sim-box",
            machine_selector="TlsSim",
            expected_roster_id=roster_id,
        )
        adapter = RestrictedAmiGentDiscovery(
            exchange=exchange,
            store=store,
            binding=binding,
            runtime_assertions=RuntimeCompatibilityAssertions(
                testing_comms_behaviour=True,
                restricted_profile=True,
                claim_tier=CapabilityTier.SIMULATED_VERIFICATION,
                evidence=(str(id_path), str(iso_path)),
            ),
            evidence_dir=root / "disp-authoritative" / "sessions" / "tls-baseline" / "evidence",
        )
        assessment = adapter.assess_compatibility()
        baseline = adapter.discover_baseline()
        plain_ok, plain_detail = _no_plain(world)
        opcodes = {int(k): v for k, v in (getattr(fake, "counts", {}) or {}).items()}
        opcodes_ok = _opcode_ok(opcodes)
        roster_ok = (
            baseline.target is not None and baseline.target.target_id == roster_id
        )
        run_dirs = list(store.runs.glob("*")) if hasattr(store, "runs") else []
        persisted = any((rd / "result.json").is_file() for rd in run_dirs)
        recovery = adapter.automatic_recovery_action_counts()
        no_recovery = all(recovery.get(k, 0) == 0 for k in (
            "retries", "reconnects", "fallback_transports", "post_loss_probes"
        ))

        exchange.close()
        transport = getattr(exchange, "transport", None)
        if transport is not None and hasattr(transport, "verify_terminated"):
            term = transport.verify_terminated()
        else:
            code = transport.poll() if transport is not None else None
            term = {"verified_exited": code is not None, "returncode": code}
        exchange = None
        provider_exited = bool(term.get("verified_exited"))

        ok = (
            assessment.compatible
            and baseline.provenance_tier == CapabilityTier.SIMULATED_VERIFICATION.value
            and world["front"].handshakes >= 1
            and plain_ok
            and opcodes_ok
            and roster_ok
            and persisted
            and no_recovery
            and provider_exited
            and adapter.physical_contact_allowed() is False
            and identity.get("live_src_digest_recomputed") is True
        )
        detail = {
            "compatible": assessment.compatible,
            "handshakes": world["front"].handshakes,
            "opcodes": {str(k): v for k, v in sorted(opcodes.items())},
            "opcodes_permitted": opcodes_ok,
            "tripwires": plain_detail,
            "roster_id": baseline.target.target_id if baseline.target else None,
            "expected_roster_id": roster_id,
            "persisted_baseline": persisted,
            "provider_terminated": provider_exited,
            "provider_termination": term,
            "recovery": recovery,
            "live_digest": identity.get("src_content_digest"),
            "package_version": identity.get("package_version"),
            "mcp_version": identity.get("mcp_version"),
            "admission_bypasses": False,
        }
        return _result(
            "framework_baseline_over_tls_front",
            ok,
            json.dumps(detail, sort_keys=True),
        )
    except Exception as e:  # noqa: BLE001
        if exchange is not None:
            contextlib_suppress(exchange.close)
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
    report = sanitise_tls_report(report)
    text = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0 if report.get("actionable_ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
