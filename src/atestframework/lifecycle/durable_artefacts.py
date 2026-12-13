"""Durable host retention of observation artefacts (survives runner exit).

Persists raw observation bytes under a host directory. Digests are computed
from retained content; placeholders are refused. Semantic conclusions must be
entailed by raw observation contents — matching semantic declarations alone is
insufficient. Not a security sandbox.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Mapping

from atestframework.lifecycle.retained_artefacts import (
    RetainedArtefactRecord,
    RetainedArtefactStore,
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


def _raw_entails_health_semantic(raw: Mapping[str, Any], semantic: Mapping[str, Any]) -> list[str]:
    issues: list[str] = []
    quality = str(raw.get("observation_quality") or "")
    healthy = bool(semantic.get("healthy"))
    sf = bool(semantic.get("software_failure_detected"))
    if healthy:
        if quality != "verified_healthy":
            issues.append(
                "target_health semantic.healthy=True not entailed by raw "
                f"observation_quality={quality!r}"
            )
        excerpt = str(raw.get("screen_text_excerpt") or "")
        if not excerpt.strip():
            issues.append(
                "target_health semantic.healthy=True not entailed by empty "
                "raw screen_text_excerpt"
            )
        if raw.get("software_failure_tokens_present") is True:
            issues.append(
                "target_health semantic.healthy=True contradicts raw "
                "software_failure_tokens_present"
            )
    if sf and quality not in {"software_failure", "verified_healthy"}:
        # SF may be detected only with verified observation content.
        if quality in {"empty", "failed", "missing", ""}:
            issues.append(
                "target_health software_failure_detected not entailed by raw "
                f"observation_quality={quality!r}"
            )
    if quality in {"empty", "failed", "missing"} and healthy:
        issues.append(
            "target_health cannot be healthy when raw observation_quality is "
            f"{quality!r}"
        )
    return issues


def _raw_entails_termination_semantic(
    raw: Mapping[str, Any], semantic: Mapping[str, Any]
) -> list[str]:
    issues: list[str] = []
    classification = str(semantic.get("classification") or "")
    orderly = bool(semantic.get("orderly_shutdown_acknowledged"))
    if classification == "ORDERLY" or orderly:
        if raw.get("tasks_observation_ok") is not True:
            issues.append(
                "ORDERLY termination not entailed: raw tasks observation not ok"
            )
        if raw.get("fresh_final_observation") is False:
            issues.append(
                "ORDERLY termination refused: raw marks observation as stale "
                "(fresh final termination evidence required)"
            )
        if raw.get("termination_subject") == "interactive_shell":
            # Resident Echo completes inside the Shell. Orderly termination is
            # Shell/CLI absence, not a claim that a separate Echo process ended,
            # and not the functional oracle.
            if raw.get("shell_task_present") is not False:
                issues.append(
                    "ORDERLY termination not entailed: interactive Shell/CLI "
                    "task present or ambiguous"
                )
            if raw.get("separate_echo_process_terminated") is True:
                issues.append(
                    "ORDERLY termination must not claim a separate Echo process "
                    "terminated"
                )
            if raw.get("echo_task_present") is True:
                issues.append(
                    "ORDERLY termination not entailed: raw reports Echo task present"
                )
            return issues
        if raw.get("echo_task_present") is True:
            issues.append(
                "ORDERLY termination not entailed: raw reports Echo task present"
            )
        if raw.get("rc") != 0 or raw.get("oracle_ok") is not True:
            issues.append(
                "ORDERLY termination not entailed by raw Echo rc/oracle_ok"
            )
        if str(raw.get("outcome") or "") != "PASS":
            issues.append(
                "ORDERLY termination not entailed by raw Echo outcome"
            )
        if "shell_task_present" in raw and raw.get("shell_task_present") is not False:
            issues.append(
                "ORDERLY termination not entailed: interactive Shell/CLI "
                "task present or ambiguous"
            )
    return issues


def _raw_entails_filesystem_semantic(
    raw: Mapping[str, Any], semantic: Mapping[str, Any]
) -> list[str]:
    issues: list[str] = []
    presence = str(raw.get("presence_status") or "")
    still = list(semantic.get("still_present") or [])
    if still:
        if presence != "present":
            issues.append(
                "filesystem still_present not entailed by raw presence_status="
                f"{presence!r}"
            )
    else:
        # Clean claim: must be confirmed absent — empty listing / errors are not enough.
        if presence in {"empty_listing_ambiguous", "list_failed", "missing", ""}:
            issues.append(
                "filesystem clean (no still_present) not entailed by raw "
                f"presence_status={presence!r}; confirmed_absent required"
            )
        elif presence == "present":
            issues.append(
                "filesystem clean claim contradicts raw presence_status=present"
            )
        elif presence not in {"confirmed_absent", "present"}:
            # present handled above when still non-empty; allow confirmed_absent only
            if presence != "confirmed_absent":
                issues.append(
                    "filesystem clean claim requires raw presence_status="
                    "confirmed_absent"
                )
    return issues


def _raw_entails_resources_semantic(
    raw: Mapping[str, Any], semantic: Mapping[str, Any]
) -> list[str]:
    issues: list[str] = []
    for key in ("baseline_free_bytes", "final_free_bytes"):
        if key in semantic and key in raw and semantic.get(key) != raw.get(key):
            issues.append(
                f"resources semantic.{key} not equal to raw.{key}"
            )
    return issues


def semantic_issues_for_artefact(
    *,
    domain: str,
    payload: Mapping[str, Any],
    evidence: Any,
    binding_run_id: str = "",
    binding_target_id: str = "",
    verification_stage: str = "",
) -> list[str]:
    """Validate binding, evidence agreement, and raw→semantic entailment."""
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
        return issues

    # Evidence field agreement (declaration match).
    if domain == "target_health":
        if bool(semantic.get("healthy")) != bool(evidence.target_health.healthy):
            issues.append("target_health artefact semantic.healthy disagrees")
        if bool(semantic.get("software_failure_detected")) != bool(
            evidence.target_health.software_failure_detected
        ):
            issues.append(
                "target_health artefact semantic.software_failure_detected disagrees"
            )
        issues.extend(_raw_entails_health_semantic(raw, semantic))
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
        issues.extend(_raw_entails_termination_semantic(raw, semantic))
    elif domain == "filesystem":
        if list(semantic.get("owned_paths") or []) != list(evidence.filesystem.owned_paths):
            issues.append("filesystem artefact owned_paths disagree with evidence")
        if list(semantic.get("still_present") or []) != list(
            evidence.filesystem.still_present
        ):
            issues.append("filesystem artefact still_present disagree with evidence")
        issues.extend(_raw_entails_filesystem_semantic(raw, semantic))
    elif domain == "resources":
        if semantic.get("baseline_free_bytes") != evidence.resources.baseline_free_bytes:
            issues.append(
                "resources artefact baseline_free_bytes disagrees with evidence"
            )
        if semantic.get("final_free_bytes") != evidence.resources.final_free_bytes:
            issues.append("resources artefact final_free_bytes disagrees with evidence")
        issues.extend(_raw_entails_resources_semantic(raw, semantic))
    return issues
