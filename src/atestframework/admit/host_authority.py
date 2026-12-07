"""Single authoritative host registry for disposable target admission (ADR-0014).

One per-user host anchor pins the only registry root that may admit disposable
targets, together with explicitly declared protected (held) targets whose
storage boundaries are verified against their emulator configurations.

Consumer-supplied registry locations (target configuration ``registry_dir``,
``--registry-dir`` arguments and :data:`TARGET_REGISTRY_ENV`) never establish
admission authority: they are accepted only when they canonically equal the
anchored root. Without an anchor, admission is refused.

The anchor location comes from the operating system's per-user state folder
(the Windows known-folder API, or the account's home directory on Linux) rather
than from environment variables a consumer process could redirect.

Every interpreter must see the same anchor. On Windows, interpreters running
inside an app package (for example the Microsoft Store Python, however it is
launched, and virtual environments created from it) are subject to MSIX file
system virtualisation: new folders they create under the per-user folder are
redirected to a package-private copy, which packaged readers then prefer over
the real file. Admission and establishment therefore share one location
boundary: any package-private copy of the authority folder is a conflicting
anchor and refuses; every anchor read (and the establishment write) must
resolve, through its open handle, to the real per-user location; packaged
interpreters may read the anchor but never establish it. WSL interpreters
resolve a different per-user location on the same host and are refused.
"""

from __future__ import annotations

import json
import os
import platform
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from atestframework.adapt.paths import validate_target_id
from atestframework.admit.disposable_registry import (
    LEGACY_DISPOSABLE_MACHINE_ID,
    LEGACY_DISPOSABLE_PORT,
    TARGET_REGISTRY_ENV,
    CanonicalStorageIdentity,
    ProtectedTargetSentinel,
    TargetAdmissionError,
    _is_reparse_or_symlink,
    _is_same_or_ancestor,
    canonicalise_host_path,
    get_emulator_verifier,
    storage_identities_overlap,
)

AUTHORITY_SCHEMA = "atestframework.host_admission_authority.v1"
AUTHORITY_DIRNAME = "ATestFramework"
AUTHORITY_FILENAME = "host-admission-authority.json"

_APPMODEL_ERROR_NO_PACKAGE = 15700
_ERROR_INSUFFICIENT_BUFFER = 122


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _windows_local_appdata() -> Path:
    import ctypes
    from ctypes import wintypes

    class _GUID(ctypes.Structure):
        _fields_ = [
            ("Data1", wintypes.DWORD),
            ("Data2", wintypes.WORD),
            ("Data3", wintypes.WORD),
            ("Data4", ctypes.c_ubyte * 8),
        ]

    # FOLDERID_LocalAppData {F1B32785-6FBA-4FCF-9D55-7B8E7F157091}
    folder = _GUID(
        0xF1B32785,
        0x6FBA,
        0x4FCF,
        (ctypes.c_ubyte * 8)(0x9D, 0x55, 0x7B, 0x8E, 0x7F, 0x15, 0x70, 0x91),
    )
    shell32 = ctypes.windll.shell32  # type: ignore[attr-defined]
    ole32 = ctypes.windll.ole32  # type: ignore[attr-defined]
    shell32.SHGetKnownFolderPath.argtypes = [
        ctypes.POINTER(_GUID),
        wintypes.DWORD,
        wintypes.HANDLE,
        ctypes.POINTER(ctypes.c_wchar_p),
    ]
    out = ctypes.c_wchar_p()
    hr = shell32.SHGetKnownFolderPath(ctypes.byref(folder), 0, None, ctypes.byref(out))
    if hr != 0 or not out.value:
        raise TargetAdmissionError(
            f"cannot resolve the per-user LocalAppData folder (HRESULT {hr:#x}); "
            "host admission authority unavailable"
        )
    try:
        return Path(out.value)
    finally:
        ole32.CoTaskMemFree(out)


def authority_file_path() -> Path:
    """Per-user host anchor location (not configurable by consumer processes)."""
    if os.name == "nt":
        return _windows_local_appdata() / AUTHORITY_DIRNAME / AUTHORITY_FILENAME
    import pwd

    home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    return home / ".local" / "state" / "atestframework" / AUTHORITY_FILENAME


