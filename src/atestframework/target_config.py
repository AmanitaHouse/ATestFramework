"""Target configuration separate from test definitions."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class TargetConfig:
    """Host-side target binding — never embed this in test JSON."""

    adapter: str = "simulated"
    target_id: str = "sim-target"
    # Disposition / exclusive execution ownership key. Workloads that share a
    # machine must use the same machine_id (and preferably the same state_dir).
    machine_id: str | None = None
    state_dir: str | None = None
    extensions: tuple[str, ...] = ()
    adapter_options: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "adapter": self.adapter,
            "target_id": self.target_id,
            "machine_id": self.machine_id,
            "state_dir": self.state_dir,
            "extensions": list(self.extensions),
            "adapter_options": dict(self.adapter_options),
        }


class TargetConfigError(ValueError):
    """Invalid target configuration."""


def load_target_config(path: Path | str | None) -> TargetConfig:
    """Load target config JSON.

    Adapter name existence is validated at ``create_adapter`` time so that
    extension modules may register additional adapters before construction.
    """
    if path is None:
        return TargetConfig()
    p = Path(path)
    raw = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise TargetConfigError("target config must be a JSON object")
    adapter = str(raw.get("adapter", "simulated")).strip()
    if not adapter:
        raise TargetConfigError("adapter must be a non-empty string")
    target_id = str(raw.get("target_id", "sim-target")).strip() or "sim-target"
    machine_raw = raw.get("machine_id")
    machine_id = None
    if machine_raw is not None:
        machine_id = str(machine_raw).strip() or None
    state_dir = raw.get("state_dir")
    if state_dir is not None:
        state_dir = str(state_dir)
    exts = raw.get("extensions") or []
    if not isinstance(exts, list) or not all(isinstance(x, str) for x in exts):
        raise TargetConfigError("extensions must be a list of module name strings")
    options = raw.get("adapter_options") or {}
    if not isinstance(options, dict):
        raise TargetConfigError("adapter_options must be an object")
    unknown = set(raw) - {
        "adapter",
        "target_id",
        "machine_id",
        "state_dir",
        "extensions",
        "adapter_options",
    }
    if unknown:
        raise TargetConfigError(f"unknown target config fields: {sorted(unknown)}")
    return TargetConfig(
        adapter=adapter,
        target_id=target_id,
        machine_id=machine_id,
        state_dir=state_dir,
        extensions=tuple(exts),
        adapter_options=dict(options),
    )
