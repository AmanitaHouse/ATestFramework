"""Target-specific network admission for restricted physical discovery.

Enforces the exact authorised endpoint including base port. Distinguishes the
configured amigentd base port from the TLS port (base+1) used by AmiGent pin
f3990b6. Resolves the actual TLS pin AmiGent would select from dedicated XDG
configuration (tls-<alias>.pem). Application-level only — not a sandbox.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse

ContactMode = Literal["host_simulated_tls", "physical"]

# AmiGent tls.safe() collapses unsafe characters; mirror for pin filenames.
_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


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


def amigent_tls_safe(name: str) -> str:
    """Mirror AmiGent ``tls.safe`` for pin filename stems."""
    return _SAFE.sub("_", name.strip()) or "_"


def tls_fingerprint(material: bytes | str) -> str:
    raw = material.encode("utf-8") if isinstance(material, str) else material
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def assert_connected_peer_certificate(peer: bytes, authorised_pin: bytes) -> None:
    """The connected certificate must be the authorised pin, not an adapter label.

    ``peer`` is the socket peer certificate (DER or the pin bytes themselves).
    ``authorised_pin`` is the PEM material whose fingerprint was issued.
    """
    import ssl

    if not isinstance(peer, (bytes, bytearray)) or not bytes(peer):
        raise PermissionError("connected peer certificate is missing")
    if not isinstance(authorised_pin, (bytes, bytearray)) or not bytes(authorised_pin):
        raise PermissionError("authorised TLS pin is missing")
    peer_bytes = bytes(peer)
    pin = bytes(authorised_pin)
    if peer_bytes == pin:
        return
    try:
        der = ssl.PEM_cert_to_DER_cert(pin.decode("ascii"))
    except (ValueError, ssl.SSLError, UnicodeDecodeError) as exc:
        raise PermissionError("authorised pin is not a PEM certificate") from exc
    if peer_bytes != der:
        raise PermissionError(
            "connected peer certificate does not match the authorised pin"
        )


def resolve_selected_tls_pin(
    *,
    xdg_config_home: Path,
    machine_selector: str,
    roster_id: str,
    host: str,
    authorised_fingerprint: str,
    roster_entry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Resolve the pin AmiGent would select under dedicated XDG configuration.

    Selection mirrors ``amigent.tls.pinned``: first existing ``tls-<alias>.pem``
    among roster id / name / host / seen addresses. Refuses absent pins,
    ambiguous conflicting pin material, and fingerprint mismatch before contact.
    """
    folder = Path(xdg_config_home) / "amigent"
    if not folder.is_dir():
        raise PermissionError("dedicated amigent config folder missing")
    aliases: list[str] = []
    for name in (roster_id, machine_selector, host):
        if name and name not in aliases:
            aliases.append(name)
    if roster_entry:
        for seen in roster_entry.get("seen") or []:
            text = str(seen)
            if text and text not in aliases:
                aliases.append(text)
    found: list[tuple[str, Path, bytes]] = []
    for alias in aliases:
        path = folder / f"tls-{amigent_tls_safe(alias)}.pem"
        if path.is_file():
            material = path.read_bytes()
            found.append((alias, path, material))
    if not found:
        raise PermissionError(
            f"no TLS pin selected for aliases {aliases!r}; "
            "tls-<name|id|host>.pem required under dedicated XDG before contact"
        )
    # Ambiguous if multiple distinct pin materials would compete.
    digests = {hashlib.sha256(m).hexdigest() for _, _, m in found}
    if len(digests) > 1:
        raise PermissionError(
            "ambiguous TLS pin selection refused: conflicting pin material "
            f"for aliases {[a for a, _, _ in found]}"
        )
    alias, path, material = found[0]
    fp = tls_fingerprint(material)
    if fp != authorised_fingerprint:
        raise PermissionError(
            f"selected TLS pin {path.name} fingerprint {fp} != authorised {authorised_fingerprint}"
        )
    return {
        "selected_alias": alias,
        "pin_path": str(path),
        "tls_certificate_fingerprint": fp,
        "aliases_considered": aliases,
        "pin_files_matched": [p.name for _, p, _ in found],
    }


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
    # Simulated exercise of the physical launch path (loopback FakeAmiga only).
    path_verification: bool = False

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
            # Exact authorised endpoint only. Residual host-egress risk remains
            # for real physical (ADR-0011). Path-verification uses loopback only.
            if self.path_verification:
                if exp_host not in {"127.0.0.1", "::1", "localhost"}:
                    raise PermissionError(
                        "physical path_verification requires loopback endpoint"
                    )
            elif exp_host in {"127.0.0.1", "::1", "localhost"}:
                raise PermissionError(
                    "physical contact_mode refuses loopback endpoints "
                    "(host_simulated_tls / path_verification provenance distinct)"
                )
        else:
            raise PermissionError(f"unsupported contact_mode {self.contact_mode!r}")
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
        """Verify dedicated roster maps selector/id to authorised host only."""
        path = Path(xdg_config_home) / "amigent" / "amigas.json"
        if not path.is_file():
            raise PermissionError("dedicated roster amigas.json missing")
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise PermissionError("roster must be a JSON list")
        if not data:
            raise PermissionError("dedicated roster is empty")
        # Dedicated session roster must not contain unexpected machines.
        unexpected = [
            e
            for e in data
            if isinstance(e, dict)
            and not (
                e.get("id") == roster_id and e.get("name") == machine_selector
            )
        ]
        if unexpected or len(data) != 1:
            raise PermissionError(
                "unexpected roster entries refused; dedicated roster must contain "
                "only the authorised machine"
            )
        entry = data[0]
        if not isinstance(entry, dict):
            raise PermissionError("roster entry must be an object")
        if entry.get("id") != roster_id or entry.get("name") != machine_selector:
            raise PermissionError("roster id/name do not both match authorisation")
        host, _ = self.host_and_base_port()
        entry_host = str(entry.get("host") or "")
        if entry_host != host:
            raise PermissionError(
                f"roster host {entry_host!r} != authorised host {host!r}"
            )
        return dict(entry)

    def assert_selected_pin(
        self,
        *,
        xdg_config_home: Path,
        machine_selector: str,
        roster_id: str,
        roster_entry: dict[str, Any],
    ) -> dict[str, Any]:
        host, _ = self.host_and_base_port()
        return resolve_selected_tls_pin(
            xdg_config_home=xdg_config_home,
            machine_selector=machine_selector,
            roster_id=roster_id,
            host=host,
            authorised_fingerprint=self.tls_certificate_fingerprint,
            roster_entry=roster_entry,
        )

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
            "residual_host_egress_risk": True,
            "residual_host_egress_policy": (
                "ADR-0011: residual host-egress risk accepted for the initial "
                "supervised physical session only; OS-level allow-list deferred "
                "before unattended operation. Not a comprehensive sandbox."
            ),
            "os_level_network_allow_list": "deferred",
            "path_verification": self.path_verification,
            "note": (
                "AmiGent TLS dials base_port+1. Pin selected via tls-<alias>.pem "
                "under dedicated XDG. Application restrictions refuse "
                "plaintext/fallback/scan/rediscovery. No preliminary physical TLS "
                "probe; TLS refusal during authorised baseline uses conservative "
                "failure handling."
            ),
        }


__all__ = [
    "NetworkAdmissionContract",
    "amigent_tls_port",
    "amigent_tls_safe",
    "parse_endpoint",
    "resolve_selected_tls_pin",
    "tls_fingerprint",
]
