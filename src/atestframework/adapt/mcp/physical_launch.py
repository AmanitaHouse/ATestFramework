"""Restricted physical (ADR-0011) AmiGent stdio launch — not Increment 4 isolation.

Reuses stdio transport, candidate identity verification and controlled env
construction. Does **not** require loopback-only networking or an isolation
boundary. The Increment 4 isolated launcher remains unchanged and strict.

Physical contact still requires a separately issued session authorisation bound
through the admission seal, plus sealed admitted execution ownership (durable
claim + exclusive run). Direct launcher invocation without that ownership is
refused. This module does not mint authorisations.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping, Sequence

from atestframework.adapt.mcp.isolated_amigent import (
    FORBIDDEN_ENV_KEYS,
    PINNED_CANDIDATE_SRC_DIGEST,
    PROTECTED_ENV_KEYS,
    REQUIRED_ENV,
    build_isolated_amigent_env,
    expected_isolated_command,
    require_live_candidate_digest,
    validate_candidate_identity,
)
from atestframework.adapt.mcp.stdio import (
    DEFAULT_MAX_TRANSPORT_BYTES,
    StdioMcpExchange,
    StdioProcessTransport,
)

# Private seal: only open_restricted_physical_stdio_exchange may construct.
_PHYSICAL_SEAL = object()

LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost"})


def _parse_endpoint(endpoint: str) -> tuple[str, int]:
    """Local parse to avoid importing amigent package (circular import)."""
    text = endpoint.strip()
    if text.count(":") != 1:
        raise PermissionError(f"network_endpoint must be host:base_port; got {endpoint!r}")
    host, port_s = text.split(":", 1)
    if not host or not port_s.isdigit():
        raise PermissionError(f"invalid network_endpoint {endpoint!r}")
    return host, int(port_s)


def _load_json(path: Path) -> dict[str, Any]:
    import json

    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise PermissionError(f"admission record must be a JSON object: {path}")
    return data


def _require_admission_ownership(
    *,
    authorisation: Any,
    admission_ownership: Any,
    identity: Mapping[str, Any],
    expected_xdg_config_home: str | Path | None,
) -> None:
    """Launcher gate: durable claim + exclusive ownership required."""
    if admission_ownership is None:
        raise PermissionError(
            "restricted physical launch refused: admitted execution ownership "
            "required (direct launcher invocation without admission claim / "
            "exclusive ownership is not permitted)"
        )
    # Duck-type the sealed ownership without importing amigent (circular).
    if getattr(admission_ownership, "authorisation_id", None) != getattr(
        authorisation, "authorisation_id", None
    ):
        raise PermissionError(
            "restricted physical launch refused: ownership authorisation_id mismatch"
        )
    if getattr(admission_ownership, "session_id", None) != getattr(
        authorisation, "session_id", None
    ):
        raise PermissionError(
            "restricted physical launch refused: ownership session_id mismatch"
        )
    if getattr(admission_ownership, "contract_digest", None) != authorisation.contract_digest():
        raise PermissionError(
            "restricted physical launch refused: ownership contract_digest mismatch"
        )
    claim = getattr(admission_ownership, "claim_path", None)
    if not claim or not Path(str(claim)).is_file():
        raise PermissionError(
            "restricted physical launch refused: durable execution claim missing"
        )
    run_id = getattr(admission_ownership, "run_id", None)
    if not isinstance(run_id, str) or not run_id.strip():
        raise PermissionError(
            "restricted physical launch refused: exclusive execution run_id missing"
        )
    bound_interp = getattr(admission_ownership, "runtime_interpreter", None)
    exe = identity.get("executable") or identity.get("candidate_python")
    if not bound_interp or not exe:
        raise PermissionError(
            "restricted physical launch refused: bound runtime interpreter missing"
        )
    if Path(str(bound_interp)).expanduser().absolute() != Path(str(exe)).expanduser().absolute():
        raise PermissionError(
            "restricted physical launch refused: interpreter does not match "
            "approved session runtime"
        )
    bound_xdg = getattr(admission_ownership, "dedicated_xdg_config_home", None)
    if expected_xdg_config_home is not None and bound_xdg:
        if Path(str(bound_xdg)).resolve() != Path(expected_xdg_config_home).resolve():
            raise PermissionError(
                "restricted physical launch refused: XDG_CONFIG_HOME does not match "
                "approved session configuration"
            )


def validate_physical_launch(
    command: Sequence[str],
    env: Mapping[str, str] | None,
    *,
    identity: Mapping[str, Any],
    authorisation: Any,
    expected_xdg_config_home: str | Path | None = None,
    admission_ownership: Any = None,
) -> None:
    """Refuse launch unless identity, authorisation binding and env match."""
    _require_admission_ownership(
        authorisation=authorisation,
        admission_ownership=admission_ownership,
        identity=identity,
        expected_xdg_config_home=expected_xdg_config_home,
    )
    validate_candidate_identity(identity)
    package_file = Path(str(identity["package_file"])).resolve()
    amigent_src = package_file.parent.parent.parent
    require_live_candidate_digest(
        amigent_src,
        identity_digest=str(identity.get("src_content_digest") or "") or None,
    )
    expected = expected_isolated_command(identity)
    if list(command) != expected:
        raise PermissionError(
            "restricted physical launch refused: command does not match verified "
            "candidate interpreter -m amigent.server"
        )
    exe = identity.get("executable") or identity.get("candidate_python")
    if not isinstance(exe, str) or not exe.strip():
        raise PermissionError("restricted physical launch refused: executable missing")
    # Compare without following venv/bin/python → system python symlinks.
    cmd_exe = Path(command[0]).expanduser().absolute()
    id_exe = Path(exe).expanduser().absolute()
    if cmd_exe != id_exe:
        raise PermissionError(
            "restricted physical launch refused: interpreter mismatch"
        )
    if env is None:
        raise PermissionError(
            "restricted physical launch refused: controlled environment required"
        )
    for key, value in REQUIRED_ENV.items():
        if env.get(key) != value:
            raise PermissionError(
                f"restricted physical launch refused: {key} must be {value!r}"
            )
    if env.get("AMIGENT_REQUIRE_TLS") != "1":
        raise PermissionError(
            "restricted physical launch refused: AMIGENT_REQUIRE_TLS=1 required"
        )
    for key in FORBIDDEN_ENV_KEYS:
        if key in env and env.get(key) not in (None, ""):
            raise PermissionError(
                f"restricted physical launch refused: {key} must not select "
                "another runtime or production configuration"
            )
    xdg = env.get("XDG_CONFIG_HOME")
    if not xdg:
        raise PermissionError(
            "restricted physical launch refused: XDG_CONFIG_HOME required"
        )
    if expected_xdg_config_home is not None:
        if Path(xdg).resolve() != Path(expected_xdg_config_home).resolve():
            raise PermissionError(
                "restricted physical launch refused: XDG_CONFIG_HOME mismatch"
            )
    host = env.get("AMIGENT_HOST", "")
    auth_host, auth_port = _parse_endpoint(authorisation.network_endpoint)
    if host != auth_host:
        raise PermissionError(
            f"restricted physical launch refused: AMIGENT_HOST {host!r} != "
            f"authorised host {auth_host!r}"
        )
    if str(env.get("AMIGENT_SCREEN_PORT")) != str(auth_port):
        raise PermissionError(
            "restricted physical launch refused: AMIGENT_SCREEN_PORT != "
            "authorised base port"
        )
    # Path-verification / simulated authorisations: loopback only.
    if authorisation.path_verification or authorisation.fictional:
        if host not in LOOPBACK:
            raise PermissionError(
                "restricted physical path verification refused: non-loopback "
                "target (simulated authorisation cannot contact non-loopback)"
            )
        if not authorisation.fictional:
            raise PermissionError(
                "path_verification authorisation must be fictional"
            )
    else:
        # Real physical authorisation: refuse loopback (distinct provenance).
        if host in LOOPBACK:
            raise PermissionError(
                "restricted physical launch refused: real physical authorisation "
                "cannot use loopback (host_simulated / path verification distinct)"
            )
        if authorisation.contact_mode != "physical":
            raise PermissionError(
                "restricted physical launch refused: contact_mode must be physical"
            )
        if not authorisation.operator_supervision_confirmed:
            raise PermissionError("operator supervision confirmation required")
        if not authorisation.residual_host_egress_acknowledged:
            raise PermissionError("residual host-egress acknowledgement required")

    pythonpath = env.get("PYTHONPATH", "")
    pkg_path = Path(str(identity["package_file"])).resolve()
    expected_src = str(pkg_path.parent.parent.resolve())
    path_parts = [p for p in pythonpath.split(os.pathsep) if p]
    if path_parts != [expected_src]:
        raise PermissionError(
            "restricted physical launch refused: PYTHONPATH must be exactly the "
            "verified candidate src directory"
        )


def build_physical_amigent_env(
    *,
    identity: Mapping[str, Any],
    xdg_config_home: str | Path,
    screen_port: int,
    ctl_port: int,
    key: str,
    host: str,
    extra: Mapping[str, str] | None = None,
    no_update_check: bool = True,
) -> dict[str, str]:
    """Controlled env for physical / path-verification launch (TLS required)."""
    # Reuse protected-key construction from the isolated builder, then override
    # host (may be non-loopback for real physical) and force REQUIRE_TLS.
    env = build_isolated_amigent_env(
        identity=identity,
        xdg_config_home=xdg_config_home,
        screen_port=screen_port,
        ctl_port=ctl_port,
        key=key,
        host=host,
        extra=extra,
        no_update_check=no_update_check,
    )
    # build_isolated_amigent_env forces host into env; re-assert authorised host
    # and TLS (PROTECTED may have dropped REQUIRE_TLS from extra).
    env["AMIGENT_HOST"] = host
    env["AMIGENT_REQUIRE_TLS"] = "1"
    # Drop isolation-only assumptions: FORBIDDEN still applied by builder.
    for forbidden in FORBIDDEN_ENV_KEYS:
        env.pop(forbidden, None)
    for key in PROTECTED_ENV_KEYS:
        if key == "AMIGENT_HOST":
            env[key] = host
    env["AMIGENT_REQUIRE_TLS"] = "1"
    return env


@dataclass
class AuthorisedRestrictedPhysicalExchange(StdioMcpExchange):
    """Authorised ADR-0011 restricted physical (or path-verification) exchange."""

    _seal: object = field(default=None, repr=False, compare=False)
    _identity: dict[str, Any] = field(default_factory=dict, repr=False)
    _authorisation: Any = field(default=None, repr=False)
    _admission_ownership: Any = field(default=None, repr=False)
    _path_verification: bool = field(default=False, repr=False)

    def __post_init__(self) -> None:
        if self._seal is not _PHYSICAL_SEAL:
            raise PermissionError(
                "AuthorisedRestrictedPhysicalExchange requires "
                "open_restricted_physical_stdio_exchange; forged construction refused"
            )
        if self._authorisation is None:
            raise PermissionError(
                "restricted physical exchange requires bound session authorisation"
            )
        validate_physical_launch(
            self.transport.command,
            self.transport.env,
            identity=self._identity,
            authorisation=self._authorisation,
            expected_xdg_config_home=(self.transport.env or {}).get("XDG_CONFIG_HOME"),
            admission_ownership=self._admission_ownership,
        )

    @property
    def authorised_restricted_physical(self) -> bool:
        try:
            if self._authorisation is None:
                return False
            validate_physical_launch(
                self.transport.command,
                self.transport.env,
                identity=self._identity,
                authorisation=self._authorisation,
                admission_ownership=self._admission_ownership,
            )
        except PermissionError:
            return False
        return self._seal is _PHYSICAL_SEAL

    @property
    def path_verification(self) -> bool:
        return bool(self._path_verification or (
            self._authorisation is not None and self._authorisation.path_verification
        ))

    @property
    def candidate_identity(self) -> dict[str, Any]:
        return dict(self._identity)

    @property
    def bound_authorisation(self) -> Any:
        assert self._authorisation is not None
        return self._authorisation

    @property
    def admission_ownership(self) -> Any:
        return self._admission_ownership

    def start(self) -> None:
        assert self._authorisation is not None
        validate_physical_launch(
            self.transport.command,
            self.transport.env,
            identity=self._identity,
            authorisation=self._authorisation,
            admission_ownership=self._admission_ownership,
        )
        super().start()


def is_authorised_restricted_physical_exchange(exchange: Any) -> bool:
    return isinstance(exchange, AuthorisedRestrictedPhysicalExchange) and bool(
        getattr(exchange, "authorised_restricted_physical", False)
    )


def open_restricted_physical_stdio_exchange(
    *,
    authorisation: Any,
    identity_path: str | Path,
    xdg_config_home: str | Path,
    screen_port: int,
    ctl_port: int,
    key: str,
    host: str,
    admission_ownership: Any,
    env_extra: Mapping[str, str] | None = None,
    no_update_check: bool = True,
    max_message_bytes: int = DEFAULT_MAX_TRANSPORT_BYTES,
    max_stderr_bytes: int = 64_000,
    startup_timeout: float = 30.0,
    send_timeout: float = 60.0,
    shutdown_timeout: float = 10.0,
    start: bool = True,
) -> AuthorisedRestrictedPhysicalExchange:
    """Open a restricted physical (or simulated path-verification) stdio exchange.

    Requires sealed admitted execution ownership (durable claim + exclusive run).
    Does not require Increment 4 isolation. Does not mint authorisations.
    Path-verification authorisations remain loopback-only and fictional.
    """
    if admission_ownership is None:
        raise PermissionError(
            "restricted physical launch refused: admitted execution ownership "
            "required (direct launcher invocation without admission claim / "
            "exclusive ownership is not permitted)"
        )
    identity = _load_json(Path(identity_path))
    validate_candidate_identity(identity)
    package_file = Path(str(identity["package_file"])).resolve()
    amigent_src = package_file.parent.parent.parent
    require_live_candidate_digest(
        amigent_src,
        identity_digest=str(identity.get("src_content_digest") or "") or None,
    )
    if authorisation.runtime_identity_digest != str(identity["src_content_digest"]):
        raise PermissionError("authorisation runtime_identity_digest mismatch")
    if authorisation.runtime_package_file != str(identity["package_file"]):
        raise PermissionError("authorisation runtime_package_file mismatch")
    if authorisation.runtime_package_version != str(identity.get("package_version")):
        raise PermissionError("authorisation runtime_package_version mismatch")
    if authorisation.runtime_mcp_version != str(identity.get("mcp_version")):
        raise PermissionError("authorisation runtime_mcp_version mismatch")

    auth_host, auth_port = _parse_endpoint(authorisation.network_endpoint)
    if host != auth_host or int(screen_port) != int(auth_port):
        raise PermissionError(
            "restricted physical launch refused: host/port != authorised endpoint"
        )

    command = expected_isolated_command(identity)
    extra = dict(env_extra or {})
    extra["AMIGENT_REQUIRE_TLS"] = "1"
    env = build_physical_amigent_env(
        identity=identity,
        xdg_config_home=xdg_config_home,
        screen_port=screen_port,
        ctl_port=ctl_port,
        key=key,
        host=host,
        extra=extra,
        no_update_check=no_update_check,
    )
    validate_physical_launch(
        command,
        env,
        identity=identity,
        authorisation=authorisation,
        expected_xdg_config_home=xdg_config_home,
        admission_ownership=admission_ownership,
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
    exchange = AuthorisedRestrictedPhysicalExchange(
        transport=transport,
        _seal=_PHYSICAL_SEAL,
        _identity=dict(identity),
        _authorisation=authorisation,
        _admission_ownership=admission_ownership,
        _path_verification=bool(authorisation.path_verification),
    )
    if start:
        exchange.start()
    return exchange


__all__ = [
    "AuthorisedRestrictedPhysicalExchange",
    "PINNED_CANDIDATE_SRC_DIGEST",
    "build_physical_amigent_env",
    "is_authorised_restricted_physical_exchange",
    "open_restricted_physical_stdio_exchange",
    "validate_physical_launch",
]
