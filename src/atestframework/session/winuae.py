"""Disposable WinUAE session specification and configuration/process verification.

WinUAE is launched directly (``winuae.exe -f <config>`` or
``winuae64.exe -f <config>``) as a managed, session-owned process. The
configuration is verified, never rewritten.

WinUAE-specific ``.uae`` storage extraction and OS command-line inspection live
here and plug into the transport-independent target registry in
:mod:`atestframework.admit.disposable_registry`.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from atestframework.admit.disposable_registry import (
    DisposableTargetRegistry,
    EmulatorConfigVerification,
    PrelaunchAdmissionReceipt,
    TargetAdmissionError,
    canonicalise_host_path,
    register_emulator_verifier,
    verify_prelaunch_target_admission,
)
from atestframework.session import _platform as plat
from atestframework.session.managed import Endpoint, SessionRefused, SessionSpec

WINUAE_EXE_ENV = "ATEST_WINUAE_EXE"
WINUAE_CONFIG_ENV = "ATEST_WINUAE_CONFIG"
DISPOSABLE_ENDPOINT = Endpoint(host="127.0.0.1", port=16801)
WINUAE_IMAGE_NEEDLE = "winuae"

_TRUTHY = frozenset({"true", "yes", "1", "on"})
_FALSY = frozenset({"false", "no", "0", "off", ""})
_FORBIDDEN_AUTOMOUNT_KEYS = frozenset(
    {
        "automount_drives",
        "automount_removable",
        "automount_cddrives",
        "automount_netdrives",
        "automount_removable_extra",
        "win32.filesystem_mounter_autoswitch",
    }
)
_WRITABLE_SINGLE_PATH_KEYS = frozenset(
    {
        "statefile",
        "statefile_name",
        "flash_file",
        "rtc_file",
        "tape0",
        "sd0",
    }
)
_READONLY_ROM_KEYS = frozenset(
    {
        "kickstart_rom_file",
        "kickstart_ext_rom_file",
        "cart_file",
    }
)
# Keys that merge another configuration file into this one at load time.
_CONFIG_INCLUDE_KEYS = frozenset(
    {"config_hardware_path", "config_host_path", "config_all_path"}
)
_FLOPPY_RE = re.compile(r"^floppy([0-3])$")
_CDIMAGE_RE = re.compile(r"^cdimage([0-3])$")
_UAEHF_RE = re.compile(r"^uaehf(\d+)$")


def _strip_quotes(value: str) -> str:
    val = value.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in {'"', "'"}:
        return val[1:-1].strip()
    return val


def _is_internal_uae_token(value: str) -> bool:
    # WinUAE internal ROM / device tokens start with ':' (for example ':ENABLED', ':NOROM').
    return value.startswith(":")


def _split_amiga_prefix_path(spec: str, *, colon_prefixes: int) -> str:
    """Extract ``<host_path>`` after ``colon_prefixes`` Amiga ``dev:``/``vol:`` prefixes.

    Preserves Windows drive letters such as ``D:\\...`` inside ``<host_path>``.
    """
    cur = spec.strip()
    for _ in range(colon_prefixes):
        if ":" not in cur:
            raise ValueError(f"missing expected ':' separator in {spec!r}")
        head, tail = cur.split(":", 1)
        # Guard against accidentally stripping a bare Windows drive letter "D:\..."
        if len(head) == 1 and head.isalpha() and tail.startswith(("\\", "/")):
            return _strip_quotes(cur)
        cur = tail
    return _strip_quotes(cur)


@dataclass(frozen=True)
class UaeStorageInspection:
    writable_paths: tuple[str, ...]
    readonly_paths: tuple[str, ...]
    issues: tuple[str, ...]
    raw_flags: dict[str, str] = field(default_factory=dict)


def inspect_uae_configuration(config: Path) -> UaeStorageInspection:
    """Parse a WinUAE ``.uae`` file and extract all writable and read-only host storage paths."""
    cfg_path = Path(config)
    if not cfg_path.is_file():
        return UaeStorageInspection(
            writable_paths=(),
            readonly_paths=(),
            issues=(f"uae_config_missing:{cfg_path}",),
        )
    try:
        raw_lines = cfg_path.read_text(encoding="utf-8", errors="strict").splitlines()
    except UnicodeDecodeError:
        raw_lines = cfg_path.read_text(encoding="iso-8859-1").splitlines()
    except OSError as exc:
        return UaeStorageInspection(
            writable_paths=(),
            readonly_paths=(),
            issues=(f"uae_config_unreadable:{exc}",),
        )

    issues: list[str] = []
    writable: list[str] = []
    readonly: list[str] = []
    kv_pairs: list[tuple[int, str, str]] = []
    scalar_map: dict[str, str] = {}

    for lineno, raw_line in enumerate(raw_lines, start=1):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith(";") or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            issues.append(f"line_{lineno}:unparseable_directive")
            continue
        k_raw, v_raw = stripped.split("=", 1)
        key = k_raw.strip().lower()
        val = v_raw.strip()
        kv_pairs.append((lineno, key, val))
        scalar_map[key] = val

    if scalar_map.get("bsdsocket_emu", "").strip().lower() != "true":
        issues.append("bsdsocket_emu_not_true")
    if scalar_map.get("use_gui", "").strip().lower() != "no":
        issues.append("use_gui_not_no")
    if scalar_map.get("use_debugger", "").strip().lower() in _TRUTHY:
        issues.append("use_debugger_enabled")

    for lineno, key, val in kv_pairs:
        val_l = val.lower()
        if key in _FORBIDDEN_AUTOMOUNT_KEYS or key.startswith("automount_"):
            if val_l in _TRUTHY:
                issues.append(f"line_{lineno}:forbidden_host_automount:{key}")
            continue

        if key in _CONFIG_INCLUDE_KEYS:
            if _strip_quotes(val):
                issues.append(f"line_{lineno}:config_include_refused:{key}")
            continue

        if key == "filesystem2":
            # Format: <access>,<dev>:<vol>:<path>,<bootpri>
            parts = val.split(",", 1)
            if len(parts) != 2 or "," not in parts[1]:
                issues.append(f"line_{lineno}:malformed_filesystem2")
                continue
            access = parts[0].strip().lower()
            spec_body, _bootpri = parts[1].rsplit(",", 1)
            try:
                host_p = _split_amiga_prefix_path(spec_body, colon_prefixes=2)
            except ValueError:
                issues.append(f"line_{lineno}:malformed_filesystem2_path")
                continue
            if not host_p:
                issues.append(f"line_{lineno}:empty_filesystem2_path")
            elif access == "ro":
                readonly.append(host_p)
            elif access == "rw":
                writable.append(host_p)
            else:
                issues.append(f"line_{lineno}:unknown_filesystem2_access:{access}")

        elif key == "filesystem":
            # Legacy format: <access>,<vol>:<path>
            parts = val.split(",", 1)
            if len(parts) != 2:
                issues.append(f"line_{lineno}:malformed_filesystem")
                continue
            access = parts[0].strip().lower()
            try:
                host_p = _split_amiga_prefix_path(parts[1], colon_prefixes=1)
            except ValueError:
                issues.append(f"line_{lineno}:malformed_filesystem_path")
                continue
            if not host_p:
                issues.append(f"line_{lineno}:empty_filesystem_path")
            elif access == "ro":
                readonly.append(host_p)
            elif access == "rw":
                writable.append(host_p)
            else:
                issues.append(f"line_{lineno}:unknown_filesystem_access:{access}")

        elif _UAEHF_RE.match(key):
            # Format: dir,<access>,<dev>:<vol>:<path>,<bootpri>
            # or:     hdf,<access>,<dev>:<path>,<sectors>,<surfaces>,...
            head_parts = val.split(",", 2)
            if len(head_parts) < 3:
                issues.append(f"line_{lineno}:malformed_{key}")
                continue
            kind = head_parts[0].strip().lower()
            access = head_parts[1].strip().lower()
            rest = head_parts[2]
            try:
                if kind == "dir":
                    if "," not in rest:
                        raise ValueError("missing bootpri")
                    spec_body, _bootpri = rest.rsplit(",", 1)
                    host_p = _split_amiga_prefix_path(spec_body, colon_prefixes=2)
                elif kind == "hdf":
                    dev_and_path = rest.split(",", 1)[0]
                    host_p = _split_amiga_prefix_path(dev_and_path, colon_prefixes=1)
                else:
                    issues.append(f"line_{lineno}:unsupported_{key}_kind:{kind}")
                    continue
            except ValueError:
                issues.append(f"line_{lineno}:malformed_{key}_path")
                continue
            if not host_p:
                issues.append(f"line_{lineno}:empty_{key}_path")
            elif access == "ro":
                readonly.append(host_p)
            elif access == "rw":
                writable.append(host_p)
            else:
                issues.append(f"line_{lineno}:unknown_{key}_access:{access}")

        elif key == "hardfile2":
            # Format: <access>,<dev>:<path>,<sectors>,...
            parts = val.split(",", 2)
            if len(parts) < 2:
                issues.append(f"line_{lineno}:malformed_hardfile2")
                continue
            access = parts[0].strip().lower()
            dev_and_path = parts[1]
            try:
                host_p = _split_amiga_prefix_path(dev_and_path, colon_prefixes=1)
            except ValueError:
                host_p = _strip_quotes(dev_and_path)
            if not host_p:
                issues.append(f"line_{lineno}:empty_hardfile2_path")
            elif access == "ro":
                readonly.append(host_p)
            elif access == "rw":
                writable.append(host_p)
            else:
                issues.append(f"line_{lineno}:unknown_hardfile2_access:{access}")

        elif key == "hardfile":
            # Legacy format: <access>,<secs>,<surfaces>,<reserved>,<bsize>,<path>
            parts = val.split(",", 5)
            if len(parts) != 6:
                issues.append(f"line_{lineno}:malformed_hardfile")
                continue
            access = parts[0].strip().lower()
            host_p = _strip_quotes(parts[5])
            if not host_p:
                issues.append(f"line_{lineno}:empty_hardfile_path")
            elif access == "ro":
                readonly.append(host_p)
            elif access == "rw":
                writable.append(host_p)
            else:
                issues.append(f"line_{lineno}:unknown_hardfile_access:{access}")

        elif key in _WRITABLE_SINGLE_PATH_KEYS or key.startswith("statefile"):
            if key == "win32.statefile_path" or key.endswith("_path"):
                # Search directory hint only; actual statefile attachment uses statefile=...
                continue
            cleaned = _strip_quotes(val)
            if cleaned and not _is_internal_uae_token(cleaned):
                writable.append(cleaned)

        elif key in _READONLY_ROM_KEYS:
            cleaned = _strip_quotes(val)
            if cleaned and not _is_internal_uae_token(cleaned):
                readonly.append(cleaned)

        elif (m_flop := _FLOPPY_RE.match(key)) is not None:
            cleaned = _strip_quotes(val)
            if cleaned and not _is_internal_uae_token(cleaned):
                idx = m_flop.group(1)
                wp = scalar_map.get(f"floppy{idx}wp", "").strip().lower() in _TRUTHY
                if wp:
                    readonly.append(cleaned)
                else:
                    writable.append(cleaned)

        elif _CDIMAGE_RE.match(key):
            cleaned = _strip_quotes(val)
            if cleaned and not _is_internal_uae_token(cleaned):
                readonly.append(cleaned)

    # Deduplicate preserving order while checking explicit absolute path requirement.
    dedup_w: list[str] = []
    seen_w: set[str] = set()
    for p in writable:
        if not Path(p).is_absolute() or (os.name == "nt" and not Path(p).drive):
            issues.append(f"relative_writable_path_refused:{p}")
            continue
        k = os.path.normcase(os.path.normpath(p))
        if k not in seen_w:
            seen_w.add(k)
            dedup_w.append(p)

    dedup_ro: list[str] = []
    seen_ro: set[str] = set()
    for p in readonly:
        if not Path(p).is_absolute() or (os.name == "nt" and not Path(p).drive):
            issues.append(f"relative_readonly_path_refused:{p}")
            continue
        k = os.path.normcase(os.path.normpath(p))
        if k not in seen_ro:
            seen_ro.add(k)
            dedup_ro.append(p)

    return UaeStorageInspection(
        writable_paths=tuple(dedup_w),
        readonly_paths=tuple(dedup_ro),
        issues=tuple(issues),
        raw_flags={
            k: scalar_map[k]
            for k in (
                "config_version",
                "bsdsocket_emu",
                "use_gui",
                "cpu_model",
                "chipset",
                "chipmem_size",
                "a3000mem_size",
            )
            if k in scalar_map
        },
    )


def verify_disposable_uae_config(config: Path) -> list[str]:
    """Return issues that make ``config`` unsuitable for an unattended disposable session."""
    insp = inspect_uae_configuration(config)
    return list(insp.issues)


def _read_process_command_line(pid: int) -> tuple[str, list[str]] | None:
    """Return ``(executable_path, argv_or_tokens)`` for live ``pid`` or ``None``."""
    if pid <= 0:
        return None
    if plat.IS_LINUX:
        cmdline_file = Path(f"/proc/{pid}/cmdline")
        exe_link = Path(f"/proc/{pid}/exe")
        try:
            raw = cmdline_file.read_bytes()
        except OSError:
            return None
        if not raw:
            return None
        tokens = [t.decode("utf-8", errors="replace") for t in raw.rstrip(b"\x00").split(b"\x00")]
        try:
            exe_path = os.path.realpath(exe_link)
        except OSError:
            exe_path = tokens[0] if tokens else ""
        return exe_path, tokens

    if plat.IS_WINDOWS:
        cmd = (
            f"$p = Get-CimInstance Win32_Process -Filter 'ProcessId = {int(pid)}' "
            "-ErrorAction SilentlyContinue; "
            "if ($p) { [pscustomobject]@{ exe = $p.ExecutablePath; cmd = $p.CommandLine } "
            "| ConvertTo-Json -Compress }"
        )
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", cmd],
            text=True,
            capture_output=True,
            timeout=15,
        )
        out = (proc.stdout or "").strip()
        if not out:
            return None
        try:
            data = json.loads(out)
        except json.JSONDecodeError:
            return None
        exe_path = str(data.get("exe") or "").strip()
        cmdline = str(data.get("cmd") or "").strip()
        if not cmdline:
            return None
        return exe_path, [cmdline]

    return None


def verify_winuae_live_process(
    *,
    pid: int,
    expected_exe: Path,
    expected_config: Path,
) -> tuple[bool, str]:
    """Verify that live OS ``pid`` runs ``expected_exe`` with ``-f <expected_config>``."""
    ident = plat.process_identity(pid)
    if ident is None:
        return False, f"pid {pid} is not running"
    if WINUAE_IMAGE_NEEDLE not in ident.image.lower():
        return False, f"pid {pid} image {ident.image!r} is not WinUAE"

    info = _read_process_command_line(pid)
    if info is None:
        return False, f"cannot read OS command line for pid {pid}"
    exe_str, tokens = info

    exp_exe_id = canonicalise_host_path(expected_exe, must_exist=True)
    exp_cfg_id = canonicalise_host_path(expected_config, must_exist=True)

    if exe_str and os.path.lexists(exe_str):
        live_exe_id = canonicalise_host_path(exe_str, must_exist=True)
        if live_exe_id.norm_key != exp_exe_id.norm_key:
            return (
                False,
                f"pid {pid} executable {live_exe_id.canonical_path!r} != "
                f"registered {exp_exe_id.canonical_path!r}",
            )

    joined_norm = " ".join(tokens).lower().replace("/", os.sep)
    cfg_raw_norm = str(expected_config).lower().replace("/", os.sep)
    cfg_can_norm = exp_cfg_id.canonical_path.lower().replace("/", os.sep)
    if cfg_can_norm not in joined_norm and cfg_raw_norm not in joined_norm:
        return (
            False,
            f"pid {pid} command line does not reference registered UAE config "
            f"{exp_cfg_id.canonical_path!r}",
        )
    return True, f"verified pid={pid} config={exp_cfg_id.canonical_path}"


class WinUAEVerifier:
    """EmulatorVerifier implementation for 32-bit and 64-bit WinUAE."""

    def verify_executable(self, exe_path: Path) -> None:
        exe = Path(exe_path)
        if not exe.is_file():
            raise TargetAdmissionError(f"WinUAE executable not found: {exe}")
        if WINUAE_IMAGE_NEEDLE not in exe.name.lower():
            raise TargetAdmissionError(
                f"executable {exe.name!r} is not a recognised WinUAE binary"
            )

    def verify_configuration(self, config_path: Path) -> EmulatorConfigVerification:
        insp = inspect_uae_configuration(config_path)
        if insp.issues:
            raise TargetAdmissionError(
                f"unverifiable or unsafe WinUAE configuration {config_path}: "
                f"{list(insp.issues)}"
            )
        if not insp.writable_paths:
            raise TargetAdmissionError(
                f"WinUAE configuration {config_path} declares no writable system volume"
            )
        return EmulatorConfigVerification(
            writable_paths=insp.writable_paths,
            readonly_paths=insp.readonly_paths,
            details=dict(insp.raw_flags),
        )

    def extract_storage_boundary(self, config_path: Path) -> tuple[str, ...]:
        """Writable storage of a protected (never launched) configuration.

        Launch-policy issues are irrelevant here; anything that makes the
        storage boundary itself unknowable refuses.
        """
        insp = inspect_uae_configuration(config_path)
        policy_only = ("bsdsocket_emu_not_true", "use_gui_not_no", "use_debugger_enabled")
        boundary_issues = [i for i in insp.issues if i not in policy_only]
        if boundary_issues:
            raise TargetAdmissionError(
                f"storage boundary of WinUAE configuration {config_path} is "
                f"unverifiable: {boundary_issues}"
            )
        if not insp.writable_paths:
            raise TargetAdmissionError(
                f"WinUAE configuration {config_path} mounts no writable storage"
            )
        return insp.writable_paths

    def verify_live_process(
        self,
        *,
        pid: int,
        expected_exe: Path,
        expected_config: Path,
    ) -> tuple[bool, str]:
        return verify_winuae_live_process(
            pid=pid,
            expected_exe=expected_exe,
            expected_config=expected_config,
        )


register_emulator_verifier("winuae", WinUAEVerifier())


def resolve_winuae_paths(
    exe: str | Path | None = None,
    config: str | Path | None = None,
) -> tuple[Path, Path]:
    exe_raw = exe or os.environ.get(WINUAE_EXE_ENV)
    config_raw = config or os.environ.get(WINUAE_CONFIG_ENV)
    if not exe_raw:
        raise SessionRefused(
            f"WinUAE executable not configured (--winuae-exe or {WINUAE_EXE_ENV})"
        )
    if not config_raw:
        raise SessionRefused(
            f"WinUAE configuration not configured (--winuae-config or {WINUAE_CONFIG_ENV})"
        )
    return Path(exe_raw), Path(config_raw)


def disposable_winuae_spec(
    *,
    exe: Path,
    config: Path,
    record_dir: Path,
    endpoint: Endpoint = DISPOSABLE_ENDPOINT,
    name: str = "disposable-winuae",
    ready_timeout: float = 180.0,
    max_duration: float | None = None,
    metadata: dict[str, Any] | None = None,
) -> SessionSpec:
    exe = Path(exe)
    if not exe.is_file():
        raise SessionRefused(f"WinUAE executable not found: {exe}")
    if WINUAE_IMAGE_NEEDLE not in exe.name.lower():
        raise SessionRefused(f"executable does not look like WinUAE: {exe.name}")
    issues = verify_disposable_uae_config(config)
    if issues:
        raise SessionRefused(f"disposable WinUAE configuration refused: {issues}")
    return SessionSpec(
        name=name,
        argv=[str(exe), "-f", str(Path(config))],
        record_dir=Path(record_dir),
        endpoint=endpoint,
        cwd=exe.parent,
        ready_timeout=ready_timeout,
        max_duration=max_duration,
        graceful_stop="window_close",
        graceful_timeout=20.0,
        kill_timeout=10.0,
        release_timeout=20.0,
        identity_image_needle=WINUAE_IMAGE_NEEDLE,
        metadata=dict(metadata or {}),
    )


def registered_disposable_winuae_spec(
    registry: DisposableTargetRegistry,
    *,
    machine_id: str,
    objective_id: str,
    record_dir: Path,
    requested_state_dir: str | Path | None = None,
    ready_timeout: float = 180.0,
    max_duration: float | None = None,
) -> tuple[SessionSpec, PrelaunchAdmissionReceipt]:
    """Verify registered target admission and build a ``ManagedSession`` spec."""
    try:
        receipt = verify_prelaunch_target_admission(
            registry,
            machine_id=machine_id,
            objective_id=objective_id,
            requested_state_dir=requested_state_dir,
        )
    except TargetAdmissionError as exc:
        raise SessionRefused(str(exc)) from exc

    reg = receipt.registration
    if reg.emulator_kind != "winuae":
        raise SessionRefused(
            f"registered_disposable_winuae_spec requires emulator_kind='winuae', "
            f"got {reg.emulator_kind!r}"
        )
    spec = disposable_winuae_spec(
        exe=Path(reg.emulator_exe),
        config=Path(reg.config_path),
        record_dir=Path(record_dir),
        endpoint=reg.endpoint,
        name=f"disposable-{reg.machine_id}",
        ready_timeout=ready_timeout,
        max_duration=max_duration,
        metadata={
            "machine_id": reg.machine_id,
            "emulator_kind": reg.emulator_kind,
            "emulator_exe": reg.emulator_exe,
            "emulator_sha256": reg.emulator_sha256,
            "config_path": reg.config_path,
            "config_sha256": reg.config_sha256,
            "objective_id": receipt.objective_grant.objective_id,
            "registry_dir": str(registry.root),
            "authoritative_disposition_dir": str(receipt.authoritative_disposition_dir),
        },
    )
    return spec, receipt
