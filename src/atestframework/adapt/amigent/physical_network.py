"""Target-specific network admission for restricted physical discovery.

Application-level restrictions only for this supervised model. The Increment 4
loopback-only namespace is suitable for host_simulated_tls FakeAmiga verification
but is **not** a physical-network operating model.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import urlparse

ContactMode = Literal["host_simulated_tls", "physical"]


@dataclass(frozen=True)
class NetworkAdmissionContract:
    """Only the authorised endpoint and authenticated TLS may be used."""

    contact_mode: ContactMode
    authorised_endpoint: str  # host:port or host
    tls_peer_identity: str
    require_tls: bool = True
    allow_plaintext_diagnostic: bool = False
    allow_amigactld_fallback: bool = False
    allow_scan_or_rediscovery: bool = False
    allow_unrelated_targets: bool = False

    def __post_init__(self) -> None:
        if not self.authorised_endpoint.strip():
            raise ValueError("authorised_endpoint required")
        if not self.tls_peer_identity.strip():
            raise ValueError("tls_peer_identity required")
        if self.allow_plaintext_diagnostic or self.allow_amigactld_fallback:
            raise PermissionError("plaintext/control-channel fallback not permitted")
        if self.allow_scan_or_rediscovery or self.allow_unrelated_targets:
            raise PermissionError("scan/rediscovery/unrelated targets not permitted")
        if not self.require_tls:
            raise PermissionError("AMIGENT_REQUIRE_TLS path required")

    def assert_host_allowed(self, host: str) -> None:
        expected = self._host_part(self.authorised_endpoint)
        if host != expected:
            raise PermissionError(
                f"network admission refused: host {host!r} != authorised {expected!r}"
            )
        if self.contact_mode == "host_simulated_tls":
            if host not in {"127.0.0.1", "::1", "localhost"}:
                raise PermissionError(
                    "host_simulated_tls requires loopback endpoint "
                    "(Increment 4 FakeAmiga/TlsFront verification)"
                )
        elif self.contact_mode == "physical":
            # Physical mode is not admitted this increment.
            raise PermissionError(
                "physical network contact is not authorised in this increment; "
                "loopback-only namespace is not a physical-network boundary. "
                "Operator decision required for eventual physical network path."
            )

    @staticmethod
    def _host_part(endpoint: str) -> str:
        # Accept host, host:port, or scheme://host:port
        text = endpoint.strip()
        if "://" in text:
            return urlparse(text).hostname or text
        if text.startswith("["):
            # [ipv6]:port
            end = text.find("]")
            return text[1:end] if end > 0 else text
        if text.count(":") == 1:
            return text.split(":", 1)[0]
        return text

    def to_dict(self) -> dict[str, Any]:
        return {
            "contact_mode": self.contact_mode,
            "authorised_endpoint": self.authorised_endpoint,
            "tls_peer_identity": self.tls_peer_identity,
            "require_tls": self.require_tls,
            "allow_plaintext_diagnostic": self.allow_plaintext_diagnostic,
            "allow_amigactld_fallback": self.allow_amigactld_fallback,
            "allow_scan_or_rediscovery": self.allow_scan_or_rediscovery,
            "allow_unrelated_targets": self.allow_unrelated_targets,
            "enforcement_class": "application_level",
            "loopback_namespace_suitable_for_physical": False,
            "note": (
                "Application restrictions refuse plaintext, fallback, scan and "
                "unrelated targets. OS-level physical network isolation is a "
                "separate operator decision; Increment 4 unshare netns is for "
                "host FakeAmiga verification only."
            ),
        }


__all__ = ["NetworkAdmissionContract"]