def _interpreter_package_family() -> str | None:
    """Windows app package family of this process, or ``None`` when unpackaged."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    query = kernel32.GetCurrentPackageFamilyName
    query.argtypes = [ctypes.POINTER(wintypes.UINT), wintypes.LPWSTR]
    query.restype = wintypes.LONG
    length = wintypes.UINT(0)
    rc = query(ctypes.byref(length), None)
    if rc == _APPMODEL_ERROR_NO_PACKAGE:
        return None
    if rc == _ERROR_INSUFFICIENT_BUFFER:
        buffer = ctypes.create_unicode_buffer(length.value)
        rc = query(ctypes.byref(length), buffer)
        if rc == 0 and buffer.value:
            return buffer.value
    raise TargetAdmissionError(
        f"cannot determine whether this interpreter runs inside an app package "
        f"(error {rc}); host admission authority unavailable"
    )


def _package_private_root() -> Path | None:
    """Folder holding MSIX package-private copies of the per-user folder."""
    if os.name != "nt":
        return None
    return _windows_local_appdata() / "Packages"


def _running_under_wsl() -> bool:
    if os.name == "nt":
        return False
    return "microsoft" in platform.uname().release.lower() or os.path.exists(
        "/proc/sys/fs/binfmt_misc/WSLInterop"
    )


def _package_private_authority_copies() -> tuple[str, ...]:
    """Package-private copies of the authority folder, in any app package."""
    root = _package_private_root()
    if root is None:
        return ()
    try:
        packages = list(os.scandir(root))
    except FileNotFoundError:
        return ()
    except OSError as exc:
        raise TargetAdmissionError(
            f"cannot inspect package-private folders under {root}: {exc}; "
            "host admission authority unavailable"
        ) from exc
    found: list[str] = []
    for package in packages:
        candidate = os.path.join(package.path, "LocalCache", "Local", AUTHORITY_DIRNAME)
        try:
            os.lstat(candidate)
        except (FileNotFoundError, NotADirectoryError):
            continue
        except OSError as exc:
            raise TargetAdmissionError(
                f"cannot inspect package-private location {candidate}: {exc}; "
                "host admission authority unavailable"
            ) from exc
        found.append(candidate)
    return tuple(sorted(found))


def _strip_extended_prefix(path: str) -> str:
    if path.startswith("\\\\?\\UNC\\"):
        return "\\\\" + path[8:]
    if path.startswith("\\\\?\\"):
        return path[4:]
    return path


def _opened_final_path(handle: Any) -> str | None:
    """Path the operating system actually opened for ``handle``."""
    fd = handle.fileno()
    if os.name == "nt":
        import ctypes
        import msvcrt
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        query = kernel32.GetFinalPathNameByHandleW
        query.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
        query.restype = wintypes.DWORD
        os_handle = msvcrt.get_osfhandle(fd)
        size = 512
        while True:
            buffer = ctypes.create_unicode_buffer(size)
            length = query(os_handle, buffer, size, 0)
            if length == 0:
                raise TargetAdmissionError(
                    f"cannot resolve the opened host admission authority path "
                    f"(error {ctypes.get_last_error()})"
                )
            if length < size:
                return _strip_extended_prefix(buffer.value)
            size = length + 1
    link = f"/proc/self/fd/{fd}"
    if os.path.islink(link):
        return os.readlink(link)
    return None


def _expected_folder_path(folder: Path) -> str:
    return os.path.join(os.path.realpath(folder.parent), folder.name)


def _expected_anchor_path(anchor: Path) -> str:
    return os.path.join(_expected_folder_path(anchor.parent), anchor.name)


def _require_real_authority_folder(anchor: Path) -> None:
    """Refuse an existing authority folder that is not a real directory in place."""
    folder = anchor.parent
    if not os.path.lexists(folder):
        return
    expected = _expected_folder_path(folder)
    actual = os.path.realpath(folder)
    if _is_reparse_or_symlink(folder) or not folder.is_dir() or not _same_path(actual, expected):
        raise TargetAdmissionError(
            f"host admission authority folder {folder} is not a real directory at "
            f"{expected} (it resolves to {actual}); redirected anchors (links or "
            "junctions) are refused"
        )


def _same_path(a: str, b: str) -> bool:
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


@dataclass(frozen=True)
class AuthorityLocation:
    """The verified per-user anchor location as seen by this interpreter."""

    anchor_path: Path
    interpreter_package: str | None

    def report(self) -> dict[str, Any]:
        return {
            "anchor": str(self.anchor_path),
            "interpreter": sys.executable,
            "interpreter_package_family": self.interpreter_package,
            "package_private_authority_copies": [],
        }


def verify_authority_location(*, establishing: bool) -> AuthorityLocation:
    """The location boundary shared by admission, verification and establishment.

    Refuses WSL, any package-private copy of the authority folder and, when
    ``establishing``, a packaged interpreter whose writes may be virtualised.
    """
    if _running_under_wsl():
        raise TargetAdmissionError(
            "WSL resolves a different per-user anchor location from the Windows "
            "host it shares; host admission authority is held by the Windows "
            "per-user anchor and is not supported from WSL; refused"
        )
    anchor = authority_file_path()
    package = _interpreter_package_family()
    copies = _package_private_authority_copies()
    if copies:
        raise TargetAdmissionError(
            f"package-private host admission authority location(s) {list(copies)} "
            f"conflict with the per-user anchor {anchor}: packaged interpreters "
            "would read them instead of the anchor; refused until they are removed"
        )
    _require_real_authority_folder(anchor)
    if establishing and package is not None:
        raise TargetAdmissionError(
            f"this interpreter runs inside the Windows app package {package!r}, whose "
            f"writes under the per-user folder may be redirected to a package-private "
            f"copy; host admission authority cannot be established from it. Use a "
            f"conventional (unpackaged) Python interpreter"
        )
    return AuthorityLocation(anchor_path=anchor, interpreter_package=package)


def _read_verified_anchor(anchor: Path) -> str:
    """Read the anchor, refusing a read the system redirected elsewhere."""
    expected = _expected_anchor_path(anchor)
    try:
        with open(anchor, "rb") as handle:
            actual = _opened_final_path(handle)
            raw = handle.read()
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise TargetAdmissionError(f"corrupt host admission authority {anchor}: {exc}") from exc
    if actual is None:
        actual = os.path.realpath(anchor)
    if not _same_path(actual, expected):
        raise TargetAdmissionError(
            f"host admission authority {anchor} resolves to {actual}, not the per-user "
            f"anchor location {expected}; redirected anchors (file system "
            "virtualisation, links or junctions) are refused"
        )
    return text


@dataclass(frozen=True)
class ProtectedTargetDeclaration:
    """Explicit declaration of a held target whose storage must never be shared."""

    machine_id: str
    endpoint_port: int
    authoritative_disposition_dir: str
    config_paths: tuple[str, ...]
    writable_paths: tuple[str, ...]
    emulator_kind: str = "winuae"

    def to_dict(self) -> dict[str, Any]:
        return {
            "machine_id": self.machine_id,
            "endpoint_port": int(self.endpoint_port),
            "authoritative_disposition_dir": self.authoritative_disposition_dir,
            "config_paths": list(self.config_paths),
            "writable_paths": list(self.writable_paths),
            "emulator_kind": self.emulator_kind,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProtectedTargetDeclaration":
        try:
            return cls(
                machine_id=str(data["machine_id"]).strip(),
                endpoint_port=int(data["endpoint_port"]),
                authoritative_disposition_dir=str(
                    data["authoritative_disposition_dir"]
                ).strip(),
                config_paths=tuple(str(p) for p in data["config_paths"]),
                writable_paths=tuple(str(p) for p in data["writable_paths"]),
                emulator_kind=str(data.get("emulator_kind") or "winuae").strip().lower(),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise TargetAdmissionError(
                f"corrupt protected target declaration in host authority: {exc}"
            ) from exc


@dataclass(frozen=True)
class HostAdmissionAuthority:
    anchor_path: str
    registry_root: str
    established_at: str
    protected_targets: tuple[ProtectedTargetDeclaration, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": AUTHORITY_SCHEMA,
            "registry_root": self.registry_root,
            "established_at": self.established_at,
            "protected_targets": [p.to_dict() for p in self.protected_targets],
        }

    def registry_identity(self) -> CanonicalStorageIdentity:
        return canonicalise_host_path(
            self.registry_root, must_exist=True, refuse_alias=True
        )

    def verified_sentinels(self) -> tuple[ProtectedTargetSentinel, ...]:
        return tuple(verify_protected_boundaries(p) for p in self.protected_targets)


def _canonical_writable_set(paths: Sequence[str], *, label: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in paths:
        ident = canonicalise_host_path(raw, must_exist=True, refuse_alias=True)
        out[ident.norm_key] = ident.canonical_path
    if not out:
        raise TargetAdmissionError(f"{label} declares no writable storage")
    return out


def verify_protected_boundaries(
    decl: ProtectedTargetDeclaration,
) -> ProtectedTargetSentinel:
    """Verify a protected target's storage boundary; refuse when unverifiable.

    The authoritative disposition record must exist, every configuration must
    exist, be canonical and parse, and the declared writable storage must equal
    exactly what those configurations mount.
    """
    label = f"protected target {decl.machine_id!r}"
    try:
        validate_target_id(decl.machine_id)
        if not (1024 <= int(decl.endpoint_port) <= 65535):
            raise TargetAdmissionError(f"{label} endpoint port out of range")
        disp = canonicalise_host_path(
            decl.authoritative_disposition_dir, must_exist=True, refuse_alias=True
        )
        record = Path(disp.canonical_path) / "targets" / f"{decl.machine_id}.json"
        if not record.is_file():
            raise TargetAdmissionError(
                f"{label} has no authoritative disposition record at {record}"
            )
        if not decl.config_paths:
            raise TargetAdmissionError(f"{label} declares no emulator configuration")
        verifier = get_emulator_verifier(decl.emulator_kind)
        extracted: dict[str, str] = {}
        config_ids: list[str] = []
        for cfg in decl.config_paths:
            cfg_id = canonicalise_host_path(
                cfg, must_exist=True, refuse_alias=True, refuse_hard_links=True
            )
            if cfg_id.is_dir:
                raise TargetAdmissionError(f"{label} configuration {cfg} is a directory")
            boundary = getattr(verifier, "extract_storage_boundary", None)
            if not callable(boundary):
                raise TargetAdmissionError(
                    f"emulator verifier {decl.emulator_kind!r} cannot extract "
                    f"storage boundaries for {label}"
                )
            writable = boundary(Path(cfg_id.canonical_path))
            extracted.update(
                _canonical_writable_set(writable, label=f"{label} configuration {cfg}")
            )
            config_ids.append(cfg_id.canonical_path)
        declared = _canonical_writable_set(decl.writable_paths, label=label)
        if set(declared) != set(extracted):
            raise TargetAdmissionError(
                f"{label} declared writable storage {sorted(declared.values())} does "
                f"not match configuration-mounted storage {sorted(extracted.values())}"
            )
    except TargetAdmissionError as exc:
        raise TargetAdmissionError(
            f"unverifiable protected storage boundary; admission refused: {exc}"
        ) from exc
    return ProtectedTargetSentinel(
        machine_id=decl.machine_id,
        endpoint_port=int(decl.endpoint_port),
        authoritative_disposition_dir=disp.canonical_path,
        writable_paths=tuple(sorted(declared.values())),
        config_paths=tuple(config_ids),
    )


def load_host_authority() -> HostAdmissionAuthority:
    """Load the host anchor; refuse when absent, corrupt, redirected or aliased."""
    anchor = verify_authority_location(establishing=False).anchor_path
    if not anchor.is_file():
        raise TargetAdmissionError(
            f"no authoritative host registry is established on this host "
            f"(anchor {anchor} absent); disposable admission refused"
        )
    try:
        data = json.loads(_read_verified_anchor(anchor))
    except json.JSONDecodeError as exc:
        raise TargetAdmissionError(
            f"corrupt host admission authority {anchor}: {exc}"
        ) from exc
    if not isinstance(data, dict) or data.get("schema") != AUTHORITY_SCHEMA:
        raise TargetAdmissionError(
            f"host admission authority {anchor} has unexpected schema"
        )
    root = str(data.get("registry_root") or "").strip()
    if not root:
        raise TargetAdmissionError(f"host admission authority {anchor} has no registry_root")
    authority = HostAdmissionAuthority(
        anchor_path=str(anchor),
        registry_root=root,
        established_at=str(data.get("established_at") or ""),
        protected_targets=tuple(
            ProtectedTargetDeclaration.from_dict(p)
            for p in (data.get("protected_targets") or ())
        ),
    )
    authority.registry_identity()
    return authority


PREPARED_SCHEMA = "atestframework.prepared_host_admission_authority.v1"
_CONFIG_PATTERNS = {"winuae": "*.uae"}


@dataclass(frozen=True)
class PreparedHostAuthority:
    """A fully verified anchor configuration that has not been written."""

    registry_root: str
    protected_targets: tuple[ProtectedTargetDeclaration, ...]
    sentinels: tuple[ProtectedTargetSentinel, ...]
    scan_roots: tuple[str, ...]
    scanned_configurations: tuple[str, ...]
    registered_targets: tuple[str, ...]
    held_records: tuple[str, ...] = ()

    def anchor_payload(self) -> dict[str, Any]:
        return {
            "schema": AUTHORITY_SCHEMA,
            "registry_root": self.registry_root,
            "protected_targets": [p.to_dict() for p in self.protected_targets],
        }

    def report(self) -> dict[str, Any]:
        return {
            "registry_root": self.registry_root,
            "protected_targets": [
                {
                    "machine_id": s.machine_id,
                    "endpoint_port": s.endpoint_port,
                    "authoritative_disposition_dir": s.authoritative_disposition_dir,
                    "verified_config_paths": list(s.config_paths),
                    "verified_writable_paths": list(s.writable_paths),
                }
                for s in self.sentinels
            ],
            "completeness_scan_roots": list(self.scan_roots),
            "scanned_configurations": len(self.scanned_configurations),
            "registered_targets_checked": list(self.registered_targets),
            "held_disposition_records_accounted": list(self.held_records),
        }


def load_prepared_configuration(
    path: Path | str,
) -> tuple[str, tuple[ProtectedTargetDeclaration, ...], tuple[str, ...]]:
    """Read a prepared anchor configuration (registry root, declarations, scan roots)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TargetAdmissionError(f"unreadable prepared host authority {path}: {exc}") from exc
    if not isinstance(data, dict) or data.get("schema") != PREPARED_SCHEMA:
        raise TargetAdmissionError(f"prepared host authority {path} has unexpected schema")
    root = str(data.get("registry_root") or "").strip()
    if not root:
        raise TargetAdmissionError(f"prepared host authority {path} has no registry_root")
    decls = tuple(
        ProtectedTargetDeclaration.from_dict(p) for p in data.get("protected_targets") or ()
    )
    scan_roots = tuple(str(p) for p in data.get("completeness_scan_roots") or ())
    return root, decls, scan_roots


