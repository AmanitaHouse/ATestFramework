"""Target-specific network admission for restricted physical discovery.

Enforces the exact authorised endpoint including base port. Distinguishes the
configured amigentd base port from the TLS port (base+1) used by AmiGent pin
f3990b6. Application-level only — not a comprehensive sandbox.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

ContactMode = Literal["host_simulated_tls", "physical"]


def parse_endpoint(endpoint: str) -> tuple[str, int]:
    """Return (host, base_port) from host:port (required)."""
    text = endpoint.strip()
    if "://" in text:
        parsed = urlparse(text)
        host = parsed.hostname or ""
        port = parsed.port
        if not host or port is None:
            raise PermissionError(f"endpoint must include host and port: {endpoint!r}")
        return host, int(port)
    if text.startswith("["):
        end = text.find("]")
        if end < 0 or ":" not in text[end:]:
            raise PermissionError(f"endpoint must include host and port: {endpoint!r}")
        host = text[1:end]
        port = int(text[end + 2 :])
        return host, port
    if text.count(":") != 1:
        raise PermissionError(
            f"network_endpoint must be host:base_port (exact); got {endpoint!r}"
        )
    host, port_s = text.split(":", 1)
    if not host or not port_s.isdigit():
        raise PermissionError(f"invalid network_endpoint {endpoint!r}")
    return host, int(port_s)


def amigent_tls_port(base_port: int) -> int:
    """Pinned AmiGent TLS dial uses configured screen/base port + 1 (tls.py)."""
    return base_port + 1


@dataclass(frozen=True)
class NetworkAdmissionContract:
    """Only the authorised endpoint and authenticated TLS may be used."""

    contact_mode: ContactMode
    authorised_endpoint: str  # host:base_port
    tls_certificate_fingerprint: str
    require_tls: bool = True
    allow_plaintext_diagnostic: bool = False
    allow_amigactld_fallback: bool = False
    allow_scan_or_rediscovery: bool = False
    allow_unrelated_targets: bool = False

    def __post_init__(self) -> None:
        parse_endpoint(self.authorised_endpoint)
        if not self.tls_certificate_fingerprint.startswith("sha256:"):
            raise ValueError("tls_certificate_fingerprint must be sha256:<hex>")
        if self.allow_plaintext_diagnostic or self.allow_amigactld_fallback:
            raise PermissionError("plaintext/control-channel fallback not permitted")
        if self.allow_scan_or_rediscovery or self.allow_unrelated_targets:
            raise PermissionError("scan/rediscovery/unrelated targets not permitted")
        if not self.require_tls:
            raise PermissionError("AMIGENT_REQUIRE_TLS path required")

    def host_and_base_port(self) -> tuple[str, int]:
        return parse_endpoint(self.authorised_endpoint)

    def assert_endpoint_match(
        self, *, host: str, base_port: int, tls_listen_port: int | None = None
    ) -> None:
        exp_host, exp_base = self.host_and_base_port()
        if host != exp_host or int(base_port) != exp_base:
            raise PermissionError(
                f"network admission refused: {host!r}:{base_port} != "
                f"authorised {self.authorised_endpoint!r}"
            )
        if self.contact_mode == "host_simulated_tls":
            if exp_host not in {"127.0.0.1", "::1", "localhost"}:
                raise PermissionError(
                    "host_simulated_tls requires loopback endpoint "
                    "(Increment 4 FakeAmiga/TlsFront verification)"
                )
        elif self.contact_mode == "physical":
            raise PermissionError(
                "physical network contact is not authorised in this increment; "
                "loopback-only namespace is not a physical-network boundary. "
                "Operator decision required for eventual physical network path."
            )
        if tls_listen_port is not None and int(tls_listen_port) != amigent_tls_port(
            exp_base
        ):
            raise PermissionError(
                f"TLS listen port {tls_listen_port} != amigent base+1 "
                f"{amigent_tls_port(exp_base)} for {self.authorised_endpoint!r}"
            )

    def assert_roster_resolves(
        self,
        *,
        xdg_config_home: Path,
        machine_selector: str,
        roster_id: str,
    ) -> dict[str, Any]:
        """Verify dedicated roster maps selector/id to authorised host."""
        path = Path(xdg_config_home) / "amigent" / "amigas.json"
        if not path.is_file():
            raise PermissionError("dedicated roster amigas.json missing")
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise PermissionError("roster must be a JSON list")
        matches = [
            e
            for e in data
            if isinstance(e, dict)
            and (e.get("id") == roster_id or e.get("name") == machine_selector)
        ]
        if not matches:
            raise PermissionError(
                f"roster does not resolve selector {machine_selector!r} / id {roster_id!r}"
            )
        if len(matches) != 1:
            raise PermissionError("ambiguous roster resolution refused")
        entry = matches[0]
        if entry.get("id") != roster_id or entry.get("name") != machine_selector:
            raise PermissionError("roster id/name do not both match authorisation")
        host, _ = self.host_and_base_port()
        entry_host = str(entry.get("host") or "")
        if entry_host != host:
            raise PermissionError(
                f"roster host {entry_host!r} != authorised host {host!r}"
            )
        return dict(entry)

    def to_dict(self) -> dict[str, Any]:
        host, base = self.host_and_base_port()
        return {
            "contact_mode": self.contact_mode,
            "authorised_endpoint": self.authorised_endpoint,
            "authorised_host": host,
            "amigentd_base_port": base,
            "amigent_tls_port": amigent_tls_port(base),
            "tls_certificate_fingerprint": self.tls_certificate_fingerprint,
            "require_tls": self.require_tls,
            "enforcement_class": "application_level",
            "loopback_namespace_suitable_for_physical": False,
            "note": (
                "AmiGent TLS dials base_port+1. Application restrictions refuse "
                "plaintext/fallback/scan. OS-level physical network isolation is a "
                "separate operator decision."
            ),
        }


__all__ = [
    "NetworkAdmissionContract",
    "amigent_tls_port",
    "parse_endpoint",
]
