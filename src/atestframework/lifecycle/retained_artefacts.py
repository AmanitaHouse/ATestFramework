"""Host-retained observation artefacts with content-digest verification.

Placeholder digests are refused: validation re-reads retained bytes and checks
SHA-256. This module does not provide a security sandbox for trusted extensions.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from dataclasses import dataclass, field
from typing import Any, Mapping


def sha256_hex(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def encode_observation_payload(payload: Mapping[str, Any]) -> bytes:
    """Canonical JSON bytes for a retained observation payload."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


@dataclass
class RetainedArtefactRecord:
    artefact_id: str
    content: bytes
    content_digest: str
    captured_seq: int
    domain: str


@dataclass
class RetainedArtefactStore:
    """In-process host retention for offline / reference observation artefacts."""

    _records: dict[str, RetainedArtefactRecord] = field(default_factory=dict)
    _seq: int = 0

    @property
    def current_seq(self) -> int:
        return self._seq

    def retain(
        self,
        *,
        domain: str,
        payload: Mapping[str, Any],
        artefact_id: str | None = None,
    ) -> RetainedArtefactRecord:
        """Retain actual observation bytes and return id + digest + sequence."""
        if type(domain) is not str or not domain.strip():  # noqa: E721
            raise ValueError("domain must be a non-empty str")
        content = encode_observation_payload(payload)
        digest = sha256_hex(content)
        self._seq += 1
        aid = artefact_id or f"art-{domain}-{secrets.token_hex(8)}"
        if aid in self._records:
            raise ValueError(f"artefact_id already retained: {aid!r}")
        record = RetainedArtefactRecord(
            artefact_id=aid,
            content=content,
            content_digest=digest,
            captured_seq=self._seq,
            domain=domain,
        )
        self._records[aid] = record
        return record

    def get(self, artefact_id: str) -> RetainedArtefactRecord | None:
        return self._records.get(artefact_id)

    def verify(
        self,
        *,
        artefact_id: str,
        expected_digest: str,
        domain: str | None = None,
        max_staleness_seq: int | None = None,
    ) -> list[str]:
        """Re-read retained bytes and verify digest (and optional freshness)."""
        issues: list[str] = []
        record = self._records.get(artefact_id)
        if record is None:
            return [f"observation artefact nonexistent: {artefact_id!r}"]
        actual = sha256_hex(record.content)
        if actual != record.content_digest:
            issues.append(
                f"retained artefact {artefact_id!r} corrupted "
                "(stored digest does not match content)"
            )
        if actual != expected_digest:
            issues.append(
                f"observation artefact digest mismatch for {artefact_id!r}: "
                f"expected {expected_digest}, actual {actual}"
            )
        if domain is not None and record.domain != domain:
            issues.append(
                f"observation artefact domain mismatch for {artefact_id!r}: "
                f"retained={record.domain!r}, claimed={domain!r}"
            )
        if max_staleness_seq is not None:
            age = self._seq - record.captured_seq
            if age > max_staleness_seq:
                issues.append(
                    f"stale observation artefact {artefact_id!r}: "
                    f"age_seq={age}, max={max_staleness_seq}"
                )
        return issues