def _identity_set(paths: Sequence[str]) -> list[CanonicalStorageIdentity]:
    return [canonicalise_host_path(p, must_exist=False) for p in paths]


def _first_overlap(
    candidates: Sequence[CanonicalStorageIdentity],
    protected: Sequence[CanonicalStorageIdentity],
) -> str | None:
    for cand in candidates:
        for prot in protected:
            overlaps, reason = storage_identities_overlap(cand, prot)
            if overlaps:
                return reason
    return None


def _canonical_scan_roots(scan_roots: Sequence[str]) -> list[CanonicalStorageIdentity]:
    if not scan_roots:
        raise TargetAdmissionError(
            "completeness scan roots are required: without them undeclared held "
            "targets cannot be excluded"
        )
    roots = []
    for raw_root in scan_roots:
        root = canonicalise_host_path(str(raw_root), must_exist=True)
        if not root.is_dir:
            raise TargetAdmissionError(f"completeness scan root {raw_root} is not a directory")
        roots.append(root)
    return roots


def _within_scan_roots(path: str, roots: Sequence[CanonicalStorageIdentity]) -> bool:
    key = canonicalise_host_path(path, must_exist=False).norm_key
    return any(_is_same_or_ancestor(root.norm_key, key) for root in roots)


def _require_coverage(
    label: str, paths: Sequence[str], roots: Sequence[CanonicalStorageIdentity]
) -> None:
    for path in paths:
        if not _within_scan_roots(path, roots):
            raise TargetAdmissionError(
                f"completeness scan roots do not cover {label} {path}"
            )


