"""Disposable WinUAE AmigaOS lifecycle observation adapter.

Genuine non-fictional ``lifecycle.application`` path for disposable loopback
AmiGent only. Uses existing Shell-route / channel primitives (sysinfo, list,
mkdir/delete, Echo, screen_text). Does not invent AmiGent capabilities, does
not resume ApolloExplorer, and does not contact physical ApolloOS.

FakeAmiga/offline fixtures remain separate; this adapter requires live
disposable contact (``fictional=False``).
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, ClassVar

from atestframework.adapt.amigent.physical_echo_shell_adapter import (
    PhysicalEchoShellAdapter,
)
from atestframework.adapt.amigent.resource_measure import measure_via_channel
from atestframework.adapt.errors import (
    AdapterError,
    BaselineError,
    CleanupError,
    CommunicationsError,
)
from atestframework.adapt.protocol import (
    AdapterStateView,
    BaselineSnapshot,
    CapabilitySet,
    ResourceSnapshot,
)
from atestframework.admit.disposable_registry import (
    DisposableTargetRegistration,
    DisposableTargetRegistry,
    LiveSessionAdmissionReceipt,
    TargetAdmissionError,
    verify_no_state_dir_bypass,
)
from atestframework.admit.registered_binding import is_genuine_binding
from atestframework.amiga_dos_oracle import (
    AVAIL_COMMAND_ABSOLUTE,
    ORACLE_COMMAND_ABSOLUTE,
    evaluate_avail_oracle,
    require_admitted_disposable_lifecycle_command,
)
from atestframework.lifecycle.application_lifecycle import (
    ApplicationLifecycleEvidence,
    EvidenceProvenance,
    FilesystemCleanupObservation,
    ObservationArtefact,
    PhaseRecord,
    ProcessTerminationObservation,
    ResourceReclaimObservation,
    TargetHealthObservation,
    TerminationClass,
    VerificationStage,
    VerifiedAcquisition,
    ok_phase,
)
from atestframework.adapt.amigent.disposable_endpoint import (
    DISPOSABLE_MACHINE_ID,
    assert_adapter_disposable_identity,
    require_disposable_endpoint,
    require_registered_disposable_for_loopback,
)
from atestframework.adapt.amigent.disposable_observations import (
    observe_filesystem_path,
    observe_screen_health,
    verify_disposable_runtime_environment,
)
from atestframework.lifecycle.durable_artefacts import DurableRetainedArtefactStore
from atestframework.model.types import Operation

# Must remain under framework workspace prefix ``RAM:atest/``.
DISPOSABLE_LIFECYCLE_SESSION_PATH = "RAM:atest/lifecycle-disposable/"
_WORKSPACE_PARENT = "RAM:atest"
_MARKER_NAME = "owned-marker"
_MARKER_BYTES = b"ATF-LIFECYCLE-OWNED\n"

# Echo Shell-route is an observation-mechanism demonstration only — not proof of
# long-running application lifecycle support.


def _norm(path: str) -> str:
    return path.rstrip("/") + "/"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class DisposableLifecycleAdapter(PhysicalEchoShellAdapter):
    """Live disposable WinUAE adapter for genuine lifecycle acceptance."""

    # Ownership / admission markers (not general EXEC).
    confined_echo_shell_route: bool = True
    disposable_lifecycle_observation: bool = True
    application_lifecycle_contract: bool = True
    objective_authorised: bool = False
    require_tls: bool = False
    environment: str = "workbench"
    # Durable artefact root (set by runner / harness before execute).
    durable_artefact_root: Path | None = None
    artefact_store: DurableRetainedArtefactStore = field(
        default_factory=DurableRetainedArtefactStore
    )
    pending_acquisitions: list[VerifiedAcquisition] = field(default_factory=list)
    lifecycle_require_artefact_verification: bool = True
    lifecycle_max_artefact_staleness_seq: int = 32
    lifecycle_run_id: str = ""
    lifecycle_objective_id: str = ""
    lifecycle_target_id: str = ""
    lifecycle_session_id: str = ""
    lifecycle_max_tolerance: int = 0
    last_lifecycle_evidence: dict[str, Any] | None = None
    baseline: BaselineSnapshot | None = None
    allocations: dict[str, int] = field(default_factory=dict)
    expected_machine_id: str = DISPOSABLE_MACHINE_ID
    registration: DisposableTargetRegistration | None = None
    last_session_receipt: LiveSessionAdmissionReceipt | None = None
    last_runtime_verification: dict[str, Any] | None = None
    last_executed_command: str = ORACLE_COMMAND_ABSOLUTE
    last_avail_report: dict[str, Any] | None = None
    # Measured free_bytes variation vs stage-3 baseline (investigation only).
    last_reclaim_delta_bytes: int | None = None

    def __post_init__(self) -> None:
        if self.registration is not None:
            self.expected_machine_id = self.registration.machine_id
        require_disposable_endpoint(
            host=self.host,
            port=self.port,
            roster=self.roster,
            machine_id=self.expected_machine_id,
            registration=self.registration,
        )
        if self.durable_artefact_root is None and self.registration is not None:
            self.durable_artefact_root = (
                Path(self.registration.authoritative_disposition_dir) / "artefacts"
            )
        if self.durable_artefact_root is not None:
            self.artefact_store = DurableRetainedArtefactStore(
                root=Path(self.durable_artefact_root)
            )
        # Genuine disposable mode requires semantic payloads.
        setattr(self.artefact_store, "require_semantic_payloads", True)

    def physical_contact_allowed(self) -> bool:
        return bool(
            self.objective_authorised
            and self.confined_echo_shell_route
            and self.disposable_lifecycle_observation
        )

    registered_adapter_name: ClassVar[str] = "disposable_lifecycle"

    def _enforce_loopback_admission(self, *, pre_run: bool = False) -> None:
        self._before_contact(pre_run=pre_run)

    def validate_run_scope(self, defn: Any) -> None:
        self._before_contact(pre_run=True)
        if self.last_session_receipt is not None and defn is not None:
            grant = self.last_session_receipt.objective_grant
            for op in getattr(defn, "execute", ()) or ():
                if op.op.lower() == "observe_application_lifecycle":
                    cmd = str(op.args.get("command") or ORACLE_COMMAND_ABSOLUTE)
                    require_admitted_disposable_lifecycle_command(cmd)
                    if cmd not in set(grant.allowed_commands):
                        raise TargetAdmissionError(
                            f"command {cmd!r} is not permitted under objective "
                            f"{grant.objective_id!r} (allowed: {list(grant.allowed_commands)})"
                        )

    def verify_authoritative_store(self, store: Any, *, ownership_id: str) -> None:
        if str(ownership_id) != str(self.expected_machine_id):
            raise TargetAdmissionError(
                f"disposition ownership mismatch: runner ownership_id {ownership_id!r} "
                f"must equal registered machine_id {self.expected_machine_id!r}"
            )
        binding = getattr(self, "registered_loopback_binding", None)
        if not is_genuine_binding(binding) or binding.machine_id != self.expected_machine_id:
            raise TargetAdmissionError(
                f"disposable lifecycle run for {self.expected_machine_id!r} is not "
                "bound to its authoritative disposition"
            )
        reg = self.registration
        if reg is None:
            reg = DisposableTargetRegistry().load(self.expected_machine_id)
            self.registration = reg
        verify_no_state_dir_bypass(reg, getattr(store, "root", None))

    def _before_contact(self, *, pre_run: bool = False) -> None:
        assert_adapter_disposable_identity(self)
        binding = getattr(self, "registered_loopback_binding", None)
        if binding is not None and getattr(binding, "machine_id", None) != self.expected_machine_id:
            raise AdapterError(
                f"run binding for {getattr(binding, 'machine_id', None)!r} does not "
                f"match adapter machine {self.expected_machine_id!r}"
            )
        receipt = require_registered_disposable_for_loopback(
            host=self.host,
            port=self.port,
            adapter_name=self.registered_adapter_name,
            binding=binding,
            allow_active_self_lock=True,
            pre_run_admission=pre_run,
        )
        assert receipt is not None
        self.registration = receipt.registration
        self.last_session_receipt = receipt
        if self.durable_artefact_root is None:
            self.durable_artefact_root = (
                receipt.authoritative_disposition_dir / "artefacts"
            )
            if self.lifecycle_run_id:
                self.artefact_store = DurableRetainedArtefactStore(
                    root=self.durable_artefact_root / self.lifecycle_run_id
                )
                setattr(self.artefact_store, "require_semantic_payloads", True)

    def probe_capabilities(self) -> CapabilitySet:
        return CapabilitySet(
            capabilities=frozenset(
                {
                    "lifecycle.application",
                    "obs.amiga_dos_command",
                    "sim.baseline",
                    "sim.cleanup",
                    "sim.filesystem",
                }
            ),
            environment=self.environment,
            fictional=False,
        )

    def bind_lifecycle_run_context(
        self,
        *,
        run_id: str,
        objective_id: str,
        target_id: str,
        session_id: str,
        max_reclaim_tolerance_bytes: int = 0,
    ) -> None:
        binding = getattr(self, "registered_loopback_binding", None)
        receipt = self.last_session_receipt
        if is_genuine_binding(binding) and objective_id != binding.objective_id:
            raise TargetAdmissionError(
                f"lifecycle authorisation objective {objective_id!r} does not match "
                f"the run binding objective {binding.objective_id!r}"
            )
        if receipt is not None and int(max_reclaim_tolerance_bytes) > int(
            receipt.objective_grant.max_reclaim_tolerance_bytes
        ):
            raise TargetAdmissionError(
                f"lifecycle reclaim tolerance {max_reclaim_tolerance_bytes} exceeds the "
                f"registered objective's {receipt.objective_grant.max_reclaim_tolerance_bytes}"
            )
        self.lifecycle_run_id = run_id
        self.lifecycle_objective_id = objective_id
        self.lifecycle_target_id = target_id
        self.lifecycle_session_id = session_id
        self.lifecycle_max_tolerance = max_reclaim_tolerance_bytes
        if self.durable_artefact_root is not None:
            root = Path(self.durable_artefact_root) / run_id
            self.artefact_store = DurableRetainedArtefactStore(root=root)
            setattr(self.artefact_store, "require_semantic_payloads", True)

    def seal_lifecycle_authorisation(self, defn: Any, *, target_id: str) -> Any:
        raise AdapterError(
            "disposable lifecycle adapter refuses adapter self-authorisation; "
            "supply LifecycleObjectiveAuthorisation externally"
        )

    def verified_session_acquisitions(self) -> list[VerifiedAcquisition]:
        items = list(self.pending_acquisitions)
        self.pending_acquisitions.clear()
        return items

    def read_resources(self) -> ResourceSnapshot:
        self._before_contact()
        return super().read_resources()

    def capture_baseline(self) -> BaselineSnapshot:
        self._before_contact()
        with self._with_helpers() as helpers:
            self._env()
            import sys as _sys

            _sys.path.insert(0, str(self.amigent_src))
            from amigent import safety
            from amigent.channel import AmigaChannel

            def _open_ch():
                safety.resume(self.host)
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
                runtime_obs = verify_disposable_runtime_environment(
                    open_channel_fn=_open_ch,
                    screen_text_fn=helpers["screen_text"],
                    ui_tree_fn=helpers["screen"].ui_tree,
                    list_dir_fn=helpers["list_dir"],
                    read_tasks_fn=self._read_tasks,
                )
            except Exception as exc:  # noqa: BLE001
                raise BaselineError(
                    f"disposable runtime/capability verification failed: {exc}"
                ) from exc
            self.last_runtime_verification = runtime_obs

        snap = self.read_resources()
        self.baseline = BaselineSnapshot(
            free_bytes=snap.free_bytes,
            paths=tuple(sorted(self.paths)),
            owned_paths=tuple(sorted(self.owned_paths)),
            environment=self.environment,
            notes="disposable_lifecycle_winuae",
        )
        return self.baseline

    def _with_helpers(self):
        """Bind channel helpers and always close the screen socket."""
        self._before_contact()
        helpers = self._bind_channel_helpers()

        class _Helpers:
            def __enter__(self_inner):
                return helpers

            def __exit__(self_inner, *exc):
                screen = helpers.get("screen")
                if screen is not None:
                    try:
                        screen.close()
                    except Exception:  # noqa: BLE001
                        pass
                return False

        return _Helpers()

    def prepare(self, ops: tuple[Operation, ...], *, max_scratch_bytes: int) -> dict[str, Any]:
        self.pending_acquisitions.clear()
        with self._with_helpers() as helpers:
            for op in ops:
                if op.op.lower() != "mkdir":
                    raise AdapterError("disposable lifecycle prepare admits mkdir only")
                path = _norm(str(op.args["path"]))
                if path != DISPOSABLE_LIFECYCLE_SESSION_PATH:
                    raise AdapterError(
                        f"refusing prepare mkdir of unauthorised path {path}"
                    )
                # AmigaDOS MakeDir is not mkdir -p; ensure workspace parent exists.
                # Parent is not session-owned (may pre-exist on disposable RAM:).
                try:
                    helpers["mkdir"](_WORKSPACE_PARENT)
                except Exception:  # noqa: BLE001
                    pass
                helpers["mkdir"](path.rstrip("/"))
                marker = path + _MARKER_NAME
                helpers["put_bytes"](_MARKER_BYTES, marker)
                self.paths.add(path)
                self.paths.add(marker)
                self.owned_paths.add(path)
                self.owned_paths.add(marker)
                self.allocations[marker] = len(_MARKER_BYTES)
                self.scratch_used_bytes += len(_MARKER_BYTES)
                record = self.artefact_store.retain(
                    domain="filesystem",
                    payload={
                        "binding": self._binding_dict(VerificationStage.EXECUTE.value),
                        "raw": {
                            "event": "acquisition",
                            "path": path,
                            "marker": marker,
                            "marker_bytes": len(_MARKER_BYTES),
                            "authorised_op": "mkdir",
                            "observed_at": _utc_now(),
                            "presence_status": "present",
                        },
                        "semantic": {
                            "owned_paths": [path],
                            "still_present": [path],
                        },
                    },
                )
                self.pending_acquisitions.append(
                    VerifiedAcquisition(
                        path=path,
                        artefact_id=record.artefact_id,
                        content_digest=record.content_digest,
                        authorised_op="mkdir",
                    )
                )
        return {
            "phase": "prepare",
            "paths": sorted(self.paths),
            "owned_paths": sorted(self.owned_paths),
            "free_bytes": self.free_bytes,
        }

    def _run_route(self, command: str):
        """Disposable path: Echo Shell-route with Shell task-termination capability."""
        from atestframework.adapt.amigent.echo_shell_route_runner import (
            run_echo_shell_route,
        )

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

        def tasks() -> list[str]:
            self._env()
            import sys as _sys

            _sys.path.insert(0, str(self.amigent_src))
            from amigent import safety
            from amigent.channel import AmigaChannel

            safety.resume(self.host)
            chn = AmigaChannel(
                self.roster,
                self.port,
                timeout=30.0,
                key=self.key,
                address=self.host,
            )
            chn.connect()
            try:
                rows = chn.tasks()
                return [str(r) for r in (rows or [])]
            finally:
                try:
                    chn.close()
                except Exception:  # noqa: BLE001
                    pass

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
                menus=screen.menus,
                menu_select=menu_select,
                move=screen.move,
                button=screen.button,
                click=screen.click,
                tasks=tasks,
                require_shell_task_termination=True,
                poll_seconds=90.0,
                allow_disposable_utilities=True,
            )
        finally:
            try:
                screen.close()
            except Exception:  # noqa: BLE001
                pass

    def execute(
        self, ops: tuple[Operation, ...], *, max_scratch_bytes: int
    ) -> dict[str, Any]:
        if len(ops) != 1 or ops[0].op.lower() != "observe_application_lifecycle":
            raise AdapterError(
                "disposable lifecycle execute admits observe_application_lifecycle only"
            )
        path = DISPOSABLE_LIFECYCLE_SESSION_PATH
        if path not in self.owned_paths:
            raise AdapterError("session path not acquired under prepare")

        # Independently observe a short-lived AmigaDOS process terminate.
        command = str(ops[0].args.get("command") or ORACLE_COMMAND_ABSOLUTE)
        try:
            require_admitted_disposable_lifecycle_command(command)
        except ValueError as exc:
            raise AdapterError(str(exc)) from exc
        if self.last_session_receipt is not None:
            allowed_cmds = set(self.last_session_receipt.objective_grant.allowed_commands)
            if command not in allowed_cmds:
                raise AdapterError(
                    f"command {command!r} is not authorised under objective "
                    f"{self.last_session_receipt.objective_grant.objective_id!r}"
                )
        self.last_executed_command = command
        self.last_avail_report = None
        route = self._run_route(command)
        self.last_route = route
        self.last_output = route.normalised_stdout or ""
        self.last_rc = route.rc
        if route.outcome != "PASS" or not route.oracle_ok or route.rc != 0:
            raise AdapterError(
                f"lifecycle workload ({command}) failed: outcome={route.outcome} "
                f"rc={route.rc} detail={route.oracle_detail}"
            )
        if command == AVAIL_COMMAND_ABSOLUTE:
            sysinfo_totals: dict[str, int] | None = None
            if self.last_runtime_verification:
                si = self.last_runtime_verification.get("os_sysinfo") or {}
                totals_tmp: dict[str, int] = {}
                for k in ("chip_total", "fast_total"):
                    if k in si and str(si[k]).strip().isdigit():
                        totals_tmp[k] = int(str(si[k]).strip())
                if totals_tmp:
                    sysinfo_totals = totals_tmp
            av_ok, av_detail, av_rep = evaluate_avail_oracle(
                route.stdout_raw, route.rc, sysinfo_totals=sysinfo_totals
            )
            if not av_ok or av_rep is None:
                raise AdapterError(f"Avail oracle cross-check failed: {av_detail}")
            self.last_avail_report = av_rep.to_dict()

        with self._with_helpers() as helpers:
            health_raw, health_obs = self._observe_health(helpers)
            fs_raw, still = self._observe_filesystem(helpers, path, expect_present=True)
        term_raw, term_class, orderly = self._observe_termination(
            route,
            fresh_final=True,
            require_tasks=True,
        )
        res_snap = self.read_resources()
        baseline_free = (
            self.baseline.free_bytes if self.baseline is not None else res_snap.free_bytes
        )
        self.last_reclaim_delta_bytes = abs(res_snap.free_bytes - baseline_free)

        artefacts = self._retain_observation_set(
            stage=VerificationStage.EXECUTE,
            health_raw=health_raw,
            health_obs=health_obs,
            term_raw=term_raw,
            term_class=term_class,
            orderly=orderly,
            fs_raw=fs_raw,
            path=path,
            still_present=still,
            baseline_free=baseline_free,
            final_free=res_snap.free_bytes,
        )
        evidence = self._build_evidence(
            stage=VerificationStage.EXECUTE,
            artefacts=artefacts,
            path=path,
            still_present=still,
            baseline_free=baseline_free,
            final_free=res_snap.free_bytes,
            health_obs=health_obs,
            term_class=term_class,
            orderly=orderly,
            shutdown_completed=orderly,
            reclamation_completed=False,
            observer="disposable.lifecycle.winuae",
        )
        self.last_lifecycle_evidence = evidence.to_public_dict()
        return {
            "phase": "execute",
            "output": self.last_output,
            "rc": self.last_rc,
            "application_lifecycle": dict(self.last_lifecycle_evidence),
            "adapter_declared_success": True,
            "paths": sorted(self.paths),
            "owned_paths": sorted(self.owned_paths),
            "free_bytes": self.free_bytes,
            "durable_artefact_root": str(self.artefact_store.root or ""),
        }

    def cleanup(self, ops: tuple[Operation, ...]) -> dict[str, Any]:
        with self._with_helpers() as helpers:
            for op in ops:
                if op.op.lower() != "rmdir":
                    raise CleanupError("disposable lifecycle cleanup admits rmdir only")
                path = _norm(str(op.args.get("path", "")))
                if path not in self.owned_paths:
                    raise CleanupError(f"refusing cleanup of unowned path {path}")
                # Delete owned children then directory.
                marker = path + _MARKER_NAME
                try:
                    helpers["delete"](marker)
                except Exception:  # noqa: BLE001
                    pass
                helpers["delete"](path.rstrip("/"))
                self.owned_paths.discard(marker)
                self.owned_paths.discard(path)
                self.paths.discard(marker)
                self.paths.discard(path)
                self.scratch_used_bytes = max(
                    0, self.scratch_used_bytes - self.allocations.pop(marker, 0)
                )
        # Refresh free bytes after cleanup.
        self.read_resources()
        return {
            "phase": "cleanup",
            "paths": sorted(self.paths),
            "owned_paths": sorted(self.owned_paths),
            "free_bytes": self.free_bytes,
        }

    def fetch_evidence(self, kinds: tuple[str, ...]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for kind in kinds:
            if kind == "stdout":
                out[kind] = self.last_output
            elif kind == "baseline":
                base_payload: dict[str, Any] = {
                    "free_bytes": self.free_bytes,
                    "paths": sorted(self.paths),
                    "environment": self.environment,
                }
                if self.last_runtime_verification is not None:
                    base_payload["runtime_verification"] = dict(
                        self.last_runtime_verification
                    )
                if self.last_session_receipt is not None:
                    base_payload["session_admission"] = {
                        "machine_id": self.last_session_receipt.registration.machine_id,
                        "objective_id": self.last_session_receipt.objective_grant.objective_id,
                        "session_id": self.last_session_receipt.session_id,
                        "session_pid": self.last_session_receipt.session_pid,
                        "session_creation_token": self.last_session_receipt.session_creation_token,
                        "process_cmdline_detail": self.last_session_receipt.process_cmdline_detail,
                        "endpoint": {
                            "host": self.last_session_receipt.registration.endpoint_host,
                            "port": self.last_session_receipt.registration.endpoint_port,
                        },
                    }
                if self.last_avail_report is not None:
                    base_payload["avail_report"] = dict(self.last_avail_report)
                out[kind] = base_payload
            elif kind == "application_lifecycle" and self.last_lifecycle_evidence:
                out[kind] = dict(self.last_lifecycle_evidence)
        return out

    def verify_cleanup(self, baseline: BaselineSnapshot) -> tuple[bool, list[str]]:
        details: list[str] = []
        if self.owned_paths:
            details.append(f"owned artefacts remain: {sorted(self.owned_paths)}")
        # Fail closed on unexplained absolute free_bytes variation; do not widen
        # the clamp to conceal Echo Shell-route / NewShell jitter.
        slack = max(int(self.lifecycle_max_tolerance), 0)
        delta = abs(self.free_bytes - baseline.free_bytes)
        self.last_reclaim_delta_bytes = delta
        if delta > slack:
            details.append(
                f"free_bytes variation unexplained: final={self.free_bytes} "
                f"baseline={baseline.free_bytes} delta={delta} "
                f"tolerance={slack}"
            )
        return (not details), details

    def _read_tasks(self) -> list[str]:
        self._before_contact()
        self._env()
        import sys

        sys.path.insert(0, str(self.amigent_src))
        from amigent import safety
        from amigent.channel import AmigaChannel

        safety.resume(self.host)
        ch = AmigaChannel(
            self.roster, self.port, timeout=30.0, key=self.key, address=self.host
        )
        ch.connect()
        try:
            rows = ch.tasks()
            if not isinstance(rows, list):
                raise AdapterError("tasks() did not return a list")
            return [str(r) for r in rows]
        finally:
            try:
                ch.close()
            except Exception:  # noqa: BLE001
                pass

    def collect_lifecycle_final_verification(
        self,
        *,
        owned_paths: tuple[str, ...] = (),
        baseline_free_bytes: int | None = None,
    ) -> dict[str, Any]:
        path = DISPOSABLE_LIFECYCLE_SESSION_PATH
        with self._with_helpers() as helpers:
            health_raw, health_obs = self._observe_health(helpers)
            fs_raw, still = self._observe_filesystem(
                helpers, path, expect_present=False
            )
        # Fresh final termination evidence — must not reuse execute-only tasks.
        term_raw, term_class, orderly = self._observe_termination(
            self.last_route,
            fresh_final=True,
            require_tasks=True,
        )
        res_snap = self.read_resources()
        baseline = (
            baseline_free_bytes
            if baseline_free_bytes is not None
            else (
                self.baseline.free_bytes
                if self.baseline is not None
                else res_snap.free_bytes
            )
        )
        self.last_reclaim_delta_bytes = abs(res_snap.free_bytes - baseline)
        artefacts = self._retain_observation_set(
            stage=VerificationStage.POST_CLEANUP,
            health_raw=health_raw,
            health_obs=health_obs,
            term_raw=term_raw,
            term_class=term_class,
            orderly=orderly,
            fs_raw=fs_raw,
            path=path,
            still_present=still,
            baseline_free=baseline,
            final_free=res_snap.free_bytes,
        )
        # Filesystem clean only when absence is confirmed — not on list errors.
        reclaimed_fs = (
            fs_raw.get("presence_status") == "confirmed_absent" and not still
        )
        evidence = self._build_evidence(
            stage=VerificationStage.POST_CLEANUP,
            artefacts=artefacts,
            path=path,
            still_present=still,
            baseline_free=baseline,
            final_free=res_snap.free_bytes,
            health_obs=health_obs,
            term_class=term_class,
            orderly=orderly,
            shutdown_completed=orderly,
            reclamation_completed=reclaimed_fs,
            observer="disposable.lifecycle.winuae.final",
            owned_paths_override=owned_paths or (path,),
        )
        return evidence.to_public_dict()

    def _observe_health(
        self, helpers: dict[str, Any]
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Return raw + observation dict; never treat empty/failed as healthy."""
        return observe_screen_health(
            helpers["screen_text"],
            observer="disposable.screen_text",
        )

    def _observe_filesystem(
        self,
        helpers: dict[str, Any],
        path: str,
        *,
        expect_present: bool,
    ) -> tuple[dict[str, Any], tuple[str, ...]]:
        """Distinguish present / confirmed_absent / empty / communication failure."""
        return observe_filesystem_path(
            helpers["list_dir"],
            path,
            expect_present=expect_present,
            observer="disposable.amiga_list",
        )

    def _observe_termination(
        self,
        route: Any,
        *,
        fresh_final: bool,
        require_tasks: bool,
    ) -> tuple[dict[str, Any], TerminationClass, bool]:
        """ORDERLY only when route succeeds and fresh tasks observation succeeds."""
        route_ok = bool(
            route is not None
            and getattr(route, "rc", None) == 0
            and getattr(route, "oracle_ok", False)
            and getattr(route, "outcome", "") == "PASS"
        )
        tasks_ok = False
        echo_present = False
        task_rows: list[str] = []
        tasks_error = ""
        if require_tasks:
            try:
                task_rows = self._read_tasks()
                tasks_ok = True
                echo_present = any(
                    tok in str(row).lower()
                    for row in task_rows
                    for tok in ("echo", "avail")
                )
            except Exception as exc:  # noqa: BLE001
                tasks_error = str(exc)
                tasks_ok = False
        raw = {
            "observer": "disposable.echo_shell_route+tasks",
            "observed_at": _utc_now(),
            "command": self.last_executed_command,
            "rc": getattr(route, "rc", None) if route is not None else None,
            "normalised_stdout": (
                getattr(route, "normalised_stdout", None) if route is not None else None
            ),
            "outcome": getattr(route, "outcome", None) if route is not None else None,
            "oracle_ok": getattr(route, "oracle_ok", None) if route is not None else None,
            "steps": list(getattr(route, "steps", ()) or ()) if route is not None else [],
            "tasks_observation_ok": tasks_ok,
            "echo_task_present": echo_present,
            "tasks_snapshot": task_rows[:40],
            "tasks_error": tasks_error,
            "fresh_final_observation": bool(fresh_final),
        }
        orderly = bool(route_ok and tasks_ok and not echo_present)
        if not tasks_ok and require_tasks:
            # Task observation failure must prevent orderly-termination acceptance.
            return raw, TerminationClass.UNKNOWN, False
        if echo_present:
            return raw, TerminationClass.STILL_RUNNING, False
        if orderly:
            return raw, TerminationClass.ORDERLY, True
        return raw, TerminationClass.UNKNOWN, False

    def _binding_dict(self, stage: str) -> dict[str, str]:
        return {
            "run_id": self.lifecycle_run_id,
            "objective_id": self.lifecycle_objective_id,
            "target_id": self.lifecycle_target_id,
            "session_id": self.lifecycle_session_id,
            "verification_stage": stage,
        }

    def _retain_observation_set(
        self,
        *,
        stage: VerificationStage,
        health_raw: dict[str, Any],
        health_obs: dict[str, Any],
        term_raw: dict[str, Any],
        term_class: TerminationClass,
        orderly: bool,
        fs_raw: dict[str, Any],
        path: str,
        still_present: tuple[str, ...],
        baseline_free: int,
        final_free: int,
    ) -> tuple[ObservationArtefact, ...]:
        stage_v = stage.value
        bind = self._binding_dict(stage_v)
        arts: list[ObservationArtefact] = []

        def retain(domain: str, raw: dict[str, Any], semantic: dict[str, Any]) -> None:
            record = self.artefact_store.retain(
                domain=domain,
                payload={"binding": bind, "raw": raw, "semantic": semantic},
            )
            arts.append(
                ObservationArtefact(
                    domain=domain,
                    artefact_id=record.artefact_id,
                    content_digest=record.content_digest,
                    captured_seq=record.captured_seq,
                )
            )

        retain(
            "target_health",
            health_raw,
            {
                "healthy": bool(health_obs.get("healthy")),
                "software_failure_detected": bool(
                    health_obs.get("software_failure_detected")
                ),
            },
        )
        retain(
            "process_termination",
            term_raw,
            {
                "classification": term_class.value,
                "orderly_shutdown_acknowledged": orderly,
                "listen_port_open": False,
            },
        )
        retain(
            "filesystem",
            fs_raw,
            {
                "owned_paths": [path],
                "still_present": list(still_present),
            },
        )
        retain(
            "resources",
            {
                "observer": "disposable.sysinfo",
                "observed_at": _utc_now(),
                "resource_source": self.resource_source,
                "baseline_free_bytes": baseline_free,
                "final_free_bytes": final_free,
                "reclaim_delta_bytes": abs(final_free - baseline_free),
                "investigation_note": (
                    "absolute free_bytes reclaim uses sealed tolerance only; "
                    "Echo Shell-route NewShell jitter must not widen the clamp"
                ),
            },
            {
                "baseline_free_bytes": baseline_free,
                "final_free_bytes": final_free,
            },
        )
        return tuple(arts)

    def _build_evidence(
        self,
        *,
        stage: VerificationStage,
        artefacts: tuple[ObservationArtefact, ...],
        path: str,
        still_present: tuple[str, ...],
        baseline_free: int,
        final_free: int,
        health_obs: dict[str, Any],
        term_class: TerminationClass,
        orderly: bool,
        shutdown_completed: bool,
        reclamation_completed: bool,
        observer: str,
        owned_paths_override: tuple[str, ...] | None = None,
    ) -> ApplicationLifecycleEvidence:
        owned = owned_paths_override if owned_paths_override is not None else (path,)
        health_observed = bool(health_obs.get("observed"))
        return ApplicationLifecycleEvidence(
            startup=ok_phase(observer),
            readiness=ok_phase(observer),
            execution=ok_phase(observer),
            shutdown=ok_phase(observer) if shutdown_completed else PhaseRecord(
                completed=False, observer=observer, detail="pending", adapter_claimed_ok=False
            ),
            reclamation=ok_phase(observer) if reclamation_completed else PhaseRecord(
                completed=False, observer=observer, detail="pending", adapter_claimed_ok=False
            ),
            target_health=TargetHealthObservation(
                observed=health_observed,
                healthy=bool(health_obs.get("healthy")) if health_observed else False,
                software_failure_detected=bool(
                    health_obs.get("software_failure_detected")
                ),
                software_failure_code=(
                    "screen_token"
                    if health_obs.get("software_failure_detected")
                    else None
                ),
                alert_text=str(health_obs.get("quality") or ""),
                observer=observer,
            ),
            termination=ProcessTerminationObservation(
                observed=True,
                classification=term_class,
                listen_port_open=False,
                orderly_shutdown_acknowledged=orderly,
                observer=observer,
                detail=(
                    "echo_shell_route_mechanism_demo"
                    if orderly
                    else "termination_not_orderly"
                ),
            ),
            filesystem=FilesystemCleanupObservation(
                observed=True,
                owned_paths=owned,
                still_present=still_present,
                observer=observer,
            ),
            resources=ResourceReclaimObservation(
                observed=True,
                baseline_free_bytes=baseline_free,
                final_free_bytes=final_free,
                tolerance_bytes=self.lifecycle_max_tolerance,
                observer=observer,
            ),
            provenance=EvidenceProvenance.OBSERVED,
            verification_stage=stage,
            run_id=self.lifecycle_run_id,
            objective_id=self.lifecycle_objective_id,
            target_id=self.lifecycle_target_id,
            session_id=self.lifecycle_session_id,
            session_owned_paths=owned,
            observation_artefacts=artefacts,
            adapter_declared_success=True,
            notes=(
                "Echo Shell-route is an observation-mechanism demonstration; "
                "not long-running application lifecycle proof"
            ),
        )
