"""Physical TargetAdapter for the small AmigaDOS Shell-route regression suite."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

from atestframework.adapt.amigent.dos_regression_shell_route import (
    DosRegressionEvidence,
    run_dos_regression_suite,
)
from atestframework.adapt.amigent.resource_measure import measure_via_channel
from atestframework.adapt.errors import AdapterError, CommunicationsError
from atestframework.adapt.protocol import (
    AdapterStateView,
    BaselineSnapshot,
    CapabilitySet,
    ResourceSnapshot,
)
from atestframework.amiga_dos_regression import SUITE_FAIL_TOKEN
from atestframework.model.types import Operation


@dataclass
class PhysicalDosRegressionAdapter:
    host: str
    port: int
    roster: str
    key: str
    amigent_src: Path
    environment: str = "workbench"
    confined_echo_shell_route: bool = True
    objective_authorised: bool = True
    last_output: str = ""
    last_rc: int | None = None
    last_route: DosRegressionEvidence | None = None
    paths: set[str] = field(default_factory=set)
    owned_paths: set[str] = field(default_factory=set)
    free_bytes: int = 0
    scratch_used_bytes: int = 0
    _contact_count: int = 0

    real_target_transport: ClassVar[bool] = True
    registered_adapter_name: ClassVar[str] = "physical_dos_regression"

    def physical_contact_allowed(self) -> bool:
        return bool(self.objective_authorised and self.confined_echo_shell_route)

    def _enforce_loopback_admission(self, *, pre_run: bool = False) -> None:
        from atestframework.adapt.amigent.disposable_endpoint import (
            require_registered_disposable_for_loopback,
        )

        require_registered_disposable_for_loopback(
            host=self.host,
            port=self.port,
            adapter_name=self.registered_adapter_name,
            binding=getattr(self, "registered_loopback_binding", None),
            pre_run_admission=pre_run,
        )

    def validate_run_scope(self, _defn: Any) -> None:
        self._enforce_loopback_admission(pre_run=True)

    def probe_capabilities(self) -> CapabilitySet:
        return CapabilitySet(
            capabilities=frozenset({"obs.amiga_dos_command", "sim.baseline"}),
            environment=self.environment,
            fictional=False,
        )

    def read_resources(self) -> ResourceSnapshot:
        """Measure free memory via AmiGent sysinfo; refuse fictional figures."""
        self._enforce_loopback_admission()
        self._contact_count += 1
        os.environ["AMIGENT_TESTING"] = "1"
        os.environ["AMIGENT_REQUIRE_TLS"] = "1"
        os.environ["AMIGENT_TLS"] = "on"
        os.environ.pop("AMIGENT_READ_ONLY", None)
        os.environ["AMIGENT_HOST"] = self.roster
        os.environ["AMIGENT_KEY"] = self.key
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
            snap, _source = measure_via_channel(
                open_channel,
                scratch_used_bytes=self.scratch_used_bytes,
                reserve_bytes=1024 * 1024,
            )
        except CommunicationsError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise CommunicationsError(
                f"resource measurement failed: {exc}"
            ) from exc
        self.free_bytes = snap.free_bytes
        return snap

    def capture_baseline(self) -> BaselineSnapshot:
        self._enforce_loopback_admission()
        self._contact_count += 1
        return BaselineSnapshot(
            free_bytes=self.free_bytes,
            paths=(),
            owned_paths=(),
            environment=self.environment,
            notes="physical_dos_regression_shell_route",
        )

    def prepare(self, ops: tuple[Operation, ...], *, max_scratch_bytes: int) -> dict[str, Any]:
        if ops:
            raise AdapterError("dos regression adapter refuses prepare ops")
        return {"phase": "prepare", "output": "", "paths": [], "owned_paths": []}

    def execute(
        self, ops: tuple[Operation, ...], *, max_scratch_bytes: int
    ) -> dict[str, Any]:
        self._contact_count += 1
        if len(ops) != 1 or ops[0].op.lower() != "observe_amiga_dos_regression":
            raise AdapterError("exactly one observe_amiga_dos_regression required")
        if ops[0].args.get("suite") != "amiga_dos_small":
            raise AdapterError("only suite amiga_dos_small admitted")
        if max_scratch_bytes < 4096:
            raise AdapterError("max_scratch_bytes too small")

        ev = self._run()
        self.last_route = ev
        self.last_output = ev.output_token or SUITE_FAIL_TOKEN
        self.last_rc = ev.suite_rc
        if ev.outcome not in {"PASS", "SUITE_FAIL"}:
            raise AdapterError(f"DOS regression route failed: {ev.outcome}: {ev.reason}")
        return {
            "phase": "execute",
            "output": self.last_output,
            "rc": self.last_rc,
            "route_outcome": ev.outcome,
            "route_reason": ev.reason,
            "cases": [
                {
                    "case_id": c.case_id,
                    "passed": c.passed,
                    "detail": c.detail,
                    "rc": c.rc,
                    "evidence": c.evidence,
                    "classification": c.classification,
                }
                for c in ev.cases
            ],
            "paths": [],
            "owned_paths": [],
            "scratch_used_bytes": 0,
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
                    "paths": [],
                    "environment": self.environment,
                }
        return out

    def cleanup(self, ops: tuple[Operation, ...]) -> dict[str, Any]:
        if ops:
            raise AdapterError("dos regression adapter refuses cleanup ops")
        return {"phase": "cleanup", "output": "", "paths": [], "owned_paths": []}

    def cleanup_safe(self) -> tuple[bool, str]:
        return True, "adapter-owned staging cleaned inside execute route"

    def state_view(self) -> AdapterStateView:
        return AdapterStateView(
            free_bytes=self.free_bytes,
            paths=(),
            owned_paths=(),
            last_output=self.last_output,
            scratch_used_bytes=0,
            last_rc=self.last_rc,
        )

    def verify_cleanup(self, baseline: BaselineSnapshot) -> tuple[bool, list[str]]:
        return True, []

    def transfer_ok(self) -> bool:
        return True

    def host_persist_ok(self) -> bool:
        return True

    def result_write_ok(self) -> bool:
        return True

    def perform_recovery_checks(self) -> dict[str, Any]:
        return {"ok": True}

    def _run(self) -> DosRegressionEvidence:
        self._enforce_loopback_admission()
        os.environ["AMIGENT_TESTING"] = "1"
        os.environ["AMIGENT_REQUIRE_TLS"] = "1"
        os.environ["AMIGENT_TLS"] = "on"
        os.environ.pop("AMIGENT_READ_ONLY", None)
        os.environ["AMIGENT_HOST"] = self.roster
        os.environ["AMIGENT_KEY"] = self.key
        import sys

        sys.path.insert(0, str(self.amigent_src))
        from amigent import safety, screentext
        from amigent.amigentd import Amigentd
        from amigent.channel import AmigaChannel

        safety.resume(self.host)
        time.sleep(0.3)

        def channel():
            last = None
            for _ in range(4):
                try:
                    safety.resume(self.host)
                    time.sleep(0.3)
                    ch = AmigaChannel(
                        self.roster,
                        self.port,
                        timeout=60.0,
                        key=self.key,
                        address=self.host,
                    )
                    ch.connect()
                    return ch
                except Exception as exc:  # noqa: BLE001
                    last = exc
                    time.sleep(1.0)
            raise last  # type: ignore[misc]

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

        def write_file(path: str, data: bytes):
            ch = channel()
            try:
                ch.write_file(path, data, append=False)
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
            screen.click(200, 200, "left", False)
            time.sleep(0.3)
            return run_dos_regression_suite(
                list_dir=list_dir,
                mkdir=mkdir,
                write_file=write_file,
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
                poll_seconds=60.0,
            )
        finally:
            try:
                screen.close()
            except Exception:
                pass
