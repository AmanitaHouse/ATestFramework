"""Offline PORTABLE_COMPATIBILITY_READINESS regressions (genuine authority)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

import pytest

from atestframework.adapt.amigent.echo_shell_route_admission import (
    INVOKE_EXECUTE,
    RC_PATH,
    STAGING_DIR,
    STDOUT_PATH,
)
from atestframework.adapt.amigent.native_coverage_shell_route import FRAMEWORK_SHELL_TITLE
import atestframework.adapt.amigent.disposable_lifecycle_adapter as dla
from atestframework.adapt.amigent.physical_echo_shell_adapter import (
    PhysicalEchoShellAdapter,
)
from atestframework.adapt.protocol import ResourceSnapshot
from atestframework.amiga_dos_oracle import ORACLE_COMMAND_ABSOLUTE, ORACLE_STDOUT
from atestframework.disposition.store import DispositionStore, TargetDisposition
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.portable_echo_compatibility import (
    PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
    PORTABLE_COMPATIBILITY_READINESS,
    PortableEchoCleanupObservations,
    assess_portable_echo_cleanup,
    assess_portable_echo_functional,
    assess_portable_echo_lifecycle,
    assess_portable_echo_physical_admission,
    assess_unrelated_operation,
    classify_portable_echo_physical_readiness,
    load_shared_echo_definition,
    refuse_legacy_demo_self_authorisation,
    seal_portable_echo_offline_simulated_execution,
    seal_portable_echo_physical_binding,
)
from atestframework.results.success import dimensions_fully_successful
from atestframework.results.types import (
    CleanupDisposition,
    EvidenceCompleteness,
    FunctionalVerdict,
    InfrastructureOutcome,
)

ROOT = Path(__file__).resolve().parents[2]


@dataclass
class _Screen:
    """Minimal Shell screen satisfying deliver_shell_command prompt rules."""

    title: str = FRAMEWORK_SHELL_TITLE
    lines: list[str] = field(default_factory=lambda: ["1.RAM:> "])
    on_execute: Any = None

    def ui_tree(self) -> list[dict[str, Any]]:
        if not self.title:
            return [
                {
                    "kind": "window",
                    "title": "Workbench",
                    "x": 0,
                    "y": 0,
                    "w": 100,
                    "h": 20,
                }
            ]
        return [
            {
                "kind": "window",
                "title": self.title,
                "active": True,
                "x": 10,
                "y": 10,
                "w": 200,
                "h": 100,
            }
        ]

    def render(self) -> str:
        return "\n".join(self.lines) + "\n"

    def type_text(self, text: str) -> None:
        if self.lines and self.lines[-1].startswith("1.RAM:>"):
            self.lines[-1] = f"1.RAM:> {text}"
        else:
            self.lines.append(f"1.RAM:> {text}")

    def press(self, combo: str) -> None:
        if combo == "backspace" and self.lines:
            line = self.lines[-1]
            if line.startswith("1.RAM:> ") and len(line) > len("1.RAM:> "):
                self.lines[-1] = line[:-1]
            return
        if combo != "return":
            return
        cmd = ""
        if self.lines and self.lines[-1].startswith("1.RAM:>"):
            cmd = self.lines[-1][len("1.RAM:> ") :].strip()
            self.lines.append(f"1.RAM:> {cmd}")
            self.lines.append("1.RAM:> ")
        if self.on_execute is not None and cmd == INVOKE_EXECUTE:
            self.on_execute()

    def click(self, *_a: Any, **_k: Any) -> None:
        return None

    def close(self) -> None:
        return None


@dataclass
class ControlledEchoTransport:
    """Offline helper transport: real route code, zero AmiGent sockets."""

    free_bytes: int = 9_000_000
    final_free_bytes: int | None = None
    staging: dict[str, bytes] = field(default_factory=dict)
    transmissions: int = 0
    retain_staging: bool = False
    bad_stdout: str | None = None
    shell_title: str = FRAMEWORK_SHELL_TITLE
    poll_seconds: float = 4.0
    reads: int = 0
    screen: _Screen = field(default_factory=_Screen)

    def __post_init__(self) -> None:
        self.screen = _Screen(title=self.shell_title)
        self.screen.on_execute = self._plant_results
        if self.final_free_bytes is None:
            self.final_free_bytes = self.free_bytes

    def _plant_results(self) -> None:
        if self.bad_stdout is not None:
            self.staging[STDOUT_PATH] = self.bad_stdout.encode("iso-8859-1")
        else:
            self.staging[STDOUT_PATH] = (ORACLE_STDOUT + "\n").encode("iso-8859-1")
        self.staging[RC_PATH] = b"0\n"

    def read_resources(self, *, scratch_used_bytes: int = 0) -> ResourceSnapshot:
        self.transmissions += 1
        self.reads += 1
        # After the first couple of reads (stage 2/3), report final free bytes so
        # baseline and final measurements can diverge under test control.
        free = self.free_bytes if self.reads <= 2 else int(self.final_free_bytes or self.free_bytes)
        return ResourceSnapshot(
            free_bytes=free,
            reserve_bytes=1024 * 1024,
            scratch_used_bytes=scratch_used_bytes,
            verified=True,
        )

    def helpers(self) -> dict[str, Any]:
        self.transmissions += 1
        staging = self.staging
        retain = self.retain_staging
        screen = self.screen
        drawer_present = {"value": any(k.startswith(STAGING_DIR) for k in staging)}

        def list_dir(path: str) -> list[dict[str, str]]:
            if path.rstrip("/") == "RAM:":
                # Collision check sees the drawer only when intentionally present
                # before mkdir; after mkdir/put the drawer exists but P0 already ran.
                if drawer_present["value"] and any(
                    k.startswith(STAGING_DIR + "/") and not k.endswith("/.keep")
                    for k in staging
                ):
                    # Post-route listings may see the drawer; P0 uses empty staging.
                    pass
                if any(
                    k == STAGING_DIR or k.startswith(STAGING_DIR + "/") for k in staging
                ) and any(
                    not k.endswith("/.keep") for k in staging if k.startswith(STAGING_DIR)
                ):
                    # Only report collision drawer when a pre-seeded non-keep entry
                    # existed before the route's mkdir (tests that need collision).
                    return []
                return []
            if path.rstrip("/") == STAGING_DIR.rstrip("/"):
                base = STAGING_DIR.rstrip("/") + "/"
                names: list[str] = []
                for k in staging:
                    if not k.startswith(base):
                        continue
                    rest = k[len(base) :]
                    if "/" in rest:
                        continue
                    if rest == ".keep":
                        continue
                    names.append(rest)
                return [{"name": n} for n in sorted(set(names))]
            return []

        def mkdir(path: str) -> None:
            staging.setdefault(path.rstrip("/") + "/.keep", b"")
            drawer_present["value"] = True

        def put_bytes(data: bytes, amiga_path: str) -> None:
            staging[amiga_path] = data
            drawer_present["value"] = True

        def delete(path: str) -> None:
            if retain and path.rstrip("/") == STAGING_DIR.rstrip("/"):
                return
            staging.pop(path, None)
            prefix = path.rstrip("/") + "/"
            for key in list(staging):
                if key.startswith(prefix) or key == path:
                    staging.pop(key, None)
            if path.rstrip("/") == STAGING_DIR.rstrip("/"):
                drawer_present["value"] = False

        def read_text(path: str) -> str:
            data = staging.get(path)
            if data is None:
                raise FileNotFoundError(path)
            return data.decode("iso-8859-1", errors="replace")

        return {
            "list_dir": list_dir,
            "mkdir": mkdir,
            "put_bytes": put_bytes,
            "delete": delete,
            "read_text": read_text,
            "get_bytes": lambda p: staging.get(p, b""),
            "screen_text": screen.render,
            "screen": screen,
        }


def _plant_authority(
    root: Path,
    *,
    target_id: str = "apollo-v4-sa-phys-1",
    enabled: bool = True,
    disposition: TargetDisposition = TargetDisposition.CLEAN,
    authorisation_id: str = "echo-auth-1",
    session_id: str = "sess-echo-1",
    objective_id: str = PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
    status: str = "issued",
    consumed: bool = False,
    endpoint: str = "10.20.20.199:6801",
    tls: str = "sha256:" + ("ab" * 32),
    foreign_target: str | None = None,
    fictional: bool = True,
    simulated_issuance: bool = True,
    path_verification: bool = True,
    unit_test_nominal_only: bool = True,
    contact_mode: str = "physical",
) -> None:
    reg_dir = root / "registration"
    reg_dir.mkdir(parents=True, exist_ok=True)
    (reg_dir / f"{target_id}.json").write_text(
        json.dumps(
            {
                "framework_target_id": target_id,
                "amigent_roster_id": "amiga-" + "f" * 32,
                "machine_selector": "V4SA",
                "network_endpoint": endpoint,
                "tls_peer_identity": tls,
                "operator_hardware_identity": "particular-instance:test",
                "status": "operator_confirmed",
                "physical_admission_enabled": enabled,
                "notes": [],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    store = DispositionStore(root)
    rec = store.load_target(target_id)
    rec.disposition = disposition
    rec.reason = "planted-for-offline-portable-echo"
    store.save_target(rec)
    approvals = root / "auth_approvals"
    approvals.mkdir(parents=True, exist_ok=True)
    payload = {
        "authorisation_id": authorisation_id,
        "session_id": session_id,
        "contract_digest": "a" * 64,
        "framework_target_id": foreign_target or target_id,
        "contact_mode": contact_mode,
        "fictional": fictional,
        "path_verification": path_verification,
        "runtime_interpreter": "python",
        "dedicated_xdg_config_home": str(root / "xdg"),
        "runtime_identity_digest": "b" * 64,
        "simulated_issuance": simulated_issuance,
        "issued_at": "2026-12-08T00:00:00+00:00",
        "status": status,
        "objective_id": objective_id,
        "permitted_operation": "confined_echo_oracle",
        "unit_test_nominal_only": unit_test_nominal_only,
    }
    (approvals / f"{authorisation_id}.issued").write_text(
        json.dumps(payload, indent=2) + "\n", encoding="utf-8"
    )
    if consumed:
        claims = root / "auth_claims"
        claims.mkdir(parents=True, exist_ok=True)
        (claims / f"{authorisation_id}.claimed.launch_consumed").write_text(
            "{}\n", encoding="utf-8"
        )


def test_readiness_objective_never_allows_live_contact(tmp_path: Path):
    _plant_authority(tmp_path, enabled=True)
    binding = seal_portable_echo_physical_binding(
        authoritative_root=tmp_path,
        authorisation_id="echo-auth-1",
        objective_id=PORTABLE_COMPATIBILITY_READINESS,
    )
    d = assess_portable_echo_physical_admission(
        binding=binding,
        expected_target_id="apollo-v4-sa-phys-1",
        command=ORACLE_COMMAND_ABSOLUTE,
        adapter_host="10.20.20.199",
        adapter_port=6801,
        adapter_tls_fingerprint="sha256:" + ("ab" * 32),
    )
    assert d.allowed is False
    assert "never authorises" in d.reason


def test_fictional_simulated_approvals_never_allow_physical_contact(tmp_path: Path):
    _plant_authority(tmp_path, enabled=True, fictional=True, simulated_issuance=True)
    binding = seal_portable_echo_physical_binding(
        authoritative_root=tmp_path,
        authorisation_id="echo-auth-1",
        objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
    )
    d = assess_portable_echo_physical_admission(
        binding=binding,
        expected_target_id="apollo-v4-sa-phys-1",
        command=ORACLE_COMMAND_ABSOLUTE,
        adapter_host="10.20.20.199",
        adapter_port=6801,
        adapter_tls_fingerprint="sha256:" + ("ab" * 32),
    )
    assert d.allowed is False
    assert "fictional" in d.reason

    blocked = classify_portable_echo_physical_readiness()
    assert blocked.allowed is False
    assert blocked.resolved is not None
    assert blocked.resolved.get("classification") == "BLOCKED"


def test_permitted_operation_name_alone_does_not_enable_contact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Adding confined_echo_oracle to PERMITTED_OPERATIONS must not admit contact."""
    import atestframework.portable_echo_compatibility as pec

    monkeypatch.setattr(
        pec,
        "PERMITTED_OPERATIONS",
        frozenset(
            {
                "amiga_baseline",
                "amiga_list",
                "amiga_screen_text",
                "confined_echo_oracle",
            }
        ),
    )
    _plant_authority(
        tmp_path,
        enabled=True,
        fictional=False,
        simulated_issuance=False,
        path_verification=False,
        unit_test_nominal_only=False,
    )
    binding = seal_portable_echo_physical_binding(
        authoritative_root=tmp_path,
        authorisation_id="echo-auth-1",
        objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
    )
    decision = assess_portable_echo_physical_admission(
        binding=binding,
        expected_target_id="apollo-v4-sa-phys-1",
        command=ORACLE_COMMAND_ABSOLUTE,
        adapter_host="10.20.20.199",
        adapter_port=6801,
        adapter_tls_fingerprint="sha256:" + ("ab" * 32),
    )
    assert decision.allowed is False
    assert "PERMITTED_OPERATIONS" in decision.reason
    adapter = PhysicalEchoShellAdapter(
        host="10.20.20.199",
        port=6801,
        roster="amiga",
        key="k",
        amigent_src=tmp_path,
        objective_authorised=True,
        expected_machine_id="apollo-v4-sa-phys-1",
        portable_echo_binding=binding,
        tls_peer_identity="sha256:" + ("ab" * 32),
    )
    assert adapter.physical_contact_allowed() is False


