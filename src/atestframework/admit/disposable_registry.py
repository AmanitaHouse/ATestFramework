"""Reusable host-side disposable target registration and admission (ADR-0014).

Transport- and emulator-independent core binding:
- stable ``machine_id``;
- verified emulator executable and configuration digests;
- structured provisioning provenance and canonicalised writable/read-only storage;
- authoritative ``DispositionStore`` root and exclusive execution ownership;
- unique loopback endpoint;
- verified ``ManagedSession`` identity and live process/listener ownership;
- explicit host-side objective authorisation and permitted capabilities.

Emulator-specific configuration parsing and OS command-line inspection plug in
via :func:`register_emulator_verifier` (WinUAE registers in
``atestframework.session.winuae``).
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import stat
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Protocol, Sequence

from atestframework.adapt.paths import validate_target_id
from atestframework.admit.gates import AdmissionError, check_disposition
from atestframework.disposition.store import (
    CorruptStateError,
    DispositionStore,
    TargetDisposition,
    TargetRecord,
    _pid_alive,
)
from atestframework.persist import atomic_write_json
from atestframework.session import _platform as session_plat
from atestframework.session.managed import (
    Endpoint,
    SessionRefused,
    require_managed_session,
)

LEGACY_DISPOSABLE_MACHINE_ID = "disposable-amigaos-a4000"
LEGACY_DISPOSABLE_PORT = 16801
TARGET_REGISTRY_ENV = "ATEST_TARGET_REGISTRY_DIR"
ACTIVE_OBJECTIVE_ENV = "ATEST_OBJECTIVE_ID"

_MAX_NESTED_SCAN_ENTRIES = 25_000
_WIN_FILE_ATTRIBUTE_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


class TargetAdmissionError(AdmissionError):
    """Fail-closed target registration, storage-isolation, or session-admission refusal."""

    def __init__(self, message: str) -> None:
        super().__init__(message, test_specific=False)


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def is_loopback_host(host: str) -> bool:
    raw = (host or "").strip().lower()
    if not raw:
        return False
    if raw == "localhost":
        return True
    if raw.startswith("[") and raw.endswith("]"):
        raw = raw[1:-1]
    try:
        return ipaddress.ip_address(raw).is_loopback
    except ValueError:
        return False


def normalise_loopback_host(host: str) -> str:
    raw = (host or "").strip().lower()
    if not is_loopback_host(raw):
        raise TargetAdmissionError(
            f"disposable target endpoint host {host!r} is not a loopback address"
        )
    if raw in {"localhost", "127.0.0.1"}:
        return "127.0.0.1"
    if raw in {"::1", "[::1]"}:
        return "::1"
    # Keep specific 127.x.y.z if explicitly chosen, canonicalised via ipaddress.
    return str(ipaddress.ip_address(raw.strip("[]")))


def _strip_win_extended_prefix(path_str: str) -> str:
    if os.name != "nt":
        return path_str
    if path_str.startswith("\\\\?\\UNC\\"):
        return "\\\\" + path_str[8:]
    if path_str.startswith("\\\\?\\"):
        return path_str[4:]
    return path_str


def _is_truly_absolute(raw: str) -> bool:
    if not raw or "\x00" in raw:
        return False
    p = Path(raw)
    if not p.is_absolute():
        return False
    if os.name == "nt":
        # Reject drive-relative paths like "\foo\bar" where drive is empty.
        return bool(p.drive)
    return True


def _is_reparse_or_symlink(path: str | Path) -> bool:
    try:
        st = os.lstat(path)
    except OSError as exc:
        raise TargetAdmissionError(
            f"cannot inspect filesystem metadata for {path}: {exc}"
        ) from exc
    if stat.S_ISLNK(st.st_mode):
        return True
    if os.name == "nt":
        attrs = int(getattr(st, "st_file_attributes", 0) or 0)
        if attrs & _WIN_FILE_ATTRIBUTE_REPARSE_POINT:
            return True
    return False


def _is_same_or_ancestor(ancestor_norm: str, child_norm: str) -> bool:
    if ancestor_norm == child_norm:
        return True
    sep = os.sep
    prefix = ancestor_norm if ancestor_norm.endswith(sep) else ancestor_norm + sep
    return child_norm.startswith(prefix)


@dataclass(frozen=True)
class CanonicalStorageIdentity:
    """Resolved host filesystem identity including symlink/junction and file-ID resolution."""

    raw_path: str
    canonical_path: str
    norm_key: str
    device_id: int
    file_id: int
    exists: bool
    is_dir: bool
    was_alias: bool
    nested_link_targets: tuple["CanonicalStorageIdentity", ...] = ()


def canonicalise_host_path(
    raw_path: str | Path,
    *,
    must_exist: bool = True,
    scan_nested_links: bool = False,
    refuse_alias: bool = False,
    refuse_hard_links: bool = False,
) -> CanonicalStorageIdentity:
    """Resolve canonical path, symlink/NTFS-junction targets, and file identity.

    Fails closed on relative paths, NUL bytes, missing paths (when ``must_exist``
    is True), broken symlinks/junctions, or nested links inside writable mounts
    that escape the mount root. ``refuse_alias`` refuses symlinks, junctions and
    non-canonical spellings; ``refuse_hard_links`` refuses a file with more than
    one hard link. Scanning a directory refuses every nested hard-linked file,
    because a second name for the same data may lie outside any known boundary.
    """
    raw = str(raw_path).strip()
    if not _is_truly_absolute(raw):
        raise TargetAdmissionError(
            f"storage/configuration path must be an explicit absolute path: {raw_path!r}"
        )
    was_alias = False
    exists = os.path.lexists(raw)
    if exists:
        was_alias = _is_reparse_or_symlink(raw)
    elif must_exist:
        raise TargetAdmissionError(f"required host path does not exist: {raw}")

    try:
        resolved = _strip_win_extended_prefix(os.path.realpath(raw))
    except OSError as exc:
        raise TargetAdmissionError(
            f"cannot canonicalise host path {raw}: {exc}"
        ) from exc

    if must_exist and not os.path.exists(resolved):
        raise TargetAdmissionError(
            f"host path {raw} resolves to non-existent target {resolved}"
        )

    norm_raw = os.path.normcase(os.path.normpath(_strip_win_extended_prefix(raw)))
    norm_key = os.path.normcase(os.path.normpath(resolved))
    if norm_raw != norm_key:
        was_alias = True

    if refuse_alias and was_alias:
        raise TargetAdmissionError(
            f"host path {raw!r} is an alias (symlink, junction or non-canonical "
            f"spelling) of {resolved!r}; registered configuration and storage "
            "paths must be canonical"
        )

    device_id = 0
    file_id = 0
    is_dir = False
    if os.path.exists(resolved):
        try:
            st = os.stat(resolved)
        except OSError as exc:
            raise TargetAdmissionError(
                f"cannot stat canonicalised path {resolved}: {exc}"
            ) from exc
        device_id = int(getattr(st, "st_dev", 0) or 0)
        file_id = int(getattr(st, "st_ino", 0) or 0)
        is_dir = stat.S_ISDIR(st.st_mode)
        if (
            (refuse_hard_links or scan_nested_links)
            and not is_dir
            and int(getattr(st, "st_nlink", 1) or 1) > 1
        ):
            raise TargetAdmissionError(
                f"host file {resolved!r} has {st.st_nlink} hard links; a hard-linked "
                "file aliases storage outside any verifiable boundary"
            )

    nested: list[CanonicalStorageIdentity] = []
    if scan_nested_links and is_dir:
        nested = _scan_directory_for_links(resolved, root_norm_key=norm_key)

    return CanonicalStorageIdentity(
        raw_path=raw,
        canonical_path=resolved,
        norm_key=norm_key,
        device_id=device_id,
        file_id=file_id,
        exists=os.path.exists(resolved),
        is_dir=is_dir,
        was_alias=was_alias,
        nested_link_targets=tuple(nested),
    )


def _scan_directory_for_links(
    root_dir: str, *, root_norm_key: str
) -> list[CanonicalStorageIdentity]:
    """Bounded scan of a writable directory mount for nested symlinks or NTFS junctions.

    Any nested symlink/reparse point whose target escapes ``root_dir`` or is
    broken fails closed immediately so a subdirectory junction cannot alias
    another target's storage.
    """
    found: list[CanonicalStorageIdentity] = []
    stack = [root_dir]
    scanned = 0
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                entries = list(it)
        except OSError as exc:
            raise TargetAdmissionError(
                f"cannot inspect writable storage directory {current}: {exc}"
            ) from exc
        for entry in entries:
            scanned += 1
            if scanned > _MAX_NESTED_SCAN_ENTRIES:
                raise TargetAdmissionError(
                    f"writable directory {root_dir} exceeds {_MAX_NESTED_SCAN_ENTRIES} "
                    "entries; refusing unverifiable nested alias scan"
                )
            entry_path = entry.path
            if _is_reparse_or_symlink(entry_path):
                target_id = canonicalise_host_path(
                    entry_path, must_exist=True, scan_nested_links=False
                )
                if not _is_same_or_ancestor(root_norm_key, target_id.norm_key):
                    raise TargetAdmissionError(
                        f"writable directory {root_dir} contains symlink/junction "
                        f"{entry_path} escaping mount root to {target_id.canonical_path}"
                    )
                found.append(target_id)
                continue
            try:
                if entry.is_dir(follow_symlinks=False):
                    stack.append(entry_path)
                    continue
                # DirEntry.stat() reports st_nlink as 0 on Windows; stat the path.
                st = os.stat(entry_path, follow_symlinks=False)
            except OSError as exc:
                raise TargetAdmissionError(
                    f"cannot inspect directory entry {entry_path}: {exc}"
                ) from exc
            if int(getattr(st, "st_nlink", 1) or 1) > 1:
                raise TargetAdmissionError(
                    f"writable directory {root_dir} contains hard-linked file "
                    f"{entry_path} (st_nlink={st.st_nlink}); nested hard links may "
                    "alias storage outside the mount"
                )
    return found


def storage_identities_overlap(
    first: CanonicalStorageIdentity,
    second: CanonicalStorageIdentity,
) -> tuple[bool, str]:
    """Return ``(overlaps, reason)`` for two canonicalised host storage identities."""
    if first.norm_key == second.norm_key:
        return True, (
            f"identical canonical path {first.canonical_path!r} "
            f"(from {first.raw_path!r} and {second.raw_path!r})"
        )
    if (
        first.device_id
        and first.file_id
        and second.device_id
        and second.file_id
        and (first.device_id, first.file_id) == (second.device_id, second.file_id)
    ):
        return True, (
            f"identical filesystem object (dev={first.device_id}, ino={first.file_id}) "
            f"between {first.raw_path!r} and {second.raw_path!r}"
        )
    if _is_same_or_ancestor(first.norm_key, second.norm_key):
        return True, (
            f"overlapping directory hierarchy: {second.canonical_path!r} is inside "
            f"{first.canonical_path!r}"
        )
    if _is_same_or_ancestor(second.norm_key, first.norm_key):
        return True, (
            f"overlapping directory hierarchy: {first.canonical_path!r} is inside "
            f"{second.canonical_path!r}"
        )
    for nested_a in first.nested_link_targets:
        ov, why = storage_identities_overlap(nested_a, second)
        if ov:
            return True, f"nested alias inside {first.raw_path!r}: {why}"
    for nested_b in second.nested_link_targets:
        ov, why = storage_identities_overlap(first, nested_b)
        if ov:
            return True, f"nested alias inside {second.raw_path!r}: {why}"
    return False, ""


@dataclass(frozen=True)
class WritableStorageMount:
    role: str
    kind: str
    path: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "WritableStorageMount":
        return cls(
            role=str(data["role"]).strip(),
            kind=str(data["kind"]).strip(),
            path=str(data["path"]).strip(),
        )


@dataclass(frozen=True)
class ReadOnlyMediaRef:
    role: str
    path: str
    sha256: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ReadOnlyMediaRef":
        return cls(
            role=str(data["role"]).strip(),
            path=str(data["path"]).strip(),
            sha256=str(data.get("sha256") or "").strip().lower(),
        )


@dataclass(frozen=True)
class ProvisioningProvenance:
    source_kind: str
    source_description: str
    base_os_reference: str
    provisioned_at: str
    daemon_sha256: str = ""
    source_paths: tuple[str, ...] = ()
    cloned_from_held_target: bool = False
    notes: tuple[str, ...] = ()

    def validate(self) -> None:
        if self.cloned_from_held_target:
            raise TargetAdmissionError(
                "provisioning provenance refused: cloning a held target does not "
                "establish an independent clean environment"
            )
        for field_name in (
            "source_kind",
            "source_description",
            "base_os_reference",
            "provisioned_at",
        ):
            val = str(getattr(self, field_name) or "").strip()
            if not val:
                raise TargetAdmissionError(
                    f"provisioning provenance missing required field {field_name!r}"
                )

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["source_paths"] = list(self.source_paths)
        d["notes"] = list(self.notes)
        return d

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ProvisioningProvenance":
        return cls(
            source_kind=str(data.get("source_kind") or "").strip(),
            source_description=str(data.get("source_description") or "").strip(),
            base_os_reference=str(data.get("base_os_reference") or "").strip(),
            provisioned_at=str(data.get("provisioned_at") or "").strip(),
            daemon_sha256=str(data.get("daemon_sha256") or "").strip().lower(),
            source_paths=tuple(str(p) for p in (data.get("source_paths") or ())),
            cloned_from_held_target=bool(data.get("cloned_from_held_target", False)),
            notes=tuple(str(n) for n in (data.get("notes") or ())),
        )


@dataclass(frozen=True)
class ObjectiveAuthorisationGrant:
    objective_id: str
    authorised_under: str
    permitted_capabilities: tuple[str, ...]
    allowed_commands: tuple[str, ...] = ("C:Echo ATEST_ORACLE_OK",)
    permitted_prepare_ops: tuple[str, ...] = ("mkdir",)
    permitted_cleanup_ops: tuple[str, ...] = ("rmdir",)
    max_reclaim_tolerance_bytes: int = 0
    active: bool = True
    # Execute operations the objective authorises; none unless declared.
    permitted_execute_ops: tuple[str, ...] = ()
    # Commands the qualification plan may type. Empty means historical grants
    # still check plan commands against ``allowed_commands``.
    qualification_commands: tuple[str, ...] = ()
    # When set, ``qualify_execution_environment`` may run only this plan.
    admitted_qualification_plan: str = ""

    def validate(self) -> None:
        if not self.objective_id or not self.objective_id.strip():
            raise TargetAdmissionError("objective_id in authorisation grant must be non-empty")
        if not self.authorised_under or not self.authorised_under.strip():
            raise TargetAdmissionError(
                f"objective {self.objective_id!r} missing authorised_under reference"
            )
        if not self.permitted_capabilities:
            raise TargetAdmissionError(
                f"objective {self.objective_id!r} must declare permitted_capabilities"
            )
        for cap in self.permitted_capabilities:
            if "exec" in cap.lower() and cap.lower() not in {"obs.amiga_dos_command"}:
                raise TargetAdmissionError(
                    f"objective {self.objective_id!r} cannot authorise general EXEC capability {cap!r}"
                )
        if self.max_reclaim_tolerance_bytes < 0 or self.max_reclaim_tolerance_bytes > 64:
            raise TargetAdmissionError(
                f"objective {self.objective_id!r} max_reclaim_tolerance_bytes "
                f"{self.max_reclaim_tolerance_bytes} outside 0..64"
            )

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["permitted_capabilities"] = list(self.permitted_capabilities)
        d["allowed_commands"] = list(self.allowed_commands)
        d["permitted_prepare_ops"] = list(self.permitted_prepare_ops)
        d["permitted_cleanup_ops"] = list(self.permitted_cleanup_ops)
        d["permitted_execute_ops"] = list(self.permitted_execute_ops)
        d["qualification_commands"] = list(self.qualification_commands)
        d["admitted_qualification_plan"] = self.admitted_qualification_plan
        return d

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "ObjectiveAuthorisationGrant":
        return cls(
            objective_id=str(data.get("objective_id") or "").strip(),
            authorised_under=str(data.get("authorised_under") or "").strip(),
            permitted_capabilities=tuple(
                str(x) for x in (data.get("permitted_capabilities") or ())
            ),
            allowed_commands=tuple(
                str(x) for x in (data.get("allowed_commands") or ("C:Echo ATEST_ORACLE_OK",))
            ),
            permitted_prepare_ops=tuple(
                str(x) for x in (data.get("permitted_prepare_ops") or ("mkdir",))
            ),
            permitted_cleanup_ops=tuple(
                str(x) for x in (data.get("permitted_cleanup_ops") or ("rmdir",))
            ),
            max_reclaim_tolerance_bytes=int(data.get("max_reclaim_tolerance_bytes", 0)),
            active=bool(data.get("active", True)),
            permitted_execute_ops=tuple(
                str(x) for x in (data.get("permitted_execute_ops") or ())
            ),
            qualification_commands=tuple(
                str(x) for x in (data.get("qualification_commands") or ())
            ),
            admitted_qualification_plan=str(
                data.get("admitted_qualification_plan") or ""
            ),
        )


@dataclass(frozen=True)
class DisposableTargetRegistration:
    """Authoritative host-side registration record for one disposable target."""

    machine_id: str
    emulator_kind: str
    emulator_exe: str
    emulator_sha256: str
    config_path: str
    config_sha256: str
    endpoint_host: str
    endpoint_port: int
    authoritative_disposition_dir: str
    writable_storage: tuple[WritableStorageMount, ...]
    readonly_storage: tuple[ReadOnlyMediaRef, ...]
    provenance: ProvisioningProvenance
    permitted_capabilities: tuple[str, ...]
    permitted_adapters: tuple[str, ...] = ("disposable_lifecycle",)
    objective_grants: tuple[ObjectiveAuthorisationGrant, ...] = ()
    key_path: str = ""
    environment: str = "workbench"
    registered_at: str = field(default_factory=_utc_now)
    # Set only by DisposableTargetRegistry.register after the authoritative
    # disposition record is durably initialised; empty means never initialised.
    disposition_initialised_at: str = ""

    @property
    def endpoint(self) -> Endpoint:
        return Endpoint(host=self.endpoint_host, port=int(self.endpoint_port))

    def validate_structure(self) -> None:
        validate_target_id(self.machine_id)
        if not self.emulator_kind or not self.emulator_kind.strip():
            raise TargetAdmissionError("emulator_kind is required")
        normalise_loopback_host(self.endpoint_host)
        if (
            not isinstance(self.endpoint_port, int)
            or isinstance(self.endpoint_port, bool)
            or not (1024 <= self.endpoint_port <= 65535)
        ):
            raise TargetAdmissionError(
                f"endpoint_port must be an unprivileged TCP port 1024..65535, got {self.endpoint_port!r}"
            )
        if not _is_truly_absolute(self.authoritative_disposition_dir):
            raise TargetAdmissionError(
                "authoritative_disposition_dir must be an absolute path: "
                f"{self.authoritative_disposition_dir!r}"
            )
        if not self.writable_storage:
            raise TargetAdmissionError(
                f"target {self.machine_id!r} must declare at least one writable_storage mount"
            )
        for m in self.writable_storage:
            if not m.role or not m.kind or not _is_truly_absolute(m.path):
                raise TargetAdmissionError(
                    f"invalid writable_storage entry on {self.machine_id!r}: {m}"
                )
        for ro in self.readonly_storage:
            if not ro.role or not _is_truly_absolute(ro.path):
                raise TargetAdmissionError(
                    f"invalid readonly_storage entry on {self.machine_id!r}: {ro}"
                )
        if self.key_path and not _is_truly_absolute(self.key_path):
            raise TargetAdmissionError(
                f"key_path on {self.machine_id!r} must be an absolute path"
            )
        self.provenance.validate()
        if not self.permitted_capabilities:
            raise TargetAdmissionError(
                f"target {self.machine_id!r} must declare permitted_capabilities"
            )
        for grant in self.objective_grants:
            grant.validate()
            extra_caps = set(grant.permitted_capabilities) - set(self.permitted_capabilities)
            if extra_caps:
                raise TargetAdmissionError(
                    f"objective grant {grant.objective_id!r} exceeds target "
                    f"permitted_capabilities: {sorted(extra_caps)}"
                )

    def find_objective_grant(self, objective_id: str | None) -> ObjectiveAuthorisationGrant:
        oid = (objective_id or "").strip()
        if not oid:
            raise TargetAdmissionError(
                f"missing objective authorisation for target {self.machine_id!r}"
            )
        for grant in self.objective_grants:
            if grant.objective_id == oid and grant.active:
                return grant
        raise TargetAdmissionError(
            f"objective {oid!r} is not authorised for target {self.machine_id!r}"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "machine_id": self.machine_id,
            "emulator_kind": self.emulator_kind,
            "emulator_exe": self.emulator_exe,
            "emulator_sha256": self.emulator_sha256.lower(),
            "config_path": self.config_path,
            "config_sha256": self.config_sha256.lower(),
            "endpoint_host": normalise_loopback_host(self.endpoint_host),
            "endpoint_port": int(self.endpoint_port),
            "authoritative_disposition_dir": self.authoritative_disposition_dir,
            "writable_storage": [m.to_dict() for m in self.writable_storage],
            "readonly_storage": [r.to_dict() for r in self.readonly_storage],
            "provenance": self.provenance.to_dict(),
            "permitted_capabilities": list(self.permitted_capabilities),
            "permitted_adapters": list(self.permitted_adapters),
            "objective_grants": [g.to_dict() for g in self.objective_grants],
            "key_path": self.key_path,
            "environment": self.environment,
            "registered_at": self.registered_at,
            "disposition_initialised_at": self.disposition_initialised_at,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DisposableTargetRegistration":
        if not isinstance(data, Mapping):
            raise TargetAdmissionError("target registration record must be a JSON object")
        try:
            reg = cls(
                machine_id=str(data["machine_id"]).strip(),
                emulator_kind=str(data["emulator_kind"]).strip().lower(),
                emulator_exe=str(data["emulator_exe"]).strip(),
                emulator_sha256=str(data["emulator_sha256"]).strip().lower(),
                config_path=str(data["config_path"]).strip(),
                config_sha256=str(data["config_sha256"]).strip().lower(),
                endpoint_host=normalise_loopback_host(str(data["endpoint_host"])),
                endpoint_port=int(data["endpoint_port"]),
                authoritative_disposition_dir=str(
                    data["authoritative_disposition_dir"]
                ).strip(),
                writable_storage=tuple(
                    WritableStorageMount.from_dict(x)
                    for x in (data.get("writable_storage") or ())
                ),
                readonly_storage=tuple(
                    ReadOnlyMediaRef.from_dict(x)
                    for x in (data.get("readonly_storage") or ())
                ),
                provenance=ProvisioningProvenance.from_dict(
                    data.get("provenance") or {}
                ),
                permitted_capabilities=tuple(
                    str(x) for x in (data.get("permitted_capabilities") or ())
                ),
                permitted_adapters=tuple(
                    str(x)
                    for x in (
                        data.get("permitted_adapters") or ("disposable_lifecycle",)
                    )
                ),
                objective_grants=tuple(
                    ObjectiveAuthorisationGrant.from_dict(x)
                    for x in (data.get("objective_grants") or ())
                ),
                key_path=str(data.get("key_path") or "").strip(),
                environment=str(data.get("environment") or "workbench").strip(),
                registered_at=str(data.get("registered_at") or _utc_now()).strip(),
                disposition_initialised_at=str(
                    data.get("disposition_initialised_at") or ""
                ).strip(),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise TargetAdmissionError(
                f"corrupt or incomplete target registration record: {exc}"
            ) from exc
        reg.validate_structure()
        return reg


@dataclass(frozen=True)
class ProtectedTargetSentinel:
    """Read-only sentinel protecting an established/held target without mutating it.

    Built only from a verified host-authority declaration
    (:func:`atestframework.admit.host_authority.verify_protected_boundaries`).
    """

    machine_id: str
    endpoint_port: int
    authoritative_disposition_dir: str
    writable_paths: tuple[str, ...]
    config_paths: tuple[str, ...]


@dataclass(frozen=True)
class EmulatorConfigVerification:
    writable_paths: tuple[str, ...]
    readonly_paths: tuple[str, ...]
    details: dict[str, Any] = field(default_factory=dict)


class EmulatorVerifier(Protocol):
    def verify_executable(self, exe_path: Path) -> None: ...

    def verify_configuration(self, config_path: Path) -> EmulatorConfigVerification: ...

    def verify_live_process(
        self,
        *,
        pid: int,
        expected_exe: Path,
        expected_config: Path,
    ) -> tuple[bool, str]: ...


_EMULATOR_VERIFIERS: dict[str, EmulatorVerifier] = {}


def register_emulator_verifier(kind: str, verifier: EmulatorVerifier) -> None:
    _EMULATOR_VERIFIERS[kind.strip().lower()] = verifier


def get_emulator_verifier(kind: str) -> EmulatorVerifier:
    key = (kind or "").strip().lower()
    if key == "winuae" and key not in _EMULATOR_VERIFIERS:
        # Lazy import registers the WinUAE integration layer.
        import atestframework.session.winuae  # noqa: F401
    verifier = _EMULATOR_VERIFIERS.get(key)
    if verifier is None:
        raise TargetAdmissionError(
            f"no emulator verifier registered for emulator_kind={kind!r}"
        )
    return verifier


def inspect_disposition_readonly(
    disposition_dir: Path, machine_id: str
) -> tuple[bool, str, TargetDisposition]:
    """Check machine disposition without creating or modifying any files in ``disposition_dir``.

    Preserves historical ``TAINTED`` stores byte-for-byte when refusing launch.
    A missing directory or record is never treated as ``CLEAN``: established
    state that cannot be read refuses admission.
    """
    tid = validate_target_id(machine_id)
    root = Path(disposition_dir)
    if not root.is_dir():
        return (
            False,
            f"authoritative disposition directory {root} for {tid} is missing; "
            "established disposition state is lost or relocated",
            TargetDisposition.UNKNOWN,
        )

    lock_path = root / "in_progress" / f"{tid}.lock"
    meta_path = root / "in_progress" / f"{tid}.json"
    if lock_path.exists() or meta_path.exists():
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                pid = int(meta.get("pid") or -1)
            except (OSError, ValueError, json.JSONDecodeError):
                return (
                    False,
                    f"target {tid} has corrupt in-progress execution marker",
                    TargetDisposition.UNKNOWN,
                )
            if _pid_alive(pid):
                return (
                    False,
                    f"target {tid} already has an active execution in progress (pid={pid})",
                    TargetDisposition.UNKNOWN,
                )
        return (
            False,
            f"target {tid} has an abandoned incomplete execution marker",
            TargetDisposition.UNKNOWN,
        )

    target_file = root / "targets" / f"{tid}.json"
    if not target_file.is_file():
        return (
            False,
            f"authoritative disposition record {target_file} is missing; "
            "established disposition state is lost or was never initialised",
            TargetDisposition.UNKNOWN,
        )
    try:
        raw = json.loads(target_file.read_text(encoding="utf-8"))
        rec = TargetRecord.from_dict(raw)
    except (OSError, json.JSONDecodeError, CorruptStateError, ValueError, TypeError) as exc:
        return (
            False,
            f"corrupt disposition record for {tid}: {exc}",
            TargetDisposition.UNKNOWN,
        )
    if rec.target_id != tid:
        return (
            False,
            f"disposition record {target_file} belongs to {rec.target_id!r}, not {tid!r}",
            TargetDisposition.UNKNOWN,
        )
    if rec.disposition == TargetDisposition.CLEAN:
        return True, "clean", TargetDisposition.CLEAN
    if (
        rec.disposition == TargetDisposition.PENDING_OPERATOR_CONFIRMATION
        and rec.operator_confirmed
    ):
        return True, "operator_confirmed", rec.disposition
    return (
        False,
        (
            f"target {tid} blocked by authoritative disposition {rec.disposition.value}: "
            f"{rec.reason or 'recovery/confirmation required'}"
        ),
        rec.disposition,
    )


def registration_binding_for(
    registration: "DisposableTargetRegistration",
    *,
    registry_root: Path,
    initialised_at: str,
) -> dict[str, Any]:
    disp = canonicalise_host_path(
        registration.authoritative_disposition_dir, must_exist=False
    )
    return {
        "machine_id": registration.machine_id,
        "registry_root": str(registry_root),
        "authoritative_disposition_dir": disp.canonical_path,
        "registered_at": registration.registered_at,
        "initialised_at": initialised_at,
    }


def inspect_registered_disposition(
    registration: "DisposableTargetRegistration",
    *,
    registry_root: Path,
    allow_active_self_lock: bool = False,
) -> tuple[bool, str, TargetDisposition]:
    """Strict read-only disposition check for a registered target.

    Distinguishes a target initialised at registration from one whose
    established state has been lost: a missing directory or record, a corrupt
    record, a record without the registration binding, or a record bound to a
    different location, registry or registration all refuse. Nothing is created
    or modified.

    ``allow_active_self_lock`` admits the current process's own in-progress
    execution when the record is CLEAN or was tainted by that same run (Stage 8
    post-cleanup observation).
    """
    tid = validate_target_id(registration.machine_id)
    if not registration.disposition_initialised_at:
        return (
            False,
            f"target {tid} was registered without durable disposition "
            "initialisation; its disposition cannot be distinguished from lost "
            "state and admission is refused",
            TargetDisposition.UNKNOWN,
        )
    disp_id = canonicalise_host_path(
        registration.authoritative_disposition_dir, must_exist=False
    )
    root = Path(disp_id.canonical_path)
    if not root.is_dir():
        return (
            False,
            f"authoritative disposition directory {root} for {tid} is missing; "
            "established disposition state is lost or relocated",
            TargetDisposition.UNKNOWN,
        )
    if disp_id.was_alias:
        return (
            False,
            f"authoritative disposition directory {registration.authoritative_disposition_dir!r} "
            f"for {tid} is an alias of {disp_id.canonical_path!r}",
            TargetDisposition.UNKNOWN,
        )

    active_run_id = ""
    meta_path = root / "in_progress" / f"{tid}.json"
    lock_path = root / "in_progress" / f"{tid}.lock"
    if lock_path.exists() or meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            pid = int(meta.get("pid") or -1)
            marker_run = str(meta.get("run_id") or "")
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            return (
                False,
                f"target {tid} has a corrupt or incomplete in-progress execution marker",
                TargetDisposition.UNKNOWN,
            )
        if allow_active_self_lock and pid == os.getpid() and marker_run:
            active_run_id = marker_run
        elif _pid_alive(pid):
            return (
                False,
                f"target {tid} already has an active execution in progress (pid={pid})",
                TargetDisposition.UNKNOWN,
            )
        else:
            return (
                False,
                f"target {tid} has an abandoned incomplete execution marker",
                TargetDisposition.UNKNOWN,
            )

    target_file = root / "targets" / f"{tid}.json"
    if not target_file.is_file():
        return (
            False,
            f"authoritative disposition record {target_file} for {tid} is missing; "
            "established disposition state is lost (never defaulted to CLEAN)",
            TargetDisposition.UNKNOWN,
        )
    try:
        rec = TargetRecord.from_dict(json.loads(target_file.read_text(encoding="utf-8")))
    except (OSError, json.JSONDecodeError, CorruptStateError, ValueError, TypeError) as exc:
        return (
            False,
            f"corrupt disposition record for {tid}: {exc}",
            TargetDisposition.UNKNOWN,
        )
    if rec.target_id != tid:
        return (
            False,
            f"disposition record {target_file} belongs to {rec.target_id!r}, not {tid!r}",
            TargetDisposition.UNKNOWN,
        )

    admissible = rec.disposition == TargetDisposition.CLEAN or (
        rec.disposition == TargetDisposition.PENDING_OPERATOR_CONFIRMATION
        and rec.operator_confirmed
    )
    self_tainted = bool(active_run_id) and rec.taint_run_id == active_run_id
    if not admissible and not self_tainted:
        return (
            False,
            (
                f"target {tid} blocked by authoritative disposition {rec.disposition.value}: "
                f"{rec.reason or 'recovery/confirmation required'}"
            ),
            rec.disposition,
        )

    binding = rec.registration_binding or {}
    if not binding:
        return (
            False,
            f"disposition record for {tid} carries no registration binding; it was "
            "not initialised at registration and cannot establish CLEAN",
            TargetDisposition.UNKNOWN,
        )
    expected = registration_binding_for(
        registration,
        registry_root=registry_root,
        initialised_at=registration.disposition_initialised_at,
    )
    norm = lambda p: os.path.normcase(os.path.normpath(str(p)))  # noqa: E731
    if str(binding.get("machine_id")) != tid:
        why = f"bound to machine {binding.get('machine_id')!r}"
    elif norm(binding.get("authoritative_disposition_dir", "")) != norm(
        expected["authoritative_disposition_dir"]
    ):
        why = (
            "relocated: record was initialised at "
            f"{binding.get('authoritative_disposition_dir')!r}"
        )
    elif norm(binding.get("registry_root", "")) != norm(registry_root):
        why = f"bound to a different registry {binding.get('registry_root')!r}"
    elif str(binding.get("initialised_at")) != registration.disposition_initialised_at:
        why = "initialised for a different registration"
    else:
        why = ""
    if why:
        return (
            False,
            f"disposition record for {tid} does not belong to this registration: {why}",
            TargetDisposition.UNKNOWN,
        )
    if self_tainted:
        return True, f"active run {active_run_id} owns the recorded taint", rec.disposition
    if active_run_id:
        return True, f"active run {active_run_id} holds exclusive execution", rec.disposition
    if rec.disposition == TargetDisposition.CLEAN:
        return True, "clean", rec.disposition
    return True, "operator_confirmed", rec.disposition


class DisposableTargetRegistry:
    """The host's single authoritative registry of verified disposable targets.

    ``root`` is optional and is accepted only when it canonically equals the
    root pinned by the host admission authority; protected targets come from
    that authority's verified declarations.
    """

    def __init__(
        self,
        root: Path | str | None = None,
        *,
        extra_sentinels: Sequence[ProtectedTargetSentinel] = (),
    ) -> None:
        from atestframework.admit.host_authority import (
            load_host_authority,
            resolve_authoritative_registry_root,
        )

        self.authority = load_host_authority()
        self.root = resolve_authoritative_registry_root(root, authority=self.authority)
        self.targets_dir = self.root / "targets"
        self._sentinels = (*self.authority.verified_sentinels(), *extra_sentinels)

    def _record_path(self, machine_id: str) -> Path:
        tid = validate_target_id(machine_id)
        return self.targets_dir / f"{tid}.json"

    def list_registrations(self) -> list[DisposableTargetRegistration]:
        if not self.targets_dir.is_dir():
            return []
        items: list[DisposableTargetRegistration] = []
        for path in sorted(self.targets_dir.glob("*.json")):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise TargetAdmissionError(
                    f"corrupt target registration file {path}: {exc}"
                ) from exc
            reg = DisposableTargetRegistration.from_dict(raw)
            if f"{reg.machine_id}.json" != path.name:
                raise TargetAdmissionError(
                    f"registration filename {path.name!r} does not match machine_id {reg.machine_id!r}"
                )
            items.append(reg)
        return items

    def list_sentinels(self) -> tuple[ProtectedTargetSentinel, ...]:
        return self._sentinels

    def get_sentinel(self, machine_id: str) -> ProtectedTargetSentinel | None:
        for s in self._sentinels:
            if s.machine_id == machine_id:
                return s
        return None

    def load(self, machine_id: str) -> DisposableTargetRegistration:
        tid = validate_target_id(machine_id)
        path = self._record_path(tid)
        if not path.is_file():
            sentinel = self.get_sentinel(tid)
            if sentinel is not None:
                if sentinel.authoritative_disposition_dir:
                    ok, reason, _disp = inspect_disposition_readonly(
                        Path(sentinel.authoritative_disposition_dir), tid
                    )
                    if not ok:
                        raise TargetAdmissionError(
                            f"protected target {tid!r} refused before launch: {reason}"
                        )
                raise TargetAdmissionError(
                    f"target {tid!r} is a protected legacy identity and has not been "
                    "re-admitted as an active independent target"
                )
            raise TargetAdmissionError(f"unknown disposable target identity {tid!r}")
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise TargetAdmissionError(
                f"unreadable target registration {path}: {exc}"
            ) from exc
        reg = DisposableTargetRegistration.from_dict(raw)
        if reg.machine_id != tid:
            raise TargetAdmissionError(
                f"registration machine_id mismatch: file {tid!r} contains {reg.machine_id!r}"
            )
        return reg

    def verify_registration_integrity_and_isolation(
        self,
        candidate: DisposableTargetRegistration,
        *,
        allow_same_machine_update: bool = False,
        read_only_recheck: bool = False,
    ) -> EmulatorConfigVerification:
        """Verify digests, emulator config, provenance, and non-aliased storage isolation."""
        candidate.validate_structure()

        # 1. Emulator executable existence, verifier & SHA-256.
        exe_id = canonicalise_host_path(
            candidate.emulator_exe, must_exist=True, refuse_alias=True
        )
        if exe_id.is_dir:
            raise TargetAdmissionError(
                f"emulator_exe is a directory, not a file: {candidate.emulator_exe}"
            )
        verifier = get_emulator_verifier(candidate.emulator_kind)
        verifier.verify_executable(Path(exe_id.canonical_path))
        actual_exe_sha = sha256_file(Path(exe_id.canonical_path))
        if actual_exe_sha.lower() != candidate.emulator_sha256.lower():
            raise TargetAdmissionError(
                f"emulator executable SHA-256 mismatch for {candidate.machine_id!r}: "
                f"got {actual_exe_sha}, expected {candidate.emulator_sha256}"
            )

        # 2. Emulator configuration existence, SHA-256, and structural/storage parse.
        cfg_id = canonicalise_host_path(
            candidate.config_path,
            must_exist=True,
            refuse_alias=True,
            refuse_hard_links=True,
        )
        if cfg_id.is_dir:
            raise TargetAdmissionError(
                f"config_path is a directory, not a file: {candidate.config_path}"
            )
        key_id: CanonicalStorageIdentity | None = None
        if candidate.key_path:
            key_id = canonicalise_host_path(
                candidate.key_path,
                must_exist=True,
                refuse_alias=True,
                refuse_hard_links=True,
            )
        actual_cfg_sha = sha256_file(Path(cfg_id.canonical_path))
        if actual_cfg_sha.lower() != candidate.config_sha256.lower():
            raise TargetAdmissionError(
                f"configuration SHA-256 mismatch for {candidate.machine_id!r}: "
                f"got {actual_cfg_sha}, expected {candidate.config_sha256}"
            )
        cfg_ver = verifier.verify_configuration(Path(cfg_id.canonical_path))

        # 3. Canonicalise candidate writable storage & verify 1-to-1 match with config.
        cand_writable: list[tuple[WritableStorageMount, CanonicalStorageIdentity]] = []
        for mount in candidate.writable_storage:
            ident = canonicalise_host_path(
                mount.path, must_exist=True, scan_nested_links=True, refuse_alias=True
            )
            for prev_mount, prev_ident in cand_writable:
                ov, why = storage_identities_overlap(ident, prev_ident)
                if ov:
                    raise TargetAdmissionError(
                        f"target {candidate.machine_id!r} mounts overlapping/aliased "
                        f"writable storage ({mount.role} vs {prev_mount.role}): {why}"
                    )
            cand_writable.append((mount, ident))

        cfg_writable_ids = [
            canonicalise_host_path(
                p, must_exist=True, scan_nested_links=True, refuse_alias=True
            )
            for p in cfg_ver.writable_paths
        ]
        declared_norms = {ident.norm_key for _, ident in cand_writable}
        extracted_norms = {ident.norm_key for ident in cfg_writable_ids}
        undeclared = sorted(extracted_norms - declared_norms)
        missing_in_cfg = sorted(declared_norms - extracted_norms)
        if undeclared or missing_in_cfg:
            raise TargetAdmissionError(
                f"configuration writable storage mismatch on {candidate.machine_id!r}: "
                f"undeclared_in_registration={undeclared}, missing_from_config={missing_in_cfg}"
            )

        # 4. Canonicalise read-only media & verify SHA-256 + no overlap with writable storage.
        cand_readonly: list[tuple[ReadOnlyMediaRef, CanonicalStorageIdentity]] = []
        for ro in candidate.readonly_storage:
            ro_id = canonicalise_host_path(ro.path, must_exist=True, refuse_alias=True)
            if ro_id.is_dir:
                raise TargetAdmissionError(
                    f"readonly_storage {ro.role!r} must be an immutable media file, got directory {ro.path}"
                )
            if ro.sha256:
                ro_sha = sha256_file(Path(ro_id.canonical_path))
                if ro_sha.lower() != ro.sha256.lower():
                    raise TargetAdmissionError(
                        f"readonly_storage {ro.role!r} SHA-256 mismatch on {candidate.machine_id!r}: "
                        f"got {ro_sha}, expected {ro.sha256}"
                    )
            for m, w_id in cand_writable:
                ov, why = storage_identities_overlap(ro_id, w_id)
                if ov:
                    raise TargetAdmissionError(
                        f"readonly_storage {ro.role!r} overlaps writable_storage {m.role!r}: {why}"
                    )
            cand_readonly.append((ro, ro_id))

        cfg_ro_norms = {
            canonicalise_host_path(p, must_exist=True, refuse_alias=True).norm_key
            for p in cfg_ver.readonly_paths
        }
        decl_ro_norms = {ro_id.norm_key for _, ro_id in cand_readonly}
        undeclared_ro = sorted(cfg_ro_norms - decl_ro_norms)
        if undeclared_ro:
            raise TargetAdmissionError(
                f"configuration references undeclared read-only media on {candidate.machine_id!r}: "
                f"{undeclared_ro}"
            )

        # 5. Authoritative disposition directory must not overlap writable emulator storage.
        disp_id = canonicalise_host_path(
            candidate.authoritative_disposition_dir, must_exist=False, refuse_alias=True
        )
        for m, w_id in cand_writable:
            ov, why = storage_identities_overlap(disp_id, w_id)
            if ov:
                raise TargetAdmissionError(
                    f"authoritative_disposition_dir overlaps writable emulator storage {m.role!r}: {why}"
                )

        # 6. Provenance source paths (when provided on host) must not come from held/other writable trees.
        prov_ids: list[CanonicalStorageIdentity] = []
        for sp in candidate.provenance.source_paths:
            if _is_truly_absolute(sp) and os.path.lexists(sp):
                prov_ids.append(canonicalise_host_path(sp, must_exist=True))

        # 7. Check protected sentinels (including held disposable-amigaos-a4000).
        # Reserved legacy identity and port stay refused even where no held
        # target exists on this host.
        if candidate.machine_id == LEGACY_DISPOSABLE_MACHINE_ID:
            raise TargetAdmissionError(
                f"cannot register reserved/protected target identity {LEGACY_DISPOSABLE_MACHINE_ID!r}"
            )
        if int(candidate.endpoint_port) == LEGACY_DISPOSABLE_PORT:
            raise TargetAdmissionError(
                f"endpoint port {candidate.endpoint_port} conflicts with protected target "
                f"{LEGACY_DISPOSABLE_MACHINE_ID!r}"
            )
        # Host records the candidate's writable storage must never reach.
        protected_records: list[tuple[str, CanonicalStorageIdentity]] = [
            ("the authoritative target registry", canonicalise_host_path(self.root)),
            (
                "the host admission authority anchor",
                canonicalise_host_path(self.authority.anchor_path),
            ),
            (f"{candidate.machine_id!r} configuration", cfg_id),
            (f"{candidate.machine_id!r} disposition records", disp_id),
        ]
        if key_id is not None:
            protected_records.append((f"{candidate.machine_id!r} key", key_id))
        # Other targets' writable storage that must never reach the candidate's records.
        foreign_writable: list[tuple[str, CanonicalStorageIdentity]] = []

        for sentinel in self._sentinels:
            if candidate.machine_id == sentinel.machine_id:
                raise TargetAdmissionError(
                    f"cannot register reserved/protected target identity {sentinel.machine_id!r}"
                )
            if candidate.endpoint_port == sentinel.endpoint_port:
                raise TargetAdmissionError(
                    f"endpoint port {candidate.endpoint_port} conflicts with protected target "
                    f"{sentinel.machine_id!r}"
                )
            sent_disp = canonicalise_host_path(
                sentinel.authoritative_disposition_dir, must_exist=True
            )
            protected_records.append(
                (f"protected target {sentinel.machine_id!r} disposition records", sent_disp)
            )
            ov, why = storage_identities_overlap(disp_id, sent_disp)
            if ov:
                raise TargetAdmissionError(
                    f"authoritative_disposition_dir conflicts with protected target "
                    f"{sentinel.machine_id!r}: {why}"
                )
            for sent_cfg_path in sentinel.config_paths:
                sent_cfg = canonicalise_host_path(sent_cfg_path, must_exist=True)
                protected_records.append(
                    (f"protected target {sentinel.machine_id!r} configuration", sent_cfg)
                )
                ov, why = storage_identities_overlap(cfg_id, sent_cfg)
                if ov:
                    raise TargetAdmissionError(
                        f"config_path aliases protected target {sentinel.machine_id!r}: {why}"
                    )
            for wp in sentinel.writable_paths:
                sent_w = canonicalise_host_path(wp, must_exist=True)
                foreign_writable.append(
                    (f"protected target {sentinel.machine_id!r} writable storage", sent_w)
                )
                for m, w_id in cand_writable:
                    ov, why = storage_identities_overlap(w_id, sent_w)
                    if ov:
                        raise TargetAdmissionError(
                            f"writable storage {m.role!r} aliases/overlaps protected target "
                            f"{sentinel.machine_id!r}: {why}"
                        )
                for p_id in prov_ids:
                    ov, why = storage_identities_overlap(p_id, sent_w)
                    if ov:
                        raise TargetAdmissionError(
                            f"provisioning provenance source aliases protected/held target "
                            f"{sentinel.machine_id!r}: {why}"
                        )

        # 8. Check against all other registered targets in the registry.
        for other in self.list_registrations():
            if other.machine_id == candidate.machine_id:
                if not allow_same_machine_update and not read_only_recheck:
                    raise TargetAdmissionError(
                        f"conflicting target identity: {candidate.machine_id!r} is already registered"
                    )
                other_disp_id = canonicalise_host_path(
                    other.authoritative_disposition_dir, must_exist=False
                )
                if disp_id.norm_key != other_disp_id.norm_key:
                    raise TargetAdmissionError(
                        f"refusing change of authoritative_disposition_dir for {candidate.machine_id!r} "
                        f"(existing={other.authoritative_disposition_dir!r}, "
                        f"proposed={candidate.authoritative_disposition_dir!r})"
                    )
                if not read_only_recheck:
                    # Updating an existing registration must never alter a held target!
                    ok, reason, _disp = inspect_disposition_readonly(
                        Path(other.authoritative_disposition_dir), other.machine_id
                    )
                    if not ok:
                        raise TargetAdmissionError(
                            f"refusing registration modification for held target "
                            f"{candidate.machine_id!r}: {reason}"
                        )
                continue

            if int(other.endpoint_port) == int(candidate.endpoint_port):
                raise TargetAdmissionError(
                    f"endpoint port {candidate.endpoint_port} already registered to "
                    f"{other.machine_id!r}"
                )
            other_disp = canonicalise_host_path(
                other.authoritative_disposition_dir, must_exist=False
            )
            protected_records.append(
                (f"registered target {other.machine_id!r} disposition records", other_disp)
            )
            ov, why = storage_identities_overlap(disp_id, other_disp)
            if ov:
                raise TargetAdmissionError(
                    f"authoritative_disposition_dir overlaps registered target "
                    f"{other.machine_id!r}: {why}"
                )
            try:
                other_cfg = canonicalise_host_path(other.config_path, must_exist=True)
            except TargetAdmissionError as exc:
                raise TargetAdmissionError(
                    f"storage boundary of registered target {other.machine_id!r} is "
                    f"unverifiable: {exc}"
                ) from exc
            protected_records.append(
                (f"registered target {other.machine_id!r} configuration", other_cfg)
            )
            ov, why = storage_identities_overlap(cfg_id, other_cfg)
            if ov:
                raise TargetAdmissionError(
                    f"config_path aliases registered target {other.machine_id!r}: {why}"
                )
            if other.key_path:
                protected_records.append(
                    (
                        f"registered target {other.machine_id!r} key",
                        canonicalise_host_path(other.key_path, must_exist=False),
                    )
                )

            other_writable_ids: list[tuple[WritableStorageMount, CanonicalStorageIdentity]] = []
            for om in other.writable_storage:
                try:
                    ow_id = canonicalise_host_path(om.path, must_exist=True)
                except TargetAdmissionError as exc:
                    raise TargetAdmissionError(
                        f"storage boundary of registered target {other.machine_id!r} is "
                        f"unverifiable: {exc}"
                    ) from exc
                other_writable_ids.append((om, ow_id))
                foreign_writable.append(
                    (f"registered target {other.machine_id!r} writable storage {om.role!r}", ow_id)
                )

            for m, w_id in cand_writable:
                for om, ow_id in other_writable_ids:
                    ov, why = storage_identities_overlap(w_id, ow_id)
                    if ov:
                        raise TargetAdmissionError(
                            f"writable storage {m.role!r} on {candidate.machine_id!r} "
                            f"shares/aliases {om.role!r} on {other.machine_id!r}: {why}"
                        )
                for oro in other.readonly_storage:
                    if os.path.lexists(oro.path):
                        oro_id = canonicalise_host_path(oro.path, must_exist=True)
                        ov, why = storage_identities_overlap(w_id, oro_id)
                        if ov:
                            raise TargetAdmissionError(
                                f"writable storage {m.role!r} overlaps read-only media "
                                f"of {other.machine_id!r}: {why}"
                            )

            for ro, ro_id in cand_readonly:
                for om, ow_id in other_writable_ids:
                    ov, why = storage_identities_overlap(ro_id, ow_id)
                    if ov:
                        raise TargetAdmissionError(
                            f"readonly_storage {ro.role!r} overlaps writable storage "
                            f"{om.role!r} of {other.machine_id!r}: {why}"
                        )

            for p_id in prov_ids:
                for om, ow_id in other_writable_ids:
                    ov, why = storage_identities_overlap(p_id, ow_id)
                    if ov:
                        raise TargetAdmissionError(
                            f"provisioning provenance source overlaps writable storage "
                            f"{om.role!r} of {other.machine_id!r}: {why}"
                        )

        # 9. Writable storage must never reach configuration, key, registry,
        # authority or disposition records (the candidate's own or anyone else's).
        for m, w_id in cand_writable:
            for label, rec_id in protected_records:
                ov, why = storage_identities_overlap(w_id, rec_id)
                if ov:
                    raise TargetAdmissionError(
                        f"writable storage {m.role!r} on {candidate.machine_id!r} "
                        f"overlaps {label}: {why}"
                    )
        own_records = [
            (f"{candidate.machine_id!r} configuration", cfg_id),
            (f"{candidate.machine_id!r} disposition records", disp_id),
        ]
        if key_id is not None:
            own_records.append((f"{candidate.machine_id!r} key", key_id))
        for f_label, f_id in foreign_writable:
            for label, rec_id in own_records:
                ov, why = storage_identities_overlap(f_id, rec_id)
                if ov:
                    raise TargetAdmissionError(
                        f"{label} lies within {f_label}: {why}"
                    )

        return cfg_ver

    def register(
        self,
        registration: DisposableTargetRegistration,
        *,
        allow_update: bool = False,
    ) -> DisposableTargetRegistration:
        """Verify, durably initialise disposition, then persist a registration.

        A first-time registration writes the authoritative CLEAN record with its
        registration binding before the registration itself, into a disposition
        directory that holds no prior state. An update keeps the existing
        initialisation and requires that state to be intact and admissible.
        """
        self.verify_registration_integrity_and_isolation(
            registration, allow_same_machine_update=allow_update
        )
        path = self._record_path(registration.machine_id)
        if path.is_file():
            existing = self.load(registration.machine_id)
            ok, reason, _disp = inspect_registered_disposition(
                existing, registry_root=self.root
            )
            if not ok:
                raise TargetAdmissionError(
                    f"refusing registration update for {registration.machine_id!r}: {reason}"
                )
            registration = replace(
                registration,
                registered_at=existing.registered_at,
                disposition_initialised_at=existing.disposition_initialised_at,
            )
        else:
            registration = replace(
                registration,
                disposition_initialised_at=self._initialise_disposition(registration),
            )
        self.targets_dir.mkdir(parents=True, exist_ok=True)
        try:
            atomic_write_json(path, registration.to_dict())
        except OSError as exc:
            raise TargetAdmissionError(
                f"failed to persist target registration {path}: {exc}"
            ) from exc
        return registration

    def _initialise_disposition(self, registration: DisposableTargetRegistration) -> str:
        root = Path(
            canonicalise_host_path(
                registration.authoritative_disposition_dir,
                must_exist=False,
                refuse_alias=True,
            ).canonical_path
        )
        if root.exists():
            if not root.is_dir():
                raise TargetAdmissionError(
                    f"authoritative_disposition_dir {root} exists and is not a directory"
                )
            if any(root.iterdir()):
                raise TargetAdmissionError(
                    f"authoritative_disposition_dir {root} already holds disposition "
                    "state; registration never adopts or resets existing state"
                )
        initialised_at = _utc_now()
        record = TargetRecord(
            target_id=registration.machine_id,
            reason="initialised at registration",
            registration_binding=registration_binding_for(
                registration, registry_root=self.root, initialised_at=initialised_at
            ),
        )
        try:
            for sub in ("targets", "in_progress", "runs", "recovery"):
                (root / sub).mkdir(parents=True, exist_ok=True)
            target_file = root / "targets" / f"{registration.machine_id}.json"
            atomic_write_json(target_file, record.to_dict())
        except OSError as exc:
            raise TargetAdmissionError(
                f"failed to initialise authoritative disposition for "
                f"{registration.machine_id!r} at {root}: {exc}"
            ) from exc
        return initialised_at


def verify_no_state_dir_bypass(
    registration: DisposableTargetRegistration,
    requested_state_dir: str | Path | None,
) -> Path:
    """Ensure ``requested_state_dir`` (if supplied) cannot replace the machine's authoritative store."""
    auth_id = canonicalise_host_path(
        registration.authoritative_disposition_dir, must_exist=False
    )
    if requested_state_dir is not None and str(requested_state_dir).strip():
        req_raw = Path(str(requested_state_dir)).resolve()
        req_id = canonicalise_host_path(str(req_raw), must_exist=False)
        if req_id.norm_key != auth_id.norm_key:
            ok, reason, disp = inspect_disposition_readonly(
                Path(auth_id.canonical_path), registration.machine_id
            )
            raise TargetAdmissionError(
                f"disposition bypass refused for {registration.machine_id!r}: "
                f"requested state_dir {str(requested_state_dir)!r} does not match "
                f"registered authoritative_disposition_dir {auth_id.canonical_path!r} "
                f"(authoritative_disposition={disp.value}, admissible={ok}, detail={reason})"
            )
    return Path(auth_id.canonical_path)


