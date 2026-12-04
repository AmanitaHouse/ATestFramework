"""Restricted admission for a verified isolated AmiGent candidate (Increment 4).

Admits only a specifically verified candidate launched under recorded isolation
evidence. Does not enable arbitrary subprocess commands, unrestricted MCP
forwarding, or production runtime selection. Physical contact remains
prohibited at the adapter boundary.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from .stdio import (
    DEFAULT_MAX_TRANSPORT_BYTES,
    StdioMcpExchange,
    StdioProcessTransport,
)

# Private seal: only open_isolated_amigent_stdio_exchange may construct.
_ISOLATED_SEAL = object()

PINNED_CANDIDATE_REVISION = "f3990b6bcb1c08155da50701eea488d9ecf748ff"
REQUIRED_ENV = {
    "AMIGENT_TESTING": "1",
    "AMIGENT_READ_ONLY": "1",
}
FORBIDDEN_ENV_TRUTHY = (
    "AMIGENT_REQUIRE_TLS",  # plain FakeAmiga path; must not pretend TLS satisfied
)
PROTECTED_ENV_KEYS = frozenset({
    "AMIGENT_TESTING",
    "AMIGENT_READ_ONLY",
    "PYTHONPATH",
    "XDG_CONFIG_HOME",
    "AMIGENT_HOST",
})


def _load_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise PermissionError(f"admission record must be a JSON object: {path}")
    return data


def validate_isolation_evidence(record: Mapping[str, Any]) -> None:
    """Refuse unless isolation evidence records an enforced non-loopback block."""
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


def validate_candidate_identity(
    record: Mapping[str, Any],
    *,
    expected_revision: str = PINNED_CANDIDATE_REVISION,
) -> None:
    """Refuse unless the candidate identity matches the pinned revision contract."""
    rev = record.get("source_revision")
    if rev != expected_revision:
        raise PermissionError(
            f"isolated AmiGent admission refused: source_revision {rev!r} != "
            f"pinned {expected_revision!r}"
        )
    if record.get("source_status") != "clean":
        raise PermissionError(
            "isolated AmiGent admission refused: candidate source_status must be clean"
        )
    if record.get("has_amiga_baseline") is not True:
        raise PermissionError(
            "isolated AmiGent admission refused: has_amiga_baseline not established"
        )
    if record.get("testing_contains_baseline") is not True and (
        "amiga_baseline" not in (record.get("intersection_tools") or [])
    ):
        raise PermissionError(
            "isolated AmiGent admission refused: Area A/B baseline tool not in "
            "intersection_tools"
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


def expected_isolated_command(identity: Mapping[str, Any]) -> list[str]:
    exe = identity.get("executable") or identity.get("candidate_python")
    assert isinstance(exe, str)
    return [exe, "-m", "amigent.server"]


def validate_isolated_amigent_launch(
    command: Sequence[str],
    env: Mapping[str, str] | None,
    *,
    identity: Mapping[str, Any],
    isolation: Mapping[str, Any],
    expected_revision: str = PINNED_CANDIDATE_REVISION,
) -> None:
    """Refuse launch unless identity, isolation and controlled env match."""
    validate_isolation_evidence(isolation)
    validate_candidate_identity(identity, expected_revision=expected_revision)
    expected = expected_isolated_command(identity)
    if list(command) != expected:
        raise PermissionError(
            "isolated AmiGent admission refused: command does not match verified "
            "candidate interpreter -m amigent.server"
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
    # Forbid obvious production roster reuse markers if present as empty-check hooks.
    if env.get("ATEST_ALLOW_PRODUCTION_ROSTER") == "1":
        raise PermissionError(
            "isolated AmiGent admission refused: production roster reuse not allowed"
        )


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

    Starts empty of AMIGENT_* inheritance; protected keys cannot be overridden
    by ``extra``.
    """
    package_file = Path(str(identity["package_file"])).resolve()
    # .../src/amigent/__init__.py → add .../src
    src = str(package_file.parent.parent)
    env: dict[str, str] = {
        "PYTHONPATH": src,
        "XDG_CONFIG_HOME": str(xdg_config_home),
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
            if k in PROTECTED_ENV_KEYS:
                continue
            env[k] = v
    # Re-assert protected values after extra merge.
    env["PYTHONPATH"] = src
    env["AMIGENT_TESTING"] = "1"
    env["AMIGENT_READ_ONLY"] = "1"
    env["XDG_CONFIG_HOME"] = str(xdg_config_home)
    env["AMIGENT_HOST"] = host
    return env


@dataclass
class AuthorisedIsolatedAmiGentExchange(StdioMcpExchange):
    """Authorised Increment 4 isolated-candidate exchange — factory only."""

    _seal: object = field(default=None, repr=False, compare=False)
    _identity: dict[str, Any] = field(default_factory=dict, repr=False)
    _isolation: dict[str, Any] = field(default_factory=dict, repr=False)
    _expected_revision: str = field(default=PINNED_CANDIDATE_REVISION, repr=False)

    def __post_init__(self) -> None:
        if self._seal is not _ISOLATED_SEAL:
            raise PermissionError(
                "AuthorisedIsolatedAmiGentExchange requires "
                "open_isolated_amigent_stdio_exchange; forged construction is refused"
            )
        validate_isolated_amigent_launch(
            self.transport.command,
            self.transport.env,
            identity=self._identity,
            isolation=self._isolation,
            expected_revision=self._expected_revision,
        )

    @property
    def authorised_isolated_amigent(self) -> bool:
        try:
            validate_isolated_amigent_launch(
                self.transport.command,
                self.transport.env,
                identity=self._identity,
                isolation=self._isolation,
                expected_revision=self._expected_revision,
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
        validate_isolated_amigent_launch(
            self.transport.command,
            self.transport.env,
            identity=self._identity,
            isolation=self._isolation,
            expected_revision=self._expected_revision,
        )
        super().start()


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
    expected_revision: str = PINNED_CANDIDATE_REVISION,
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

    Requires recorded isolation evidence and candidate identity. Does not admit
    arbitrary commands or production runtimes. Physical targets remain outside
    this admission boundary.
    """
    identity = _load_json(Path(identity_path))
    isolation = _load_json(Path(isolation_path))
    validate_isolation_evidence(isolation)
    validate_candidate_identity(identity, expected_revision=expected_revision)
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
        expected_revision=expected_revision,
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
        _expected_revision=expected_revision,
    )
    if start:
        exchange.start()
    return exchange


__all__ = [
    "AuthorisedIsolatedAmiGentExchange",
    "PINNED_CANDIDATE_REVISION",
    "build_isolated_amigent_env",
    "expected_isolated_command",
    "is_authorised_isolated_amigent_exchange",
    "open_isolated_amigent_stdio_exchange",
    "validate_candidate_identity",
    "validate_isolation_evidence",
    "validate_isolated_amigent_launch",
]