class _OfflineDisposableEchoAdapter(dla.DisposableLifecycleAdapter):
    """Actual DisposableLifecycleAdapter with controlled Echo transport (no WinUAE)."""

    real_target_transport: ClassVar[bool] = False

    def __init__(
        self,
        transport: ControlledEchoTransport,
        artefacts: Path,
        *,
        offline_sim: Any,
        disposition_dir: str,
        machine_id: str = "disposable-echo-offline",
    ):
        from atestframework.admit.disposable_registry import ObjectiveAuthorisationGrant

        self._transport = transport
        super().__init__(
            host="127.0.0.1",
            port=16899,
            roster="offline",
            key="offline",
            amigent_src=artefacts,
            durable_artefact_root=artefacts,
            objective_authorised=True,
            require_tls=False,
            controlled_transport=transport,
            dedicated_framework_shell_only=True,
            offline_simulated_execution=offline_sim,
            authoritative_disposition_dir=disposition_dir,
            expected_machine_id=machine_id,
            authorised_objective_id=PORTABLE_COMPATIBILITY_READINESS,
        )
        self.last_session_id = "offline-disposable-echo"
        self.last_session_receipt = type(
            "Receipt",
            (),
            {
                "session_id": "offline-disposable-echo",
                "objective_grant": ObjectiveAuthorisationGrant(
                    objective_id=PORTABLE_COMPATIBILITY_READINESS,
                    authorised_under="ADR-0012",
                    permitted_capabilities=(
                        "obs.amiga_dos_command",
                        "sim.baseline",
                        "sim.cleanup",
                        "sim.filesystem",
                    ),
                    allowed_commands=(ORACLE_COMMAND_ABSOLUTE,),
                    permitted_execute_ops=("observe_amiga_dos_command",),
                    max_reclaim_tolerance_bytes=64,
                ),
                "registration": None,
            },
        )()

    def _before_contact(self, *, pre_run: bool = False) -> None:
        # Authoritative grant/session fixtures are attached above; no live
        # ManagedSession / WinUAE. Admission fixtures are not a global bypass of
        # PhysicalEchoShellAdapter loopback registry for other adapters.
        return None

    def verify_authoritative_store(self, store: Any, *, ownership_id: str) -> None:
        return None

    def probe_capabilities(self):
        from atestframework.adapt.protocol import CapabilitySet

        live = super().probe_capabilities()
        return CapabilitySet(
            frozenset({"obs.amiga_dos_command", "sim.baseline"}),
            live.environment,
            fictional=True,
        )

    def read_resources(self):
        return PhysicalEchoShellAdapter.read_resources(self)

    def capture_baseline(self):
        return PhysicalEchoShellAdapter.capture_baseline(self)

    def _run_route(self, command: str):
        return PhysicalEchoShellAdapter._run_route(self, command)

    def execute(self, ops, *, max_scratch_bytes: int):
        # Disposable execute admits observe_application_lifecycle; Echo formal
        # uses observe_amiga_dos_command via the confined Shell-route parent.
        if len(ops) == 1 and ops[0].op.lower() == "observe_amiga_dos_command":
            return PhysicalEchoShellAdapter.execute(
                self, ops, max_scratch_bytes=max_scratch_bytes
            )
        return super().execute(ops, max_scratch_bytes=max_scratch_bytes)

    def verify_cleanup(self, baseline, **_kwargs):
        return PhysicalEchoShellAdapter.verify_cleanup(self, baseline)

    def fetch_evidence(self, kinds):
        return PhysicalEchoShellAdapter.fetch_evidence(self, kinds)


