#!/usr/bin/env python3
"""Lifecycle observation e2e: IsolatedAmigentObservationAdapter → AmiGent → FakeAmiga.

Must run inside the verified Increment 4 isolation boundary. Not ordinary CI.
Exercises formal LifecycleRunner with one baseline + one non-recursive RAM: list.
Does not contact physical Amigas. Does not modify production AmiGent.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

_HELPERS = Path(__file__).resolve().parent
if str(_HELPERS) not in sys.path:
    sys.path.insert(0, str(_HELPERS))

# Reuse Increment 4 constants / helpers.
from run_framework_e2e import (  # noqa: E402
    FICTIONAL_NAME,
    KEY,
    OP_EXEC,
    OP_NOTE,
    PERMITTED_BASELINE_OPS,
    Tripwire,
    configure_fake,
    prepare_xdg,
    sanitise,
    write_json,
)

OP_DIR = 24
PERMITTED_OBSERVATION_OPS = frozenset(PERMITTED_BASELINE_OPS | {OP_DIR})
# Exact bounded counts from the committed PASS fixture (R87).
EXPECTED_PASS_OPCODES = {20: 1, 24: 1, 30: 2, 31: 1, 34: 1}
SENSITIVE_CANARIES = (
    "ATEST_OBS_SENSITIVE_CANARY_9b2e4d1c",
    "ATEST_OBS_PROVIDER_ERR_CANARY_4a8f01e7",
    "CANARY_ENTRY_NAME_SECRET",
    "CANARY_RAW_LISTING_SECRET",
)


def _opcode_ok(counts: dict[int, int]) -> bool:
    if any(op in counts for op in (OP_EXEC, OP_NOTE)):
        return False
    if set(counts) != set(EXPECTED_PASS_OPCODES):
        return False
    return counts == EXPECTED_PASS_OPCODES


def _provider_terminated(exchange: Any) -> dict[str, Any]:
    """Require actual subprocess exit via poll()/verify_terminated (R87)."""
    transport = getattr(exchange, "transport", None)
    out: dict[str, Any] = {
        "close_ok": False,
        "verified_exited": False,
        "poll_after_close": None,
        "returncode": None,
    }
    if transport is None:
        return out
    try:
        exchange.close()
        out["close_ok"] = True
    except Exception as e:  # noqa: BLE001
        out["close_exception_type"] = type(e).__name__
        return out
    verify = getattr(transport, "verify_terminated", None)
    if callable(verify):
        try:
            term = verify(wait_s=5.0)
            out["verify_terminated"] = {
                k: term.get(k)
                for k in ("verified_exited", "returncode")
                if isinstance(term, dict)
            }
            out["verified_exited"] = bool(
                isinstance(term, dict) and term.get("verified_exited")
            )
            out["returncode"] = (
                term.get("returncode") if isinstance(term, dict) else None
            )
        except Exception as e:  # noqa: BLE001
            out["verify_exception_type"] = type(e).__name__
    poll = getattr(transport, "poll", None)
    if callable(poll):
        code = poll()
        out["poll_after_close"] = code
        if code is not None:
            out["verified_exited"] = True
            if out["returncode"] is None:
                out["returncode"] = code
    return out


def _public_blob_clean(payload: Any) -> bool:
    blob = json.dumps(payload or {}, sort_keys=True)
    if any(c in blob for c in SENSITIVE_CANARIES):
        return False
    if '"entry_names"' in blob or '"formatted_listing"' in blob or '"raw_listing"' in blob:
        return False
    return True


def run_observation_pass(
    *,
    out: Path,
    identity_path: str,
    isolation_path: str,
    example_path: Path,
) -> dict[str, Any]:
    from fakeamiga import FakeAmiga

    from atestframework.adapt.amigent.binding import TargetBinding
    from atestframework.adapt.amigent.compatibility import RuntimeCompatibilityAssertions
    from atestframework.adapt.amigent.lifecycle_adapter import (
        IsolatedAmigentObservationAdapter,
    )
    from atestframework.adapt.mcp.isolated_amigent import open_isolated_amigent_stdio_exchange
    from atestframework.adapt.mcp.isolation_boundary import require_current_isolation
    from atestframework.adapt.observation import ISOLATED_FAKEAMIGA_PROVENANCE_SOURCE
    from atestframework.capability.classification import CapabilityTier
    from atestframework.disposition.store import DispositionStore
    from atestframework.lifecycle.runner import LifecycleRunner
    from atestframework.model.load import load_test_file
    from atestframework.results.types import FunctionalVerdict, InfrastructureOutcome

    require_current_isolation(
        recorded=json.loads(Path(isolation_path).read_text(encoding="utf-8"))
    )

    result: dict[str, Any] = {"scenario": "observation_lifecycle_pass", "ok": False}
    ctl = Tripwire()
    xdg = out / f"xdg-obs-{uuid.uuid4().hex[:8]}"
    roster_meta = prepare_xdg(xdg, with_roster=True)
    roster_id = roster_meta["roster"]["id"]
    fake = FakeAmiga()
    configure_fake(fake, sparse=False)
    # Seed one synthetic child under RAM: so AmiGent's formatted listing yields
    # entry_count=1 (matches examples/tests/observe_directory_listing_ram_pass.json).
    fake.dirs.add("RAM:T")
    screen_port = fake.port

    disp = DispositionStore(out / "disp-obs")
    # Deferred start: specification validation + durable disposition precede launch.
    exchange = open_isolated_amigent_stdio_exchange(
        identity_path=identity_path,
        isolation_path=isolation_path,
        xdg_config_home=xdg,
        screen_port=screen_port,
        ctl_port=ctl.port,
        key=KEY,
        startup_timeout=45.0,
        send_timeout=90.0,
        start=False,
    )
    assertions = RuntimeCompatibilityAssertions(
        testing_comms_behaviour=True,
        restricted_profile=True,
        runtime_identity_note="pinned candidate under verified isolation",
        claim_tier=CapabilityTier.SIMULATED_VERIFICATION,
        evidence=(str(identity_path), str(isolation_path)),
    )
    binding = TargetBinding(
        framework_target_id="sim-box-obs",
        machine_selector=FICTIONAL_NAME,
        expected_roster_id=roster_id,
    )
    adapter = IsolatedAmigentObservationAdapter(
        exchange=exchange,
        binding=binding,
        runtime_assertions=assertions,
    )
    defn = load_test_file(example_path)
    # Bind LifecycleRunner target ID to the adapter's TargetBinding (R85).
    runner = LifecycleRunner(disp, adapter, target_id=adapter.framework_target_id)
    shutdown: dict[str, Any] = {}
    try:
        assert getattr(exchange, "_started", False) is False
        run = runner.run(defn)
        result["functional"] = run.functional.value
        result["infrastructure"] = run.infrastructure.value
        result["run_id"] = run.run_id
        result["messages"] = list(run.messages)
        result["tool_calls"] = list(adapter.ops.tool_calls)
        result["tool_call_args"] = list(adapter.ops.tool_call_args)
        result["ctl_knocks"] = ctl.knocks
        opcodes = {int(k): v for k, v in (getattr(fake, "counts", {}) or {}).items()}
        result["fake_opcode_counts"] = {str(k): v for k, v in sorted(opcodes.items())}
        evid_root = disp.runs / run.run_id / "evidence"
        obs_files = list(evid_root.glob("*directory_listing_observation*.json"))
        result["observation_evidence_files"] = len(obs_files)
        obs_payload = None
        if obs_files:
            obs_payload = json.loads(obs_files[0].read_text(encoding="utf-8")).get(
                "payload"
            )
        result["observation"] = sanitise(obs_payload) if obs_payload else None
        evid_blob = {}
        for path in evid_root.glob("*.json"):
            evid_blob[path.name] = json.loads(path.read_text(encoding="utf-8"))
        privacy_ok = _public_blob_clean(evid_blob) and _public_blob_clean(run.messages)
        result["privacy_ok"] = privacy_ok
        expected_args = [
            {"machine": FICTIONAL_NAME},
            {"machine": FICTIONAL_NAME, "path": "RAM:", "recursive": False},
        ]
        args_ok = adapter.ops.tool_call_args == expected_args
        order_ok = adapter.ops.tool_calls == ["amiga_baseline", "amiga_list"]
        result["tool_args_ok"] = args_ok
        result["tool_order_ok"] = order_ok
        dir_once = opcodes.get(OP_DIR) == 1
        result["dir_opcode_once"] = dir_once
        shutdown = _provider_terminated(exchange)
        result["provider_termination"] = shutdown
        provider_terminated = bool(
            shutdown.get("close_ok") and shutdown.get("verified_exited")
        )
        result["provider_terminated"] = provider_terminated
        result["ok"] = bool(
            run.functional is FunctionalVerdict.PASS
            and run.infrastructure is InfrastructureOutcome.COMPLETED
            and order_ok
            and args_ok
            and obs_payload
            and obs_payload.get("path") == "RAM:"
            and obs_payload.get("provenance_source")
            == ISOLATED_FAKEAMIGA_PROVENANCE_SOURCE
            and obs_payload.get("provenance_tier") == "simulated_verification"
            and obs_payload.get("entry_count") == 1
            and privacy_ok
            and ctl.knocks == 0
            and _opcode_ok(opcodes)
            and dir_once
            and provider_terminated
            and getattr(exchange, "_started", True) is True
        )
        if not result["ok"]:
            result["acceptance_failure"] = {
                "functional": result["functional"],
                "infrastructure": result["infrastructure"],
                "tool_calls": result["tool_calls"],
                "tool_call_args": result["tool_call_args"],
                "observation": result["observation"],
                "opcodes": result["fake_opcode_counts"],
                "privacy_ok": privacy_ok,
                "ctl_knocks": ctl.knocks,
                "provider_termination": shutdown,
            }
    finally:
        ctl.close()
        if fake is not None:
            try:
                fake.close()
            except Exception:  # noqa: BLE001
                pass
        if not shutdown.get("close_ok"):
            try:
                exchange.close()
            except Exception:  # noqa: BLE001
                pass
    write_json(out / "scenario_observation_lifecycle_pass.json", sanitise(result))
    return result


def run_observation_post_dir_loss(
    *,
    out: Path,
    identity_path: str,
    isolation_path: str,
    example_path: Path,
) -> dict[str, Any]:
    """Actual AmiGent/FakeAmiga post-DIR drop through formal LifecycleRunner (R88)."""
    from fakeamiga import FakeAmiga

    from atestframework.adapt.amigent.binding import TargetBinding
    from atestframework.adapt.amigent.compatibility import RuntimeCompatibilityAssertions
    from atestframework.adapt.amigent.lifecycle_adapter import (
        IsolatedAmigentObservationAdapter,
    )
    from atestframework.adapt.mcp.isolated_amigent import open_isolated_amigent_stdio_exchange
    from atestframework.adapt.mcp.isolation_boundary import require_current_isolation
    from atestframework.capability.classification import CapabilityTier
    from atestframework.disposition.store import DispositionStore, TargetDisposition
    from atestframework.lifecycle.runner import LifecycleRunner
    from atestframework.model.load import load_test_file
    from atestframework.orchestrate.queue import QueueState, SequentialQueue
    from atestframework.adapt.simulated import SimulatedAdapter
    from atestframework.results.types import FunctionalVerdict, InfrastructureOutcome

    require_current_isolation(
        recorded=json.loads(Path(isolation_path).read_text(encoding="utf-8"))
    )

    result: dict[str, Any] = {
        "scenario": "observation_lifecycle_post_dir_loss",
        "ok": False,
    }
    ctl = Tripwire()
    xdg = out / f"xdg-obs-loss-{uuid.uuid4().hex[:8]}"
    roster_meta = prepare_xdg(xdg, with_roster=True)
    roster_id = roster_meta["roster"]["id"]
    fake = FakeAmiga()
    configure_fake(fake, sparse=False)
    fake.dirs.add("RAM:T")
    screen_port = fake.port

    from amigent.channel import DIR

    dir_entered = threading.Event()
    original_channel = fake._channel

    def delayed_channel(rd, cmd, arg, x, y, w, h):  # noqa: ANN001
        if cmd == DIR:
            dir_entered.set()
            time.sleep(3.0)
        return original_channel(rd, cmd, arg, x, y, w, h)

    fake._channel = delayed_channel  # type: ignore[method-assign]

    def kill_after_dir() -> None:
        if not dir_entered.wait(timeout=45.0):
            return
        time.sleep(0.2)
        try:
            fake.drop_clients()
            fake.close()
        except Exception:  # noqa: BLE001
            pass

    threading.Thread(target=kill_after_dir, daemon=True).start()

    disp = DispositionStore(out / "disp-obs-loss")
    exchange = open_isolated_amigent_stdio_exchange(
        identity_path=identity_path,
        isolation_path=isolation_path,
        xdg_config_home=xdg,
        screen_port=screen_port,
        ctl_port=ctl.port,
        key=KEY,
        startup_timeout=45.0,
        send_timeout=90.0,
        start=False,
    )
    assertions = RuntimeCompatibilityAssertions(
        testing_comms_behaviour=True,
        restricted_profile=True,
        runtime_identity_note="pinned candidate under verified isolation",
        claim_tier=CapabilityTier.SIMULATED_VERIFICATION,
        evidence=(str(identity_path), str(isolation_path)),
    )
    binding = TargetBinding(
        framework_target_id="sim-box-obs-loss",
        machine_selector=FICTIONAL_NAME,
        expected_roster_id=roster_id,
    )
    adapter = IsolatedAmigentObservationAdapter(
        exchange=exchange,
        binding=binding,
        runtime_assertions=assertions,
    )
    defn = load_test_file(example_path)
    runner = LifecycleRunner(disp, adapter, target_id=adapter.framework_target_id)
    shutdown: dict[str, Any] = {}
    try:
        run = runner.run(defn)
        result["functional"] = run.functional.value
        result["infrastructure"] = run.infrastructure.value
        result["tainted"] = bool(run.tainted)
        result["messages"] = list(run.messages)
        result["tool_calls"] = list(adapter.ops.tool_calls)
        result["tool_call_args"] = list(adapter.ops.tool_call_args)
        result["ctl_knocks"] = ctl.knocks
        opcodes = {int(k): v for k, v in (getattr(fake, "counts", {}) or {}).items()}
        result["fake_opcode_counts"] = {str(k): v for k, v in sorted(opcodes.items())}
        result["dir_opcode_once"] = opcodes.get(OP_DIR) == 1
        result["held"] = bool(adapter.ops._held)
        wire_at_hold = adapter.ops.wire_requests_at_hold
        result["wire_requests_at_hold"] = wire_at_hold
        further_refused = False
        requests_before = None
        req_count = getattr(exchange, "request_count", None)
        if callable(req_count):
            requests_before = int(req_count())
        try:
            adapter.ops.observe_ram_list()
            result["further_call"] = "unexpectedly_allowed"
        except Exception as e:  # noqa: BLE001
            further_refused = True
            result["further_call"] = type(e).__name__
        if callable(req_count) and requests_before is not None:
            result["wire_unchanged_after_hold"] = int(req_count()) == requests_before
        else:
            # Stdio exchange may not expose request_count; rely on tool_calls freeze.
            result["wire_unchanged_after_hold"] = further_refused and adapter.ops.tool_calls == [
                "amiga_baseline",
                "amiga_list",
            ]
        target = disp.load_target(binding.framework_target_id)
        result["disposition"] = target.disposition.value
        result["disposition_non_clean"] = target.disposition != TargetDisposition.CLEAN
        q = SequentialQueue(
            disp, SimulatedAdapter(), target_id=binding.framework_target_id
        )
        q.enqueue(defn)
        q_results = q.run()
        result["queue_suspended"] = q.state == QueueState.SUSPENDED and q_results == []
        privacy_ok = _public_blob_clean(run.messages) and _public_blob_clean(
            {"opcodes": result["fake_opcode_counts"], "tools": result["tool_calls"]}
        )
        result["privacy_ok"] = privacy_ok
        shutdown = _provider_terminated(exchange)
        result["provider_termination"] = shutdown
        provider_terminated = bool(
            shutdown.get("close_ok") and shutdown.get("verified_exited")
        )
        result["provider_terminated"] = provider_terminated
        no_exec = OP_EXEC not in opcodes and OP_NOTE not in opcodes
        result["ok"] = bool(
            run.functional is FunctionalVerdict.NOT_EXECUTED
            and run.infrastructure
            in {
                InfrastructureOutcome.COMMUNICATIONS_LOST,
                InfrastructureOutcome.INTERRUPTED,
            }
            and run.tainted
            and result["dir_opcode_once"]
            and adapter.ops.tool_calls == ["amiga_baseline", "amiga_list"]
            and further_refused
            and result["wire_unchanged_after_hold"]
            and adapter.ops._held
            and result["disposition_non_clean"]
            and result["queue_suspended"]
            and privacy_ok
            and provider_terminated
            and no_exec
            and ctl.knocks == 0
        )
        if not result["ok"]:
            result["acceptance_failure"] = {
                "functional": result.get("functional"),
                "infrastructure": result.get("infrastructure"),
                "tainted": result.get("tainted"),
                "tool_calls": result.get("tool_calls"),
                "opcodes": result.get("fake_opcode_counts"),
                "disposition": result.get("disposition"),
                "provider_termination": shutdown,
            }
    finally:
        ctl.close()
        if fake is not None:
            try:
                fake.close()
            except Exception:  # noqa: BLE001
                pass
        if not shutdown.get("close_ok"):
            try:
                exchange.close()
            except Exception:  # noqa: BLE001
                pass
    write_json(
        out / "scenario_observation_lifecycle_post_dir_loss.json", sanitise(result)
    )
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--amigent-src", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--atest-src", type=Path, required=True)
    parser.add_argument("--isolation-evidence", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)

    sys.path[:0] = [str(Path(args.atest_src).resolve())]
    from atestframework.adapt.mcp.isolation_boundary import (
        assess_runtime_isolation_boundary,
        require_current_isolation,
    )

    boundary = assess_runtime_isolation_boundary()
    write_json(out / "boundary_runtime_check.json", boundary)
    try:
        require_current_isolation()
    except PermissionError as e:
        write_json(out / "boundary_refusal.json", {"error": str(e), "boundary": boundary})
        print(json.dumps({"ok": False, "error": str(e)}, indent=2))
        return 2

    feasibility = json.loads(Path(args.isolation_evidence).read_text(encoding="utf-8"))
    isolation = {
        "enforced_non_loopback_block": True,
        "gate_result": "pass",
        "confirmation_flag_only": False,
        "mechanism": feasibility.get("mechanism"),
        "af_vsock_residual": boundary.get("af_vsock_residual"),
        "feasibility_gate_result": feasibility.get("gate_result"),
        "runtime_boundary_check": boundary,
        "note": (
            "Admission binds to runtime_boundary_check.net_ns of this process; "
            "historical feasibility JSON alone does not authorise launch"
        ),
    }
    isolation_path = out / "isolation_evidence.json"
    write_json(isolation_path, isolation)

    # Probe identity with the same pinned candidate path as Increment 4.
    from run_framework_e2e import probe_identity  # noqa: WPS433

    probe_xdg = out / f"xdg-probe-{uuid.uuid4().hex[:8]}"
    prepare_xdg(probe_xdg, with_roster=False)
    identity = probe_identity(
        Path(args.python).absolute(),
        Path(args.amigent_src).absolute(),
        xdg_config_home=probe_xdg,
        atest_src=Path(args.atest_src).absolute(),
    )
    identity_local = out / "runtime_identity.local.json"
    write_json(identity_local, identity)
    write_json(out / "runtime_identity.json", sanitise(identity))

    example_path = (
        Path(args.atest_src).resolve().parent
        / "examples"
        / "tests"
        / "observe_directory_listing_ram_pass.json"
    )
    pass_result = run_observation_pass(
        out=out,
        identity_path=str(identity_local),
        isolation_path=str(isolation_path),
        example_path=example_path,
    )
    loss_result = run_observation_post_dir_loss(
        out=out,
        identity_path=str(identity_local),
        isolation_path=str(isolation_path),
        example_path=example_path,
    )
    summary = {
        "ok": bool(pass_result.get("ok") and loss_result.get("ok")),
        "physical_contact": False,
        "provenance_note": (
            "Actual AmiGent under isolation against FakeAmiga remains "
            "Simulated verification; not Observed ApolloOS evidence."
        ),
        "pass": pass_result,
        "post_dir_loss": loss_result,
    }
    write_json(out / "summary.json", sanitise(summary))
    print(
        json.dumps(
            {
                "ok": summary["ok"],
                "pass_ok": pass_result.get("ok"),
                "post_dir_loss_ok": loss_result.get("ok"),
            },
            indent=2,
        )
    )
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
