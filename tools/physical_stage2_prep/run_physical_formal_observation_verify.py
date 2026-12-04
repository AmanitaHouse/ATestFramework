#!/usr/bin/env python3
"""Phase 3 physical formal observation rehearsal. No physical contact.

Drives ``prepare_physical_formal_observation`` → ``LifecycleRunner`` (sealed
execution lease) → physical finaliser through the real restricted physical
launcher, for empty and populated non-recursive ``RAM:`` listings plus the
fail-closed refusal and failure cases.

Modes (both path-verification only → Simulated provenance, never Observed):

- ``offline``: real subprocess stdlib stand-in for ``amigent.server`` (no network
  I/O; candidate pin checks substituted and recorded in the report). Runs on
  any host, including Windows.
- ``isolated``: pinned AmiGent candidate + FakeAmiga/TlsFront over loopback TLS
  inside the Increment 4 ephemeral namespace (Linux/WSL; see
  ``run_isolated_physical_formal_observation.sh``).

The committed report contains outcomes and Booleans only — no run ids, paths,
entry names or provider text.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import traceback
from pathlib import Path
from typing import Any, Callable

HOST = "127.0.0.1"
OP_DIR = 24
OP_EXEC = 21
OP_NOTE = 37
PERMITTED_LIST_OPS = frozenset({20, 30, 31, 34, OP_DIR})  # CHANNEL/SYSINFO/VOLUMES/COMPRESS/DIR


def _opcode_ok(counts: dict[int, int]) -> bool:
    if any(op in counts for op in (OP_EXEC, OP_NOTE)):
        return False
    return set(counts).issubset(PERMITTED_LIST_OPS) if counts else False


def _outcome(world: Any, session: Any, result: Any, final: dict[str, Any]) -> dict[str, Any]:
    """Sanitised outcome: no run ids, paths, entry names or provider text."""
    from atestframework.adapt.amigent.observation_privacy import observation_canary_files

    out: dict[str, Any] = {
        "functional": result.functional.value if result is not None else None,
        "infrastructure": result.infrastructure.value if result is not None else None,
        "tainted": bool(result.tainted) if result is not None else None,
        "result_run_is_lease_run": (
            result is not None and result.run_id == session.lease.run_id
        ),
        "lease_fictional": session.lease.fictional,
        "tool_calls": list(final.get("tool_calls") or []),
        "fresh_baseline_tool_calls": final.get("fresh_baseline_tool_calls"),
        "fully_complete": final.get("fully_complete"),
        "completion_authorized": final.get("completion_authorized"),
        "completion_state": final.get("completion_state"),
        "authoritative_completion": final.get("authoritative_completion"),
        "physical_session_success": final.get("physical_session_success"),
        "finalisation_failure_code": (final.get("finalisation_failure") or {}).get(
            "code"
        ),
        "launch_revalidation": [
            [r.get("phase"), r.get("ok")] for r in final.get("launch_revalidation") or []
        ],
        "workbench_state_verified": (final.get("declared_test_context") or {}).get(
            "workbench_state_verified"
        ),
        "local_listing_present": final.get("local_listing_present"),
        "exclusion_retained": final.get("exclusion_retained"),
        "exclusion_holder_after": final.get("exclusion_holder_after"),
        "interrupt_reason": final.get("interrupt_reason"),
        "finalisation_failed": final.get("finalisation_error") is not None,
        "provider_verified_exited": (final.get("provider_termination") or {}).get(
            "verified_exited"
        ),
        "is_target_recovery": final.get("is_target_recovery"),
        "recovery_actions": final.get("recovery_actions"),
        "public_tree_canary_files": len(final.get("public_tree_canary_files") or []),
        "provider_starts": world.provider_starts() if world.package_dir else None,
        "provider_tool_requests": (
            len(world.provider_tool_calls()) if world.package_dir else None
        ),
    }
    if result is not None:
        run_dir = session.store.runs / result.run_id
        out["public_tree_canary_scan"] = len(observation_canary_files(run_dir))
        obs_path = run_dir / "evidence" / "05_directory_listing_observation.json"
        if obs_path.is_file():
            obs = json.loads(obs_path.read_text(encoding="utf-8")).get("payload") or {}
            out["observation"] = {
                k: obs.get(k)
                for k in (
                    "path",
                    "recursive",
                    "empty_directory",
                    "entry_count",
                    "provenance_tier",
                    "provenance_source",
                )
            }
        base_path = run_dir / "evidence" / "03_baseline.json"
        if base_path.is_file():
            base = json.loads(base_path.read_text(encoding="utf-8")).get("payload") or {}
            out["baseline"] = {
                k: base.get(k)
                for k in (
                    "retained_observed_baseline",
                    "historical_evidence",
                    "current_run_observation",
                    "retained_baseline_provenance_tier",
                )
            }
    return out


def _success_ok(o: dict[str, Any], *, empty: bool) -> bool:
    obs = o.get("observation") or {}
    return bool(
        o["functional"] == "PASS"
        and o["infrastructure"] == "COMPLETED"
        and o["result_run_is_lease_run"]
        and o["lease_fictional"] is True
        and o["tool_calls"] == ["amiga_list"]
        and o["fresh_baseline_tool_calls"] == 0
        and o["fully_complete"] is True
        and o["completion_state"] == "completed"
        and o["authoritative_completion"] is True
        and o["physical_session_success"] is True
        and o["launch_revalidation"] == [["provider_start", True], ["list", True]]
        and o["workbench_state_verified"] is False
        and o["local_listing_present"] is True
        and o["exclusion_retained"] is False
        and o["exclusion_holder_after"] is None
        and o["provider_verified_exited"] is True
        and o["is_target_recovery"] is False
        and o["public_tree_canary_scan"] == 0
        and obs.get("path") == "RAM:"
        and obs.get("recursive") is False
        and obs.get("empty_directory") is empty
        and obs.get("provenance_tier") == "simulated_verification"
        and obs.get("provenance_source") == "restricted_physical_path_verification"
        and (o.get("baseline") or {}).get("retained_observed_baseline") is False
        and (o.get("baseline") or {}).get("current_run_observation") is False
    )


def _held_ok(o: dict[str, Any]) -> bool:
    rec = o.get("recovery_actions") or {}
    return bool(
        o["fully_complete"] is False
        and o["authoritative_completion"] is False
        and o["physical_session_success"] is False
        and o["exclusion_retained"] is True
        and o["exclusion_holder_after"] is not None
        and o["is_target_recovery"] is False
        and rec.get("retries") == 0
        and rec.get("reconnects") == 0
        and rec.get("recovery_actions") == 0
        and (o.get("public_tree_canary_scan") in (None, 0))
        and (o.get("provider_starts") in (None, 0, 1))
    )


def _run_case(
    report: dict[str, Any],
    name: str,
    make_world: Callable[[Path], Any],
    tmp_root: Path,
    *,
    check: Callable[[dict[str, Any]], bool],
    mutate: Callable[[Any], None] | None = None,
    drift: Callable[[Any], None] | None = None,
) -> None:
    try:
        world = make_world(tmp_root / name)
        session = world.prepare()
        if mutate is not None:
            mutate(session)
        if drift is not None:
            drift(world)
        result, final = session.run()
        outcome = _outcome(world, session, result, final)
        report["cases"].append({"case": name, "ok": check(outcome), "outcome": outcome})
    except Exception as e:  # noqa: BLE001
        report["cases"].append(
            {
                "case": name,
                "ok": False,
                "outcome": {"error": type(e).__name__, "detail": str(e)[:300]},
                "trace_tail": traceback.format_exc()[-400:],
            }
        )


def _run_refusal(
    report: dict[str, Any],
    name: str,
    make_world: Callable[[Path], Any],
    tmp_root: Path,
    *,
    attempt: Callable[[Any], None],
    setup: Callable[[Any], None] | None = None,
) -> None:
    from atestframework.disposition.store import DispositionStore

    try:
        world = make_world(tmp_root / name)
        if setup is not None:
            setup(world)
        starts_before = world.provider_starts()
        refused = False
        reason = ""
        try:
            attempt(world)
        except PermissionError as e:
            refused = True
            reason = str(e)[:200]
        store = DispositionStore(world.registration.root)
        outcome = {
            "refused": refused,
            "reason": reason,
            "provider_starts_added": world.provider_starts() - starts_before,
            "exclusion_holder": store.marker_holder_state(world.binding.framework_target_id),
        }
        report["cases"].append(
            {
                "case": name,
                "ok": refused and outcome["provider_starts_added"] == 0,
                "outcome": outcome,
            }
        )
    except Exception as e:  # noqa: BLE001
        report["cases"].append(
            {
                "case": name,
                "ok": False,
                "outcome": {"error": type(e).__name__, "detail": str(e)[:300]},
            }
        )


def run_offline(report: dict[str, Any], spec: Path | None) -> None:
    from formal_observation_offline_world import (
        POPULATED_LISTING,
        build_offline_world,
        load_smoke_definition,
        substituted_candidate_pins,
    )

    from atestframework.model.load import load_test_definition

    defn, raw = load_smoke_definition(spec)
    report.update(
        {
            "mode": "offline",
            "provider": "offline_stdio_stand_in_subprocess_no_network",
            "candidate_pins_substituted": True,
            "smoke_spec_id": defn.id,
        }
    )

    def world(**kw):
        return lambda root: build_offline_world(root, defn=defn, raw=raw, **kw)

    def _variant_defn():
        alt = json.loads(json.dumps(raw))
        alt["assertions"] = [
            {"kind": "observation_empty_directory_equals", "value": True}
        ]
        return load_test_definition(alt), alt

    def _unverified_termination(session: Any) -> None:
        transport = session._exchange.transport  # noqa: SLF001
        real = transport.verify_terminated

        def _verify(*, wait_s=None):
            real(wait_s=wait_s)
            return {"verified_exited": False, "note": "injected"}

        transport.verify_terminated = _verify

    def _refused_before_contact(o: dict[str, Any]) -> bool:
        reval = o.get("launch_revalidation") or []
        return bool(
            _held_ok(o)
            and o["functional"] == "NOT_EXECUTED"
            and o["provider_starts"] == 0
            and o["provider_tool_requests"] == 0
            and reval[:1] == [["provider_start", False]]
        )

    def _drift_roster(w: Any) -> None:
        path = w.xdg / "amigent" / "amigas.json"
        roster = json.loads(path.read_text(encoding="utf-8"))
        roster.append({"id": "amiga-" + "e" * 32, "name": "Other", "host": "192.0.2.99"})
        path.write_text(json.dumps(roster), encoding="utf-8")

    def _drift_pin(w: Any) -> None:
        for pem in (w.xdg / "amigent").glob("tls-*.pem"):
            pem.write_bytes(b"-----BEGIN CERTIFICATE-----\nDRIFT\n-----END CERTIFICATE-----\n")

    def _drift_retained(w: Any) -> None:
        for path in (w.registration.root / "sessions").glob("*/evidence/baseline_result.json"):
            path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")

    def _corrupt_retrieved_before_finalise(session: Any) -> None:
        real = session.finalise

        def _finalise(result=None):
            if result is not None:
                path = session.store.runs / result.run_id / "evidence" / "07_retrieved.json"
                data = json.loads(path.read_text(encoding="utf-8"))
                data["payload"]["directory_listing_observation"]["entry_count"] = 7
                path.write_text(json.dumps(data), encoding="utf-8")
            return real(result)

        session.finalise = _finalise

    def _direct_execute_refused(name: str, tmp_root: Path) -> None:
        try:
            w = world(scenario={"list_text": POPULATED_LISTING})(tmp_root / name)
            session = w.prepare()
            refusals = []
            for attempt in (
                lambda: session.adapter.execute(
                    session.test_definition.execute, max_scratch_bytes=0
                ),
                session.adapter.ops.observe_ram_list,
            ):
                try:
                    attempt()
                    refusals.append(False)
                except Exception:  # noqa: BLE001
                    refusals.append(True)
            final = session.finalise(None)
            o = _outcome(w, session, None, final)
            o["direct_invocations_refused"] = refusals
            ok = bool(
                refusals == [True, True]
                and _held_ok(o)
                and o["provider_starts"] == 0
                and o["provider_tool_requests"] == 0
            )
            report["cases"].append({"case": name, "ok": ok, "outcome": o})
        except Exception as e:  # noqa: BLE001
            report["cases"].append(
                {"case": name, "ok": False,
                 "outcome": {"error": type(e).__name__, "detail": str(e)[:300]}}
            )

    with tempfile.TemporaryDirectory(prefix="atest-formal-obs-") as tmp, (
        substituted_candidate_pins()
    ):
        root = Path(tmp)
        _run_case(report, "empty_ram_listing_success", world(scenario={"list_text": ""}),
                  root, check=lambda o: _success_ok(o, empty=True))
        _run_case(report, "populated_ram_listing_success",
                  world(scenario={"list_text": POPULATED_LISTING}),
                  root, check=lambda o: _success_ok(o, empty=False))
        _run_refusal(report, "refuse_mismatched_specification", world(), root,
                     attempt=lambda w: w.prepare(
                         test_definition=_variant_defn()[0], raw=_variant_defn()[1]))
        _run_refusal(report, "refuse_discovery_only_contract",
                     world(operation_class="readonly_discovery"), root,
                     attempt=lambda w: w.prepare())
        _run_refusal(report, "refuse_consumed_authorisation", world(), root,
                     setup=lambda w: w.prepare().run(), attempt=lambda w: w.prepare())
        _run_case(report, "startup_failure_held", world(scenario={"mode": "exit_on_start"}),
                  root, check=_held_ok)
        _run_case(report, "interruption_during_list_held",
                  world(scenario={"mode": "exit_on_call"}), root, check=_held_ok)
        _run_case(report, "malformed_observation_held",
                  world(scenario={"list_text": "NOT A VALID LISTING LINE"}),
                  root, check=_held_ok)
        _run_case(report, "evidence_persistence_failure_held",
                  world(scenario={"list_text": POPULATED_LISTING}), root,
                  check=_held_ok,
                  mutate=lambda s: setattr(s.adapter, "transfer_fail_after", 2))
        _run_case(report, "termination_unverified_held",
                  world(scenario={"list_text": POPULATED_LISTING}), root,
                  check=_held_ok, mutate=_unverified_termination)
        _run_case(report, "finalisation_persist_failure_held",
                  world(scenario={"list_text": POPULATED_LISTING}), root,
                  check=_held_ok,
                  mutate=lambda s: setattr(s, "fail_finalisation_persist", True))
        # R89-R91 integrity cases.
        _direct_execute_refused("direct_execute_refused_before_admission", root)
        for case, drift in (
            ("roster_drift_after_prepare_refused", _drift_roster),
            ("pin_drift_after_prepare_refused", _drift_pin),
            ("retained_evidence_drift_after_prepare_refused", _drift_retained),
        ):
            _run_case(report, case, world(scenario={"list_text": POPULATED_LISTING}),
                      root, check=_refused_before_contact, drift=drift)
        _run_case(report, "completion_record_failure_held",
                  world(scenario={"list_text": POPULATED_LISTING}), root,
                  check=lambda o: _held_ok(o)
                  and o["functional"] == "PASS"
                  and o["completion_state"] == "completion_failed",
                  mutate=lambda s: setattr(s.store, "fail_completion_record", True))
        _run_case(report, "evidence_corruption_before_finalise_held",
                  world(scenario={"list_text": POPULATED_LISTING}), root,
                  check=lambda o: _held_ok(o)
                  and o["functional"] == "PASS"
                  and o["finalisation_failure_code"] == "observation_mismatch",
                  mutate=_corrupt_retrieved_before_finalise)


def run_isolated(report: dict[str, Any], args: Any, spec: Path | None) -> int:
    """Pinned candidate + FakeAmiga inside the Increment 4 namespace."""
    tools = Path(__file__).resolve().parent
    from host_tls_assessment import (  # noqa: E402
        probe_candidate_for_tls_assessment,
        require_tls_assessment_isolation,
    )

    amigent_src = args.amigent_src.absolute()
    candidate_python = args.python.absolute()
    atest_src = args.atest_src.absolute()
    report.update(
        {
            "mode": "isolated",
            "provider": "pinned_amigent_candidate_with_fakeamiga_tls_front",
            "candidate_pins_substituted": False,
        }
    )
    with tempfile.TemporaryDirectory(prefix="atest-formal-obs-iso-") as tmp:
        root = Path(tmp)
        probe_xdg = root / "probe-xdg"
        probe_xdg.mkdir(parents=True)
        os.environ["XDG_CONFIG_HOME"] = str(probe_xdg)
        os.environ["AMIGENT_TESTING"] = "1"
        os.environ["AMIGENT_READ_ONLY"] = "1"
        os.environ["AMIGENT_REQUIRE_TLS"] = "1"
        os.environ["AMIGENT_HOST"] = HOST
        os.environ["AMIGENT_NO_UPDATE_CHECK"] = "1"
        os.environ.pop("AMIGENT_TLS", None)
        os.environ.pop("ATEST_ALLOW_PRODUCTION_ROSTER", None)
        try:
            boundary = require_tls_assessment_isolation()
            identity = probe_candidate_for_tls_assessment(
                candidate_python=candidate_python,
                amigent_src=amigent_src,
                xdg_config_home=probe_xdg,
                atest_src=atest_src,
            )
            report["cases"].append(
                {
                    "case": "outer_gates",
                    "ok": True,
                    "outcome": {"net_ns": boundary.get("net_ns") is not None},
                }
            )
        except Exception as e:  # noqa: BLE001
            report["cases"].append(
                {"case": "outer_gates", "ok": False,
                 "outcome": {"error": f"{type(e).__name__}: {e}"[:300]}}
            )
            return 1

        sys.path[:0] = [str(amigent_src / "src"), str(amigent_src / "tests"), str(tools)]
        from formal_observation_offline_world import (  # noqa: E402
            build_offline_world,
            load_smoke_definition,
        )
        from tls_front_reuse import KEY as FAKE_KEY  # noqa: E402
        from tls_front_reuse import managed_stage  # noqa: E402

        os.environ["AMIGENT_KEY"] = FAKE_KEY
        defn, raw = load_smoke_definition(spec)
        report["smoke_spec_id"] = defn.id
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

        def _post_dir_held(o: dict[str, Any]) -> bool:
            return bool(
                _held_ok(o)
                and o["functional"] == "NOT_EXECUTED"
                and o["infrastructure"] in {"COMMUNICATIONS_LOST", "INTERRUPTED"}
                and o["tool_calls"] == ["amiga_list"]
                and o["fresh_baseline_tool_calls"] == 0
                and o["provider_verified_exited"] is True
                and o["launch_revalidation"] == [["provider_start", True], ["list", True]]
                and o["opcodes_ok"]
                and o["dir_opcodes"] == 1
                and o["plaintext_knocks"] == 0
                and "observation" not in o
            )

        def _iso_case(
            name: str, *, populated: bool, drop_after_dir: bool = False
        ) -> None:
            fake_world: dict[str, Any] = {}
            try:
                fake_world = build()
                fake_world["fake"].info = dict(rich_info)
                fake_world["fake"].volume_lines = ["RAM Disk:\t1024\t2048\t3072\t512"]
                fake_world["fake"].drop_after_dir = drop_after_dir
                if populated:
                    fake_world["fake"].dirs.add("RAM:T")
                world = build_offline_world(
                    root / name,
                    defn=defn,
                    raw=raw,
                    identity=identity,
                    pin_material=fake_world["certificate"],
                    base_port=int(fake_world["port"]),
                    ctl_port=int(fake_world["ctl"].port),
                    key=FAKE_KEY,
                    session_id=f"sess-{name.replace('_', '-')}",
                    authorisation_id=f"auth-{name.replace('_', '-')}",
                )
                session = world.prepare()
                result, final = session.run()
                outcome = _outcome(world, session, result, final)
                counts = {
                    int(k): v
                    for k, v in (getattr(fake_world["fake"], "counts", {}) or {}).items()
                }
                outcome["opcodes"] = {str(k): v for k, v in sorted(counts.items())}
                outcome["opcodes_ok"] = _opcode_ok(counts)
                outcome["dir_opcodes"] = counts.get(OP_DIR, 0)
                outcome["tls_handshakes"] = getattr(fake_world.get("front"), "handshakes", None)
                outcome["plaintext_knocks"] = getattr(fake_world.get("wire"), "knocks", None)
                if drop_after_dir:
                    ok = _post_dir_held(outcome) and (outcome["tls_handshakes"] or 0) >= 1
                else:
                    ok = (
                        _success_ok(outcome, empty=not populated)
                        and outcome["opcodes_ok"]
                        and outcome["dir_opcodes"] == 1
                        and (outcome["tls_handshakes"] or 0) >= 1
                        and outcome["plaintext_knocks"] == 0
                    )
                report["cases"].append({"case": name, "ok": bool(ok), "outcome": outcome})
            except Exception as e:  # noqa: BLE001
                report["cases"].append(
                    {
                        "case": name,
                        "ok": False,
                        "outcome": {"error": f"{type(e).__name__}: {e}"[:300]},
                        "trace_tail": traceback.format_exc()[-400:],
                    }
                )

        def _iso_connection_failure() -> None:
            import socket

            try:
                fake_world = build()
                s = socket.socket()
                s.bind((HOST, 0))
                unused = s.getsockname()[1]
                s.close()
                world = build_offline_world(
                    root / "connection_failure",
                    defn=defn,
                    raw=raw,
                    identity=identity,
                    pin_material=fake_world["certificate"],
                    base_port=int(unused),
                    ctl_port=int(fake_world["ctl"].port),
                    key=FAKE_KEY,
                    session_id="sess-connection-failure",
                    authorisation_id="auth-connection-failure",
                )
                session = world.prepare()
                result, final = session.run()
                outcome = _outcome(world, session, result, final)
                report["cases"].append(
                    {
                        "case": "connection_failure_held",
                        "ok": _held_ok(outcome)
                        and outcome["provider_verified_exited"] is True
                        and outcome["functional"] == "NOT_EXECUTED",
                        "outcome": outcome,
                    }
                )
            except Exception as e:  # noqa: BLE001
                report["cases"].append(
                    {
                        "case": "connection_failure_held",
                        "ok": False,
                        "outcome": {"error": f"{type(e).__name__}: {e}"[:300]},
                    }
                )

        with managed_stage(root / "stage") as build:
            _iso_case("empty_ram_listing_success", populated=False)
            _iso_case("populated_ram_listing_success", populated=True)
            _iso_case("post_dir_interruption_held", populated=True, drop_after_dir=True)
            _iso_connection_failure()
    return 0


def main() -> int:
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode", choices=("offline", "isolated"), default="offline")
    p.add_argument("--atest-src", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--spec", type=Path, default=None)
    p.add_argument("--amigent-src", type=Path)
    p.add_argument("--python", type=Path)
    args = p.parse_args()

    sys.path[:0] = [str(args.atest_src.absolute()), str(Path(__file__).resolve().parent)]
    report: dict[str, Any] = {
        "physical_contact": False,
        "operational_mint": False,
        "contact_mode": "physical",
        "path_verification": True,
        "operation_class": "formal_observation",
        "operation": "amiga_list",
        "permitted_arguments": {"path": "RAM:", "recursive": False},
        "cases": [],
    }
    if args.mode == "offline":
        run_offline(report, args.spec)
    else:
        if args.amigent_src is None or args.python is None:
            p.error("--mode isolated requires --amigent-src and --python")
        run_isolated(report, args, args.spec)
    report["actionable_ok"] = bool(report["cases"]) and all(c["ok"] for c in report["cases"])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"actionable_ok": report["actionable_ok"],
                      "cases": {c["case"]: c["ok"] for c in report["cases"]}}, indent=2))
    return 0 if report["actionable_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