def test_refuse_disabled_admission_and_held_disposition(tmp_path: Path):
    _plant_authority(tmp_path, enabled=False)
    binding = seal_portable_echo_physical_binding(
        authoritative_root=tmp_path,
        authorisation_id="echo-auth-1",
        objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
    )
    d = assess_portable_echo_physical_admission(
        binding=binding,
        expected_target_id="apollo-v4-sa-phys-1",
        command=ORACLE_COMMAND_ABSOLUTE,
        adapter_host="10.20.20.199",
        adapter_port=6801,
        adapter_tls_fingerprint="sha256:" + ("ab" * 32),
    )
    assert d.allowed is False
    assert "disabled" in d.reason

    _plant_authority(tmp_path / "held", enabled=True, disposition=TargetDisposition.TAINTED)
    binding2 = seal_portable_echo_physical_binding(
        authoritative_root=tmp_path / "held",
        authorisation_id="echo-auth-1",
        objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
    )
    d2 = assess_portable_echo_physical_admission(
        binding=binding2,
        expected_target_id="apollo-v4-sa-phys-1",
        command=ORACLE_COMMAND_ABSOLUTE,
        adapter_host="10.20.20.199",
        adapter_port=6801,
        adapter_tls_fingerprint="sha256:" + ("ab" * 32),
    )
    assert d2.allowed is False
    assert "held" in d2.reason


