"""Offline world for Phase 3 physical formal observation rehearsals and tests.

The restricted physical launcher starts a **real subprocess**: a stdlib-only
``amigent.server`` stand-in written into a temporary package. The stand-in
speaks newline-delimited MCP JSON-RPC over stdio, records every request it
receives, and performs **no network I/O**. It is neither AmiGent nor FakeAmiga
and never contacts an Amiga.

Candidate pin checks (``validate_candidate_identity`` and
``require_live_candidate_digest``) are substituted inside
``substituted_candidate_pins()`` only, because the stand-in is not the pinned
candidate tree. Every report produced with this world records
``candidate_pins_substituted: true``.

``genuine=True`` worlds exercise the non-fictional ownership wiring with a real
operator-approval issuance chain against a TEST-NET-1 documentation endpoint
(192.0.2.0/24, never contacted). Their Observed-labelled evidence exists only
in temporary directories and is never a physical observation; committed
fixtures use path-verification (Simulated) worlds only.
"""

from __future__ import annotations

import contextlib
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

PV_HOST = "127.0.0.1"
GENUINE_HOST = "192.0.2.80"
BASE_PORT = 6800
CTL_PORT = 6900
KEY = "atest-formal-observation-offline-key"
PIN_MATERIAL = (
    b"-----BEGIN CERTIFICATE-----\nFORMAL-OBSERVATION-OFFLINE\n"
    b"-----END CERTIFICATE-----\n"
)
ROSTER_ID = "amiga-" + "f" * 32
MACHINE = "PhysFormal"
TARGET_ID = "fictional-phys-formal-1"
RETAINED_RUN = "7d0c2a51-3f7e-4b8e-9a51-0c2f6b1e9d44"
RETAINED_SESSION = "sess-retained-formal-baseline"
RETAINED_AT = "2026-12-04T06:00:00Z"
POPULATED_LISTING = "DIR          0 2026-11-02 10:00:00 T"

