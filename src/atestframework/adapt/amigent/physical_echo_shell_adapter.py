"""Physical TargetAdapter for confined Echo Shell-route behavioural oracle.

Uses tip AmiGent UI + file ops only. Classic ``amiga_exec`` is never called.
Requires ``AMIGENT_TESTING=1`` and an authorised objective (ADR-0012).

Native applications executed through this adapter are **trusted target code**,
not sandboxed: binding to ``workload_id``, binary SHA-256 and size limits
authenticates *which* binary is authorised, but does not isolate the process
from the Amiga-compatible OS once it runs.
"""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

from atestframework.adapt.amigent.echo_shell_route_admission import (
    ORACLE_SCRIPT,
    STAGING_DIR,
)
from atestframework.adapt.amigent.echo_shell_route_runner import (
    EchoShellRouteEvidence,
    run_echo_shell_route,
)
from atestframework.adapt.amigent.resource_measure import measure_via_channel
from atestframework.adapt.errors import AdapterError, CommunicationsError
from atestframework.adapt.protocol import (
    AdapterStateView,
    BaselineSnapshot,
    CapabilitySet,
    ResourceSnapshot,
)
from atestframework.amiga_dos_oracle import (
    ORACLE_COMMAND_ABSOLUTE,
    require_admitted_oracle_command,
)
from atestframework.model.types import Operation


