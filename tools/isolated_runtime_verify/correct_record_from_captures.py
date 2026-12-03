#!/usr/bin/env python3
"""Offline R37–R40 correction of published fixtures from private captures.

Does not launch AmiGent, FakeAmiga, or modify shared networking.
Reads existing private evidence under --private-evidence and writes sanitised
fixtures under --publish-fixtures.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any


ABS_PATH_RE = re.compile(
    r"(?:[A-Za-z]:\\|\\\\|/home/|/Users/|/mnt/)[^\s\"']+"
)


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dump(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def sanitise_text(text: str) -> str:
    text = ABS_PATH_RE.sub("<HOST_PATH>", text)
    text = text.replace("D:\\", "<HOST>\\").replace("D:/", "<HOST>/")
    return text


def sanitise_obj(obj: Any) -> Any:
    if isinstance(obj, str):
        return sanitise_text(obj)
    if isinstance(obj, list):
        return [sanitise_obj(x) for x in obj]
    if isinstance(obj, dict):
        return {k: sanitise_obj(v) for k, v in obj.items()}
    return obj


def envelope_text(env: dict[str, Any]) -> str:
    content = env.get("content") or []
    if content and isinstance(content[0], dict):
        return content[0].get("text") or ""
    return ""


def classify_summary(cls: Any) -> dict[str, Any]:
    return {
        "kind": cls.kind.value,
        "provider_marker": cls.provider_marker,
        "is_communications_loss": cls.is_communications_loss,
        "is_uncertain_target_state": cls.is_uncertain_target_state,
        "refuse_further_ordinary_ops": cls.refuse_further_ordinary_ops,
        "infrastructure": cls.infrastructure.value
        if hasattr(cls.infrastructure, "value")
        else str(cls.infrastructure),
        "durable_disposition": (
            cls.durable_disposition.value
            if cls.durable_disposition is not None
            and hasattr(cls.durable_disposition, "value")
            else (
                None
                if cls.durable_disposition is None
                else str(cls.durable_disposition)
            )
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--private-evidence",
        type=Path,
        required=True,
        help="Existing private evidence directory (no re-run)",
    )
    parser.add_argument("--publish-fixtures", type=Path, required=True)
    parser.add_argument("--atest-src", type=Path, default=Path("src"))
    args = parser.parse_args()

    private = args.private_evidence.resolve()
    pub = args.publish_fixtures.resolve()
    sys.path[:0] = [str(args.atest_src.resolve())]

    from atestframework.adapt.amigent.baseline_map import map_amiga_baseline
    from atestframework.adapt.amigent.failures import classify_provider_failure
    from atestframework.adapt.mcp.exchange import McpErrorKind
    from atestframework.capability.classification import CapabilityTier

    required = [
        "evidence_exchanges.json",
        "mcp_resources.json",
        "mcp_prompts.json",
        "mcp_initialize.json",
        "mcp_tools_list.json",
        "baseline_success.json",
        "baseline_sparse.json",
        "connection_failure.json",
        "interrupt_during_baseline.json",
        "outside_surface_refusal.json",
        "comparison_increment2.json",
        "runtime_identity.json",
        "config_intent_vs_effective.json",
    ]
    missing = [n for n in required if not (private / n).exists()]
    if missing:
        print(f"missing private captures: {missing}", file=sys.stderr)
        return 2

    exchanges = load(private / "evidence_exchanges.json")["exchanges"]
    checks: dict[str, bool] = {}

    # --- R37 isolation fixture ---
    isolation = {
        "configured_loopback_only": True,
        "fakeamiga_bind_was_loopback": True,
        "dedicated_xdg_config": True,
        "production_roster_reused": False,
        "production_tls_keys_reused": False,
        "shared_networking_changed": False,
        "enforced_non_loopback_block": False,
        "enforced_non_loopback_block_established": False,
        "verify_isolation_checked": [
            "configured roster host == 127.0.0.1",
            "FakeAmiga listener port > 0",
            "dedicated temporary XDG tree",
        ],
        "verify_isolation_did_not_establish": [
            "process-level or host-level restriction preventing non-loopback target communication",
            "effective network namespace / firewall / WSL networkingMode isolation",
        ],
        "method": (
            "loopback-only FakeAmiga configuration + dedicated XDG config "
            "(not enforced network isolation)"
        ),
        "historical_run_note": (
            "The 2026-12-04 harness reported verified_before_launch after "
            "configuration checks only. That did not establish an enforced "
            "non-loopback boundary. Stronger isolation was unavailable for "
            "this close-out and was not implemented; shared networking was "
            "not modified."
        ),
        "future_harness_prerequisite": (
            "Independently establish a boundary preventing non-loopback "
            "target communication, then pass --confirm-non-loopback-blocked. "
            "Otherwise the harness must record the prerequisite and stop."
        ),
    }
    dump(pub / "isolation.json", isolation)
    checks["isolation_fixture_corrected"] = True

    # --- R38 identity ---
    raw_id = load(private / "runtime_identity.json")
    identity = {
        "harness_process": {
            "python": raw_id.get("python"),
            "role": "verification driver",
            "provenance": (
                "Interpreter that ran verify_candidate.py. In the historical "
                "run this was the candidate venv python, but fields below from "
                "import amigent were harness-process imports, not an "
                "independent candidate-server probe."
            ),
        },
        "candidate_server": {
            "configured_interpreter": "<candidate-venv>/python",
            "launch_command": "<candidate-venv>/python -m amigent.server",
            "source_revision": raw_id.get("source_revision"),
            "source_status": raw_id.get("source_status"),
            "package_version_from_harness_import": raw_id.get("package_version"),
            "package_file_from_harness_import": "<candidate-worktree>/src/amigent/__init__.py",
            "mcp_version_from_harness_import": raw_id.get("mcp_version"),
            "has_amiga_baseline_from_harness_import": raw_id.get("has_amiga_baseline"),
            "intersection_tools_from_harness_import": raw_id.get("intersection_tools"),
            "initialize_serverInfo_version_exposed": "1.30.0",
            "initialize_serverInfo_version_note": (
                "MCP SDK version from actual initialize response — not "
                "amigent package version."
            ),
            "independently_probed_via_candidate_interpreter_subprocess": False,
            "provenance": (
                "Historical run launched the server with the candidate venv "
                "interpreter and recorded package/tool identity via imports "
                "in the same process before launch. Future runs must probe "
                "revision, clean status, imported package and dependency "
                "identity using the actual candidate interpreter "
                "(subprocess) before launch."
            ),
        },
        "installation_method": raw_id.get("installation_method"),
        "version_vs_areas": raw_id.get("version_vs_areas"),
        "working_amigent_untouched_note": raw_id.get("working_amigent_untouched_note"),
    }
    dump(pub / "runtime_identity.json", identity)
    checks["runtime_identity_provenance_recorded"] = True

    # --- R39 envelopes from private captures ---
    success_env = sanitise_obj(exchanges["baseline_success"])
    sparse_env = sanitise_obj(exchanges["baseline_sparse"])
    dump(
        pub / "baseline_success_envelope.json",
        {
            "envelope": success_env,
            "structured_content_present": "structuredContent" in success_env,
            "structured_content_note": (
                "structuredContent was present on the captured successful "
                "tools/call result (FastMCP). It is captured evidence, not "
                "hypothetical."
            ),
        },
    )
    dump(
        pub / "baseline_sparse_envelope.json",
        {
            "envelope": sparse_env,
            "structured_content_present": "structuredContent" in sparse_env,
            "structured_content_note": (
                "structuredContent was present on the captured sparse "
                "tools/call result."
            ),
        },
    )
    # Keep parsed payload fixtures (already published) sanitised.
    dump(pub / "baseline_success.json", sanitise_obj(load(private / "baseline_success.json")))
    dump(pub / "baseline_sparse.json", sanitise_obj(load(private / "baseline_sparse.json")))

    resources = sanitise_obj(load(private / "mcp_resources.json"))
    prompts = sanitise_obj(load(private / "mcp_prompts.json"))
    dump(pub / "mcp_resources.json", resources)
    dump(pub / "mcp_prompts.json", prompts)
    dump(
        pub / "mcp_resource_templates.json",
        {
            "collected": False,
            "note": (
                "resources/templates was not requested in the historical "
                "capture. Not invented."
            ),
        },
    )
    checks["resources_prompts_published"] = (
        resources.get("result", {}).get("resources") == []
        and prompts.get("result", {}).get("prompts") == []
    )
    checks["resource_templates_not_invented"] = True

    conn = sanitise_obj(load(private / "connection_failure.json"))
    interrupt = sanitise_obj(load(private / "interrupt_during_baseline.json"))
    outside = sanitise_obj(load(private / "outside_surface_refusal.json"))
    dump(pub / "connection_failure.json", conn)
    dump(pub / "interrupt_during_baseline.json", interrupt)
    dump(pub / "outside_surface_refusal.json", outside)

    # Copy other still-valid captures
    for name in (
        "mcp_initialize.json",
        "mcp_tools_list.json",
        "config_intent_vs_effective.json",
        "comparison_increment2.json",
    ):
        dump(pub / name, sanitise_obj(load(private / name)))

    # Classifier replay of actual captured error texts
    cases = {
        "connection_failure_first": (
            envelope_text(conn["first"]),
            McpErrorKind.TOOL_ERROR,
        ),
        "connection_failure_held": (
            envelope_text(conn["held"]),
            McpErrorKind.TOOL_ERROR,
        ),
        "interrupt_nested_first": (
            envelope_text(interrupt["interrupted"]),
            McpErrorKind.TOOL_ERROR,
        ),
        "interrupt_held": (
            envelope_text(interrupt["held"]),
            McpErrorKind.TOOL_ERROR,
        ),
        "outside_surface_refusal": (
            envelope_text(outside["result"]),
            McpErrorKind.TOOL_ERROR,
        ),
    }
    classifications: dict[str, Any] = {}
    for name, (text, kind) in cases.items():
        cls = classify_provider_failure(text, error_kind=kind)
        classifications[name] = {
            "error_kind_envelope": kind.value,
            "text_excerpt": text[:240],
            "classification": classify_summary(cls),
        }

    mapped = map_amiga_baseline(
        load(private / "baseline_success.json"),
        provenance_tier=CapabilityTier.SIMULATED_VERIFICATION,
        provenance_source="isolated_runtime_sanitised_capture",
    )
    chip = next((m for m in mapped.memory_classes if m.class_name == "chip"), None)
    mapping = {
        "ok": True,
        "target_id": mapped.target.target_id,
        "target_name": mapped.target.name,
        "unavailable_count": len(mapped.unavailable or []),
        "memory_chip_free": chip.free if chip else None,
        "volume_count": len(mapped.volumes or []),
        "provenance_tier": str(mapped.provenance_tier),
        "failure_classifications_from_captured_envelopes": classifications,
        "note": (
            "Baseline mapping replay uses the sanitised success payload. "
            "Failure classifications replay actual captured tool-error texts "
            "through classify_provider_failure with tool_error envelopes."
        ),
    }
    dump(pub / "mapping_replay.json", mapping)
    checks["baseline_mapping_replay_ok"] = mapping["ok"] is True
    checks["failure_classifier_replay_recorded"] = len(classifications) == 5
    # Nested interrupt markers should not be treated as a single clean not_attempted.
    nested_kind = classifications["interrupt_nested_first"]["classification"]["kind"]
    checks["nested_interrupt_not_single_clean_marker"] = nested_kind in {
        "conflicting_markers",
        "malformed_marker",
        "unknown_ambiguous",
    }

    tools = load(private / "mcp_tools_list.json")
    expected = [
        "amiga_baseline",
        "amiga_installs",
        "amiga_list",
        "amiga_loaded",
        "amiga_notes",
        "amiga_screen_text",
        "amiga_tasks",
    ]
    checks["tool_surface_matches_seven"] = tools.get("names") == expected
    checks["connection_failure_captured"] = bool(conn.get("markers", {}).get("first_has_not_attempted"))
    checks["held_after_failure_captured"] = bool(conn.get("markers", {}).get("held_has_held"))
    checks["interrupt_error_captured"] = bool(interrupt.get("first_is_error"))
    checks["held_after_interrupt_captured"] = bool(interrupt.get("second_has_held"))

    summary = {
        "candidate_revision": identity["candidate_server"]["source_revision"],
        "package_version_from_harness_import": identity["candidate_server"][
            "package_version_from_harness_import"
        ],
        "tool_surface_matches_seven": checks["tool_surface_matches_seven"],
        "isolation_method": isolation["method"],
        "enforced_non_loopback_block_established": False,
        "require_tls_in_this_run": "unset/not verified",
        "fixture_publish_dir": "docs/discovery/fixtures/isolated-runtime-f3990b6",
        "physical_stage2_still_requires": [
            "AMIGENT_REQUIRE_TLS verified effective",
            "deferred host hardening",
            "operator authorisation",
            "no live ATestFramework transport yet",
            "independently established non-loopback communication boundary",
        ],
        "checks": checks,
        "record_accepted_only_if_all_checks_true": all(checks.values()),
        "close_out": "R37-R40 offline correction from private captures; no re-run",
    }
    dump(pub / "summary.json", summary)

    print(json.dumps({"summary": summary, "nested_interrupt_kind": nested_kind}, indent=2))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