SERVER_SOURCE = r'''"""Offline stdio MCP stand-in (no network I/O). Not AmiGent, not FakeAmiga."""
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCENARIO = json.loads((HERE / "scenario.json").read_text(encoding="utf-8"))
CALLS = HERE / "calls.jsonl"


def _log(entry):
    with CALLS.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, sort_keys=True) + "\n")


def _send(obj):
    sys.stdout.buffer.write((json.dumps(obj) + "\n").encode("utf-8"))
    sys.stdout.buffer.flush()


def _reply(rid, result):
    _send({"jsonrpc": "2.0", "id": rid, "result": result})


def main():
    mode = SCENARIO.get("mode", "success")
    _log({"event": "start", "pid": os.getpid()})
    if mode == "exit_on_start":
        return 3
    for raw in sys.stdin.buffer:
        line = raw.strip()
        if not line:
            continue
        msg = json.loads(line)
        method = msg.get("method")
        rid = msg.get("id")
        params = msg.get("params") or {}
        _log({"event": "request", "method": method, "params": params})
        if rid is None:
            continue
        if method == "initialize":
            if mode == "bad_protocol":
                _reply(rid, {"protocolVersion": "1999-01-01",
                             "serverInfo": {"name": "amigent"}})
                continue
            _reply(rid, {
                "protocolVersion": "2025-06-18",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "amigent", "version": "offline-stand-in"},
            })
            continue
        if method == "tools/list":
            _reply(rid, {"tools": SCENARIO["tools"]})
            continue
        if method == "tools/call":
            if mode == "exit_on_call":
                return 4
            if mode == "hang_on_call":
                time.sleep(float(SCENARIO.get("hang_s", 30)))
                continue
            if mode == "tool_error":
                _reply(rid, {"content": [{"type": "text",
                                          "text": SCENARIO.get("error_text", "")}],
                             "isError": True})
                continue
            if mode == "malformed_envelope":
                _reply(rid, {"content": "not-a-content-list", "isError": False})
                continue
            _reply(rid, {"content": [{"type": "text",
                                      "text": SCENARIO.get("list_text", "")}],
                         "isError": False})
            continue
        _send({"jsonrpc": "2.0", "id": rid,
               "error": {"code": -32601, "message": "method not found"}})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _restricted_tools() -> list[dict[str, Any]]:
    from atestframework.adapt.mcp.simulated import compatible_restricted_tools

    return [
        {
            "name": t.name,
            "description": t.description,
            "inputSchema": dict(t.input_schema),
            "annotations": dict(t.annotations),
        }
        for t in compatible_restricted_tools()
    ]


@contextlib.contextmanager
def substituted_candidate_pins() -> Iterator[None]:
    """Substitute candidate pin checks for the offline stand-in only."""
    from atestframework.adapt.mcp import physical_launch

    saved = (
        physical_launch.validate_candidate_identity,
        physical_launch.require_live_candidate_digest,
    )
    physical_launch.validate_candidate_identity = lambda record: None
    physical_launch.require_live_candidate_digest = (
        lambda src, *, identity_digest=None: identity_digest or ""
    )
    try:
        yield
    finally:
        (
            physical_launch.validate_candidate_identity,
            physical_launch.require_live_candidate_digest,
        ) = saved


def smoke_definition_path() -> Path:
    return (
        Path(__file__).resolve().parents[2]
        / "examples"
        / "tests"
        / "observe_directory_listing_physical_ram_smoke.json"
    )


def load_smoke_definition(path: Path | None = None) -> tuple[Any, dict[str, Any]]:
    from atestframework.model.load import load_test_definition

    spec = Path(path) if path is not None else smoke_definition_path()
    raw = json.loads(spec.read_text(encoding="utf-8"))
    return load_test_definition(raw), raw


@dataclass
class OfflineWorld:
    root: Path
    genuine: bool
    registration: Any
    binding: Any
    authorisation: Any
    preflight: Any
    identity: dict[str, Any]
    identity_path: Path
    xdg: Path
    defn: Any
    raw: dict[str, Any] | None
    # None when a real candidate identity is supplied (isolated rehearsal).
    package_dir: Path | None
    retained: Any
    key: str = KEY
    ctl_port: int = CTL_PORT
    issued_approval: Any = None
    extra: dict[str, Any] = field(default_factory=dict)

    def set_scenario(self, **scenario: Any) -> None:
        if self.package_dir is None:
            raise RuntimeError("scenario applies to the offline stand-in only")
        data = {"mode": "success", "list_text": "", "tools": _restricted_tools()}
        data.update(scenario)
        (self.package_dir / "scenario.json").write_text(
            json.dumps(data, indent=2) + "\n", encoding="utf-8"
        )

    def provider_events(self) -> list[dict[str, Any]]:
        if self.package_dir is None:
            return []
        path = self.package_dir / "calls.jsonl"
        if not path.is_file():
            return []
        return [
            json.loads(line)
            for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def provider_starts(self) -> int:
        return sum(1 for e in self.provider_events() if e.get("event") == "start")

    def provider_tool_calls(self) -> list[dict[str, Any]]:
        return [
            e["params"]
            for e in self.provider_events()
            if e.get("event") == "request" and e.get("method") == "tools/call"
        ]

    def prepare(self, **kwargs: Any) -> Any:
        from atestframework.adapt.amigent.physical_formal_observation import (
            prepare_physical_formal_observation,
        )

        params: dict[str, Any] = dict(
            registration=self.registration,
            binding=self.binding,
            authorisation=self.authorisation,
            preflight=self.preflight,
            test_definition=self.defn,
            identity_path=self.identity_path,
            xdg_config_home=self.xdg,
            key=self.key,
            ctl_port=self.ctl_port,
            raw=self.raw,
        )
        params.update(kwargs)
        return prepare_physical_formal_observation(**params)


def _install_provider(root: Path) -> tuple[Path, dict[str, Any]]:
    pkg = root / "provider" / "pkg" / "amigent"
    pkg.mkdir(parents=True, exist_ok=True)
    (pkg / "__init__.py").write_text(
        '"""Offline stand-in package (not AmiGent)."""\n', encoding="utf-8"
    )
    (pkg / "server.py").write_text(SERVER_SOURCE, encoding="utf-8")
    identity = {
        "executable": sys.executable,
        "candidate_python": sys.executable,
        "package_file": str((pkg / "__init__.py").resolve()),
        "package_version": "1.5.0",
        "mcp_version": "1.30.0",
        "src_content_digest": "offline-stand-in-not-pinned-candidate",
        "source_revision": "offline-stand-in",
        "source_tree": "offline-stand-in",
        "source_status": "clean",
        "has_amiga_baseline": True,
    }
    return pkg, identity


def _prepare_xdg(xdg: Path, host: str, *, key: str, pin_material: bytes) -> None:
    cfg = xdg / "amigent"
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / f"key-{host}").write_text(key + "\n", encoding="utf-8")
    (cfg / f"key-{ROSTER_ID}").write_text(key + "\n", encoding="utf-8")
    entry = {
        "id": ROSTER_ID,
        "name": MACHINE,
        "host": host,
        "seen": [host],
        "default": True,
    }
    (cfg / "amigas.json").write_text(json.dumps([entry], indent=2) + "\n", encoding="utf-8")
    for stem in (host, ROSTER_ID, MACHINE):
        (cfg / f"tls-{stem}.pem").write_bytes(pin_material)


def _plant_retained_baseline(root: Path, binding: Any) -> str:
    """Synthetic retained baseline evidence (offline; never a new observation)."""
    from atestframework.results.types import (
        EvidenceCompleteness,
        FunctionalVerdict,
        InfrastructureOutcome,
        RunResult,
    )

    evidence = root / "sessions" / RETAINED_SESSION / "evidence"
    evidence.mkdir(parents=True, exist_ok=True)
    ref = f"sessions/{RETAINED_SESSION}/evidence/baseline_result.json"
    (evidence / "baseline_result.json").write_text(
        json.dumps(
            {
                "run_id": RETAINED_RUN,
                "session_id": RETAINED_SESSION,
                "framework_target_id": binding.framework_target_id,
                "observed_at_utc": RETAINED_AT,
                "baseline": {
                    "ok": True,
                    "provenance_tier": "observed",
                    "provenance_source": "restricted_physical_observation",
                },
                "operation_timing": {
                    "elapsed_operation_s": 1.5,
                    "enforced_budget_s": 60.0,
                },
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (evidence / "final_disposition.json").write_text(
        json.dumps(
            {
                "run_id": RETAINED_RUN,
                "session_id": RETAINED_SESSION,
                "framework_target_id": binding.framework_target_id,
                "successful_baseline_collection": True,
                "is_verified_operational_baseline": False,
                "fully_complete": True,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    runs = root / "runs" / RETAINED_RUN
    runs.mkdir(parents=True, exist_ok=True)
    result = RunResult(
        run_id=RETAINED_RUN,
        test_id="physical:restricted_admission",
        target_id=binding.framework_target_id,
        functional=FunctionalVerdict.NOT_EXECUTED,
        infrastructure=InfrastructureOutcome.COMPLETED,
        evidence_completeness=EvidenceCompleteness.COMPLETE,
        messages=["retained baseline (synthetic offline fixture)"],
    )
    (runs / "result.json").write_text(
        json.dumps(result.to_dict(), indent=2) + "\n", encoding="utf-8"
    )
    return ref


def _pre_evidence(ref: str) -> Any:
    from atestframework.adapt.amigent.physical_preflight import (
        ReadonlyDiscoveryPreEvidence,
    )

    return ReadonlyDiscoveryPreEvidence(
        retained_observed_baseline_run_id=RETAINED_RUN,
        retained_baseline_observed_at_utc=RETAINED_AT,
        retained_baseline_provenance_tier="observed",
        retained_baseline_evidence_ref=ref,
        unattended_readonly_discovery_accepted=True,
        no_competing_clients_policy=True,
        residual_host_egress_accepted_for_readonly_discovery=True,
        o5_daemon_tls_uncertainty_accepted=True,
        limited_resource_effects_acknowledged=True,
        physical_recovery_known_available=True,
        no_fresh_console_telemetry_required=True,
        no_rebootstrap_required=True,
        recorded_at_utc="2026-12-04T08:00:00Z",
    )


def build_offline_world(
    root: Path,
    *,
    genuine: bool = False,
    defn: Any = None,
    raw: dict[str, Any] | None = None,
    session_id: str = "sess-formal-obs-1",
    authorisation_id: str = "auth-formal-obs-1",
    approved_digest: str | None = None,
    operation_class: str = "formal_observation",
    issue: bool = True,
    scenario: dict[str, Any] | None = None,
    identity: dict[str, Any] | None = None,
    pin_material: bytes = PIN_MATERIAL,
    base_port: int = BASE_PORT,
    ctl_port: int = CTL_PORT,
    key: str = KEY,
) -> OfflineWorld:
    """Build registration, retained pre-evidence, contract and provider stand-in.

    ``approved_digest`` overrides the digest bound into the contract (refusal
    tests). ``issue`` controls real operator-approval issuance for genuine worlds.
    Supplying ``identity`` (a verified candidate record) skips the stand-in;
    the isolated rehearsal then passes FakeAmiga's certificate, port and key.
    """
    from atestframework.adapt.amigent.list_admission import (
        canonical_list_contract_arguments,
    )
    from atestframework.adapt.amigent.physical_authorisation import (
        SessionAuthorisation,
        issue_real_session_approval,
        mint_simulated_physical_path_authorisation,
        registration_contract_digest,
    )
    from atestframework.adapt.amigent.physical_binding import PhysicalTargetBinding
    from atestframework.adapt.amigent.physical_network import tls_fingerprint
    from atestframework.adapt.amigent.physical_operator_approval import (
        build_session_approval_proposal,
        persist_session_approval_proposal,
        record_operator_approval_response,
    )
    from atestframework.adapt.amigent.physical_preflight import (
        build_operator_preflight_from_console_package,
        fictional_complete_preflight,
        persist_readonly_discovery_pre_evidence,
    )
    from atestframework.adapt.amigent.physical_registration import (
        PhysicalRegistrationStore,
    )
    from atestframework.model.digest import test_specification_digest

    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    auth_root = root / "authoritative"
    auth_root.mkdir(parents=True, exist_ok=True)
    if defn is None:
        defn, raw = load_smoke_definition()
    digest = (
        approved_digest
        if approved_digest is not None
        else test_specification_digest(defn)
    )
    package_dir: Path | None = None
    if identity is None:
        package_dir, identity = _install_provider(root)
    identity_path = root / "identity.json"
    identity_path.write_text(json.dumps(identity, indent=2) + "\n", encoding="utf-8")
    host = GENUINE_HOST if genuine else PV_HOST
    binding = PhysicalTargetBinding(
        framework_target_id=TARGET_ID,
        amigent_roster_id=ROSTER_ID,
        machine_selector=MACHINE,
        network_endpoint=f"{host}:{base_port}",
        tls_peer_identity=tls_fingerprint(pin_material),
        operator_hardware_identity="operator-label:offline-formal-observation",
        status="operator_confirmed" if genuine else "host_verified",
        notes=("offline formal observation world; synthetic provider stand-in",),
    )
    registration = PhysicalRegistrationStore(auth_root)
    registration.register(binding)
    ref = _plant_retained_baseline(auth_root, binding)
    retained = _pre_evidence(ref)
    persist_readonly_discovery_pre_evidence(
        authoritative_root=auth_root, session_id=session_id, record=retained
    )
    xdg = root / "xdg"
    _prepare_xdg(xdg, host, key=key, pin_material=pin_material)

    issued = None
    if genuine:
        preflight = build_operator_preflight_from_console_package(
            framework_target_id=binding.framework_target_id,
            record_id="console-preflight-offline-formal",
            o1_session_header="offline formal observation package",
            o2_environment="Workbench",
            o3_os_identity="ApolloOS (synthetic offline label)",
            o6_host_runtime="offline stand-in / 1.5.0 / mcp 1.30.0",
            o7_memory_and_reserve=(
                "chip_free=1048576 B; fast_free=8388608 B; total_free=9437184 B; "
                "operator_reserve=adequate_for_single_baseline"
            ),
            o8_responsiveness_and_ram="responsive=yes; ram_usable=yes",
            o9_physical_recovery="recovery_available=yes; console+power",
            o10_binding=binding.framework_target_id,
            o11_package_seal="offline sealed",
            no_concurrent_amigents_confirmed=True,
        )
        auth = SessionAuthorisation(
            authorisation_id=authorisation_id,
            contact_mode="physical",
            framework_target_id=binding.framework_target_id,
            amigent_roster_id=binding.amigent_roster_id,
            machine_selector=binding.machine_selector,
            network_endpoint=binding.network_endpoint,
            tls_certificate_fingerprint=binding.tls_peer_identity,
            operator_hardware_identity=binding.operator_hardware_identity,
            runtime_identity_digest=str(identity["src_content_digest"]),
            runtime_package_file=str(identity["package_file"]),
            runtime_package_version=str(identity["package_version"]),
            runtime_mcp_version=str(identity["mcp_version"]),
            authoritative_root=str(auth_root.resolve()),
            preflight_contract_digest=preflight.contract_digest(),
            registration_contract_digest=registration_contract_digest(binding),
            session_id=session_id,
            fictional=False,
            permitted_operation="amiga_list",
            permitted_arguments=canonical_list_contract_arguments(),
            operation_class=operation_class,
            operator_supervision_confirmed=False,
            residual_host_egress_acknowledged=True,
            volatile_session_refresh_digest=retained.contract_digest(),
            o5_daemon_tls_uncertainty_accepted=True,
            **(
                {"test_specification_digest": digest}
                if operation_class == "formal_observation"
                else {}
            ),
        )
        if issue:
            xdg.mkdir(parents=True, exist_ok=True)
            proposal = build_session_approval_proposal(
                authorisation=auth,
                runtime_interpreter=identity["executable"],
                dedicated_xdg_config_home=xdg,
            )
            persist_session_approval_proposal(
                authoritative_root=auth_root, proposal=proposal
            )
            attestation = record_operator_approval_response(
                proposal=proposal,
                operator_response_text=(
                    f"I approve session contract {proposal.proposal_digest}"
                ),
            )
            issued = issue_real_session_approval(
                authoritative_root=auth_root,
                authorisation=auth,
                runtime_interpreter=identity["executable"],
                dedicated_xdg_config_home=xdg,
                operator_approval_attestation=attestation,
            )
    else:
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
            tls_pin_material=pin_material,
            permitted_operation="amiga_list",
            permitted_arguments=canonical_list_contract_arguments(),
            operation_class=operation_class,
            test_specification_digest=(
                digest if operation_class == "formal_observation" else ""
            ),
            volatile_session_refresh_digest=retained.contract_digest(),
        )

    world = OfflineWorld(
        root=root,
        genuine=genuine,
        registration=registration,
        binding=binding,
        authorisation=auth,
        preflight=preflight,
        identity=identity,
        identity_path=identity_path,
        xdg=xdg,
        defn=defn,
        raw=raw,
        package_dir=package_dir,
        retained=retained,
        key=key,
        ctl_port=ctl_port,
        issued_approval=issued,
    )
    if package_dir is not None:
        world.set_scenario(**(scenario or {}))
    return world


__all__ = [
    "GENUINE_HOST",
    "KEY",
    "OfflineWorld",
    "POPULATED_LISTING",
    "PV_HOST",
    "RETAINED_RUN",
    "TARGET_ID",
    "build_offline_world",
    "load_smoke_definition",
    "substituted_candidate_pins",
]
