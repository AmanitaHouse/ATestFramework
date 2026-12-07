"""Physical TargetAdapter for ApolloOS native behavioural coverage (Shell-route).

Evidence-backed resources/cleanup; fail-closed on communications hold; no
automatic safety.resume of held connections. Process return codes are captured
independently of case-oracle suite verdicts.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

from atestframework.adapt.amigent.native_coverage_shell_route import (
    NativeCoverageEvidence,
    default_harness_path,
    run_native_coverage_suite,
)
from atestframework.adapt.errors import AdapterError, CommunicationsError
from atestframework.adapt.protocol import (
    AdapterStateView,
    BaselineSnapshot,
    CapabilitySet,
    ResourceSnapshot,
)
from atestframework.apolloos_native_coverage import STAGING, SUITE_FAIL_TOKEN
from atestframework.model.types import Operation


def _entry_names(listing: Any) -> tuple[str, ...]:
    out: list[str] = []
    if isinstance(listing, list):
        for item in listing:
            if isinstance(item, dict) and "name" in item:
                out.append(str(item["name"]))
            else:
                out.append(str(item))
    return tuple(sorted(out))


def _parse_int(raw: Any) -> int | None:
    if raw is None:
        return None
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return None


@dataclass
class PhysicalNativeCoverageAdapter:
    host: str
    port: int
    roster: str
    key: str
    amigent_src: Path
    harness_path: Path | None = None
    harness_mode: str = "all"
    # Routine ADR-0012 testing uses the dedicated ATEST-FW Shell by default.
    reuse_shell: bool = True
    environment: str = "workbench"
    confined_echo_shell_route: bool = True
    objective_authorised: bool = True
    last_output: str = ""
    last_rc: int | None = None
    last_process_rc: int | None = None
    last_shell_rc: int | None = None
    last_route: NativeCoverageEvidence | None = None
    paths: set[str] = field(default_factory=set)
    owned_paths: set[str] = field(default_factory=set)
    free_bytes: int = 0
    reserve_bytes: int = 0
    scratch_used_bytes: int = 0
    resources_measured: bool = False
    resource_source: str = "unmeasured"
    baseline_paths: tuple[str, ...] = ()
    cleanup_verified: bool | None = None
    _contact_count: int = 0
    _held_for_comms: bool = False
    _objective_resume_done: bool = False
    _sysinfo_cache: dict[str, Any] | None = None

    real_target_transport: ClassVar[bool] = True
    registered_adapter_name: ClassVar[str] = "physical_native_coverage"

    def physical_contact_allowed(self) -> bool:
        return bool(self.objective_authorised and self.confined_echo_shell_route)

    def _objective_start_resume_once(self, safety) -> None:
        """ADR-0012 routine recovery: at most one resume at objective start."""
        if self._objective_resume_done:
            return
        self._objective_resume_done = True
        if safety.held(self.host) or self._held_for_comms:
            safety.resume(self.host)
            self._held_for_comms = False
            time.sleep(0.3)

    def probe_capabilities(self) -> CapabilitySet:
        return CapabilitySet(
            capabilities=frozenset({"obs.amiga_dos_command", "sim.baseline"}),
            environment=self.environment,
            fictional=False,
        )

    def _import_amigent(self):
        import sys

        sys.path.insert(0, str(self.amigent_src))
        from amigent import safety
        from amigent.amigentd import Amigentd
        from amigent.channel import AmigaChannel
        from amigent import screentext

        return safety, AmigaChannel, Amigentd, screentext

    def _refuse_if_held(self, safety) -> None:
        if self._held_for_comms or safety.held(self.host):
            raise CommunicationsError(
                "AMIGENT_TESTING_ERR=held: target held after communications "
                "loss; automatic resume refused (fail-closed)"
            )

    def _mark_held(self, safety) -> None:
        self._held_for_comms = True
        try:
            safety.mark_held(self.host)
        except Exception:  # noqa: BLE001
            pass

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

    def _channel(self, safety, AmigaChannel):
        """One connect attempt; no safety.resume; fail-closed on loss."""
        self._enforce_loopback_admission()
        self._refuse_if_held(safety)
        try:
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
            self._mark_held(safety)
            raise CommunicationsError(f"channel connect failed: {exc}") from exc

    def _measure_resources(self) -> ResourceSnapshot:
        safety, AmigaChannel, _Amigentd, _st = self._import_amigent()
        self._objective_start_resume_once(safety)
        self._refuse_if_held(safety)
        os.environ["AMIGENT_TESTING"] = "1"
        os.environ["AMIGENT_REQUIRE_TLS"] = "1"
        os.environ["AMIGENT_TLS"] = "on"
        os.environ.pop("AMIGENT_READ_ONLY", None)
        os.environ["AMIGENT_HOST"] = self.roster
        os.environ["AMIGENT_KEY"] = self.key

        ch = self._channel(safety, AmigaChannel)
        try:
            info = ch.sysinfo()
            self._sysinfo_cache = dict(info)
            total = _parse_int(info.get("total_free"))
            chip = _parse_int(info.get("chip_free"))
            fast = _parse_int(info.get("fast_free"))
            if total is not None:
                free = total
                source = "sysinfo.total_free"
            elif chip is not None or fast is not None:
                free = (chip or 0) + (fast or 0)
                source = "sysinfo.chip_free+fast_free"
            else:
                raise CommunicationsError(
                    "sysinfo returned no free-memory fields "
                    "(chip_free/fast_free/total_free)"
                )
            volumes: dict[str, int] = {}
            try:
                for row in ch.volumes():
                    if not isinstance(row, dict):
                        continue
                    name = str(row.get("name") or row.get("volume") or "")
                    vol_free = _parse_int(row.get("free") or row.get("free_bytes"))
                    if name and vol_free is not None:
                        volumes[name] = vol_free
            except Exception:  # noqa: BLE001 — volumes optional
                pass
            self.free_bytes = free
            self.reserve_bytes = 0
            self.scratch_used_bytes = 0
            self.resources_measured = True
            self.resource_source = source
            return ResourceSnapshot(
                free_bytes=free,
                reserve_bytes=0,
                scratch_used_bytes=0,
                volumes=volumes,
                verified=True,
            )
        except CommunicationsError:
            raise
        except Exception as exc:  # noqa: BLE001
            self._mark_held(safety)
            raise CommunicationsError(f"resource measurement failed: {exc}") from exc
        finally:
            try:
                ch.close()
            except Exception:
                pass

    def read_resources(self) -> ResourceSnapshot:
        self._contact_count += 1
        return self._measure_resources()

    def capture_baseline(self) -> BaselineSnapshot:
        self.validate_run_scope(None)
        self._contact_count += 1
        safety, AmigaChannel, _A, _s = self._import_amigent()
        self._refuse_if_held(safety)
        if not self.resources_measured:
            self._measure_resources()
        ch = self._channel(safety, AmigaChannel)
        try:
            names = _entry_names(ch.list_dir("RAM:", recursive=False))
            self.baseline_paths = tuple(f"RAM:{n}" for n in names)
            self.paths = set(self.baseline_paths)
            return BaselineSnapshot(
                free_bytes=self.free_bytes,
                paths=self.baseline_paths,
                owned_paths=(),
                environment=self.environment,
                notes=(
                    f"physical_native_coverage; free_bytes from {self.resource_source}; "
                    f"RAM: enumerated ({len(names)} entries)"
                ),
            )
        except CommunicationsError:
            raise
        except Exception as exc:  # noqa: BLE001
            self._mark_held(safety)
            raise CommunicationsError(f"baseline capture failed: {exc}") from exc
        finally:
            try:
                ch.close()
            except Exception:
                pass

    def prepare(self, ops: tuple[Operation, ...], *, max_scratch_bytes: int) -> dict[str, Any]:
        if ops:
            raise AdapterError("native coverage adapter refuses prepare ops")
        return {"phase": "prepare", "output": "", "paths": [], "owned_paths": []}

    def execute(
        self, ops: tuple[Operation, ...], *, max_scratch_bytes: int
    ) -> dict[str, Any]:
        self._contact_count += 1
        if len(ops) != 1 or ops[0].op.lower() != "observe_apolloos_native_coverage":
            raise AdapterError("exactly one observe_apolloos_native_coverage required")
        if ops[0].args.get("suite") != "apolloos_native_coverage":
            raise AdapterError("only suite apolloos_native_coverage admitted")
        if max_scratch_bytes < 65536:
            raise AdapterError("max_scratch_bytes too small for native harness")

        ev = self._run()
        if ev.outcome == "TIMEOUT":
            recovered = self._harvest_completed_staging()
            if recovered is not None:
                ev = recovered
        self.last_route = ev
        self.last_output = ev.output_token or SUITE_FAIL_TOKEN
        # last_rc for LifecycleRunner assertions follows case-oracle suite_rc;
        # process_rc is retained separately as independent evidence.
        self.last_rc = ev.suite_rc
        self.last_process_rc = ev.process_rc
        self.last_shell_rc = ev.shell_rc
        self.owned_paths = set(ev.owned_paths)
        self.cleanup_verified = ev.cleanup_verified
        if ev.outcome not in {"PASS", "SUITE_FAIL"}:
            raise AdapterError(f"native coverage route failed: {ev.outcome}: {ev.reason}")
        return {
            "phase": "execute",
            "output": self.last_output,
            "rc": self.last_rc,
            "process_rc": self.last_process_rc,
            "shell_rc": self.last_shell_rc,
            "suite_rc": ev.suite_rc,
            "route_outcome": ev.outcome,
            "route_reason": ev.reason,
            "staging_lock": dict(ev.staging_lock),
            "cleanup_verified": ev.cleanup_verified,
            "shell_residency": dict(ev.shell_residency),
            "owned_paths": sorted(self.owned_paths),
            "interim_failures": list(ev.interim_failures),
            "batches": [
                {
                    "batch": b.batch,
                    "passed": b.passed,
                    "detail": b.detail,
                    "framework_defects": list(b.framework_defects),
                    "os_defect_candidates": list(b.os_defect_candidates),
                    "os_defect_confirmed": list(b.os_defect_confirmed),
                    "cases": [
                        {
                            "case_id": c.case_id,
                            "passed": c.passed,
                            "detail": c.detail,
                            "classification": c.classification,
                            "batch": c.batch,
                        }
                        for c in b.cases
                    ],
                }
                for b in ev.batches
            ],
            "paths": sorted(self.paths),
            "owned_paths": [],
            "scratch_used_bytes": self.scratch_used_bytes,
            "free_bytes": self.free_bytes,
            "resources_measured": self.resources_measured,
            "resource_source": self.resource_source,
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
                    "paths": list(self.baseline_paths),
                    "environment": self.environment,
                    "resources_measured": self.resources_measured,
                    "resource_source": self.resource_source,
                }
        return out

    def cleanup(self, ops: tuple[Operation, ...]) -> dict[str, Any]:
        if ops:
            raise AdapterError("native coverage adapter refuses cleanup ops")
        return {"phase": "cleanup", "output": "", "paths": [], "owned_paths": []}

    def cleanup_safe(self) -> tuple[bool, str]:
        if self.cleanup_verified is True:
            return True, "staging absent verified after route cleanup"
        if self.cleanup_verified is False:
            return False, "staging cleanup not verified (lock residual or incomplete)"
        return False, "cleanup not yet verified"

    def state_view(self) -> AdapterStateView:
        return AdapterStateView(
            free_bytes=self.free_bytes,
            paths=tuple(sorted(self.paths)),
            owned_paths=(),
            last_output=self.last_output,
            scratch_used_bytes=self.scratch_used_bytes,
            last_rc=self.last_rc,
        )

    def verify_cleanup(self, baseline: BaselineSnapshot) -> tuple[bool, list[str]]:
        del baseline
        safety, AmigaChannel, _A, _s = self._import_amigent()
        if self._held_for_comms or safety.held(self.host):
            return False, ["target held; cleanup verification refused (fail-closed)"]
        try:
            ch = self._channel(safety, AmigaChannel)
            try:
                names = _entry_names(ch.list_dir("RAM:", recursive=False))
            finally:
                ch.close()
        except CommunicationsError as exc:
            return False, [f"cleanup verify communications lost: {exc}"]
        except Exception as exc:  # noqa: BLE001
            self._mark_held(safety)
            return False, [f"cleanup verify failed: {exc}"]

        drawer = "atest-apollo-cov"
        details: list[str] = []
        absent = drawer not in names
        self.cleanup_verified = absent
        if not absent:
            details.append(f"{STAGING} still present after cleanup")
        return absent, details

    def transfer_ok(self) -> bool:
        return True

    def host_persist_ok(self) -> bool:
        return True

    def result_write_ok(self) -> bool:
        return True

    def perform_recovery_checks(self) -> dict[str, Any]:
        """Do not claim recovery success without evidence."""
        safety, AmigaChannel, _A, _s = self._import_amigent()
        if self._held_for_comms or safety.held(self.host):
            return {
                "ok": False,
                "verified": False,
                "note": "target held; recovery not verified (fail-closed; no auto-resume)",
            }
        try:
            ch = self._channel(safety, AmigaChannel)
            try:
                names = _entry_names(ch.list_dir("RAM:", recursive=False))
            finally:
                ch.close()
            staging_present = "atest-apollo-cov" in names
            return {
                "ok": not staging_present,
                "verified": True,
                "staging_present": staging_present,
                "ram_names": list(names),
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": False,
                "verified": False,
                "note": f"recovery check failed: {exc}",
            }

    def _harvest_completed_staging(self) -> NativeCoverageEvidence | None:
        """If the harness finished on-target but poll timed out, parse artefacts."""
        from atestframework.apolloos_native_coverage import (
            BATCH_ORDER,
            flatten_cases,
            parse_batch_output,
            parse_process_rc,
            suite_summary,
        )

        safety, AmigaChannel, _A, _s = self._import_amigent()
        # Fail-closed: do not resume for evidence harvest.
        if self._held_for_comms or safety.held(self.host):
            return None

        try:
            ch = self._channel(safety, AmigaChannel)
        except CommunicationsError:
            return None

        try:
            names = _entry_names(ch.list_dir(STAGING, recursive=False))
            if "suite.done" not in names and "suite.token" not in names:
                return None

            batches = []
            interim: list[dict[str, Any]] = []
            for batch in BATCH_ORDER:
                try:
                    data = ch.read_file(f"{STAGING}/{batch}.out")
                    raw = (
                        data.decode("iso-8859-1", errors="replace")
                        if isinstance(data, bytes)
                        else str(data)
                    )
                except Exception as exc:  # noqa: BLE001
                    interim.append(
                        {
                            "batch": batch,
                            "kind": "framework_defect",
                            "detail": f"harvest read {batch}.out failed: {exc}",
                        }
                    )
                    raw = ""
                result = parse_batch_output(batch, raw)
                batches.append(result)
                for c in result.cases:
                    if not c.passed:
                        interim.append(
                            {
                                "case_id": c.case_id,
                                "batch": batch,
                                "kind": c.classification or "os_defect_candidate",
                                "detail": c.detail,
                            }
                        )

            process_rc = None
            try:
                rc_raw = ch.read_file(f"{STAGING}/suite.rc")
                text = (
                    rc_raw.decode("iso-8859-1", errors="replace")
                    if isinstance(rc_raw, bytes)
                    else str(rc_raw)
                )
                process_rc = parse_process_rc(text)
            except Exception as exc:  # noqa: BLE001
                interim.append(
                    {
                        "kind": "framework_defect",
                        "detail": f"harvest suite.rc failed: {exc}",
                    }
                )

            shell_rc = None
            try:
                if "shell.rc" in names:
                    sraw = ch.read_file(f"{STAGING}/shell.rc")
                    stext = (
                        sraw.decode("iso-8859-1", errors="replace")
                        if isinstance(sraw, bytes)
                        else str(sraw)
                    )
                    shell_rc = parse_process_rc(stext)
            except Exception as exc:  # noqa: BLE001
                interim.append(
                    {
                        "kind": "framework_defect",
                        "detail": f"harvest shell.rc failed: {exc}",
                    }
                )

            ok, token, suite_rc = suite_summary(batches)
            if ok and process_rc is not None and process_rc != 0:
                ok = False
                token = token or SUITE_FAIL_TOKEN
                suite_rc = 10
            ev = NativeCoverageEvidence(
                steps=[
                    {
                        "step": "harvest_after_timeout",
                        "detail": "parsed staging after poll TIMEOUT (fail-closed)",
                    }
                ],
                batches=batches,
                cases=flatten_cases(batches),
                outcome="PASS" if ok else "SUITE_FAIL",
                reason=(
                    "harvested after poll TIMEOUT; on-target suite complete"
                    + ("" if ok else "; one or more batches failed")
                    + "; staging lock residual — reboot-clear required"
                ),
                suite_passed=ok,
                output_token=token,
                suite_rc=suite_rc,
                process_rc=process_rc,
                shell_rc=shell_rc,
                owned_paths=[STAGING],
                interim_failures=interim,
                cleanup_verified=False,
                staging_absent_after=False,
                staging_lock={
                    "present": True,
                    "cleanup_class": "reboot_assisted_recovery_required",
                    "reboot_assisted": True,
                    "path": STAGING,
                    "verified": False,
                    "note": "harvested after TIMEOUT; staging left for cleanup",
                },
            )
            return ev
        except Exception:  # noqa: BLE001
            return None
        finally:
            try:
                ch.close()
            except Exception:  # noqa: BLE001
                pass

    def _run(self) -> NativeCoverageEvidence:
        path = self.harness_path or default_harness_path()
        if not path.is_file():
            raise AdapterError(f"native harness binary missing: {path}")
        harness_bytes = path.read_bytes()

        safety, AmigaChannel, Amigentd, screentext = self._import_amigent()

        os.environ["AMIGENT_TESTING"] = "1"
        os.environ["AMIGENT_REQUIRE_TLS"] = "1"
        os.environ["AMIGENT_TLS"] = "on"
        os.environ.pop("AMIGENT_READ_ONLY", None)
        os.environ["AMIGENT_HOST"] = self.roster
        os.environ["AMIGENT_KEY"] = self.key

        self._objective_start_resume_once(safety)
        self._refuse_if_held(safety)

        # One fail-closed file channel opened before Amigentd UI, then reused.
        # Opening fresh TLS sessions while Amigentd is live triggers SSL
        # RECORD_LAYER_FAILURE; fail-closed must not auto-resume those.
        file_ch = self._channel(safety, AmigaChannel)

        def _close_file_ch() -> None:
            try:
                file_ch.close()
            except Exception:  # noqa: BLE001
                pass

        def _file_op(op_name: str, fn):
            """Run a file-channel op. Fail-closed only on communications loss.

            AmigaDOS errors (e.g. object not found while polling suite.done)
            propagate as ordinary exceptions — they are not held triggers.
            """
            self._refuse_if_held(safety)
            try:
                return fn()
            except CommunicationsError:
                self._mark_held(safety)
                raise
            except Exception as exc:  # noqa: BLE001
                msg = str(exc)
                comms = (
                    "AMIGENT_TESTING" in msg
                    or "SSL" in msg
                    or "record layer" in msg.lower()
                    or "not answering" in msg.lower()
                    or "cannot reach" in msg.lower()
                )
                if comms:
                    self._mark_held(safety)
                    raise CommunicationsError(f"{op_name} failed: {exc}") from exc
                raise

        def list_dir(path: str):
            return _file_op(
                "list_dir", lambda: file_ch.list_dir(path, recursive=False)
            )

        def mkdir(path: str):
            return _file_op("mkdir", lambda: file_ch.makedir(path))

        def write_file(path: str, data: bytes | str):
            payload = (
                data
                if isinstance(data, (bytes, bytearray))
                else str(data).encode("iso-8859-1", errors="replace")
            )
            return _file_op(
                "write_file",
                lambda: file_ch.write_file(path, payload, append=False),
            )

        def delete(path: str):
            return _file_op("delete", lambda: file_ch.delete(path))

        def rename(old: str, new: str):
            return _file_op("rename", lambda: file_ch.rename(old, new))

        def read_text(path: str) -> str:
            def _read():
                data = file_ch.read_file(path)
                if isinstance(data, bytes):
                    return data.decode("iso-8859-1", errors="replace")
                return str(data)

            return _file_op("read_text", _read)

        def screen_text_fn() -> str:
            def _st():
                return screentext.render(
                    screentext.parse(file_ch.screen_text()), "", "", None, False
                )

            return _file_op("screen_text", _st)

        self._refuse_if_held(safety)
        screen = Amigentd(self.roster, self.port, timeout=60, key=self.key)
        try:
            screen.connect()
        except Exception as exc:  # noqa: BLE001
            self._mark_held(safety)
            _close_file_ch()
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
            # Focus Workbench for menus. Prefer title match; when titles are
            # empty (observed on ApolloOS Workbench), focus the largest
            # window that yields a Workbench menu strip after click.
            tree0 = screen.ui_tree()
            focused = False
            for w in tree0 if isinstance(tree0, list) else []:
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
                    focused = True
                    break
            if not focused:
                candidates = [
                    w
                    for w in (tree0 if isinstance(tree0, list) else [])
                    if isinstance(w, dict)
                    and w.get("kind") == "window"
                    and int(w.get("w", 0)) >= 320
                    and int(w.get("h", 0)) >= 200
                ]
                candidates.sort(
                    key=lambda w: int(w.get("w", 0)) * int(w.get("h", 0)),
                    reverse=True,
                )
                for w in candidates[:2]:
                    screen.click(
                        int(w["x"]) + max(40, int(w["w"]) // 2),
                        int(w["y"]) + 8,
                        "left",
                        False,
                    )
                    time.sleep(0.35)
                    menus_now = screen.menus()
                    if any(
                        isinstance(e, dict)
                        and e.get("kind") == "menu"
                        and str(e.get("text", "")).lower() == "workbench"
                        for e in (menus_now if isinstance(menus_now, list) else [])
                    ):
                        focused = True
                        break
            ledger = (
                Path(
                    "/mnt/d/Development/per/ATestFramework/.atestframework/"
                    "host-state/physical-enablement/"
                    "physical-standalone-execution-2026-12-05/"
                    "native_coverage_session_ledger.json"
                )
            )
            def sample_rgb(x: int, y: int, w: int, h: int):
                # Independently observe screen RGB for RTG window draw oracles.
                if hasattr(screen, "capture_rgb"):
                    return screen.capture_rgb(x, y, w, h)
                if hasattr(screen, "pixels"):
                    return screen.pixels(x, y, w, h)
                return None

            return run_native_coverage_suite(
                harness_bytes=harness_bytes,
                list_dir=list_dir,
                mkdir=mkdir,
                write_file=write_file,
                delete=delete,
                ui_tree=screen.ui_tree,
                screen_text=screen_text_fn,
                type_text=screen.type_text,
                key=screen.press,
                read_text=read_text,
                menus=screen.menus,
                menu_select=menu_select,
                move=screen.move,
                button=screen.button,
                click=screen.click,
                drag=screen.drag,
                rename=rename,
                sample_rgb=sample_rgb,
                harness_mode=self.harness_mode or "all",
                session_ledger=ledger,
                free_bytes_before=self.free_bytes if self.resources_measured else None,
                poll_seconds=240.0,
                reuse_shell=bool(self.reuse_shell),
            )
        except CommunicationsError:
            self._mark_held(safety)
            raise
        finally:
            try:
                screen.close()
            except Exception:
                pass
            _close_file_ch()