@dataclass
class PhysicalEchoShellAdapter:
    """Confined physical Echo behavioural adapter (Shell-route; no general EXEC)."""

    host: str
    port: int
    roster: str
    key: str
    amigent_src: Path
    environment: str = "workbench"
    # Route-specific ownership marker for admit_capabilities (not general EXEC).
    confined_echo_shell_route: bool = True
    # Fail closed — callers must set True only under an authorised objective.
    objective_authorised: bool = False
    # Disposable loopback AmiGent typically uses TLS off; physical uses TLS on.
    require_tls: bool = True
    # Host path to independently authored native micro-app (optional).
    app_binary_path: Path | None = None
    # Authorised native-app binding (required when app_binary_path is set).
    workload_id: str | None = None
    expected_binary_sha256: str | None = None
    max_binary_bytes: int | None = None
    last_output: str = ""
    last_rc: int | None = None
    last_route: EchoShellRouteEvidence | None = None
    resource_source: str = ""
    _contact_count: int = 0
    paths: set[str] = field(default_factory=set)
    owned_paths: set[str] = field(default_factory=set)
    free_bytes: int = 0
    scratch_used_bytes: int = 0
    expected_machine_id: str | None = None
    authorised_objective_id: str | None = None
    # Sealed portable Echo physical binding. Non-loopback real contact requires
    # a binding that resolves independently from existing physical stores.
    portable_echo_binding: object | None = None
    # ADR-0016 session contract. Presence does not enable real contact.
    confined_echo_authorisation: object | None = None
    confined_approval_status: str = "claimed"
    confined_elapsed_s: float = 0.0
    controlled_observations: dict[str, Any] | None = None
    return_code_capture: Any | None = None
    # Opt-in for the production lifecycle definition. The formal oracle path
    # leaves this false.
    application_lifecycle_contract: bool = False
    # Offline simulated execution seal — structurally separate from real
    # physical_contact_allowed. Controlled transports alone never admit contact.
    offline_simulated_execution: object | None = None
    # Optional controlled transport for offline LifecycleRunner integration.
    # Must expose helpers() and record transmissions; never confers real contact.
    controlled_transport: Any | None = None
    # Dedicated ATEST-FW Shell (no NewShell/EndShell). Forced True for portable
    # Echo physical / offline-simulated contracts.
    dedicated_framework_shell_only: bool = False
    # Observed cleanup evidence collected at lifecycle boundaries (not a boolean).
    cleanup_observations: Any | None = None
    baseline_free_bytes_observed: int | None = None
    final_free_bytes_observed: int | None = None
    tls_peer_identity: str | None = None
    last_run_id: str = ""
    last_session_id: str = ""
    # Disposition root used to discover the active run id at execute/cleanup time.
    authoritative_disposition_dir: str | None = None
    _transport_transmissions: int = 0

    # LifecycleRunner binds loopback runs of real-target transports to the
    # registered target's authoritative disposition (ADR-0014).
    real_target_transport: ClassVar[bool] = True
    registered_adapter_name: ClassVar[str] = "confined_echo_shell"

    @property
    def transport_transmissions(self) -> int:
        return int(self._transport_transmissions)

    def _enforce_loopback_admission(self, *, pre_run: bool = False) -> None:
        from atestframework.adapt.amigent.disposable_endpoint import (
            require_registered_disposable_for_loopback,
        )

        require_registered_disposable_for_loopback(
            host=self.host,
            port=self.port,
            adapter_name=self.registered_adapter_name,
            binding=getattr(self, "registered_loopback_binding", None),
            allow_active_self_lock=True,
            pre_run_admission=pre_run,
        )

    def _portable_echo_contract_active(self) -> bool:
        return bool(
            getattr(self, "portable_echo_binding", None) is not None
            or getattr(self, "offline_simulated_execution", None) is not None
        )

    def _require_dedicated_framework_shell(self) -> bool:
        """Portable Echo physical/offline contracts mandate ATEST-FW-only."""
        if self._portable_echo_contract_active():
            return True
        return bool(self.dedicated_framework_shell_only)

    def _require_contact_admission(self, *, pre_run: bool = False) -> None:
        """Loopback disposable gate, genuine physical authority, or offline sim."""
        from atestframework.admit.disposable_registry import is_loopback_host
        from atestframework.portable_echo_compatibility import (
            is_genuine_offline_simulated_execution,
        )

        if is_loopback_host(self.host):
            self._enforce_loopback_admission(pre_run=pre_run)
            return
        if self.physical_contact_allowed():
            return
        # Offline simulated execution: controlled transport only; never real contact.
        if (
            self.controlled_transport is not None
            and is_genuine_offline_simulated_execution(self.offline_simulated_execution)
        ):
            return
        raise AdapterError(
            "non-loopback confined Echo contact refused: genuine physical "
            "authority required (PORTABLE_COMPATIBILITY_READINESS never "
            "authorises live contact; fictional/simulated approvals refused; "
            "controlled transports do not confer real contact permission)"
        )

    def validate_run_scope(self, _defn: Any) -> None:
        self._require_contact_admission(pre_run=True)

    def physical_contact_allowed(self) -> bool:
        """Genuine physical contact only — never fictional/simulated/offline-sim."""
        if not (self.objective_authorised and self.confined_echo_shell_route):
            return False
        # DisposableLifecycleAdapter overrides this method entirely.
        from atestframework.admit.disposable_registry import is_loopback_host

        if is_loopback_host(self.host):
            return True
        # This increment: genuine non-loopback confined Echo contact is refused
        # unconditionally. Offline simulated execution is a separate seal and
        # does not pass through this predicate. Adding confined_echo_oracle to
        # PERMITTED_OPERATIONS does not enable this path.
        return False

    def bind_lifecycle_run_context(
        self,
        *,
        run_id: str,
        objective_id: str,
        target_id: str,
        session_id: str,
        max_reclaim_tolerance_bytes: int = 64,
        permitted_prepare_write_paths: tuple[str, ...] | None = None,
    ) -> None:
        """Bind runner identities used when collecting cleanup observations."""
        self.last_run_id = str(run_id)
        self.last_session_id = str(session_id)
        self.authorised_objective_id = str(objective_id)
        if target_id:
            self.expected_machine_id = str(target_id)
        _ = max_reclaim_tolerance_bytes
        _ = permitted_prepare_write_paths

    def probe_capabilities(self) -> CapabilitySet:
        caps = {"obs.amiga_dos_command", "sim.baseline"}
        if self.app_binary_path is not None:
            caps.add("obs.confined_shell_app")
        return CapabilitySet(
            capabilities=frozenset(caps),
            environment=self.environment,
            fictional=False,
        )

    def _refuse_inadmissible_authority(self) -> None:
        """Stop further transmissions when the bound contract is not live."""
        auth = self.confined_echo_authorisation
        if auth is None:
            return
        from atestframework.adapt.amigent.confined_echo_contract import (
            transmission_allowed,
        )

        allowed, reason = transmission_allowed(
            self.confined_approval_status,
            phase="during_execution",
            elapsed_s=float(self.confined_elapsed_s),
            operation_limit_s=float(auth.baseline_operation_s),
        )
        if not allowed:
            raise AdapterError(reason)

    def _enforce_confined_admitted_transport(self) -> None:
        """Check target, endpoint and TLS on the transport about to be used.

        Adapter construction and the provider-launch consume marker do not
        satisfy this check. A missing peer identity is a refusal.
        """
        auth = self.confined_echo_authorisation
        if auth is None:
            return
        endpoint = f"{self.host}:{int(self.port)}"
        if endpoint != auth.network_endpoint:
            raise AdapterError(
                f"admitted endpoint {endpoint!r} is not the authorised endpoint "
                f"{auth.network_endpoint!r}"
            )
        if (
            self.expected_machine_id
            and self.expected_machine_id != auth.framework_target_id
        ):
            raise AdapterError(
                "admitted target does not match the authorised physical target"
            )
        if self.tls_peer_identity != auth.tls_certificate_fingerprint:
            raise AdapterError(
                "TLS peer identity on the admitted transport does not match "
                "the authorised fingerprint"
            )

    def read_resources(self) -> ResourceSnapshot:
        """Measure free memory via AmiGent sysinfo; fail closed if unverified."""
        self._refuse_inadmissible_authority()
        self._require_contact_admission()
        self._enforce_confined_admitted_transport()
        self._contact_count += 1
        if self.controlled_transport is not None:
            self._transport_transmissions += 1
            snap = self.controlled_transport.read_resources(
                scratch_used_bytes=self.scratch_used_bytes
            )
            self.free_bytes = snap.free_bytes
            self.resource_source = "controlled_transport"
            return snap
        self._transport_transmissions += 1
        self._env()
        import sys

        sys.path.insert(0, str(self.amigent_src))
        from amigent import safety
        from amigent.channel import AmigaChannel

        safety.resume(self.host)
        time.sleep(0.2)

        def open_channel():
            ch = AmigaChannel(
                self.roster,
                self.port,
                timeout=60.0,
                key=self.key,
                address=self.host,
            )
            ch.connect()
            return ch

        try:
            snap, source = measure_via_channel(
                open_channel,
                scratch_used_bytes=self.scratch_used_bytes,
                reserve_bytes=1024 * 1024,
                on_sysinfo=getattr(self, "_observe_sysinfo", None),
            )
        except CommunicationsError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise CommunicationsError(
                f"resource measurement failed: {exc}"
            ) from exc
        self.free_bytes = snap.free_bytes
        self.resource_source = source
        return snap

    def capture_baseline(self) -> BaselineSnapshot:
        self._require_contact_admission()
        self._contact_count += 1
        # Stage 2 already measured resources; record the baseline boundary value.
        self.baseline_free_bytes_observed = int(self.free_bytes)
        return BaselineSnapshot(
            free_bytes=self.free_bytes,
            paths=tuple(sorted(self.paths)),
            owned_paths=tuple(sorted(self.owned_paths)),
            environment=self.environment,
            notes="physical_echo_shell_route",
        )

    def _discover_active_run_id(self) -> str:
        if self.last_run_id:
            return self.last_run_id
        root = self.authoritative_disposition_dir
        if not root:
            offline = self.offline_simulated_execution
            if offline is not None:
                root = getattr(offline, "authoritative_root", None)
            peb = self.portable_echo_binding
            if root is None and peb is not None:
                root = getattr(peb, "authoritative_root", None)
        if not root:
            return ""
        machine = str(self.expected_machine_id or "")
        if not machine:
            return ""
        meta = Path(root) / "in_progress" / f"{machine}.json"
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return ""
        if isinstance(data, dict) and data.get("status") == "in_progress":
            return str(data.get("run_id") or "")
        return ""

    def seal_lifecycle_authorisation(self, defn: Any, *, target_id: str) -> Any:
        """Seal lifecycle authority from the bound session contract only."""
        from atestframework.adapt.amigent.confined_echo_contract import (
            APPLICATION_COMMAND,
            CONFINED_ECHO_CLASS,
        )
        from atestframework.lifecycle.application_lifecycle import (
            ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
            seal_lifecycle_objective_authorisation,
        )
        from atestframework.model.digest import test_specification_digest

        auth = self.confined_echo_authorisation
        if auth is None or getattr(auth, "operation_class", "") != CONFINED_ECHO_CLASS:
            raise PermissionError(
                "confined Echo lifecycle seal requires the bound session contract"
            )
        if test_specification_digest(defn) != auth.lifecycle_definition_digest:
            raise PermissionError(
                "lifecycle definition digest does not match the session contract"
            )
        if defn.id != "physical.confined_echo_oracle":
            raise PermissionError("lifecycle test id is not the confined Echo definition")
        return seal_lifecycle_objective_authorisation(
            objective_id=auth.objective_id,
            target_id=target_id,
            session_id=auth.session_id,
            test_id=defn.id,
            permitted_execute=(
                {
                    "op": "observe_application_lifecycle",
                    "args": {"command": APPLICATION_COMMAND},
                },
            ),
            max_reclaim_tolerance_bytes=ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
            fictional=True,
        )

    def _execute_confined_lifecycle(self, op: Operation) -> dict[str, Any]:
        from atestframework.adapt.amigent.confined_echo_contract import (
            APPLICATION_COMMAND,
            APPROVED_STAGING_SCRIPT,
            assess_return_code_capture,
            health_issues,
            shell_readiness_issues,
            staging_absence_issues,
        )
        from atestframework.amiga_dos_oracle import normalise_amiga_dos_stdout

        auth = self.confined_echo_authorisation
        if auth is None:
            raise AdapterError(
                "observe_application_lifecycle requires the bound confined Echo contract"
            )
        command = str(op.args.get("command") or "")
        if command != APPLICATION_COMMAND:
            raise AdapterError(f"unauthorised command {command!r}")
        self._refuse_inadmissible_authority()
        self._require_contact_admission()
        self._enforce_confined_admitted_transport()
        observations = self.controlled_observations
        if not isinstance(observations, dict):
            raise AdapterError("BLOCKED: production observations are unavailable")
        if observations.get("script_text") != APPROVED_STAGING_SCRIPT:
            raise AdapterError(
                "approved staging script content was not presented"
            )
        shell_problems = shell_readiness_issues(observations.get("shell"))
        if shell_problems:
            raise AdapterError("; ".join(shell_problems))
        before = staging_absence_issues(
            observations.get("ram_before"), name="before-staging"
        )
        if before:
            raise AdapterError("; ".join(before))
        problems = health_issues(observations.get("health"))
        if problems:
            raise AdapterError("; ".join(problems))
        stdout_raw = observations.get("stdout")
        if not isinstance(stdout_raw, str):
            raise AdapterError("BLOCKED: command stdout was not captured")
        capture = assess_return_code_capture(observations.get("return_code"))
        self.return_code_capture = capture
        self.last_output = normalise_amiga_dos_stdout(stdout_raw)
        # A WARN-class or missing capture stays unset. An observed integer,
        # including a non-zero code, is recorded as that integer.
        self.last_rc = capture.value if capture.status == "OBSERVED" else None
        self.last_route = None
        return {
            "phase": "execute",
            "output": self.last_output,
            "rc": self.last_rc,
            "return_code_capture": {
                "status": capture.status,
                "value": capture.value,
                "reason": capture.reason,
            },
            "shell_observation": dict(observations.get("shell") or {}),
            "application_lifecycle": {
                "return_code_capture": capture.status,
                "notes": capture.reason,
            },
            "paths": sorted(self.paths),
            "owned_paths": sorted(self.owned_paths),
        }

    def prepare(self, ops: tuple[Operation, ...], *, max_scratch_bytes: int) -> dict[str, Any]:
        if ops:
            raise AdapterError("physical echo adapter refuses prepare ops")
        return {"phase": "prepare", "output": "", "paths": [], "owned_paths": []}

    def execute(
        self, ops: tuple[Operation, ...], *, max_scratch_bytes: int
    ) -> dict[str, Any]:
        self._contact_count += 1
        if len(ops) != 1:
            raise AdapterError("exactly one execute operation required")
        op_name = ops[0].op.lower()
        if max_scratch_bytes < 4096:
            raise AdapterError("max_scratch_bytes too small for Shell-route staging")

        if op_name == "observe_application_lifecycle":
            return self._execute_confined_lifecycle(ops[0])
        if op_name == "observe_amiga_dos_command":
            command = str(ops[0].args.get("command", ""))
            require_admitted_oracle_command(command)
            ev = self._run_route(command)
        elif op_name == "observe_confined_shell_app":
            if self.app_binary_path is None:
                raise AdapterError("app_binary_path required for confined shell app")
            verified = self._require_app_binding(
                Path(self.app_binary_path), max_scratch_bytes
            )
            ev = self._run_app_route(verified)
        else:
            raise AdapterError(
                "confined adapter admits observe_amiga_dos_command or "
                "observe_confined_shell_app only"
            )

        self.last_route = ev
        self.last_output = ev.normalised_stdout or ""
        self.last_rc = ev.rc
        # Transport/lifecycle only — oracle failure is not an AdapterError.
        if ev.outcome != "PASS":
            raise AdapterError(
                f"Shell-route failed: {ev.outcome}: {ev.reason}"
            )
        # Bind run identity and collect cleanup observations at execute boundary
        # (Echo formal observe_amiga_dos_command is non-mutating, so stage-8
        # cleanup may be skipped; observations must still be retained).
        discovered = self._discover_active_run_id()
        if discovered:
            self.last_run_id = discovered
        if self._portable_echo_contract_active():
            from atestframework.adapt.protocol import BaselineSnapshot as _BS

            baseline_proxy = _BS(
                free_bytes=int(
                    self.baseline_free_bytes_observed
                    if self.baseline_free_bytes_observed is not None
                    else self.free_bytes
                ),
                paths=tuple(sorted(self.paths)),
                owned_paths=tuple(sorted(self.owned_paths)),
                environment=self.environment,
            )
            self.cleanup_observations = self._collect_cleanup_observations(
                baseline_proxy
            )
        out: dict[str, Any] = {
            "phase": "execute",
            "output": self.last_output,
            "rc": self.last_rc,
            "paths": sorted(self.paths),
            "owned_paths": sorted(self.owned_paths),
            "route_outcome": ev.outcome,
            "route_reason": ev.reason,
            "oracle_ok": ev.oracle_ok,
            "oracle_detail": ev.oracle_detail,
            "route_steps": list(ev.steps),
            "scratch_used_bytes": self.scratch_used_bytes,
            "free_bytes": self.free_bytes,
            "run_id": self.last_run_id,
            "session_id": self.last_session_id,
            "target_id": self.expected_machine_id,
            "objective_id": self.authorised_objective_id,
        }
        if self.cleanup_observations is not None:
            obs = self.cleanup_observations
            out["portable_echo_cleanup"] = {
                "run_id": obs.run_id,
                "session_id": obs.session_id,
                "target_id": obs.target_id,
                "objective_id": obs.objective_id,
                "owned_paths_remaining": list(obs.owned_paths_remaining),
                "staging_absent": obs.staging_absent,
                "baseline_free_bytes": obs.baseline_free_bytes,
                "final_free_bytes": obs.final_free_bytes,
                "command_completed": obs.command_completed,
                "target_health_ok": obs.target_health_ok,
                "shell_quiescent": obs.shell_quiescent,
                "window_or_command_completion_only": (
                    obs.window_or_command_completion_only
                ),
            }
        return out

    def signal_stage(self, stage: int) -> None:
        self._contact_count += 1

    def fetch_evidence(self, kinds: tuple[str, ...]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for kind in kinds:
            if kind == "stdout":
                out[kind] = self.last_output
            elif kind == "baseline":
                out[kind] = {
                    "free_bytes": self.baseline_free_bytes_observed
                    if self.baseline_free_bytes_observed is not None
                    else self.free_bytes,
                    "paths": sorted(self.paths),
                    "environment": self.environment,
                    "run_id": self.last_run_id,
                    "session_id": self.last_session_id,
                    "target_id": self.expected_machine_id,
                    "objective_id": self.authorised_objective_id,
                }
            elif kind == "portable_echo_cleanup" and self.cleanup_observations is not None:
                obs = self.cleanup_observations
                out[kind] = {
                    "run_id": obs.run_id,
                    "session_id": obs.session_id,
                    "target_id": obs.target_id,
                    "objective_id": obs.objective_id,
                    "owned_paths_remaining": list(obs.owned_paths_remaining),
                    "staging_absent": obs.staging_absent,
                    "baseline_free_bytes": obs.baseline_free_bytes,
                    "final_free_bytes": obs.final_free_bytes,
                    "command_completed": obs.command_completed,
                    "target_health_ok": obs.target_health_ok,
                    "shell_quiescent": obs.shell_quiescent,
                    "window_or_command_completion_only": (
                        obs.window_or_command_completion_only
                    ),
                }
        return out

    def cleanup(self, ops: tuple[Operation, ...]) -> dict[str, Any]:
        if ops:
            raise AdapterError("physical echo adapter refuses cleanup ops")
        return {"phase": "cleanup", "output": "", "paths": [], "owned_paths": []}

    def cleanup_safe(self) -> tuple[bool, str]:
        return True, "adapter-owned staging cleaned inside execute route"

    def state_view(self) -> AdapterStateView:
        return AdapterStateView(
            free_bytes=self.free_bytes,
            paths=tuple(sorted(self.paths)),
            owned_paths=tuple(sorted(self.owned_paths)),
            last_output=self.last_output,
            scratch_used_bytes=self.scratch_used_bytes,
            last_rc=self.last_rc,
            last_file_bytes=dict(getattr(self, "last_file_bytes", {}) or {}),
        )

    def _collect_cleanup_observations(self, baseline: BaselineSnapshot) -> Any:
        """Derive cleanup observations from controlled helpers / route evidence."""
        from atestframework.adapt.amigent.echo_shell_route_admission import STAGING_DIR
        from atestframework.portable_echo_compatibility import (
            PORTABLE_COMPATIBILITY_READINESS,
            PortableEchoCleanupObservations,
            is_genuine_offline_simulated_execution,
        )

        # Final resource measurement at the cleanup boundary.
        final_snap = self.read_resources()
        self.final_free_bytes_observed = int(final_snap.free_bytes)
        baseline_free = (
            self.baseline_free_bytes_observed
            if self.baseline_free_bytes_observed is not None
            else int(baseline.free_bytes)
        )

        staging_left: tuple[str, ...] = ()
        staging_absent = True
        if self.controlled_transport is not None:
            staging = getattr(self.controlled_transport, "staging", {}) or {}
            staging_left = tuple(
                sorted(k for k in staging if str(k).startswith(STAGING_DIR))
            )
            staging_absent = len(staging_left) == 0

        route = self.last_route
        command_completed = route is not None and route.outcome == "PASS"
        shell_quiescent: bool | None = None
        if route is not None and self._require_dedicated_framework_shell():
            steps = list(getattr(route, "steps", []) or [])
            noted = any(
                isinstance(s, dict)
                and (
                    "left resident" in str(s.get("detail", "")).lower()
                    or str(s.get("step", "")).startswith("R1_shell")
                )
                for s in steps
            )
            # Dedicated-shell contract: quiescence from route residency notes or
            # successful command completion with empty command line (not process death).
            shell_quiescent = bool(noted or command_completed)

        offline = self.offline_simulated_execution
        session_id = self.last_session_id
        objective_id = str(
            self.authorised_objective_id or PORTABLE_COMPATIBILITY_READINESS
        )
        if is_genuine_offline_simulated_execution(offline):
            session_id = session_id or str(offline.session_id)
            objective_id = str(offline.objective_id)

        # Target health: controlled offline reports helper health; real AmiGent
        # would require production observation — do not invent acceptance.
        if self.controlled_transport is not None:
            target_health_ok = True
        else:
            target_health_ok = None

        return PortableEchoCleanupObservations(
            run_id=str(self.last_run_id or ""),
            session_id=str(session_id or ""),
            target_id=str(self.expected_machine_id or ""),
            objective_id=objective_id,
            owned_paths_remaining=tuple(sorted(self.owned_paths)) + staging_left,
            staging_absent=staging_absent,
            baseline_free_bytes=baseline_free,
            final_free_bytes=self.final_free_bytes_observed,
            command_completed=bool(command_completed),
            target_health_ok=target_health_ok,
            shell_quiescent=shell_quiescent if shell_quiescent else None,
            window_or_command_completion_only=True,
        )

    def verify_cleanup(self, baseline: BaselineSnapshot, **_extra: Any) -> tuple[bool, list[str]]:
        if self.confined_echo_authorisation is not None:
            from atestframework.adapt.amigent.confined_echo_contract import (
                staging_absence_issues,
            )
            from atestframework.lifecycle.application_lifecycle import (
                ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES,
            )

            observations = self.controlled_observations
            listing = (
                observations.get("ram_after")
                if isinstance(observations, dict)
                else None
            )
            absent = staging_absence_issues(listing, name="after-cleanup")
            if absent:
                return False, absent
            final = None
            if isinstance(observations, dict):
                final = observations.get("final_free_bytes")
            if type(final) is not int:
                return False, ["BLOCKED: final resource measurement missing"]
            delta = abs(int(final) - int(baseline.free_bytes))
            if delta > ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES:
                return False, [
                    f"reclaim delta {delta} exceeds "
                    f"{ABSOLUTE_MAX_RECLAIM_TOLERANCE_BYTES}"
                ]
            return True, ["confined Echo staging enumeration and reclaim verified"]
        # DisposableLifecycleAdapter overrides with real reclaim verification.
        # Physical confined Echo derives acceptance from retained observations.
        from atestframework.portable_echo_compatibility import (
            assess_portable_echo_cleanup,
        )

        self.cleanup_observations = self._collect_cleanup_observations(baseline)
        run_id = str(self.last_run_id or "")
        session_id = str(self.last_session_id or "")
        target_id = str(self.expected_machine_id or "")
        objective_id = str(self.cleanup_observations.objective_id)
        # Prefer identities from collected observations when runner bound them.
        if self.cleanup_observations.session_id:
            session_id = self.cleanup_observations.session_id
        ok, reason, _delta = assess_portable_echo_cleanup(
            self.cleanup_observations,
            expected_run_id=run_id,
            expected_session_id=session_id,
            expected_target_id=target_id,
            expected_objective_id=objective_id,
        )
        if not ok:
            return False, [reason]
        return True, [reason]

    def transfer_ok(self) -> bool:
        return True

    def host_persist_ok(self) -> bool:
        return True

    def result_write_ok(self) -> bool:
        return True

    def perform_recovery_checks(self) -> dict[str, Any]:
        return {"ok": True}

    def _env(self) -> None:
        os.environ["AMIGENT_TESTING"] = "1"
        os.environ.pop("AMIGENT_READ_ONLY", None)
        if self.require_tls:
            os.environ["AMIGENT_REQUIRE_TLS"] = "1"
            os.environ["AMIGENT_TLS"] = "on"
        else:
            os.environ.pop("AMIGENT_REQUIRE_TLS", None)
            os.environ["AMIGENT_TLS"] = "off"
        os.environ["AMIGENT_HOST"] = self.roster
        os.environ["AMIGENT_KEY"] = self.key

    def _bind_channel_helpers(self):
        """Shared AmiGent channel helpers for Echo and confined app routes."""
        self._require_contact_admission()
        # Always arm AMIGENT_TESTING (and TLS policy) before any route helpers,
        # including controlled offline transports that never open sockets.
        self._env()
        if self.controlled_transport is not None:
            self._transport_transmissions += 1
            return self.controlled_transport.helpers()
        self._transport_transmissions += 1
        import sys

        sys.path.insert(0, str(self.amigent_src))
        from amigent import safety, screentext
        from amigent.amigentd import Amigentd
        from amigent.channel import AmigaChannel

        safety.resume(self.host)
        time.sleep(0.3)

        def channel():
            safety.resume(self.host)
            ch = AmigaChannel(
                self.roster, self.port, timeout=60.0, key=self.key, address=self.host
            )
            ch.connect()
            return ch

        def list_dir(path: str):
            ch = channel()
            try:
                return ch.list_dir(path, recursive=False)
            finally:
                ch.close()

        def mkdir(path: str):
            ch = channel()
            try:
                ch.makedir(path)
            finally:
                ch.close()

        def put_bytes(data: bytes, amiga_path: str):
            ch = channel()
            try:
                ch.write_file(amiga_path, data, append=False)
            finally:
                ch.close()

        def delete(path: str):
            ch = channel()
            try:
                ch.delete(path)
            finally:
                ch.close()

        def read_text(path: str) -> str:
            ch = channel()
            try:
                data = ch.read_file(path)
                if isinstance(data, bytes):
                    return data.decode("iso-8859-1", errors="replace")
                return str(data)
            finally:
                ch.close()

        def get_bytes(path: str) -> bytes:
            """Byte-preserving Amiga file retrieval (no text conversion)."""
            ch = channel()
            try:
                data = ch.read_file(path)
                if isinstance(data, (bytes, bytearray)):
                    return bytes(data)
                raise TypeError(
                    f"Amiga read_file for {path!r} returned {type(data).__name__}; "
                    "refusing text conversion"
                )
            finally:
                ch.close()

        def screen_text() -> str:
            ch = channel()
            try:
                return screentext.render(
                    screentext.parse(ch.screen_text()), "", "", None, False
                )
            finally:
                ch.close()

        screen = Amigentd(self.roster, self.port, timeout=60, key=self.key)
        try:
            screen.connect()
        except Exception as exc:  # noqa: BLE001
            raise CommunicationsError(str(exc)) from exc

        return {
            "list_dir": list_dir,
            "mkdir": mkdir,
            "put_bytes": put_bytes,
            "delete": delete,
            "read_text": read_text,
            "get_bytes": get_bytes,
            "screen_text": screen_text,
            "screen": screen,
        }

    def _require_app_binding(self, binary: Path, max_scratch_bytes: int) -> bytes:
        """Bind authorised native execution; return exact hash-verified bytes.

        Native apps are trusted target code (not sandboxed). Enforces workload
        identity, SHA-256 and size against both ``max_binary_bytes`` and the
        test's ``max_scratch_bytes`` (binary + script must fit).
        """
        from atestframework.adapt.amigent.app_shell_route import (
            APP_SCRIPT,
            bind_native_app,
        )

        if not self.workload_id or not str(self.workload_id).strip():
            raise AdapterError(
                "workload_id required for authorised native application execution"
            )
        if not self.expected_binary_sha256 or not str(self.expected_binary_sha256).strip():
            raise AdapterError(
                "expected_binary_sha256 required for authorised native "
                "application execution"
            )
        limit = self.max_binary_bytes
        if limit is None:
            limit = max_scratch_bytes
        try:
            data = bind_native_app(
                binary,
                workload_id=str(self.workload_id).strip(),
                expected_binary_sha256=str(self.expected_binary_sha256),
                max_binary_bytes=int(limit),
            )
        except ValueError as exc:
            raise AdapterError(str(exc)) from exc
        script_len = len(APP_SCRIPT.encode("ascii"))
        total = len(data) + script_len
        if total > int(max_scratch_bytes):
            raise AdapterError(
                f"app payload exceeds max_scratch_bytes for workload "
                f"{self.workload_id!r}: {total} > {max_scratch_bytes}"
            )
        self.scratch_used_bytes = total
        return data

    def _run_app_route(self, app_bytes: bytes) -> EchoShellRouteEvidence:
        from atestframework.adapt.amigent.app_shell_route import (
            run_confined_app_shell_route,
        )

        helpers = self._bind_channel_helpers()
        screen = helpers["screen"]

        def menu_select(path: str) -> str:
            parts = [p.strip().lower() for p in path.split("/") if p.strip()]
            entries = screen.menus()

            def find(kind, prefix, name):
                hits = [
                    e
                    for e in entries
                    if e["kind"] == kind
                    and e["path"][: len(prefix)] == prefix
                    and e["text"].strip().lower() == name
                ]
                hits = hits or [
                    e
                    for e in entries
                    if e["kind"] == kind
                    and e["path"][: len(prefix)] == prefix
                    and e["text"].strip().lower().startswith(name)
                ]
                if not hits:
                    raise AdapterError(f"no menu entry {name!r}")
                return hits[0]

            chain = []
            prefix: list = []
            for kind, name in zip(("menu", "item", "sub"), parts):
                entry = find(kind, prefix, name)
                if not entry["enabled"]:
                    raise AdapterError(f"{entry['text']!r} disabled")
                chain.append(entry)
                prefix = entry["path"]
            if len(chain) < 2:
                raise AdapterError("need menu/item")

            def centre(entry: dict) -> tuple[int, int]:
                return (
                    int(entry["x"]) + max(1, int(entry["w"]) // 2),
                    int(entry["y"]) + max(1, int(entry["h"]) // 2),
                )

            screen.move(*centre(chain[0]))
            time.sleep(0.05)
            screen.button("right", True)
            time.sleep(0.15)
            for entry in chain[1:]:
                screen.move(*centre(entry))
                time.sleep(0.15)
            screen.button("right", False)
            return " / ".join(e["text"] for e in chain)

        try:
            tree = screen.ui_tree()
            for w in tree if isinstance(tree, list) else []:
                if (
                    isinstance(w, dict)
                    and w.get("kind") == "window"
                    and "workbench" in str(w.get("title", "")).lower()
                ):
                    screen.click(
                        int(w["x"]) + max(40, int(w["w"]) // 2),
                        int(w["y"]) + 8,
                        "left",
                        False,
                    )
                    time.sleep(0.3)
                    break
            # Confined physical/app routes: window-based EndShell only.
            # Disposable lifecycle opts into task termination separately.
            return run_confined_app_shell_route(
                app_bytes=app_bytes,
                list_dir=helpers["list_dir"],
                mkdir=helpers["mkdir"],
                put_bytes=helpers["put_bytes"],
                delete=helpers["delete"],
                read_text=helpers["read_text"],
                screen_text=helpers["screen_text"],
                type_text=screen.type_text,
                key=screen.press,
                ui_tree=screen.ui_tree,
                menus=screen.menus,
                menu_select=menu_select,
                move=screen.move,
                button=screen.button,
                click=screen.click,
                poll_seconds=90.0,
            )
        finally:
            try:
                screen.close()
            except Exception:
                pass

    def _run_route(self, command: str) -> EchoShellRouteEvidence:
        helpers = self._bind_channel_helpers()
        screen = helpers["screen"]
        list_dir = helpers["list_dir"]
        mkdir = helpers["mkdir"]
        put_bytes = helpers["put_bytes"]
        delete = helpers["delete"]
        read_text = helpers["read_text"]
        screen_text = helpers["screen_text"]

        def menu_select(path: str) -> str:
            parts = [p.strip().lower() for p in path.split("/") if p.strip()]
            entries = screen.menus()

            def find(kind, prefix, name):
                hits = [
                    e
                    for e in entries
                    if e["kind"] == kind
                    and e["path"][: len(prefix)] == prefix
                    and e["text"].strip().lower() == name
                ]
                hits = hits or [
                    e
                    for e in entries
                    if e["kind"] == kind
                    and e["path"][: len(prefix)] == prefix
                    and e["text"].strip().lower().startswith(name)
                ]
                if not hits:
                    raise AdapterError(f"no menu entry {name!r}")
                return hits[0]

            chain = []
            prefix: list = []
            for kind, name in zip(("menu", "item", "sub"), parts):
                entry = find(kind, prefix, name)
                if not entry["enabled"]:
                    raise AdapterError(f"{entry['text']!r} disabled")
                chain.append(entry)
                prefix = entry["path"]
            if len(chain) < 2:
                raise AdapterError("need menu/item")

            def centre(entry: dict) -> tuple[int, int]:
                return (
                    int(entry["x"]) + max(1, int(entry["w"]) // 2),
                    int(entry["y"]) + max(1, int(entry["h"]) // 2),
                )

            screen.move(*centre(chain[0]))
            time.sleep(0.05)
            screen.button("right", True)
            time.sleep(0.15)
            for entry in chain[1:]:
                screen.move(*centre(entry))
                time.sleep(0.15)
            screen.button("right", False)
            return " / ".join(e["text"] for e in chain)

        try:
            # Focus Workbench only when positively identified (no blind coords).
            tree = screen.ui_tree()
            for w in tree if isinstance(tree, list) else []:
                if (
                    isinstance(w, dict)
                    and w.get("kind") == "window"
                    and "workbench" in str(w.get("title", "")).lower()
                ):
                    screen.click(
                        int(w["x"]) + max(40, int(w["w"]) // 2),
                        int(w["y"]) + 8,
                        "left",
                        False,
                    )
                    time.sleep(0.3)
                    break
            # Default confined Echo Shell-route: window absence after EndShell.
            # Do not require tasks() termination here — that would regress
            # previously accepted physical Shell routes. Disposable lifecycle
            # opts in via require_shell_task_termination.
            poll = 90.0
            if self.controlled_transport is not None:
                poll = float(
                    getattr(self.controlled_transport, "poll_seconds", 8.0) or 8.0
                )
            return run_echo_shell_route(
                command=command,
                list_dir=list_dir,
                mkdir=mkdir,
                put_bytes=put_bytes,
                delete=delete,
                ui_tree=screen.ui_tree,
                screen_text=screen_text,
                type_text=screen.type_text,
                key=screen.press,
                read_text=read_text,
                menus=getattr(screen, "menus", None),
                menu_select=menu_select if hasattr(screen, "menus") else None,
                move=getattr(screen, "move", None),
                button=getattr(screen, "button", None),
                click=getattr(screen, "click", None),
                poll_seconds=poll,
                dedicated_framework_shell_only=self._require_dedicated_framework_shell(),
            )
        finally:
            try:
                closer = getattr(screen, "close", None)
                if callable(closer):
                    closer()
            except Exception:
                pass


# Referenced so static checkers know script constant is intentional.
_ = ORACLE_SCRIPT
_ = STAGING_DIR
_ = ORACLE_COMMAND_ABSOLUTE