def _walk_files(
    root: CanonicalStorageIdentity, roots: Sequence[CanonicalStorageIdentity]
) -> list[str]:
    """Every regular file under ``root``; any unreadable location refuses.

    Links are not followed: one resolving inside a scan root is covered by that
    root's own walk, and one resolving elsewhere would hide storage, so refuses.
    """
    files: list[str] = []
    pending = [root.canonical_path]
    while pending:
        current = pending.pop()
        try:
            with os.scandir(current) as entries:
                listed = sorted(entries, key=lambda e: e.name)
        except OSError as exc:
            raise TargetAdmissionError(
                f"completeness scan cannot read directory {current}: {exc}"
            ) from exc
        for entry in listed:
            if _is_reparse_or_symlink(entry.path):
                target = canonicalise_host_path(entry.path, must_exist=True)
                if not any(_is_same_or_ancestor(r.norm_key, target.norm_key) for r in roots):
                    raise TargetAdmissionError(
                        f"completeness scan found link {entry.path} resolving outside "
                        f"the scan roots to {target.canonical_path}"
                    )
                continue
            try:
                is_dir = entry.is_dir(follow_symlinks=False)
            except OSError as exc:
                raise TargetAdmissionError(
                    f"completeness scan cannot inspect {entry.path}: {exc}"
                ) from exc
            if is_dir:
                pending.append(entry.path)
            else:
                files.append(entry.path)
    return sorted(files)