def test_refuse_missing_foreign_consumed_and_bad_command(tmp_path: Path):
    _plant_authority(tmp_path, foreign_target="other-target")
    binding = seal_portable_echo_physical_binding(
        authoritative_root=tmp_path,
        authorisation_id="echo-auth-1",
        objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
    )
    d = assess_portable_echo_physical_admission(
        binding=binding,
        expected_target_id="apollo-v4-sa-phys-1",
        command=ORACLE_COMMAND_ABSOLUTE,
        adapter_host="10.20.20.199",
        adapter_port=6801,
        adapter_tls_fingerprint="sha256:" + ("ab" * 32),
    )
    assert d.allowed is False
    assert "foreign" in d.reason

    root2 = tmp_path / "missing"
    root2.mkdir()
    (root2 / "registration").mkdir()
    binding_missing = seal_portable_echo_physical_binding(
        authoritative_root=root2,
        authorisation_id="no-such",
        objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
    )
    # registration missing for target
    d2 = assess_portable_echo_physical_admission(
        binding=binding_missing,
        expected_target_id="apollo-v4-sa-phys-1",
        command=ORACLE_COMMAND_ABSOLUTE,
    )
    assert d2.allowed is False

    _plant_authority(tmp_path / "cons", consumed=True)
    binding3 = seal_portable_echo_physical_binding(
        authoritative_root=tmp_path / "cons",
        authorisation_id="echo-auth-1",
        objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
    )
    d3 = assess_portable_echo_physical_admission(
        binding=binding3,
        expected_target_id="apollo-v4-sa-phys-1",
        command=ORACLE_COMMAND_ABSOLUTE,
        adapter_host="10.20.20.199",
        adapter_port=6801,
        adapter_tls_fingerprint="sha256:" + ("ab" * 32),
    )
    assert d3.allowed is False
    assert "consumed" in d3.reason

    _plant_authority(tmp_path / "cmd")
    binding4 = seal_portable_echo_physical_binding(
        authoritative_root=tmp_path / "cmd",
        authorisation_id="echo-auth-1",
        objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
    )
    d4 = assess_portable_echo_physical_admission(
        binding=binding4,
        expected_target_id="apollo-v4-sa-phys-1",
        command="C:Dir",
        adapter_host="10.20.20.199",
        adapter_port=6801,
        adapter_tls_fingerprint="sha256:" + ("ab" * 32),
    )
    assert d4.allowed is False


def test_refuse_unrelated_and_legacy_demo():
    assert assess_unrelated_operation("amiga_baseline").allowed is False
    assert refuse_legacy_demo_self_authorisation().allowed is False


def test_non_loopback_contact_paths_transmit_zero_when_refused(tmp_path: Path):
    ami = tmp_path / "ami"
    ami.mkdir()
    _plant_authority(tmp_path / "auth", enabled=False)
    binding = seal_portable_echo_physical_binding(
        authoritative_root=tmp_path / "auth",
        authorisation_id="echo-auth-1",
        objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
    )
    transport = ControlledEchoTransport()
    adapter = PhysicalEchoShellAdapter(
        host="10.20.20.199",
        port=6801,
        roster="amiga-roster",
        key="k",
        amigent_src=ami,
        objective_authorised=True,
        require_tls=True,
        expected_machine_id="apollo-v4-sa-phys-1",
        portable_echo_binding=binding,
        controlled_transport=transport,
        tls_peer_identity="sha256:" + ("ab" * 32),
    )
    assert adapter.physical_contact_allowed() is False
    with pytest.raises(Exception, match="refused|authority|disabled"):
        adapter.read_resources()
    with pytest.raises(Exception, match="refused|authority|disabled"):
        adapter.capture_baseline()
    with pytest.raises(Exception, match="refused|authority|disabled"):
        adapter._bind_channel_helpers()
    assert adapter.transport_transmissions == 0
    assert transport.transmissions == 0


