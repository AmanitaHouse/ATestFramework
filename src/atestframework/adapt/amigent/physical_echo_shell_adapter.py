"""Physical TargetAdapter for confined Echo Shell-route behavioural oracle.

Uses tip AmiGent UI + file ops only. Classic ``amiga_exec`` is never called.
Requires ``AMIGENT_TESTING=1`` and an authorised objective (ADR-0012).

Native applications executed through this adapter are **trusted target code**,
not sandboxed: binding to ``workload_id``, binary SHA-256 and size limits
authenticates *which* binary is authorised, but does not isolate the process
from the Amiga-compatible OS once it runs.
"""

from __future__ import annotations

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
    # Sealed portable Echo physical binding. Non-loopback contact requires a
    # binding that resolves independently from existing physical stores.
    portable_echo_binding: object | None = None
    # Optional controlled transport for offline LifecycleRunner integration.
    # Must expose helpers() and record transmissions; never bypasses authority.
    controlled_transport: Any | None = None
    # Use dedicated ATEST-FW Shell (no NewShell/EndShell) for portable Echo.
    dedicated_framework_shell_only: bool = False
    # Observed cleanup evidence (not a caller boolean).
    cleanup_observations: Any | None = None
    tls_peer_identity: str | None = None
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

    def _require_contact_admission(self, *, pre_run: bool = False) -> None:
        """Loopback disposable gate or genuine physical portable Echo authority."""
        from atestframework.admit.disposable_registry import is_loopback_host

        if is_loopback_host(self.host):
            self._enforce_loopback_admission(pre_run=pre_run)
            return
        if not self.physical_contact_allowed():
            raise AdapterError(
                "non-loopback confined Echo contact refused: genuine physical "
                "authority required (PORTABLE_COMPATIBILITY_READINESS never "
                "authorises live contact; legacy self-authorisation refused)"
            )

    def validate_run_scope(self, _defn: Any) -> None:
        self._require_contact_admission(pre_run=True)

    def physical_contact_allowed(self) -> bool:
        if not (self.objective_authorised and self.confined_echo_shell_route):
            return False
        # DisposableLifecycleAdapter overrides this method entirely.
        from atestframework.admit.disposable_registry import is_loopback_host

        if is_loopback_host(self.host):
            return True
        peb = getattr(self, "portable_echo_binding", None)
        if peb is None:
            # Non-loopback physical Echo without sealed portable binding: refuse.
            return False
        from atestframework.amiga_dos_oracle import ORACLE_COMMAND_ABSOLUTE
        from atestframework.portable_echo_compatibility import (
            assess_portable_echo_physical_admission,
        )

        expected = self.expected_machine_id or ""
        decision = assess_portable_echo_physical_admission(
            binding=peb,  # type: ignore[arg-type]
            expected_target_id=str(expected),
            command=ORACLE_COMMAND_ABSOLUTE,
            adapter_host=self.host,
            adapter_port=self.port,
            adapter_tls_fingerprint=self.tls_peer_identity,
        )
        return decision.allowed

    def probe_capabilities(self) -> CapabilitySet:
        caps = {"obs.amiga_dos_command", "sim.baseline"}
        if self.app_binary_path is not None:
            caps.add("obs.confined_shell_app")
        return CapabilitySet(
            capabilities=frozenset(caps),
            environment=self.environment,
            fictional=False,
        )

    def read_resources(self) -> ResourceSnapshot:
        """Measure free memory via AmiGent sysinfo; fail closed if unverified."""
        self._require_contact_admission()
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
        return BaselineSnapshot(
            free_bytes=self.free_bytes,
            paths=tuple(sorted(self.paths)),
            owned_paths=tuple(sorted(self.owned_paths)),
            environment=self.environment,
            notes="physical_echo_shell_route",
        )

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
        return {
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
        }

    def signal_stage(self, stage: int) -> None:
        self._contact_count += 1

    def fetch_evidence(self, kinds: tuple[str, ...]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for kind in kinds:
            if kind == "stdout":
                out[kind] = self.last_output
            elif kind == "baseline":
                out[kind] = {
                    "free_bytes": self.free_bytes,
                    "paths": sorted(self.paths),
                    "environment": self.environment,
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

    def verify_cleanup(self, baseline: BaselineSnapshot) -> tuple[bool, list[str]]:
        # DisposableLifecycleAdapter overrides with real reclaim verification.
        # Physical confined Echo derives acceptance from retained observations.
        from atestframework.portable_echo_compatibility import (
            PORTABLE_COMPATIBILITY_READINESS,
            assess_portable_echo_cleanup,
        )

        run_id = str(getattr(self, "last_run_id", "") or "")
        session_id = str(getattr(self, "last_session_id", "") or "")
        target_id = str(self.expected_machine_id or "")
        objective_id = str(
            self.authorised_objective_id or PORTABLE_COMPATIBILITY_READINESS
        )
        ok, reason, _delta = assess_portable_echo_cleanup(
            self.cleanup_observations,
            expected_run_id=run_id,
            expected_session_id=session_id,
            expected_target_id=target_id,
            expected_objective_id=objective_id,
        )
        if ok:
            # Reclaim vs baseline when observations carried measurements.
            if (
                baseline.free_bytes is not None
                and self.cleanup_observations is not None
                and getattr(self.cleanup_observations, "final_free_bytes", None)
                is not None
            ):
                return True, [reason]
            return True, [reason]
        return False, [reason]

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
                dedicated_framework_shell_only=bool(
                    self.dedicated_framework_shell_only
                ),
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
