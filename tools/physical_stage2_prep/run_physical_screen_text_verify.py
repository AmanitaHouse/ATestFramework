#!/usr/bin/env python3
"""Isolated TLS FakeAmiga rehearsal for Stage 2 defaults-only amiga_screen_text.

Exercises actual provider launch, TLS exchange and TEXT opcode 32 under the
existing Increment 4 isolation + admission path. No physical contact.
Public fixture output redacts screen-content bodies.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

HOST = "127.0.0.1"
KEY = "atest-stage2-fictional-key"
OP_TEXT = 32
OP_DIR = 24
OP_EXEC = 21
OP_NOTE = 37
# CHANNEL/SYSINFO/VOLUMES/COMPRESS/TEXT — no DIR unless residual connect already characterised
PERMITTED_SCREEN_OPS = frozenset({20, 30, 31, 34, OP_TEXT})

# Recording active, no windows → AmiGent "no text recorded on the front screen…"
WIRE_EMPTY = "I\t5\t0\t0\t0\n"
# Recording + one window + one row (synthetic; fixture redacts rendered text).
# Includes a privacy canary that must never appear in public fixture outcomes.
SCREEN_TEXT_CANARY = "ATEST_SCREEN_TEXT_CANARY_7f3c9e2a"
WIRE_POPULATED = (
    "I\t5\t0\t0\t0\n"
    "W\t1\t10\t10\t200\t100\ta\tShell\n"
    f"L\t1\t20\t30\t80\t10\tSyntheticShellPrompt {SCREEN_TEXT_CANARY}\n"
)


def _fp(material: bytes) -> str:
    return "sha256:" + hashlib.sha256(material).hexdigest()


def _opcode_ok(counts: dict[int, int]) -> bool:
    if any(op in counts for op in (OP_EXEC, OP_NOTE, OP_DIR)):
        return False
    return set(counts).issubset(PERMITTED_SCREEN_OPS) if counts else False


def _harness_failure_outcome(exc: BaseException) -> dict:
    """Safe structured fields when the rehearsal harness itself fails."""
    return {
        "case_harness_failed": True,
        "failure_observed": True,
        "failure_exception_type": type(exc).__name__,
        "public_failure_category": "screen_text_unknown_failure",
        "public_failure_message": (
            "restricted amiga_screen_text failed: "
            "screen_text_unknown_failure "
            "(screen content redacted from ordinary diagnostics)"
        ),
    }


def _public_failure_fields(exc: BaseException) -> dict:
    """Explicit safe structured failure fields (no free-form provider text)."""
    from atestframework.adapt.amigent.adapter import (  # noqa: PLC0415
        RestrictedAdapterError,
    )
    from atestframework.adapt.amigent.screen_text_privacy import (  # noqa: PLC0415
        PUBLIC_FAILURE_CATEGORIES,
        public_failure_category_from_classification,
        public_failure_message,
    )

    category = "screen_text_unknown_failure"
    if isinstance(exc, RestrictedAdapterError) and exc.classification is not None:
        category = public_failure_category_from_classification(exc.classification)
    elif isinstance(exc, RestrictedAdapterError):
        text = str(exc)
        for candidate in PUBLIC_FAILURE_CATEGORIES:
            if candidate in text:
                category = candidate
                break
    return {
        "failure_observed": True,
        "failure_exception_type": type(exc).__name__,
        "public_failure_category": category,
        "public_failure_message": public_failure_message(category),
    }


def _redact_outcome(outcome: dict) -> dict:
    """Publish only explicitly allowlisted safe structured fields (R80)."""
    from atestframework.adapt.amigent.screen_text_privacy import (  # noqa: PLC0415
        contains_screen_text_canary,
        publish_screen_text_fixture_outcome,
    )

    out = publish_screen_text_fixture_outcome(outcome)
    if contains_screen_text_canary(out):
        raise RuntimeError(
            "screen-text canary escaped into public fixture outcome after publish"
        )
    return out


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
        probe_candidate_for_tls_assessment,
        require_tls_assessment_isolation,
        sanitise_tls_report,
    )

    report: dict = {
        "physical_contact": False,
        "contact_mode": "physical",
        "path_verification": True,
        "operation": "amiga_screen_text",
        "permitted_arguments": {
            "find": "",
            "window": "",
            "hidden": False,
            "x": 0,
            "y": 0,
            "width": 0,
            "height": 0,
        },
        "privacy": "screen_content_redacted_in_fixture",
        "cases": [],
    }

    def add(name: str, ok: bool, outcome: dict) -> None:
        report["cases"].append(
            {"case": name, "ok": ok, "outcome": _redact_outcome(outcome)}
        )

    with tempfile.TemporaryDirectory(prefix="atest-phys-st-") as tmp:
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
            add("outer_gates", False, _harness_failure_outcome(e))
            report["actionable_ok"] = False
            args.out.write_text(
                json.dumps(sanitise_tls_report(report), indent=2, sort_keys=True) + "\n",
                encoding="utf-8",
            )
            print(json.dumps(report, indent=2))
            return 1

        sys.path[:0] = [str(amigent_src / "src"), str(amigent_src / "tests"), str(tools)]
        from tls_front_reuse import managed_stage  # noqa: E402

        from atestframework.adapt.amigent.screen_text_admission import (  # noqa: E402
            assess_amiga_screen_text_arguments,
            canonical_screen_text_contract_arguments,
        )
        from atestframework.adapt.amigent.physical_admission import (  # noqa: E402
            open_restricted_physical_admission_session,
        )
        from atestframework.adapt.amigent.physical_authorisation import (  # noqa: E402
            mint_simulated_physical_path_authorisation,
        )
        from atestframework.adapt.amigent.physical_binding import (  # noqa: E402
            PhysicalTargetBinding,
        )
        from atestframework.adapt.amigent.physical_preflight import (  # noqa: E402
            fictional_complete_preflight,
        )
        from atestframework.adapt.amigent.physical_registration import (  # noqa: E402
            PhysicalRegistrationStore,
        )
        from atestframework.adapt.mcp.isolated_amigent import (  # noqa: E402
            validate_candidate_identity,
        )
        from atestframework.adapt.mcp.physical_launch import (  # noqa: E402
            is_authorised_restricted_physical_exchange,
        )
        from atestframework.persist import atomic_write_json  # noqa: E402

        add(
            "refuse_find_filter",
            not assess_amiga_screen_text_arguments(
                {**canonical_screen_text_contract_arguments(), "find": "x", "machine": "PhysST"}
            ).admitted,
            {"admission_refused": True},
        )
        add(
            "refuse_hidden_true",
            not assess_amiga_screen_text_arguments(
                {
                    **canonical_screen_text_contract_arguments(),
                    "hidden": True,
                    "machine": "PhysST",
                }
            ).admitted,
            {"admission_refused": True},
        )
        add(
            "refuse_bool_as_int",
            not assess_amiga_screen_text_arguments(
                {
                    **canonical_screen_text_contract_arguments(),
                    "x": False,
                    "machine": "PhysST",
                }
            ).admitted,
            {"admission_refused": True},
        )

        def _prepare_xdg(cert: bytes, roster_id: str, name: str = "PhysST") -> None:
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

        def _open_st_session(
            *,
            auth_root: Path,
            world: dict,
            identity: dict,
            session_id: str,
            authorisation_id: str,
            cert: bytes,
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
                framework_target_id="fictional-phys-st-1",
                amigent_roster_id=roster_id,
                machine_selector="PhysST",
                network_endpoint=f"{HOST}:{world['port']}",
                tls_peer_identity=fp,
                operator_hardware_identity="operator-label:fictional-st",
                status="host_verified",
                notes=("path_verification FakeAmiga screen_text rehearsal only",),
            )
            atomic_write_json(
                auth_root / "registration" / f"{binding.framework_target_id}.json",
                binding.to_dict(),
            )
            preflight = fictional_complete_preflight(
                framework_target_id=binding.framework_target_id
            )
            auth = mint_simulated_physical_path_authorisation(
                binding=binding,
                preflight=preflight,
                runtime_identity=identity,
                authoritative_root=auth_root,
                session_id=session_id,
                authorisation_id=authorisation_id,
                tls_pin_material=cert,
                permitted_operation="amiga_screen_text",
                permitted_arguments=canonical_screen_text_contract_arguments(),
                operation_class="readonly_discovery",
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
            return session, world, binding, auth

        def _close_outcome(session, world, *, failure_fields=None, label=None) -> dict:
            term = {}
            close_failed = False
            close_exception_type = None
            if session is not None and not session._closed:
                try:
                    term = session.close()
                except Exception as e:  # noqa: BLE001
                    # Type only — never embed close exception text in public trees.
                    close_failed = True
                    close_exception_type = type(e).__name__
                    term = dict(getattr(session, "provider_termination", {}) or {})
            elif session is not None:
                term = dict(session.provider_termination)
            further_refused = None
            if session is not None:
                try:
                    session.discover_screen_text_once()
                    further_refused = False
                except PermissionError:
                    further_refused = True
                except Exception:  # noqa: BLE001
                    further_refused = True
            fd = term.get("final_disposition") or {}
            opcodes = {
                int(k): v
                for k, v in (getattr(world.get("fake"), "counts", {}) or {}).items()
            }
            outcome = {
                "label": label,
                "disposition": {
                    "fully_complete": fd.get("fully_complete"),
                    "exclusion_retained": fd.get("exclusion_retained"),
                    "successful_baseline_collection": fd.get(
                        "successful_baseline_collection"
                    ),
                    "autonomous_discovery": fd.get("autonomous_discovery"),
                    "is_verified_operational_baseline": fd.get(
                        "is_verified_operational_baseline"
                    ),
                    "permitted_operation": fd.get("permitted_operation"),
                },
                "opcodes": {str(k): v for k, v in sorted(opcodes.items())},
                "opcodes_ok": _opcode_ok(opcodes),
                "text_seen": opcodes.get(OP_TEXT, 0) >= 1,
                "handshakes": getattr(world.get("front"), "handshakes", None),
                "plaintext_knocks": getattr(world.get("wire"), "knocks", None),
                "provider_termination": {
                    "verified_exited": term.get("verified_exited"),
                    "returncode": term.get("returncode"),
                    "is_target_recovery": term.get("is_target_recovery"),
                },
                "further_request_refused": further_refused,
                "close_failed": close_failed,
            }
            if close_exception_type is not None:
                outcome["close_exception_type"] = close_exception_type
            if failure_fields:
                outcome.update(failure_fields)
            return outcome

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
            "text": "1",
        }

        with managed_stage(root / "stage") as build:
            # --- Successful empty TEXT ---
            session = None
            try:
                world = build()
                world["fake"].info = dict(rich_info)
                world["fake"].volume_lines = ["RAM Disk:\t1024\t2048\t3072\t512"]
                world["fake"].screen_text_wire = WIRE_EMPTY
                _prepare_xdg(world["certificate"], roster_id)
                session, world, _binding, auth_e = _open_st_session(
                    auth_root=root / "authoritative-empty",
                    world=world,
                    identity=identity,
                    session_id="sess-st-empty",
                    authorisation_id="auth-st-empty",
                    cert=world["certificate"],
                )
                is_phys = is_authorised_restricted_physical_exchange(
                    session._exchange  # noqa: SLF001
                )
                capture = session.discover_screen_text_once()
                outcome = _close_outcome(session, world, label="empty_success")
                outcome["collection_kind"] = getattr(capture, "collection_kind", None)
                outcome["empty_text"] = bool(getattr(capture, "empty_text", None))
                outcome["public_summary"] = (
                    capture.public_summary()
                    if hasattr(capture, "public_summary")
                    else {}
                )
                outcome["path_verification"] = bool(auth_e.path_verification)
                outcome["restricted_physical_exchange"] = bool(is_phys)
                add(
                    "empty_screen_text_success",
                    bool(
                        outcome["collection_kind"] == "successful_empty"
                        and outcome["empty_text"] is True
                        and outcome["text_seen"]
                        and outcome["opcodes_ok"]
                        and outcome["handshakes"] >= 1
                        and outcome["plaintext_knocks"] == 0
                        and outcome["provider_termination"]["verified_exited"] is True
                        and outcome["disposition"]["fully_complete"] is True
                        and outcome["disposition"]["is_verified_operational_baseline"]
                        is False
                        and outcome["further_request_refused"] is True
                        and outcome["path_verification"] is True
                        and outcome["restricted_physical_exchange"] is True
                    ),
                    outcome,
                )
            except Exception as e:  # noqa: BLE001
                add(
                    "empty_screen_text_success",
                    False,
                    {
                        **_close_outcome(
                            session,
                            world if "world" in locals() else {},
                            label="empty_success",
                        ),
                        **_harness_failure_outcome(e),
                    },
                )

            # --- Populated TEXT ---
            session_p = None
            try:
                world_p = build()
                world_p["fake"].info = dict(rich_info)
                world_p["fake"].volume_lines = ["RAM Disk:\t1024\t2048\t3072\t512"]
                world_p["fake"].screen_text_wire = WIRE_POPULATED
                _prepare_xdg(world_p["certificate"], roster_id)
                session_p, world_p, _, auth_p = _open_st_session(
                    auth_root=root / "authoritative-pop",
                    world=world_p,
                    identity=identity,
                    session_id="sess-st-pop",
                    authorisation_id="auth-st-pop",
                    cert=world_p["certificate"],
                )
                is_phys_p = is_authorised_restricted_physical_exchange(
                    session_p._exchange  # noqa: SLF001
                )
                capture_p = session_p.discover_screen_text_once()
                outcome = _close_outcome(session_p, world_p, label="populated")
                outcome["collection_kind"] = getattr(capture_p, "collection_kind", None)
                outcome["empty_text"] = bool(getattr(capture_p, "empty_text", None))
                outcome["window_header_count"] = getattr(
                    capture_p, "window_header_count", None
                )
                outcome["row_line_count"] = getattr(capture_p, "row_line_count", None)
                outcome["char_count"] = getattr(capture_p, "char_count", None)
                outcome["public_summary"] = (
                    capture_p.public_summary()
                    if hasattr(capture_p, "public_summary")
                    else {}
                )
                outcome["path_verification"] = bool(auth_p.path_verification)
                outcome["restricted_physical_exchange"] = bool(is_phys_p)
                # Confirm local text existed but do not publish it.
                local_raw = getattr(capture_p, "raw_text", "") or ""
                local_has_text = bool(
                    "SyntheticShellPrompt" in local_raw and SCREEN_TEXT_CANARY in local_raw
                )
                public_blob = json.dumps(outcome, sort_keys=True)
                canary_public = SCREEN_TEXT_CANARY in public_blob
                add(
                    "populated_screen_text_success",
                    bool(
                        outcome["collection_kind"] == "successful_non_empty"
                        and outcome["empty_text"] is False
                        and local_has_text
                        and not canary_public
                        and (outcome["window_header_count"] or 0) >= 1
                        and outcome["text_seen"]
                        and outcome["opcodes_ok"]
                        and outcome["provider_termination"]["verified_exited"] is True
                        and outcome["disposition"]["fully_complete"] is True
                        and outcome["further_request_refused"] is True
                        and outcome["path_verification"] is True
                        and outcome["restricted_physical_exchange"] is True
                    ),
                    outcome,
                )
            except Exception as e:  # noqa: BLE001
                add(
                    "populated_screen_text_success",
                    False,
                    _harness_failure_outcome(e),
                )

            # --- Unsupported / empty wire (NOTEXT-equivalent) holds ---
            session_u = None
            try:
                world_u = build()
                world_u["fake"].info = dict(rich_info)
                world_u["fake"].volume_lines = ["RAM Disk:\t1024\t2048\t3072\t512"]
                world_u["fake"].screen_text_wire = ""  # no I line → AmiGent NOTEXT message
                _prepare_xdg(world_u["certificate"], roster_id)
                session_u, world_u, _, _auth_u = _open_st_session(
                    auth_root=root / "authoritative-unsup",
                    world=world_u,
                    identity=identity,
                    session_id="sess-st-unsup",
                    authorisation_id="auth-st-unsup",
                    cert=world_u["certificate"],
                )
                failure_fields = None
                unexpected_success = False
                try:
                    session_u.discover_screen_text_once()
                    unexpected_success = True
                except Exception as exc:  # noqa: BLE001
                    failure_fields = _public_failure_fields(exc)
                outcome = _close_outcome(
                    session_u,
                    world_u,
                    failure_fields=failure_fields,
                    label="unsupported",
                )
                if unexpected_success:
                    outcome["unexpected_success"] = True
                add(
                    "unsupported_screen_text_hold",
                    bool(
                        failure_fields
                        and not unexpected_success
                        and outcome["provider_termination"]["verified_exited"] is True
                        and outcome["disposition"].get("exclusion_retained") is True
                    ),
                    outcome,
                )
            except Exception as e:  # noqa: BLE001
                add(
                    "unsupported_screen_text_hold",
                    False,
                    _harness_failure_outcome(e),
                )

            # --- Communications failure retains hold ---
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
                    sess_c, _, _, _auth_c = _open_st_session(
                        auth_root=root / "authoritative-connfail",
                        world=fake_world,
                        identity=identity,
                        session_id="sess-st-connfail",
                        authorisation_id="auth-st-connfail",
                        cert=world_c["certificate"],
                    )
                    failure_fields = None
                    unexpected_success = False
                    try:
                        sess_c.discover_screen_text_once()
                        unexpected_success = True
                    except Exception as exc:  # noqa: BLE001
                        failure_fields = _public_failure_fields(exc)
                    outcome = _close_outcome(
                        sess_c,
                        fake_world,
                        failure_fields=failure_fields,
                        label="connection_failure",
                    )
                    if unexpected_success:
                        outcome["unexpected_success"] = True
                    add(
                        "screen_text_connection_failure_hold",
                        bool(
                            failure_fields
                            and not unexpected_success
                            and outcome["provider_termination"]["verified_exited"]
                            is True
                            and outcome["disposition"].get("exclusion_retained")
                            is True
                        ),
                        outcome,
                    )
                finally:
                    if sess_c is not None and not sess_c._closed:
                        sess_c.close()
            except Exception as e:  # noqa: BLE001
                add(
                    "screen_text_connection_failure_hold",
                    False,
                    _harness_failure_outcome(e),
                )

            # --- Communications loss after TEXT transmission ---
            session_drop = None
            try:
                world_d = build()
                world_d["fake"].info = dict(rich_info)
                world_d["fake"].volume_lines = ["RAM Disk:\t1024\t2048\t3072\t512"]
                world_d["fake"].screen_text_wire = WIRE_EMPTY
                world_d["fake"].drop_after_text = True
                _prepare_xdg(world_d["certificate"], roster_id)
                session_drop, world_d, _, _auth_d = _open_st_session(
                    auth_root=root / "authoritative-posttext-drop",
                    world=world_d,
                    identity=identity,
                    session_id="sess-st-posttext-drop",
                    authorisation_id="auth-st-posttext-drop",
                    cert=world_d["certificate"],
                )
                failure_fields = None
                unexpected_success = False
                try:
                    session_drop.discover_screen_text_once()
                    unexpected_success = True
                except Exception as exc:  # noqa: BLE001
                    failure_fields = _public_failure_fields(exc)
                outcome = _close_outcome(
                    session_drop,
                    world_d,
                    failure_fields=failure_fields,
                    label="post_text_drop",
                )
                if unexpected_success:
                    outcome["unexpected_success"] = True
                add(
                    "screen_text_post_text_communications_loss_hold",
                    bool(
                        failure_fields
                        and not unexpected_success
                        and SCREEN_TEXT_CANARY
                        not in json.dumps(outcome, sort_keys=True)
                        and outcome.get("text_seen") is True
                        and outcome["provider_termination"]["verified_exited"] is True
                        and outcome["disposition"].get("exclusion_retained") is True
                    ),
                    outcome,
                )
            except Exception as e:  # noqa: BLE001
                add(
                    "screen_text_post_text_communications_loss_hold",
                    False,
                    _harness_failure_outcome(e),
                )

            # --- Malformed TEXT reply after transmission ---
            session_m = None
            try:
                world_m = build()
                world_m["fake"].info = dict(rich_info)
                world_m["fake"].volume_lines = ["RAM Disk:\t1024\t2048\t3072\t512"]
                # Truncated / non-framed reply after TEXT accept.
                world_m["fake"].malformed_text_reply = (
                    b"\xff\xfe" + SCREEN_TEXT_CANARY.encode("ascii") + b"\x00\x01"
                )
                _prepare_xdg(world_m["certificate"], roster_id)
                session_m, world_m, _, _auth_m = _open_st_session(
                    auth_root=root / "authoritative-malformed",
                    world=world_m,
                    identity=identity,
                    session_id="sess-st-malformed",
                    authorisation_id="auth-st-malformed",
                    cert=world_m["certificate"],
                )
                failure_fields = None
                unexpected_success = False
                try:
                    session_m.discover_screen_text_once()
                    unexpected_success = True
                except Exception as exc:  # noqa: BLE001
                    failure_fields = _public_failure_fields(exc)
                outcome = _close_outcome(
                    session_m,
                    world_m,
                    failure_fields=failure_fields,
                    label="malformed_text",
                )
                if unexpected_success:
                    outcome["unexpected_success"] = True
                add(
                    "screen_text_malformed_response_hold",
                    bool(
                        failure_fields
                        and not unexpected_success
                        and SCREEN_TEXT_CANARY
                        not in json.dumps(outcome, sort_keys=True)
                        and outcome.get("text_seen") is True
                        and outcome["provider_termination"]["verified_exited"] is True
                        and outcome["disposition"].get("exclusion_retained") is True
                    ),
                    outcome,
                )
            except Exception as e:  # noqa: BLE001
                add(
                    "screen_text_malformed_response_hold",
                    False,
                    _harness_failure_outcome(e),
                )

        report["actionable_ok"] = all(c["ok"] for c in report["cases"])
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            json.dumps(sanitise_tls_report(report), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(json.dumps({"actionable_ok": report["actionable_ok"], "cases": [
            {"case": c["case"], "ok": c["ok"]} for c in report["cases"]
        ]}, indent=2))
        return 0 if report["actionable_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