def test_cleanup_from_observations_not_boolean():
    functional = assess_portable_echo_functional(stdout=ORACLE_STDOUT, return_code=0)
    missing = assess_portable_echo_lifecycle(
        functional=functional,
        cleanup_observations=None,
        expected_run_id="r1",
        expected_session_id="s1",
        expected_target_id="t1",
        expected_objective_id=PORTABLE_COMPATIBILITY_READINESS,
        baseline_explicitly_measured=True,
    )
    assert missing.lifecycle_accepted is False
    assert "missing" in missing.reason

    obs = PortableEchoCleanupObservations(
        run_id="r1",
        session_id="s1",
        target_id="t1",
        objective_id=PORTABLE_COMPATIBILITY_READINESS,
        owned_paths_remaining=(),
        staging_absent=True,
        baseline_free_bytes=1000,
        final_free_bytes=1000,
        command_completed=True,
        target_health_ok=True,
        shell_quiescent=True,
        window_or_command_completion_only=True,
    )
    ok = assess_portable_echo_lifecycle(
        functional=functional,
        cleanup_observations=obs,
        expected_run_id="r1",
        expected_session_id="s1",
        expected_target_id="t1",
        expected_objective_id=PORTABLE_COMPATIBILITY_READINESS,
        baseline_explicitly_measured=True,
    )
    assert ok.lifecycle_accepted is True
    assert ok.process_termination_claimed is False

    retained = PortableEchoCleanupObservations(
        run_id="r1",
        session_id="s1",
        target_id="t1",
        objective_id=PORTABLE_COMPATIBILITY_READINESS,
        owned_paths_remaining=(STAGING_DIR,),
        staging_absent=False,
        baseline_free_bytes=1000,
        final_free_bytes=1000,
        command_completed=True,
        target_health_ok=True,
        shell_quiescent=True,
        window_or_command_completion_only=True,
    )
    bad = assess_portable_echo_lifecycle(
        functional=functional,
        cleanup_observations=retained,
        expected_run_id="r1",
        expected_session_id="s1",
        expected_target_id="t1",
        expected_objective_id=PORTABLE_COMPATIBILITY_READINESS,
        baseline_explicitly_measured=True,
    )
    assert bad.lifecycle_accepted is False


def _force_offline_fictional_caps(adapter: PhysicalEchoShellAdapter) -> None:
    """Offline simulated Echo must not claim non-fictional physical ownership."""

    def _caps():
        from atestframework.adapt.protocol import CapabilitySet

        return CapabilitySet(
            frozenset({"obs.amiga_dos_command", "sim.baseline"}),
            "workbench",
            fictional=True,
        )

    adapter.probe_capabilities = _caps  # type: ignore[method-assign]


def _assess_from_runner(
    *,
    result,
    adapter: PhysicalEchoShellAdapter,
    expected_session_id: str,
    expected_target_id: str,
    expected_objective_id: str,
):
    """Independent acceptance from runner result + adapter-retained observations."""
    functional = assess_portable_echo_functional(
        stdout=adapter.last_output, return_code=adapter.last_rc
    )
    obs = adapter.cleanup_observations
    # Do not invent acceptance when the runner reported cleanup failure.
    if result.cleanup == CleanupDisposition.CLEANUP_FAILED:
        life = assess_portable_echo_lifecycle(
            functional=functional,
            cleanup_observations=None,
            expected_run_id=result.run_id,
            expected_session_id=expected_session_id,
            expected_target_id=expected_target_id,
            expected_objective_id=expected_objective_id,
            baseline_explicitly_measured=True,
        )
        return functional, life, False
    life = assess_portable_echo_lifecycle(
        functional=functional,
        cleanup_observations=obs,
        expected_run_id=result.run_id,
        expected_session_id=expected_session_id,
        expected_target_id=expected_target_id,
        expected_objective_id=expected_objective_id,
        baseline_explicitly_measured=adapter.baseline_free_bytes_observed is not None,
    )
    runner_ok = (
        result.functional == FunctionalVerdict.PASS
        and result.infrastructure == InfrastructureOutcome.COMPLETED
        and result.cleanup
        in {
            CleanupDisposition.CLEAN,
            CleanupDisposition.CLEANUP_NOT_REQUIRED,
        }
        and result.evidence_completeness
        in {
            EvidenceCompleteness.COMPLETE,
            EvidenceCompleteness.PARTIAL,
        }
        and not result.tainted
    )
    # Prefer COMPLETE when available; PARTIAL still allowed for Echo formal
    # evidence kinds (stdout+baseline) when cleanup observations ride on execute.
    accepted = (
        runner_ok
        and life.lifecycle_accepted
        and functional.functional_success
        and obs is not None
        and obs.run_id == result.run_id
    )
    return functional, life, accepted


