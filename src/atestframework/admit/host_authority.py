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
"""

from __future__ import annotations

import json
import os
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
    canonicalise_host_path,
    get_emulator_verifier,
)

AUTHORITY_SCHEMA = "atestframework.host_admission_authority.v1"
AUTHORITY_FILENAME = "host-admission-authority.json"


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
        return _windows_local_appdata() / "ATestFramework" / AUTHORITY_FILENAME
    import pwd

    home = Path(pwd.getpwuid(os.getuid()).pw_dir)
    return home / ".local" / "state" / "atestframework" / AUTHORITY_FILENAME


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
    """Load the host anchor; refuse when absent, corrupt or aliased."""
    anchor = authority_file_path()
    if not anchor.is_file():
        raise TargetAdmissionError(
            f"no authoritative host registry is established on this host "
            f"(anchor {anchor} absent); disposable admission refused"
        )
    try:
        data = json.loads(anchor.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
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


def establish_host_authority(
    registry_root: Path | str,
    *,
    protected_targets: Sequence[ProtectedTargetDeclaration] = (),
) -> HostAdmissionAuthority:
    """Create the host anchor once; never re-anchor to a different root."""
    anchor = authority_file_path()
    if anchor.exists():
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

    root = Path(str(registry_root))
    root.mkdir(parents=True, exist_ok=True)
    ident = canonicalise_host_path(str(root), must_exist=True, refuse_alias=True)
    reserved = {p.machine_id for p in protected_targets}
    for decl in protected_targets:
        verify_protected_boundaries(decl)
    if (
        LEGACY_DISPOSABLE_MACHINE_ID in reserved
        and next(
            p for p in protected_targets if p.machine_id == LEGACY_DISPOSABLE_MACHINE_ID
        ).endpoint_port
        != LEGACY_DISPOSABLE_PORT
    ):
        raise TargetAdmissionError(
            f"{LEGACY_DISPOSABLE_MACHINE_ID!r} must be declared on port {LEGACY_DISPOSABLE_PORT}"
        )
    authority = HostAdmissionAuthority(
        anchor_path=str(anchor),
        registry_root=ident.canonical_path,
        established_at=_utc_now(),
        protected_targets=tuple(protected_targets),
    )
    anchor.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(authority.to_dict(), indent=2) + "\n"
    try:
        with open(anchor, "x", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError as exc:
        raise TargetAdmissionError(
            f"host admission authority {anchor} was created concurrently; refusing"
        ) from exc
    return authority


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