@dataclass(frozen=True)
class PrelaunchAdmissionReceipt:
    registration: DisposableTargetRegistration
    objective_grant: ObjectiveAuthorisationGrant
    authoritative_disposition_dir: Path
    config_verification: EmulatorConfigVerification


def verify_prelaunch_target_admission(
    registry: DisposableTargetRegistry,
    *,
    machine_id: str,
    objective_id: str | None,
    requested_state_dir: str | Path | None = None,
    requested_host: str | None = None,
    requested_port: int | None = None,
) -> PrelaunchAdmissionReceipt:
    """Fail-closed pre-launch gate before any emulator process is spawned."""
    reg = registry.load(machine_id)
    auth_disp = verify_no_state_dir_bypass(reg, requested_state_dir)

    # Check disposition BEFORE launch without mutating held stores; strict, so
    # missing or relocated established state is never treated as CLEAN.
    ok, reason, _disp = inspect_registered_disposition(reg, registry_root=registry.root)
    if not ok:
        raise TargetAdmissionError(
            f"pre-launch admission refused for {reg.machine_id!r}: {reason}"
        )

    if requested_host is not None:
        norm_req = normalise_loopback_host(requested_host)
        if norm_req != normalise_loopback_host(reg.endpoint_host):
            raise TargetAdmissionError(
                f"endpoint host mismatch for {reg.machine_id!r}: "
                f"got {requested_host!r}, registered {reg.endpoint_host!r}"
            )
    if requested_port is not None and int(requested_port) != int(reg.endpoint_port):
        raise TargetAdmissionError(
            f"endpoint port mismatch for {reg.machine_id!r}: "
            f"got {requested_port}, registered {reg.endpoint_port}"
        )

    grant = reg.find_objective_grant(objective_id)
    cfg_ver = registry.verify_registration_integrity_and_isolation(
        reg, read_only_recheck=True
    )

    # Verify the authoritative disposition store is actually writable for run/taint records.
    try:
        store = DispositionStore(auth_disp)
        store.detect_incomplete()
        check_disposition(store, reg.machine_id)
    except (OSError, CorruptStateError, AdmissionError) as exc:
        raise TargetAdmissionError(
            f"authoritative disposition verification failed for {reg.machine_id!r}: {exc}"
        ) from exc

    # Verify permitted loopback endpoint is currently free (never kill existing listeners).
    if not session_plat.SUPPORTED:
        raise TargetAdmissionError(
            "managed sessions and endpoint listener verification require Windows or Linux"
        )
    view = session_plat.listener_view(reg.endpoint_port)
    if not view.complete:
        raise TargetAdmissionError(
            f"cannot verify TCP listeners on port {reg.endpoint_port}; failing closed"
        )
    if view.listener_count or session_plat.endpoint_accepting(
        reg.endpoint_host, reg.endpoint_port
    ):
        raise TargetAdmissionError(
            f"endpoint {reg.endpoint_host}:{reg.endpoint_port} is already occupied "
            f"by pid(s) {sorted(view.pids)}; refusing launch"
        )

    return PrelaunchAdmissionReceipt(
        registration=reg,
        objective_grant=grant,
        authoritative_disposition_dir=auth_disp,
        config_verification=cfg_ver,
    )


