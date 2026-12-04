"""Restricted admission for a verified isolated AmiGent candidate (Increment 4).

Admits only a specifically verified candidate launched under a *currently*
validated isolation boundary (R47) with reproducible candidate identity (R48).
Does not enable arbitrary subprocess commands, unrestricted MCP forwarding, or
production runtime selection. Physical contact remains prohibited.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .isolation_boundary import (
    require_current_isolation,
    require_subprocess_in_net_ns,
)
from .stdio import (
    DEFAULT_MAX_TRANSPORT_BYTES,
    StdioMcpExchange,
    StdioProcessTransport,
)

# Private seal: only open_isolated_amigent_stdio_exchange may construct.
_ISOLATED_SEAL = object()

PINNED_CANDIDATE_REVISION = "f3990b6bcb1c08155da50701eea488d9ecf748ff"
# git rev-parse f3990b6bcb1c08155da50701eea488d9ecf748ff^{tree}
PINNED_CANDIDATE_TREE = "3e37e1706c217ed3ee941e4b5e873015d5978423"
# sha256 over sorted (relpath, sha256(file)) for <candidate>/src (no __pycache__)
# Digest of a clean `git archive` of the pin (excludes __pycache__, egg-info).
PINNED_CANDIDATE_SRC_DIGEST = (
    "26752f2e0d570f35d2ca7f8148d16575afc0034ffb8d061a145b52d5aa0edd1c"
)

EXPECTED_INTERSECTION_TOOLS = frozenset({
    "amiga_baseline",
    "amiga_list",
    "amiga_screen_text",
    "amiga_tasks",
    "amiga_loaded",
    "amiga_notes",
    "amiga_installs",
})

REQUIRED_ENV = {
    "AMIGENT_TESTING": "1",
    "AMIGENT_READ_ONLY": "1",
}
PROTECTED_ENV_KEYS = frozenset({
    "AMIGENT_TESTING",
    "AMIGENT_READ_ONLY",
    "PYTHONPATH",
    "PYTHONHOME",
    "VIRTUAL_ENV",
    "XDG_CONFIG_HOME",
    "AMIGENT_HOST",
    "AMIGENT_SCREEN_PORT",
    "AMIGENT_CTL_PORT",
    "AMIGENT_KEY",
    "AMIGENT_NO_UPDATE_CHECK",
    "AMIGENT_CONFIG",
    "ATEST_ALLOW_PRODUCTION_ROSTER",
})

# Keys that select another interpreter / import / production config if present.
FORBIDDEN_ENV_KEYS = frozenset({
    "PYTHONHOME",
    "VIRTUAL_ENV",
    "AMIGENT_CONFIG",
    "ATEST_ALLOW_PRODUCTION_ROSTER",
})


def _load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise PermissionError(f"admission record must be a JSON object: {path}")
    return data


def compute_src_content_digest(amigent_src: str | Path) -> str:
    """Reproducible digest of ``<src>/`` tree (excludes ``__pycache__`` / ``.pyc``).

    Missing or unreadable trees raise ``PermissionError`` (fail closed).
    """
    root = Path(amigent_src) / "src"
    if not root.is_dir():
        raise PermissionError(f"candidate src tree missing: {root}")
    digest = hashlib.sha256()
    try:
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            if "__pycache__" in path.parts or path.name.endswith(".pyc"):
                continue
            if any(part.endswith(".egg-info") for part in path.parts):
                continue
            rel = path.relative_to(root).as_posix()
            digest.update(rel.encode("utf-8"))
            digest.update(b"\0")
            try:
                digest.update(hashlib.sha256(path.read_bytes()).digest())
            except OSError as e:
                raise PermissionError(
                    f"candidate src unreadable: {path}: {e}"
                ) from e
    except PermissionError:
        raise
    except OSError as e:
        raise PermissionError(f"candidate src tree unreadable: {root}: {e}") from e
    return digest.hexdigest()


def require_live_candidate_digest(
    amigent_src: str | Path,
    *,
    identity_digest: str | None = None,
) -> str:
    """Compute live digest and refuse unless it matches the fixed pin (and record)."""
    digest = compute_src_content_digest(amigent_src)
    if digest != PINNED_CANDIDATE_SRC_DIGEST:
        raise PermissionError(
            "isolated AmiGent admission refused: live src tree does not match "
            "pinned digest (missing/changed source is not admitted)"
        )
    if identity_digest is not None and digest != identity_digest:
        raise PermissionError(
            "isolated AmiGent admission refused: live src_content_digest mismatch "
            "versus identity record"
        )
    return digest


def validate_isolation_evidence(record: Mapping[str, Any]) -> None:
    """Static checks on recorded evidence; live namespace match is separate."""
    if record.get("enforced_non_loopback_block") is not True:
        raise PermissionError(
            "isolated AmiGent admission refused: isolation evidence must record "
            "enforced_non_loopback_block=true (confirmation flags alone are insufficient)"
        )
    gate = record.get("gate_result")
    if gate is not None and gate != "pass":
        raise PermissionError(
            f"isolated AmiGent admission refused: isolation gate_result={gate!r}"
        )
    if record.get("confirmation_flag_only") is True:
        raise PermissionError(
            "isolated AmiGent admission refused: confirmation_flag_only evidence "
            "is not enforced isolation"
        )
    check = record.get("runtime_boundary_check")
    if not isinstance(check, dict) or check.get("ok") is not True:
        raise PermissionError(
            "isolated AmiGent admission refused: runtime_boundary_check with ok=true "
            "required (historical isolation JSON alone is insufficient)"
        )
    if check.get("windows_cmd_blocked") is not True:
        raise PermissionError(
            "isolated AmiGent admission refused: windows_cmd_blocked must be true "
            "in runtime_boundary_check"
        )
    if not check.get("net_ns"):
        raise PermissionError(
            "isolated AmiGent admission refused: runtime_boundary_check.net_ns required"
        )


def validate_candidate_identity(record: Mapping[str, Any]) -> None:
    """Refuse unless identity matches the fixed pin + reproducible source digest.

    The accepted revision cannot be substituted via factory arguments; callers
    always validate against ``PINNED_CANDIDATE_REVISION`` /
    ``PINNED_CANDIDATE_TREE`` / ``PINNED_CANDIDATE_SRC_DIGEST``.
    """
    rev = record.get("source_revision")
    if rev != PINNED_CANDIDATE_REVISION:
        raise PermissionError(
            f"isolated AmiGent admission refused: source_revision {rev!r} != "
            f"pinned {PINNED_CANDIDATE_REVISION!r}"
        )
    tree = record.get("source_tree")
    if tree != PINNED_CANDIDATE_TREE:
        raise PermissionError(
            f"isolated AmiGent admission refused: source_tree {tree!r} != "
            f"pinned tree {PINNED_CANDIDATE_TREE!r}"
        )
    digest = record.get("src_content_digest")
    if digest != PINNED_CANDIDATE_SRC_DIGEST:
        raise PermissionError(
            "isolated AmiGent admission refused: src_content_digest does not match "
            "pinned archive contents (pin/clean status files alone are insufficient)"
        )
    if record.get("source_status") != "clean":
        raise PermissionError(
            "isolated AmiGent admission refused: candidate source_status must be clean"
        )
    if record.get("has_amiga_baseline") is not True:
        raise PermissionError(
            "isolated AmiGent admission refused: has_amiga_baseline not established"
        )
    tools = set(record.get("intersection_tools") or [])
    if tools != EXPECTED_INTERSECTION_TOOLS:
        raise PermissionError(
            "isolated AmiGent admission refused: intersection_tools must be exactly "
            f"{sorted(EXPECTED_INTERSECTION_TOOLS)}, got {sorted(tools)}"
        )
    exe = record.get("executable") or record.get("candidate_python")
    if not isinstance(exe, str) or not exe.strip():
        raise PermissionError(
            "isolated AmiGent admission refused: candidate executable missing"
        )
    pkg = record.get("package_file")
    if not isinstance(pkg, str) or not pkg.strip():
        raise PermissionError(
            "isolated AmiGent admission refused: package_file missing"
        )
    # Interpreter path must locate the same package tree as package_file.
    pkg_path = Path(pkg).resolve()
    try:
        # .../src/amigent/__init__.py
        if pkg_path.name != "__init__.py" or pkg_path.parent.name != "amigent":
            raise PermissionError(
                "isolated AmiGent admission refused: package_file is not "
                "amigent/__init__.py"
            )
    except PermissionError:
        raise


def expected_isolated_command(identity: Mapping[str, Any]) -> list[str]:
    exe = identity.get("executable") or identity.get("candidate_python")
    assert isinstance(exe, str)
    return [exe, "-m", "amigent.server"]


def _resolved_candidate_interpreter(identity: Mapping[str, Any]) -> Path:
    exe = identity.get("executable") or identity.get("candidate_python")
    if not isinstance(exe, str) or not exe.strip():
        raise PermissionError(
            "isolated AmiGent admission refused: candidate executable missing"
        )
    return Path(exe).expanduser().resolve()


def validate_isolated_amigent_launch(
    command: Sequence[str],
    env: Mapping[str, str] | None,
    *,
    identity: Mapping[str, Any],
    isolation: Mapping[str, Any],
    live_boundary: Mapping[str, Any] | None = None,
    expected_xdg_config_home: str | Path | None = None,
) -> dict[str, Any]:
    """Refuse launch unless identity, current isolation and controlled env match."""
    validate_isolation_evidence(isolation)
    validate_candidate_identity(identity)
    live = dict(live_boundary) if live_boundary is not None else require_current_isolation(
        recorded=dict(isolation)
    )
    expected = expected_isolated_command(identity)
    if list(command) != expected:
        raise PermissionError(
            "isolated AmiGent admission refused: command does not match verified "
            "candidate interpreter -m amigent.server"
        )
    verified_exe = _resolved_candidate_interpreter(identity)
    try:
        cmd_exe = Path(command[0]).expanduser().resolve()
    except OSError as e:
        raise PermissionError(
            f"isolated AmiGent admission refused: cannot resolve interpreter: {e}"
        ) from e
    if cmd_exe != verified_exe:
        raise PermissionError(
            "isolated AmiGent admission refused: launch interpreter does not match "
            "verified candidate executable"
        )
    candidate_py = identity.get("candidate_python")
    if isinstance(candidate_py, str) and candidate_py.strip():
        if Path(candidate_py).expanduser().resolve() != verified_exe:
            raise PermissionError(
                "isolated AmiGent admission refused: candidate_python and executable "
                "disagree"
            )
    if env is None:
        raise PermissionError(
            "isolated AmiGent admission refused: controlled environment required "
            "(cannot inherit production env)"
        )
    for key, value in REQUIRED_ENV.items():
        if env.get(key) != value:
            raise PermissionError(
                f"isolated AmiGent admission refused: {key} must be {value!r}"
            )
    for key in FORBIDDEN_ENV_KEYS:
        if key in env and env.get(key) not in (None, ""):
            raise PermissionError(
                f"isolated AmiGent admission refused: {key} must not select another "
                "runtime or production configuration"
            )
    host = env.get("AMIGENT_HOST", "")
    if host not in {"127.0.0.1", "::1", "localhost"}:
        raise PermissionError(
            "isolated AmiGent admission refused: AMIGENT_HOST must be loopback"
        )
    xdg = env.get("XDG_CONFIG_HOME")
    if not xdg:
        raise PermissionError(
            "isolated AmiGent admission refused: XDG_CONFIG_HOME required"
        )
    if expected_xdg_config_home is not None:
        if Path(xdg).resolve() != Path(expected_xdg_config_home).resolve():
            raise PermissionError(
                "isolated AmiGent admission refused: XDG_CONFIG_HOME does not match "
                "the dedicated candidate configuration directory"
            )
    pythonpath = env.get("PYTHONPATH", "")
    package_file = str(identity.get("package_file") or "")
    pkg_path = Path(package_file).resolve()
    ok_path = False
    for part in pythonpath.split(os.pathsep):
        if not part:
            continue
        try:
            pkg_path.relative_to(Path(part).resolve())
            ok_path = True
            break
        except (ValueError, OSError):
            continue
    if not ok_path:
        raise PermissionError(
            "isolated AmiGent admission refused: PYTHONPATH does not "
            "contain the verified candidate package location"
        )
    # PYTHONPATH must be exactly the candidate src (no production path prepend).
    expected_src = str(pkg_path.parent.parent.resolve())
    path_parts = [p for p in pythonpath.split(os.pathsep) if p]
    if path_parts != [expected_src]:
        raise PermissionError(
            "isolated AmiGent admission refused: PYTHONPATH must be exactly the "
            "verified candidate src directory"
        )
    return live


def build_isolated_amigent_env(
    *,
    identity: Mapping[str, Any],
    xdg_config_home: str | Path,
    screen_port: int,
    ctl_port: int,
    key: str,
    host: str = "127.0.0.1",
    extra: Mapping[str, str] | None = None,
    no_update_check: bool = True,
) -> dict[str, str]:
    """Build a controlled environment for the admitted candidate.

    Protected keys cannot be overridden by ``extra``. Forbidden runtime/config
    selectors are stripped even if present in ``extra``.
    """
    package_file = Path(str(identity["package_file"])).resolve()
    src = str(package_file.parent.parent)
    env: dict[str, str] = {
        "PYTHONPATH": src,
        "XDG_CONFIG_HOME": str(Path(xdg_config_home)),
        "AMIGENT_HOST": host,
        "AMIGENT_SCREEN_PORT": str(screen_port),
        "AMIGENT_CTL_PORT": str(ctl_port),
        "AMIGENT_KEY": key,
        "AMIGENT_TESTING": "1",
        "AMIGENT_READ_ONLY": "1",
    }
    if no_update_check:
        env["AMIGENT_NO_UPDATE_CHECK"] = "1"
    if extra:
        for k, v in dict(extra).items():
            if k in PROTECTED_ENV_KEYS or k in FORBIDDEN_ENV_KEYS:
                continue
            env[k] = v
    # Re-assert protected values after extra merge; drop forbidden selectors.
    for forbidden in FORBIDDEN_ENV_KEYS:
        env.pop(forbidden, None)
    env["PYTHONPATH"] = src
    env["AMIGENT_TESTING"] = "1"
    env["AMIGENT_READ_ONLY"] = "1"
    env["XDG_CONFIG_HOME"] = str(Path(xdg_config_home))
    env["AMIGENT_HOST"] = host
    env["AMIGENT_SCREEN_PORT"] = str(screen_port)
    env["AMIGENT_CTL_PORT"] = str(ctl_port)
    env["AMIGENT_KEY"] = key
    if no_update_check:
        env["AMIGENT_NO_UPDATE_CHECK"] = "1"
    return env


@dataclass
class AuthorisedIsolatedAmiGentExchange(StdioMcpExchange):
    """Authorised Increment 4 isolated-candidate exchange — factory only."""

    _seal: object = field(default=None, repr=False, compare=False)
    _identity: dict[str, Any] = field(default_factory=dict, repr=False)
    _isolation: dict[str, Any] = field(default_factory=dict, repr=False)
    _live_boundary: dict[str, Any] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        if self._seal is not _ISOLATED_SEAL:
            raise PermissionError(
                "AuthorisedIsolatedAmiGentExchange requires "
                "open_isolated_amigent_stdio_exchange; forged construction is refused"
            )
        expected_xdg = (self.transport.env or {}).get("XDG_CONFIG_HOME")
        self._live_boundary = validate_isolated_amigent_launch(
            self.transport.command,
            self.transport.env,
            identity=self._identity,
            isolation=self._isolation,
            live_boundary=self._live_boundary or None,
            expected_xdg_config_home=expected_xdg,
        )

    @property
    def authorised_isolated_amigent(self) -> bool:
        try:
            validate_isolated_amigent_launch(
                self.transport.command,
                self.transport.env,
                identity=self._identity,
                isolation=self._isolation,
            )
        except PermissionError:
            return False
        return self._seal is _ISOLATED_SEAL

    @property
    def candidate_identity(self) -> dict[str, Any]:
        return dict(self._identity)

    @property
    def isolation_evidence(self) -> dict[str, Any]:
        return dict(self._isolation)

    def start(self) -> None:
        # Revalidate current boundary immediately before launch.
        live = require_current_isolation(recorded=self._isolation)
        self._live_boundary = live
        validate_isolated_amigent_launch(
            self.transport.command,
            self.transport.env,
            identity=self._identity,
            isolation=self._isolation,
            live_boundary=live,
        )
        super().start()
        proc = getattr(self.transport, "_proc", None)
        pid = getattr(proc, "pid", None) if proc is not None else None
        if pid is None:
            raise PermissionError(
                "isolated AmiGent admission refused: provider pid unavailable "
                "after start"
            )
        require_subprocess_in_net_ns(int(pid), str(live["net_ns"]))


def is_authorised_isolated_amigent_exchange(exchange: Any) -> bool:
    return isinstance(exchange, AuthorisedIsolatedAmiGentExchange) and bool(
        getattr(exchange, "authorised_isolated_amigent", False)
    )


def open_isolated_amigent_stdio_exchange(
    *,
    identity_path: str | Path,
    isolation_path: str | Path,
    xdg_config_home: str | Path,
    screen_port: int,
    ctl_port: int,
    key: str,
    host: str = "127.0.0.1",
    env_extra: Mapping[str, str] | None = None,
    no_update_check: bool = True,
    max_message_bytes: int = DEFAULT_MAX_TRANSPORT_BYTES,
    max_stderr_bytes: int = 64_000,
    startup_timeout: float = 30.0,
    send_timeout: float = 60.0,
    shutdown_timeout: float = 10.0,
    start: bool = True,
) -> AuthorisedIsolatedAmiGentExchange:
    """Authorised Increment 4 path: verified isolated AmiGent candidate only.

    The pinned revision is fixed in this module; there is no ``expected_revision``
    factory argument. Live isolation is revalidated here and again at ``start()``.
    """
    identity = _load_json(Path(identity_path))
    isolation = _load_json(Path(isolation_path))
    # Live boundary first — refuse historical JSON outside the current namespace.
    live = require_current_isolation(recorded=isolation)
    validate_isolation_evidence(isolation)
    validate_candidate_identity(identity)
    # Fail closed: missing/unreadable/changed source refuses admission.
    package_file = Path(str(identity["package_file"])).resolve()
    amigent_src = package_file.parent.parent.parent  # .../src/amigent/__init__ → root
    require_live_candidate_digest(
        amigent_src,
        identity_digest=str(identity.get("src_content_digest") or "") or None,
    )
    command = expected_isolated_command(identity)
    env = build_isolated_amigent_env(
        identity=identity,
        xdg_config_home=xdg_config_home,
        screen_port=screen_port,
        ctl_port=ctl_port,
        key=key,
        host=host,
        extra=env_extra,
        no_update_check=no_update_check,
    )
    validate_isolated_amigent_launch(
        command,
        env,
        identity=identity,
        isolation=isolation,
        live_boundary=live,
        expected_xdg_config_home=xdg_config_home,
    )
    transport = StdioProcessTransport(
        command=command,
        env=env,
        max_message_bytes=max_message_bytes,
        max_stderr_bytes=max_stderr_bytes,
        startup_timeout=startup_timeout,
        send_timeout=send_timeout,
        shutdown_timeout=shutdown_timeout,
    )
    exchange = AuthorisedIsolatedAmiGentExchange(
        transport=transport,
        _seal=_ISOLATED_SEAL,
        _identity=dict(identity),
        _isolation=dict(isolation),
        _live_boundary=dict(live),
    )
    if start:
        exchange.start()
    return exchange


__all__ = [
    "AuthorisedIsolatedAmiGentExchange",
    "EXPECTED_INTERSECTION_TOOLS",
    "FORBIDDEN_ENV_KEYS",
    "PINNED_CANDIDATE_REVISION",
    "PINNED_CANDIDATE_SRC_DIGEST",
    "PINNED_CANDIDATE_TREE",
    "PROTECTED_ENV_KEYS",
    "build_isolated_amigent_env",
    "compute_src_content_digest",
    "expected_isolated_command",
    "is_authorised_isolated_amigent_exchange",
    "open_isolated_amigent_stdio_exchange",
    "require_live_candidate_digest",
    "validate_candidate_identity",
    "validate_isolation_evidence",
    "validate_isolated_amigent_launch",
]
