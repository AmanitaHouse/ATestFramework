"""Durable host retention of observation artefacts (survives runner exit).

Persists raw observation bytes under a host directory. Digests are computed
from retained content; placeholders are refused. Not a security sandbox.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from atestframework.lifecycle.retained_artefacts import (
    RetainedArtefactRecord,
    RetainedArtefactStore,
    encode_observation_payload,
    sha256_hex,
)


@dataclass
class DurableRetainedArtefactStore(RetainedArtefactStore):
    """In-memory store that also mirrors each retain to ``root`` on disk."""

    root: Path | None = None
    _meta: dict[str, dict[str, Any]] = field(default_factory=dict)

    def retain(
        self,
        *,
        domain: str,
        payload: Mapping[str, Any],
        artefact_id: str | None = None,
    ) -> RetainedArtefactRecord:
        record = super().retain(
            domain=domain, payload=payload, artefact_id=artefact_id
        )
        self._meta[record.artefact_id] = {
            "artefact_id": record.artefact_id,
            "domain": record.domain,
            "content_digest": record.content_digest,
            "captured_seq": record.captured_seq,
        }
        if self.root is not None:
            self._persist_record(record)
            self._write_index()
        return record

    def _persist_record(self, record: RetainedArtefactRecord) -> None:
        assert self.root is not None
        self.root.mkdir(parents=True, exist_ok=True)
        body = self.root / f"{record.artefact_id}.bin"
        meta = self.root / f"{record.artefact_id}.json"
        body.write_bytes(record.content)
        meta.write_text(
            json.dumps(
                {
                    "artefact_id": record.artefact_id,
                    "domain": record.domain,
                    "content_digest": record.content_digest,
                    "captured_seq": record.captured_seq,
                    "content_bytes": len(record.content),
                },
                sort_keys=True,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    def _write_index(self) -> None:
        assert self.root is not None
        index = {
            "current_seq": self._seq,
            "artefacts": sorted(
                self._meta.values(), key=lambda m: int(m["captured_seq"])
            ),
        }
        (self.root / "index.json").write_text(
            json.dumps(index, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )

    @classmethod
    def load(cls, root: Path) -> DurableRetainedArtefactStore:
        """Reload artefacts from disk for post-runner independent retrieval."""
        store = cls(root=root)
        index_path = root / "index.json"
        if not index_path.is_file():
            raise FileNotFoundError(f"artefact index missing: {index_path}")
        index = json.loads(index_path.read_text(encoding="utf-8"))
        for entry in index.get("artefacts") or ():
            aid = str(entry["artefact_id"])
            domain = str(entry["domain"])
            expected = str(entry["content_digest"])
            body_path = root / f"{aid}.bin"
            if not body_path.is_file():
                raise FileNotFoundError(f"artefact body missing: {body_path}")
            content = body_path.read_bytes()
            actual = sha256_hex(content)
            if actual != expected:
                raise ValueError(
                    f"durable artefact {aid!r} digest mismatch on load: "
                    f"expected {expected}, actual {actual}"
                )
            store._seq = max(store._seq, int(entry.get("captured_seq") or 0))
            store._records[aid] = RetainedArtefactRecord(
                artefact_id=aid,
                content=content,
                content_digest=actual,
                captured_seq=int(entry["captured_seq"]),
                domain=domain,
            )
            store._meta[aid] = {
                "artefact_id": aid,
                "domain": domain,
                "content_digest": actual,
                "captured_seq": int(entry["captured_seq"]),
            }
        return store


def decode_observation_payload(content: bytes) -> dict[str, Any]:
    data = json.loads(content.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("observation artefact payload must be a JSON object")
    return data


def semantic_issues_for_artefact(
    *,
    domain: str,
    payload: Mapping[str, Any],
    evidence: Any,
    binding_run_id: str = "",
    binding_target_id: str = "",
    verification_stage: str = "",
) -> list[str]:
    """Compare retained raw/semantic payload against claimed evidence fields."""
    issues: list[str] = []
    bind = payload.get("binding") if isinstance(payload.get("binding"), dict) else {}
    if binding_run_id and bind.get("run_id") not in (None, "", binding_run_id):
        issues.append(
            f"{domain} artefact run_id mismatch: "
            f"artefact={bind.get('run_id')!r}, evidence={binding_run_id!r}"
        )
    if binding_target_id and bind.get("target_id") not in (
        None,
        "",
        binding_target_id,
    ):
        issues.append(
            f"{domain} artefact target_id mismatch: "
            f"artefact={bind.get('target_id')!r}, evidence={binding_target_id!r}"
        )
    if verification_stage and bind.get("verification_stage") not in (
        None,
        "",
        verification_stage,
    ):
        issues.append(
            f"{domain} artefact verification_stage mismatch: "
            f"artefact={bind.get('verification_stage')!r}, "
            f"expected={verification_stage!r}"
        )

    semantic = payload.get("semantic")
    if not isinstance(semantic, Mapping):
        issues.append(f"{domain} artefact missing semantic object")
        return issues
    raw = payload.get("raw")
    if not isinstance(raw, Mapping):
        issues.append(f"{domain} artefact missing raw observation object")

    if domain == "target_health":
        if bool(semantic.get("healthy")) != bool(evidence.target_health.healthy):
            issues.append("target_health artefact semantic.healthy disagrees")
        if bool(semantic.get("software_failure_detected")) != bool(
            evidence.target_health.software_failure_detected
        ):
            issues.append(
                "target_health artefact semantic.software_failure_detected disagrees"
            )
    elif domain == "process_termination":
        claimed = evidence.termination.classification.value
        if str(semantic.get("classification")) != claimed:
            issues.append(
                "process_termination artefact classification disagrees with evidence"
            )
        if bool(semantic.get("orderly_shutdown_acknowledged")) != bool(
            evidence.termination.orderly_shutdown_acknowledged
        ):
            issues.append(
                "process_termination artefact orderly_shutdown_acknowledged disagrees"
            )
    elif domain == "filesystem":
        if list(semantic.get("owned_paths") or []) != list(evidence.filesystem.owned_paths):
            issues.append("filesystem artefact owned_paths disagree with evidence")
        if list(semantic.get("still_present") or []) != list(
            evidence.filesystem.still_present
        ):
            issues.append("filesystem artefact still_present disagree with evidence")
    elif domain == "resources":
        if semantic.get("baseline_free_bytes") != evidence.resources.baseline_free_bytes:
            issues.append(
                "resources artefact baseline_free_bytes disagrees with evidence"
            )
        if semantic.get("final_free_bytes") != evidence.resources.final_free_bytes:
            issues.append("resources artefact final_free_bytes disagrees with evidence")
    return issues