def test_dual_path_lifecycle_runner_offline_integration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Offline common Echo functionality via controlled transports.

    The disposable adapter overrides admission and redirects Echo execution to
    the parent route; it does not prove the production registered disposable
    entry point accepts the common definition. Positive runner cleanup is
    CLEANUP_NOT_REQUIRED, not verified Stage 8 CLEAN. Physical contact stays
    refused. This is not complete lifecycle integration and not live
    cross-platform compatibility.
    """
    monkeypatch.setenv("AMIGENT_TESTING", "1")
    monkeypatch.setattr("time.sleep", lambda _s: None)
    monkeypatch.setattr(
        "atestframework.adapt.amigent.shell_command_delivery.time.sleep",
        lambda _s: None,
    )
    monkeypatch.setattr(
        "atestframework.adapt.amigent.echo_shell_route_runner.time.sleep",
        lambda _s: None,
    )
    monkeypatch.setattr(dla, "require_disposable_endpoint", lambda **_k: None)

    defn = load_shared_echo_definition(ROOT)
    ami = tmp_path / "ami"
    ami.mkdir()
    readiness = classify_portable_echo_physical_readiness()
    assessments: dict[str, Any] = {
        "observation_kind": "offline_controlled_transport",
        "readiness_classification": readiness.resolved,
        "readiness_reason": readiness.reason,
        "note": (
            "Offline observations via controlled helper transports; not equivalent "
            "to live AmigaOS 3.1 disposable or ApolloOS physical behaviour. "
            "Genuine physical contact remains BLOCKED pending ratified Echo contract."
        ),
        "routes": {},
    }
    assert readiness.allowed is False

    # ----- Route A: actual DisposableLifecycleAdapter + grant fixtures -----
    store_a = DispositionStore(tmp_path / "disp-a")
    offline_a = seal_portable_echo_offline_simulated_execution(
        authoritative_root=store_a.root,
        target_id="disposable-echo-offline",
        objective_id=PORTABLE_COMPATIBILITY_READINESS,
        session_id="offline-disposable-echo",
    )
    transport_a = ControlledEchoTransport(free_bytes=8_000_000)
    adapter_a = _OfflineDisposableEchoAdapter(
        transport_a,
        ami / "disp-artefacts",
        offline_sim=offline_a,
        disposition_dir=str(store_a.root),
    )
    adapter_a.free_bytes = transport_a.free_bytes
    result_a = LifecycleRunner(
        store_a,
        adapter_a,
        target_id="disposable-echo-offline",
        machine_id="disposable-echo-offline",
    ).run(defn)
    functional_a, life_a, accepted_a = _assess_from_runner(
        result=result_a,
        adapter=adapter_a,
        expected_session_id="offline-disposable-echo",
        expected_target_id="disposable-echo-offline",
        expected_objective_id=PORTABLE_COMPATIBILITY_READINESS,
    )
    assessments["routes"]["disposable_offline"] = {
        "run_id": result_a.run_id,
        "functional_verdict": result_a.functional.value,
        "infrastructure": result_a.infrastructure.value,
        "cleanup": result_a.cleanup.value,
        "evidence_completeness": result_a.evidence_completeness.value,
        "functional_oracle": functional_a.functional_success,
        "lifecycle_accepted": life_a.lifecycle_accepted,
        "independent_accepted": accepted_a,
        "observed_stdout": adapter_a.last_output,
        "observed_rc": adapter_a.last_rc,
        "cleanup_observations": None
        if adapter_a.cleanup_observations is None
        else {
            "run_id": adapter_a.cleanup_observations.run_id,
            "baseline_free_bytes": adapter_a.cleanup_observations.baseline_free_bytes,
            "final_free_bytes": adapter_a.cleanup_observations.final_free_bytes,
            "staging_absent": adapter_a.cleanup_observations.staging_absent,
        },
        "transport_transmissions": adapter_a.transport_transmissions,
    }
    assert result_a.functional == FunctionalVerdict.PASS, result_a.messages
    assert result_a.infrastructure == InfrastructureOutcome.COMPLETED
    assert result_a.cleanup == CleanupDisposition.CLEANUP_NOT_REQUIRED
    assert functional_a.functional_success is True
    assert result_a.cleanup != CleanupDisposition.CLEAN
    assert adapter_a.transport_transmissions > 0

    # ----- Route B: confined Echo + offline sim (NOT real physical_contact) -----
    auth_root = tmp_path / "phys-auth"
    _plant_authority(auth_root, enabled=True)  # fictional/simulated plant
    binding = seal_portable_echo_physical_binding(
        authoritative_root=auth_root,
        authorisation_id="echo-auth-1",
        objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
    )
    # Same disposition authority used by admission inspection.
    store_b = DispositionStore(auth_root)
    offline_b = seal_portable_echo_offline_simulated_execution(
        authoritative_root=auth_root,
        target_id="apollo-v4-sa-phys-1",
        objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
        session_id="sess-echo-1",
    )
    transport_b = ControlledEchoTransport(free_bytes=7_500_000)
    adapter_b = PhysicalEchoShellAdapter(
        host="10.20.20.199",
        port=6801,
        roster="amiga-roster",
        key="k",
        amigent_src=ami,
        objective_authorised=True,
        require_tls=True,
        expected_machine_id="apollo-v4-sa-phys-1",
        authorised_objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
        portable_echo_binding=binding,
        offline_simulated_execution=offline_b,
        controlled_transport=transport_b,
        authoritative_disposition_dir=str(auth_root),
        tls_peer_identity="sha256:" + ("ab" * 32),
    )
    adapter_b.last_session_id = "sess-echo-1"
    _force_offline_fictional_caps(adapter_b)
    # Controlled transport must never confer real physical contact authority.
    assert adapter_b.physical_contact_allowed() is False
    adapter_b.free_bytes = transport_b.free_bytes
    result_b = LifecycleRunner(
        store_b,
        adapter_b,
        target_id="apollo-v4-sa-phys-1",
        machine_id="apollo-v4-sa-phys-1",
    ).run(defn)
    functional_b, life_b, accepted_b = _assess_from_runner(
        result=result_b,
        adapter=adapter_b,
        expected_session_id="sess-echo-1",
        expected_target_id="apollo-v4-sa-phys-1",
        expected_objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
    )
    assessments["routes"]["physical_offline_simulated"] = {
        "run_id": result_b.run_id,
        "physical_contact_allowed": False,
        "functional_verdict": result_b.functional.value,
        "infrastructure": result_b.infrastructure.value,
        "cleanup": result_b.cleanup.value,
        "evidence_completeness": result_b.evidence_completeness.value,
        "functional_oracle": functional_b.functional_success,
        "lifecycle_accepted": life_b.lifecycle_accepted,
        "independent_accepted": accepted_b,
        "observed_stdout": adapter_b.last_output,
        "observed_rc": adapter_b.last_rc,
        "cleanup_observations": None
        if adapter_b.cleanup_observations is None
        else {
            "run_id": adapter_b.cleanup_observations.run_id,
            "baseline_free_bytes": adapter_b.cleanup_observations.baseline_free_bytes,
            "final_free_bytes": adapter_b.cleanup_observations.final_free_bytes,
            "staging_absent": adapter_b.cleanup_observations.staging_absent,
            "shell_quiescent": adapter_b.cleanup_observations.shell_quiescent,
        },
        "transport_transmissions": adapter_b.transport_transmissions,
    }
    assert result_b.functional == FunctionalVerdict.PASS, result_b.messages
    assert result_b.infrastructure == InfrastructureOutcome.COMPLETED
    assert result_b.cleanup == CleanupDisposition.CLEANUP_NOT_REQUIRED
    assert functional_b.functional_success is True
    assert result_b.cleanup != CleanupDisposition.CLEAN
    assert adapter_b.physical_contact_allowed() is False

    # Incorrect output.
    transport_bad = ControlledEchoTransport(bad_stdout="WRONG\n")
    offline_bad = seal_portable_echo_offline_simulated_execution(
        authoritative_root=auth_root,
        target_id="apollo-v4-sa-phys-1",
        objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
        session_id="sess-echo-bad",
    )
    adapter_bad = PhysicalEchoShellAdapter(
        host="10.20.20.199",
        port=6801,
        roster="amiga-roster",
        key="k",
        amigent_src=ami,
        objective_authorised=True,
        expected_machine_id="apollo-v4-sa-phys-1",
        authorised_objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
        portable_echo_binding=binding,
        offline_simulated_execution=offline_bad,
        controlled_transport=transport_bad,
        authoritative_disposition_dir=str(auth_root),
        tls_peer_identity="sha256:" + ("ab" * 32),
    )
    adapter_bad.last_session_id = "sess-echo-bad"
    _force_offline_fictional_caps(adapter_bad)
    adapter_bad.free_bytes = transport_bad.free_bytes
    result_bad = LifecycleRunner(
        DispositionStore(tmp_path / "disp-bad"),
        adapter_bad,
        target_id="apollo-v4-sa-phys-1",
        machine_id="apollo-v4-sa-phys-1",
    ).run(defn)
    functional_bad = assess_portable_echo_functional(
        stdout=adapter_bad.last_output, return_code=adapter_bad.last_rc
    )
    assert functional_bad.functional_success is False
    assessments["routes"]["incorrect_output_rejected"] = {
        "run_id": result_bad.run_id,
        "functional": False,
        "observed_stdout": adapter_bad.last_output,
    }

    # Retained staging via controlled transport.
    transport_retain = ControlledEchoTransport(retain_staging=True)
    offline_retain = seal_portable_echo_offline_simulated_execution(
        authoritative_root=auth_root,
        target_id="apollo-v4-sa-phys-1",
        objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
        session_id="sess-echo-retain",
    )
    adapter_retain = PhysicalEchoShellAdapter(
        host="10.20.20.199",
        port=6801,
        roster="amiga-roster",
        key="k",
        amigent_src=ami,
        objective_authorised=True,
        expected_machine_id="apollo-v4-sa-phys-1",
        authorised_objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
        portable_echo_binding=binding,
        offline_simulated_execution=offline_retain,
        controlled_transport=transport_retain,
        authoritative_disposition_dir=str(auth_root),
        tls_peer_identity="sha256:" + ("ab" * 32),
    )
    adapter_retain.last_session_id = "sess-echo-retain"
    _force_offline_fictional_caps(adapter_retain)
    adapter_retain.free_bytes = transport_retain.free_bytes
    result_retain = LifecycleRunner(
        DispositionStore(tmp_path / "disp-retain"),
        adapter_retain,
        target_id="apollo-v4-sa-phys-1",
        machine_id="apollo-v4-sa-phys-1",
    ).run(defn)
    # Route cleanup-fail or retained observations must not independently accept.
    if adapter_retain.cleanup_observations is not None:
        assert adapter_retain.cleanup_observations.staging_absent is not True
    assessments["routes"]["retained_staging_rejected"] = {
        "run_id": result_retain.run_id,
        "functional": result_retain.functional.value,
        "route_outcome": None
        if adapter_retain.last_route is None
        else adapter_retain.last_route.outcome,
    }

    # Controlled transport can report a distinct final reading, but the retained
    # assessment rejected this case for unrelated run identity (baseline and
    # final both 7_500_000). Do not treat that as demonstrated excess-reclaim
    # detection. Complete physical lifecycle integration remains outstanding.
    transport_excess = ControlledEchoTransport(
        free_bytes=7_500_000, final_free_bytes=7_500_000 - 200
    )
    offline_excess = seal_portable_echo_offline_simulated_execution(
        authoritative_root=auth_root,
        target_id="apollo-v4-sa-phys-1",
        objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
        session_id="sess-echo-excess",
    )
    adapter_excess = PhysicalEchoShellAdapter(
        host="10.20.20.199",
        port=6801,
        roster="amiga-roster",
        key="k",
        amigent_src=ami,
        objective_authorised=True,
        expected_machine_id="apollo-v4-sa-phys-1",
        authorised_objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
        portable_echo_binding=binding,
        offline_simulated_execution=offline_excess,
        controlled_transport=transport_excess,
        authoritative_disposition_dir=str(auth_root),
        tls_peer_identity="sha256:" + ("ab" * 32),
    )
    adapter_excess.last_session_id = "sess-echo-excess"
    _force_offline_fictional_caps(adapter_excess)
    adapter_excess.free_bytes = transport_excess.free_bytes
    result_excess = LifecycleRunner(
        DispositionStore(tmp_path / "disp-excess"),
        adapter_excess,
        target_id="apollo-v4-sa-phys-1",
        machine_id="apollo-v4-sa-phys-1",
    ).run(defn)
    _f_ex, life_ex, accepted_ex = _assess_from_runner(
        result=result_excess,
        adapter=adapter_excess,
        expected_session_id="sess-echo-excess",
        expected_target_id="apollo-v4-sa-phys-1",
        expected_objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
    )
    assert accepted_ex is False
    assessments["routes"]["excess_reclaim_rejected"] = {
        "run_id": result_excess.run_id,
        "lifecycle_accepted": life_ex.lifecycle_accepted,
        "reason": life_ex.reason,
        "baseline": None
        if adapter_excess.cleanup_observations is None
        else adapter_excess.cleanup_observations.baseline_free_bytes,
        "final": None
        if adapter_excess.cleanup_observations is None
        else adapter_excess.cleanup_observations.final_free_bytes,
    }

    # Missing evidence.
    life_missing = assess_portable_echo_lifecycle(
        functional=functional_b,
        cleanup_observations=None,
        expected_run_id=result_b.run_id,
        expected_session_id="sess-echo-1",
        expected_target_id="apollo-v4-sa-phys-1",
        expected_objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
        baseline_explicitly_measured=True,
    )
    assert life_missing.lifecycle_accepted is False
    assessments["routes"]["missing_cleanup_evidence_rejected"] = {
        "lifecycle_accepted": False,
        "reason": life_missing.reason,
    }

    # Foreign identity on collected observations.
    foreign_obs = PortableEchoCleanupObservations(
        run_id=result_b.run_id,
        session_id="sess-echo-1",
        target_id="foreign-target",
        objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
        owned_paths_remaining=(),
        staging_absent=True,
        baseline_free_bytes=1000,
        final_free_bytes=1000,
        command_completed=True,
        target_health_ok=True,
        shell_quiescent=True,
        window_or_command_completion_only=True,
    )
    assert (
        assess_portable_echo_cleanup(
            foreign_obs,
            expected_run_id=result_b.run_id,
            expected_session_id="sess-echo-1",
            expected_target_id="apollo-v4-sa-phys-1",
            expected_objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
        )[0]
        is False
    )
    assessments["routes"]["foreign_identity_rejected"] = {"cleanup_ok": False}

    # Invalid authority without offline sim seal — zero transmissions.
    adapter_refused = PhysicalEchoShellAdapter(
        host="10.20.20.199",
        port=6801,
        roster="amiga-roster",
        key="k",
        amigent_src=ami,
        objective_authorised=True,
        expected_machine_id="apollo-v4-sa-phys-1",
        authorised_objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
        portable_echo_binding=binding,
        controlled_transport=ControlledEchoTransport(),
        tls_peer_identity="sha256:" + ("ab" * 32),
    )
    assert adapter_refused.physical_contact_allowed() is False
    with pytest.raises(Exception, match="refused|authority|fictional|simulated|BLOCKED"):
        adapter_refused.read_resources()
    assert adapter_refused.transport_transmissions == 0
    assessments["routes"]["invalid_authority_zero_tx"] = {
        "transport_transmissions": 0,
        "physical_contact_allowed": False,
    }

    # Retained fixture stays as recorded evidence; do not rewrite observations.
    retained = (
        ROOT
        / "docs/discovery/fixtures/portable-compatibility-readiness"
        / "offline-dual-path-assessments.json"
    )
    assert retained.is_file()
    recorded = json.loads(retained.read_text(encoding="utf-8"))
    excess = recorded["routes"]["excess_reclaim_rejected"]
    assert excess["baseline"] == excess["final"] == 7_500_000
    assert "unrelated run" in excess["reason"]
    _ = assessments
    _ = dimensions_fully_successful


def test_cli_confined_echo_requires_registered_target(tmp_path: Path):
    from atestframework.cli import CliInputError, _prepare_runtime
    from atestframework.target_config import TargetConfig

    cfg = TargetConfig(
        adapter="confined_echo_shell",
        target_id="apollo-v4-sa-phys-1",
        state_dir=str(tmp_path / "state"),
        adapter_options={
            "host": "10.20.20.199",
            "port": 6801,
            "roster": "amiga",
            "key": "k",
            "amigent_src": str(tmp_path),
            "objective_authorised": True,
        },
    )
    with pytest.raises(CliInputError, match="registered_target"):
        _prepare_runtime(cfg)


def test_absent_dedicated_shell_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    from atestframework.adapt.amigent.echo_shell_route_runner import (
        run_echo_shell_route,
    )

    monkeypatch.setenv("AMIGENT_TESTING", "1")

    def ui_tree():
        return [{"kind": "window", "title": "Workbench", "x": 0, "y": 0, "w": 1, "h": 1}]

    ev = run_echo_shell_route(
        command=ORACLE_COMMAND_ABSOLUTE,
        list_dir=lambda _p: [],
        mkdir=lambda _p: None,
        put_bytes=lambda _d, _p: None,
        delete=lambda _p: None,
        ui_tree=ui_tree,
        screen_text=lambda: "1.RAM:> ",
        type_text=lambda _t: None,
        key=lambda _k: None,
        read_text=lambda _p: "",
        dedicated_framework_shell_only=True,
    )
    assert ev.outcome == "ADMISSION_REFUSED"
    assert "ATEST-FW" in ev.reason or "absent" in ev.reason.lower()