@dataclass(frozen=True)
class LiveSessionAdmissionReceipt:
    registration: DisposableTargetRegistration
    objective_grant: ObjectiveAuthorisationGrant
    authoritative_disposition_dir: Path
    session_id: str
    session_pid: int
    session_creation_token: str
    session_record: dict[str, Any]
    process_cmdline_detail: str


def verify_live_session_target_admission(
    registry: DisposableTargetRegistry,
    *,
    machine_id: str,
    objective_id: str | None = None,
    requested_state_dir: str | Path | None = None,
    requested_host: str | None = None,
    requested_port: int | None = None,
    adapter_name: str | None = None,
    allow_active_self_lock: bool = False,
) -> LiveSessionAdmissionReceipt:
    """Fail-closed pre-contact gate inside a running ``ManagedSession``."""
    reg = registry.load(machine_id)
    auth_disp = verify_no_state_dir_bypass(reg, requested_state_dir)

    if adapter_name and adapter_name not in set(reg.permitted_adapters):
        raise TargetAdmissionError(
            f"adapter {adapter_name!r} is not permitted for target {reg.machine_id!r} "
            f"(permitted: {list(reg.permitted_adapters)})"
        )

    if requested_host is not None:
        norm_req = normalise_loopback_host(requested_host)
        if norm_req != normalise_loopback_host(reg.endpoint_host):
            raise TargetAdmissionError(
                f"endpoint host {requested_host!r} does not match registered "
                f"{reg.endpoint_host!r} for {reg.machine_id!r}"
            )
    if requested_port is not None and int(requested_port) != int(reg.endpoint_port):
        raise TargetAdmissionError(
            f"endpoint port {requested_port} does not match registered "
            f"{reg.endpoint_port} for {reg.machine_id!r}"
        )

    # Check disposition (allowing our own current-process lock if called mid-run,
    # including Stage 8 post-cleanup final observation for the same active run_id).
    # The record must exist and carry this registration's binding either way.
    ok, reason, _disp = inspect_registered_disposition(
        reg,
        registry_root=registry.root,
        allow_active_self_lock=allow_active_self_lock,
    )
    if not ok:
        raise TargetAdmissionError(
            f"target {reg.machine_id!r} blocked before contact: {reason}"
        )

    # Re-verify digests & storage isolation (catches post-registration tampering/aliases).
    registry.verify_registration_integrity_and_isolation(
        reg, read_only_recheck=True
    )

    # Require live ManagedSession owning the exact registered endpoint.
    try:
        session_record = require_managed_session(reg.endpoint)
    except SessionRefused as exc:
        raise TargetAdmissionError(
            f"managed session verification failed for {reg.machine_id!r}: {exc}"
        ) from exc

    meta = session_record.get("metadata") or {}
    rec_machine = str(meta.get("machine_id") or "").strip()
    if rec_machine != reg.machine_id:
        raise TargetAdmissionError(
            f"managed session target identity mismatch: session belongs to "
            f"{rec_machine or '(unregistered)'!r}, requested {reg.machine_id!r}"
        )
    rec_cfg_sha = str(meta.get("config_sha256") or "").strip().lower()
    if rec_cfg_sha != reg.config_sha256.lower():
        raise TargetAdmissionError(
            f"managed session config_sha256 {rec_cfg_sha!r} does not match "
            f"registered {reg.config_sha256!r}"
        )
    rec_exe_sha = str(meta.get("emulator_sha256") or "").strip().lower()
    if rec_exe_sha != reg.emulator_sha256.lower():
        raise TargetAdmissionError(
            f"managed session emulator_sha256 {rec_exe_sha!r} does not match "
            f"registered {reg.emulator_sha256!r}"
        )

    rec_objective = str(meta.get("objective_id") or "").strip()
    effective_objective = (objective_id or os.environ.get(ACTIVE_OBJECTIVE_ENV) or rec_objective).strip()
    if not effective_objective:
        raise TargetAdmissionError(
            f"missing objective authorisation in managed session for {reg.machine_id!r}"
        )
    if rec_objective and effective_objective != rec_objective:
        raise TargetAdmissionError(
            f"objective mismatch: session authorised for {rec_objective!r}, "
            f"requested {effective_objective!r}"
        )
    grant = reg.find_objective_grant(effective_objective)

    # Verify live OS process command line matches registered executable and config!
    pid = int(session_record["process"]["pid"])
    creation_token = str(session_record["process"]["creation_token"])
    verifier = get_emulator_verifier(reg.emulator_kind)
    proc_ok, proc_detail = verifier.verify_live_process(
        pid=pid,
        expected_exe=Path(reg.emulator_exe),
        expected_config=Path(reg.config_path),
    )
    if not proc_ok:
        raise TargetAdmissionError(
            f"live emulator process verification failed for {reg.machine_id!r} "
            f"(pid={pid}): {proc_detail}"
        )

    return LiveSessionAdmissionReceipt(
        registration=reg,
        objective_grant=grant,
        authoritative_disposition_dir=auth_disp,
        session_id=str(session_record["session_id"]),
        session_pid=pid,
        session_creation_token=creation_token,
        session_record=session_record,
        process_cmdline_detail=proc_detail,
    )
