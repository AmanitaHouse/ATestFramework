from __future__ import annotations

import json
from pathlib import Path

import pytest

from atestframework.adapt.simulated import SimulatedAdapter
from atestframework.disposition.store import DispositionStore
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_test_definition
from atestframework.model.types import TestDefinition


@pytest.fixture
def state_dir(tmp_path: Path) -> Path:
    return tmp_path / "state"


@pytest.fixture
def store(state_dir: Path) -> DispositionStore:
    return DispositionStore(state_dir)


@pytest.fixture
def adapter() -> SimulatedAdapter:
    return SimulatedAdapter()


@pytest.fixture
def runner(store: DispositionStore, adapter: SimulatedAdapter) -> LifecycleRunner:
    return LifecycleRunner(store, adapter, target_id="sim-target")


def make_test(**overrides) -> TestDefinition:
    base = {
        "id": "t.sample",
        "description": "sample",
        "environment": "cli_without_workbench",
        "required_capabilities": ["sim.echo", "sim.baseline"],
        "resources": {"min_free_bytes": 100, "max_scratch_bytes": 65536},
        "safety": {"write_scope": "none"},
        "prepare": [],
        "execute": [{"op": "echo", "text": "ok"}],
        "assertions": [{"kind": "output_equals", "value": "ok"}],
        "evidence": [{"kind": "stdout"}],
        "cleanup": [],
        "cleanup_verify": [],
    }
    base.update(overrides)
    raw_ops = []
    for key in ("prepare", "execute", "cleanup"):
        raw_ops.extend(base.get(key) or [])
    mutating = any(
        isinstance(o, dict) and o.get("op") in {"mkdir", "write", "rmdir", "consume_memory"}
        for o in raw_ops
    )
    caps = list(base.get("required_capabilities") or [])
    for need in ("sim.echo", "sim.baseline"):
        if need not in caps:
            caps.append(need)
    if mutating:
        for need in ("sim.filesystem", "sim.cleanup"):
            if need not in caps:
                caps.append(need)
        safety = dict(base.get("safety") or {})
        safety["write_scope"] = "ram_volatile"
        base["safety"] = safety
        if not base.get("cleanup"):
            base["cleanup"] = [{"op": "rmdir", "path": "RAM:atest/t/"}]
        if not base.get("cleanup_verify"):
            base["cleanup_verify"] = [
                {"kind": "path_absent", "path": "RAM:atest/t/"},
                {"kind": "memory_restored"},
            ]
    base["required_capabilities"] = caps
    return load_test_definition(base)


def write_json(path: Path, data: dict) -> Path:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path