@dataclass(frozen=True)
class _HeldRecord:
    path: str
    target_id: str
    store_key: str
    data: Mapping[str, Any]


def _held_record(path: str) -> _HeldRecord | None:
    """The held disposition record at ``path``, or None if ``path`` is not one."""
    targets = Path(path).parent
    if (
        targets.name != "targets"
        or not path.lower().endswith(".json")
        or not (targets.parent / "in_progress").is_dir()
    ):
        return None
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise TargetAdmissionError(
            f"completeness scan cannot read disposition record {path}: {exc}"
        ) from exc
    if not isinstance(data, dict) or "target_id" not in data or "disposition" not in data:
        raise TargetAdmissionError(f"completeness scan found malformed disposition record {path}")
    target_id = str(data["target_id"])
    if Path(path).stem != target_id:
        raise TargetAdmissionError(
            f"disposition record {path} names a different target {target_id!r}"
        )
    if data["disposition"] == "CLEAN":
        return None
    store_key = canonicalise_host_path(str(targets.parent), must_exist=True).norm_key
    return _HeldRecord(path=path, target_id=target_id, store_key=store_key, data=data)


def _record_updated_at(record: _HeldRecord) -> datetime:
    try:
        stamp = datetime.fromisoformat(str(record.data["updated_at"]))
    except (KeyError, ValueError) as exc:
        raise TargetAdmissionError(
            f"disposition record {record.path} has no valid updated_at"
        ) from exc
    if stamp.tzinfo is None:
        raise TargetAdmissionError(f"disposition record {record.path} has a naive updated_at")
    return stamp


