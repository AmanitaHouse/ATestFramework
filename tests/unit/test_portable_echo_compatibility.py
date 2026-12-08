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
    assess_portable_echo_functional,
    assess_portable_echo_lifecycle,
    assess_portable_echo_physical_admission,
    assess_unrelated_operation,
    load_shared_echo_definition,
    refuse_legacy_demo_self_authorisation,
    seal_portable_echo_physical_binding,
)

ROOT = Path(__file__).resolve().parents[2]


@dataclass
class OfflineDisposableShapedEchoAdapter(PhysicalEchoShellAdapter):
    """Disposable-shaped offline Echo: shared route code, no live loopback registry."""

    real_target_transport: ClassVar[bool] = False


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
    staging: dict[str, bytes] = field(default_factory=dict)
    transmissions: int = 0
    retain_staging: bool = False
    bad_stdout: str | None = None
    shell_title: str = FRAMEWORK_SHELL_TITLE
    poll_seconds: float = 4.0
    screen: _Screen = field(default_factory=_Screen)

    def __post_init__(self) -> None:
        self.screen = _Screen(title=self.shell_title)
        self.screen.on_execute = self._plant_results

    def _plant_results(self) -> None:
        if self.bad_stdout is not None:
            self.staging[STDOUT_PATH] = self.bad_stdout.encode("iso-8859-1")
        else:
            self.staging[STDOUT_PATH] = (ORACLE_STDOUT + "\n").encode("iso-8859-1")
        self.staging[RC_PATH] = b"0\n"

    def read_resources(self, *, scratch_used_bytes: int = 0) -> ResourceSnapshot:
        self.transmissions += 1
        return ResourceSnapshot(
            free_bytes=self.free_bytes,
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
        "contact_mode": "physical",
        "fictional": True,
        "path_verification": True,
        "runtime_interpreter": "python",
        "dedicated_xdg_config_home": str(root / "xdg"),
        "runtime_identity_digest": "b" * 64,
        "simulated_issuance": True,
        "issued_at": "2026-12-08T00:00:00+00:00",
        "status": status,
        "objective_id": objective_id,
        "permitted_operation": "confined_echo_oracle",
        "unit_test_nominal_only": True,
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


def test_dual_path_lifecycle_runner_offline_integration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """End-to-end LifecycleRunner on confined Echo with controlled transports."""
    monkeypatch.setenv("AMIGENT_TESTING", "1")
    # Controlled transport uses real delivery timing; collapse sleeps for CI.
    monkeypatch.setattr("time.sleep", lambda _s: None)
    monkeypatch.setattr(
        "atestframework.adapt.amigent.shell_command_delivery.time.sleep",
        lambda _s: None,
    )
    monkeypatch.setattr(
        "atestframework.adapt.amigent.echo_shell_route_runner.time.sleep",
        lambda _s: None,
    )

    defn = load_shared_echo_definition(ROOT)
    ami = tmp_path / "ami"
    ami.mkdir()
    assessments: dict[str, Any] = {
        "observation_kind": "offline_controlled_transport",
        "note": (
            "Offline observations via controlled helper transports; not equivalent "
            "to live AmigaOS 3.1 disposable or ApolloOS physical behaviour"
        ),
        "routes": {},
    }

    # Route A — disposable-shaped confined Echo (shared route; no WinUAE registry).
    transport_a = ControlledEchoTransport(free_bytes=8_000_000)
    adapter_a = OfflineDisposableShapedEchoAdapter(
        host="127.0.0.1",
        port=16899,
        roster="127.0.0.1",
        key="k",
        amigent_src=ami,
        objective_authorised=True,
        require_tls=False,
        expected_machine_id="disposable-echo-offline",
        authorised_objective_id=PORTABLE_COMPATIBILITY_READINESS,
        controlled_transport=transport_a,
        dedicated_framework_shell_only=True,
    )
    from atestframework.adapt.amigent import physical_echo_shell_adapter as pe_mod

    original = pe_mod.PhysicalEchoShellAdapter._enforce_loopback_admission

    def _allow_loopback(self, *, pre_run: bool = False) -> None:
        return None

    pe_mod.PhysicalEchoShellAdapter._enforce_loopback_admission = _allow_loopback  # type: ignore[method-assign]
    try:
        store_a = DispositionStore(tmp_path / "disp-a")
        adapter_a.free_bytes = transport_a.free_bytes
        result_a = LifecycleRunner(
            store_a,
            adapter_a,
            target_id="disposable-echo-offline",
            machine_id="disposable-echo-offline",
        ).run(defn)
    finally:
        pe_mod.PhysicalEchoShellAdapter._enforce_loopback_admission = original  # type: ignore[method-assign]

    functional_a = assess_portable_echo_functional(
        stdout=adapter_a.last_output, return_code=adapter_a.last_rc
    )
    staging_left_a = tuple(
        sorted(k for k in transport_a.staging if k.startswith(STAGING_DIR))
    )
    obs_a = PortableEchoCleanupObservations(
        run_id=result_a.run_id,
        session_id="offline-disposable-shaped",
        target_id="disposable-echo-offline",
        objective_id=PORTABLE_COMPATIBILITY_READINESS,
        owned_paths_remaining=tuple(sorted(adapter_a.owned_paths)) + staging_left_a,
        staging_absent=len(staging_left_a) == 0,
        baseline_free_bytes=transport_a.free_bytes,
        final_free_bytes=transport_a.free_bytes,
        command_completed=adapter_a.last_route is not None
        and adapter_a.last_route.outcome == "PASS",
        target_health_ok=True,
        shell_quiescent=True,
        window_or_command_completion_only=True,
    )
    life_a = assess_portable_echo_lifecycle(
        functional=functional_a,
        cleanup_observations=obs_a,
        expected_run_id=result_a.run_id,
        expected_session_id="offline-disposable-shaped",
        expected_target_id="disposable-echo-offline",
        expected_objective_id=PORTABLE_COMPATIBILITY_READINESS,
        baseline_explicitly_measured=True,
    )
    assessments["routes"]["disposable_shaped_offline"] = {
        "run_id": result_a.run_id,
        "functional": functional_a.functional_success,
        "lifecycle_accepted": life_a.lifecycle_accepted,
        "transport_transmissions": adapter_a.transport_transmissions,
        "route_outcome": None
        if adapter_a.last_route is None
        else adapter_a.last_route.outcome,
        "observed_stdout": adapter_a.last_output,
        "observed_rc": adapter_a.last_rc,
    }
    assert functional_a.functional_success is True, functional_a.reason
    assert life_a.lifecycle_accepted is True, life_a.reason
    assert adapter_a.transport_transmissions > 0

    # Route B — physical stores + LIVE binding + controlled transport (offline).
    auth_root = tmp_path / "phys-auth"
    _plant_authority(auth_root, enabled=True)
    binding = seal_portable_echo_physical_binding(
        authoritative_root=auth_root,
        authorisation_id="echo-auth-1",
        objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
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
        controlled_transport=transport_b,
        dedicated_framework_shell_only=True,
        tls_peer_identity="sha256:" + ("ab" * 32),
    )
    assert adapter_b.physical_contact_allowed() is True
    store_b = DispositionStore(tmp_path / "disp-b")
    adapter_b.free_bytes = transport_b.free_bytes
    result_b = LifecycleRunner(
        store_b,
        adapter_b,
        target_id="apollo-v4-sa-phys-1",
        machine_id="apollo-v4-sa-phys-1",
    ).run(defn)
    functional_b = assess_portable_echo_functional(
        stdout=adapter_b.last_output, return_code=adapter_b.last_rc
    )
    staging_left_b = tuple(
        sorted(k for k in transport_b.staging if k.startswith(STAGING_DIR))
    )
    obs_b = PortableEchoCleanupObservations(
        run_id=result_b.run_id,
        session_id="sess-echo-1",
        target_id="apollo-v4-sa-phys-1",
        objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
        owned_paths_remaining=tuple(sorted(adapter_b.owned_paths)) + staging_left_b,
        staging_absent=len(staging_left_b) == 0,
        baseline_free_bytes=transport_b.free_bytes,
        final_free_bytes=transport_b.free_bytes,
        command_completed=adapter_b.last_route is not None
        and adapter_b.last_route.outcome == "PASS",
        target_health_ok=True,
        shell_quiescent=True,
        window_or_command_completion_only=True,
    )
    life_b = assess_portable_echo_lifecycle(
        functional=functional_b,
        cleanup_observations=obs_b,
        expected_run_id=result_b.run_id,
        expected_session_id="sess-echo-1",
        expected_target_id="apollo-v4-sa-phys-1",
        expected_objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
        baseline_explicitly_measured=True,
        dedicated_shell_residency_bytes=0,
    )
    assessments["routes"]["physical_controlled_offline"] = {
        "run_id": result_b.run_id,
        "functional": functional_b.functional_success,
        "lifecycle_accepted": life_b.lifecycle_accepted,
        "transport_transmissions": adapter_b.transport_transmissions,
        "route_outcome": None
        if adapter_b.last_route is None
        else adapter_b.last_route.outcome,
        "observed_stdout": adapter_b.last_output,
        "observed_rc": adapter_b.last_rc,
    }
    assert functional_b.functional_success is True, functional_b.reason
    assert life_b.lifecycle_accepted is True, life_b.reason

    # Refusal: incorrect observed output (not pre-assigned adapter fields).
    transport_bad = ControlledEchoTransport(bad_stdout="WRONG\n")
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
        controlled_transport=transport_bad,
        dedicated_framework_shell_only=True,
        tls_peer_identity="sha256:" + ("ab" * 32),
    )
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
        "observed_rc": adapter_bad.last_rc,
    }

    # Refusal: invalid authority (disabled admission) — zero transmissions.
    auth_disabled = tmp_path / "phys-disabled"
    _plant_authority(auth_disabled, enabled=False)
    binding_disabled = seal_portable_echo_physical_binding(
        authoritative_root=auth_disabled,
        authorisation_id="echo-auth-1",
        objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
    )
    transport_refused = ControlledEchoTransport()
    adapter_refused = PhysicalEchoShellAdapter(
        host="10.20.20.199",
        port=6801,
        roster="amiga-roster",
        key="k",
        amigent_src=ami,
        objective_authorised=True,
        expected_machine_id="apollo-v4-sa-phys-1",
        authorised_objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
        portable_echo_binding=binding_disabled,
        controlled_transport=transport_refused,
        dedicated_framework_shell_only=True,
        tls_peer_identity="sha256:" + ("ab" * 32),
    )
    with pytest.raises(Exception, match="refused|authority|disabled"):
        adapter_refused.read_resources()
    assert adapter_refused.transport_transmissions == 0
    assessments["routes"]["invalid_authority_refused"] = {
        "transport_transmissions": 0,
        "allowed": False,
    }

    # Refusal: retained staging / excess reclaim observations.
    obs_retain = PortableEchoCleanupObservations(
        run_id=result_b.run_id,
        session_id="sess-echo-1",
        target_id="apollo-v4-sa-phys-1",
        objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
        owned_paths_remaining=(STAGING_DIR,),
        staging_absent=False,
        baseline_free_bytes=1000,
        final_free_bytes=1000 - 200,
        command_completed=True,
        target_health_ok=True,
        shell_quiescent=True,
        window_or_command_completion_only=True,
    )
    life_retain = assess_portable_echo_lifecycle(
        functional=functional_b,
        cleanup_observations=obs_retain,
        expected_run_id=result_b.run_id,
        expected_session_id="sess-echo-1",
        expected_target_id="apollo-v4-sa-phys-1",
        expected_objective_id=PORTABLE_COMPATIBILITY_ECHO_LIVE_VALIDATION,
        baseline_explicitly_measured=True,
    )
    assert life_retain.lifecycle_accepted is False
    assessments["routes"]["retained_staging_or_excess_reclaim_rejected"] = {
        "lifecycle_accepted": False,
        "reason": life_retain.reason,
    }

    # Missing evidence refusal.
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

    out = (
        ROOT
        / "docs/discovery/fixtures/portable-compatibility-readiness"
        / "offline-dual-path-assessments.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(assessments, indent=2) + "\n", encoding="utf-8")
    assert out.is_file()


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