def _account_for_held_records(
    found: Sequence[_HeldRecord],
    sentinels: Sequence[ProtectedTargetSentinel],
    registered_dirs: Mapping[str, str],
) -> None:
    """Every held record must be a registered target's store, a declared store,
    or a provably older copy of a declared store.

    Location never confers authority: a copy is accepted only when its record is
    strictly older than the declared record, and no record of that target cites
    recovery evidence inside one of its other stores.
    """
    declared = {
        s.machine_id: canonicalise_host_path(s.authoritative_disposition_dir, must_exist=True).norm_key
        for s in sentinels
    }
    registered = {
        mid: canonicalise_host_path(disp, must_exist=False).norm_key
        for mid, disp in registered_dirs.items()
    }
    for record in found:
        if registered.get(record.target_id) == record.store_key:
            continue
        authoritative = declared.get(record.target_id)
        if authoritative is None:
            raise TargetAdmissionError(
                f"held target {record.target_id!r} recorded in {record.path} is neither a "
                f"declared protected target nor a registered target"
            )
        if record.store_key == authoritative:
            continue
        primary = next(
            (r for r in found if r.target_id == record.target_id and r.store_key == authoritative),
            None,
        )
        if primary is None:
            raise TargetAdmissionError(
                f"held target {record.target_id!r} recorded in {record.path}, but its declared "
                f"authoritative store holds no held record"
            )
        if not _record_updated_at(record) < _record_updated_at(primary):
            raise TargetAdmissionError(
                f"held record {record.path} is not older than the declared authoritative "
                f"record {primary.path}; authority over {record.target_id!r} is ambiguous"
            )
    for record in found:
        authoritative = declared.get(record.target_id)
        evidence = str(record.data.get("recovery_evidence_path") or "")
        if authoritative is None or not evidence:
            continue
        evidence_key = canonicalise_host_path(evidence, must_exist=False).norm_key
        for other in found:
            if (
                other.target_id == record.target_id
                and other.store_key != authoritative
                and _is_same_or_ancestor(other.store_key, evidence_key)
            ):
                raise TargetAdmissionError(
                    f"disposition record {record.path} cites recovery evidence in "
                    f"{other.store_key}, not in the declared authoritative store of "
                    f"{record.target_id!r}"
                )


def _scan_completeness(
    sentinels: Sequence[ProtectedTargetSentinel],
    roots: Sequence[CanonicalStorageIdentity],
    registered_dirs: Mapping[str, str],
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Refuse unless every configuration mounting protected storage is declared
    for that target and every held disposition record is accounted for.

    Returns the scanned configurations and the accounted held records.
    """
    scanned: list[str] = []
    held: list[str] = []
    verifier = get_emulator_verifier("winuae")
    suffix = _CONFIG_PATTERNS["winuae"].lstrip("*")
    files = sorted({f for root in roots for f in _walk_files(root, roots)})
    found: list[_HeldRecord] = []
    for path in files:
        record = _held_record(path)
        if record is not None:
            found.append(record)
            held.append(path)
            continue
        if not path.lower().endswith(suffix):
            continue
        cfg_id = canonicalise_host_path(path, must_exist=True)
        scanned.append(cfg_id.canonical_path)
        try:
            mounted = verifier.extract_storage_boundary(Path(cfg_id.canonical_path))
        except TargetAdmissionError as exc:
            if "mounts no writable storage" not in str(exc):
                raise TargetAdmissionError(
                    f"completeness scan cannot determine the storage mounted by "
                    f"{cfg_id.canonical_path}: {exc}"
                ) from exc
            mounted = ()
        except (OSError, ValueError) as exc:
            raise TargetAdmissionError(
                f"completeness scan cannot read configuration {cfg_id.canonical_path}: {exc}"
            ) from exc
        mounted_ids = _identity_set(mounted)
        for sentinel in sentinels:
            reason = _first_overlap(
                mounted_ids,
                _identity_set((*sentinel.writable_paths, sentinel.authoritative_disposition_dir)),
            )
            declared = {os.path.normcase(p) for p in sentinel.config_paths}
            if reason and os.path.normcase(cfg_id.canonical_path) not in declared:
                raise TargetAdmissionError(
                    f"incomplete protected boundary for {sentinel.machine_id!r}: "
                    f"undeclared configuration {cfg_id.canonical_path} mounts its "
                    f"storage ({reason})"
                )
    _account_for_held_records(found, sentinels, registered_dirs)
    return tuple(scanned), tuple(held)


def _check_registered_targets(
    root: CanonicalStorageIdentity,
    sentinels: Sequence[ProtectedTargetSentinel],
) -> tuple[tuple[str, str, str], ...]:
    """Check each registration; return (machine id, configuration, disposition dir)."""
    from atestframework.admit.disposable_registry import DisposableTargetRegistration

    targets_dir = Path(root.canonical_path) / "targets"
    checked: list[tuple[str, str, str]] = []
    if not targets_dir.is_dir():
        return ()
    for path in sorted(targets_dir.glob("*.json")):
        try:
            reg = DisposableTargetRegistration.from_dict(
                json.loads(path.read_text(encoding="utf-8"))
            )
        except (OSError, ValueError, TypeError, KeyError) as exc:
            raise TargetAdmissionError(f"corrupt target registration {path}: {exc}") from exc
        own = _identity_set(
            (
                *(m.path for m in reg.writable_storage),
                reg.config_path,
                reg.authoritative_disposition_dir,
            )
        )
        for sentinel in sentinels:
            if sentinel.machine_id == reg.machine_id:
                raise TargetAdmissionError(
                    f"registered target {reg.machine_id!r} reuses protected identity"
                )
            if int(reg.endpoint_port) == int(sentinel.endpoint_port):
                raise TargetAdmissionError(
                    f"registered target {reg.machine_id!r} reuses protected port "
                    f"{sentinel.endpoint_port} of {sentinel.machine_id!r}"
                )
            reason = _first_overlap(
                own,
                _identity_set(
                    (
                        *sentinel.writable_paths,
                        *sentinel.config_paths,
                        sentinel.authoritative_disposition_dir,
                    )
                ),
            )
            if reason:
                raise TargetAdmissionError(
                    f"registered target {reg.machine_id!r} overlaps protected target "
                    f"{sentinel.machine_id!r}: {reason}"
                )
        checked.append((reg.machine_id, reg.config_path, reg.authoritative_disposition_dir))
    return tuple(checked)


def prepare_host_authority(
    registry_root: Path | str,
    *,
    protected_targets: Sequence[ProtectedTargetDeclaration] = (),
    completeness_scan_roots: Sequence[str] = (),
) -> PreparedHostAuthority:
    """Verify an anchor configuration completely without writing anything.

    The registry root must already exist canonically. Every protected
    declaration must verify against its configurations; declarations must not
    collide; the registry and every registered target must stay clear of
    protected storage. ``completeness_scan_roots`` are mandatory and must cover
    the host state directory holding the registry root and every declared or
    registered path; within them no configuration may mount protected storage
    unless declared for that target, every held disposition record must belong
    to a declared or registered target, and any unreadable location refuses.
    """
    ident = canonicalise_host_path(str(registry_root), must_exist=True, refuse_alias=True)
    if not ident.is_dir:
        raise TargetAdmissionError(f"registry root {registry_root} is not a directory")
    roots = _canonical_scan_roots(completeness_scan_roots)
    unscanned = {p.emulator_kind for p in protected_targets} - set(_CONFIG_PATTERNS)
    if unscanned:
        raise TargetAdmissionError(
            f"no completeness scan is defined for emulator kind(s) {sorted(unscanned)}"
        )
    ids = [p.machine_id for p in protected_targets]
    ports = [int(p.endpoint_port) for p in protected_targets]
    if len(set(ids)) != len(ids) or len(set(ports)) != len(ports):
        raise TargetAdmissionError("protected target declarations repeat an identity or port")
    legacy = next(
        (p for p in protected_targets if p.machine_id == LEGACY_DISPOSABLE_MACHINE_ID), None
    )
    if legacy is not None and int(legacy.endpoint_port) != LEGACY_DISPOSABLE_PORT:
        raise TargetAdmissionError(
            f"{LEGACY_DISPOSABLE_MACHINE_ID!r} must be declared on port {LEGACY_DISPOSABLE_PORT}"
        )
    sentinels = tuple(verify_protected_boundaries(d) for d in protected_targets)
    for sentinel in sentinels:
        reason = _first_overlap(
            [ident],
            _identity_set((*sentinel.writable_paths, sentinel.authoritative_disposition_dir)),
        )
        if reason:
            raise TargetAdmissionError(
                f"registry root overlaps protected target {sentinel.machine_id!r}: {reason}"
            )
    registered = _check_registered_targets(ident, sentinels)
    _require_coverage(
        "the registry host state directory",
        (str(Path(ident.canonical_path).parent), ident.canonical_path),
        roots,
    )
    for sentinel in sentinels:
        _require_coverage(
            f"protected target {sentinel.machine_id!r} path",
            (*sentinel.config_paths, sentinel.authoritative_disposition_dir),
            roots,
        )
    for machine_id, config_path, disposition_dir in registered:
        _require_coverage(
            f"registered target {machine_id!r} path", (config_path, disposition_dir), roots
        )
    scanned, held = _scan_completeness(
        sentinels, roots, {mid: disp for mid, _, disp in registered}
    )
    return PreparedHostAuthority(
        registry_root=ident.canonical_path,
        protected_targets=tuple(protected_targets),
        sentinels=sentinels,
        scan_roots=tuple(r.canonical_path for r in roots),
        scanned_configurations=scanned,
        registered_targets=tuple(mid for mid, _, _ in registered),
        held_records=held,
    )


def establish_host_authority(
    registry_root: Path | str,
    *,
    protected_targets: Sequence[ProtectedTargetDeclaration] = (),
    completeness_scan_roots: Sequence[str] = (),
) -> HostAdmissionAuthority:
    """Create the host anchor once; never re-anchor to a different root."""
    anchor = verify_authority_location(establishing=True).anchor_path
    existing = _existing_authority(anchor, registry_root, protected_targets)
    if existing is not None:
        return existing

    _canonical_scan_roots(completeness_scan_roots)
    root = Path(str(registry_root))
    root.mkdir(parents=True, exist_ok=True)
    prepared = prepare_host_authority(
        root,
        protected_targets=protected_targets,
        completeness_scan_roots=completeness_scan_roots,
    )
    authority = HostAdmissionAuthority(
        anchor_path=str(anchor),
        registry_root=prepared.registry_root,
        established_at=_utc_now(),
        protected_targets=tuple(protected_targets),
    )
    anchor.parent.mkdir(parents=True, exist_ok=True)
    _require_real_authority_folder(anchor)
    payload = json.dumps(authority.to_dict(), indent=2) + "\n"
    try:
        handle = open(anchor, "x", encoding="utf-8")
    except FileExistsError as exc:
        raise TargetAdmissionError(
            f"host admission authority {anchor} was created concurrently; refusing"
        ) from exc
    created = os.fstat(handle.fileno())
    try:
        # The location is verified while the file is still empty, so a file
        # left behind by a failed attempt never holds a loadable anchor.
        with handle:
            written = _opened_final_path(handle) or os.path.realpath(anchor)
            expected = _expected_anchor_path(anchor)
            if not _same_path(written, expected):
                raise TargetAdmissionError(
                    f"the host admission authority created at {anchor} resolves to "
                    f"{written}, not {expected}; redirected anchors are refused"
                )
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException as exc:
        leftover = _discard_created_anchor(anchor, created)
        if not isinstance(exc, Exception):
            raise
        outcome = (
            "the file created by this attempt was removed"
            if leftover is None
            else f"the file created by this attempt could not be removed ({leftover}) "
            "and is refused as corrupt until it is removed"
        )
        raise TargetAdmissionError(
            f"host admission authority establishment did not complete: {exc}; {outcome}"
        ) from exc
    return load_host_authority()


def _discard_created_anchor(anchor: Path, created: os.stat_result) -> str | None:
    """Remove the file this attempt created, and nothing else; return any failure."""
    try:
        if not os.path.samestat(created, os.lstat(anchor)):
            return "the path no longer refers to the file this attempt created"
        os.remove(anchor)
    except FileNotFoundError:
        return None
    except OSError as exc:
        return str(exc)
    return None


def _existing_authority(
    anchor: Path,
    registry_root: Path | str,
    protected_targets: Sequence[ProtectedTargetDeclaration],
) -> HostAdmissionAuthority | None:
    """The established authority, if any; refuse a request that would change it."""
    if not (anchor.exists() or anchor.is_symlink()):
        return None
    existing = load_host_authority()
    req = canonicalise_host_path(str(registry_root), must_exist=False)
    if req.norm_key != existing.registry_identity().norm_key:
        raise TargetAdmissionError(
            f"host admission authority already anchored to "
            f"{existing.registry_root!r}; re-anchoring to {str(registry_root)!r} refused"
        )
    if {p.machine_id for p in protected_targets} - {
        p.machine_id for p in existing.protected_targets
    }:
        raise TargetAdmissionError(
            "host admission authority already established; protected target "
            "declarations cannot be changed by re-establishment"
        )
    return existing


def verify_host_authority_establishment(
    registry_root: Path | str,
    *,
    protected_targets: Sequence[ProtectedTargetDeclaration] = (),
    completeness_scan_roots: Sequence[str] = (),
) -> dict[str, Any]:
    """Run the establishment checks without writing; report what it would do.

    Applies the same location boundary and existing-anchor handling as
    :func:`establish_host_authority`, so a configuration that verifies here is
    one that establishment would accept from this interpreter.
    """
    location = verify_authority_location(establishing=True)
    existing = _existing_authority(location.anchor_path, registry_root, protected_targets)
    if existing is not None:
        return {
            **location.report(),
            "anchor_present": True,
            "installation": "existing_anchor_retained",
            "existing_anchor": existing.to_dict(),
        }
    prepared = prepare_host_authority(
        registry_root,
        protected_targets=protected_targets,
        completeness_scan_roots=completeness_scan_roots,
    )
    return {
        **location.report(),
        "anchor_present": False,
        "installation": "anchor_would_be_written",
        **prepared.report(),
        "anchor_payload": prepared.anchor_payload(),
    }


def resolve_authoritative_registry_root(
    requested: Path | str | None = None,
    *,
    authority: HostAdmissionAuthority | None = None,
    source: str = "consumer-supplied",
) -> Path:
    """Return the anchored registry root; refuse any differing requested location."""
    auth = authority or load_host_authority()
    auth_id = auth.registry_identity()
    candidates: list[tuple[str, str]] = []
    if requested is not None and str(requested).strip():
        candidates.append((source, str(requested).strip()))
    env_val = os.environ.get(TARGET_REGISTRY_ENV, "").strip()
    if env_val:
        candidates.append((f"environment {TARGET_REGISTRY_ENV}", env_val))
    for label, raw in candidates:
        req = canonicalise_host_path(
            os.path.abspath(raw), must_exist=False
        )
        if req.norm_key != auth_id.norm_key:
            raise TargetAdmissionError(
                f"{label} registry location {raw!r} is not the authoritative host "
                f"registry {auth_id.canonical_path!r}; consumer-supplied registry "
                "locations cannot establish admission authority"
            )
    return Path(auth_id.canonical_path)
