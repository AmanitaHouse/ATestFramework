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
        "required_capabilities": ["sim.echo"],
        "resources": {"min_free_bytes": 100},
        "safety": {"write_scope": "ram_volatile"},
        "prepare": [],
        "execute": [{"op": "echo", "text": "ok"}],
        "assertions": [{"kind": "output_equals", "value": "ok"}],
        "evidence": [{"kind": "stdout"}],
        "cleanup": [],
        "cleanup_verify": [],
    }
    base.update(overrides)
    return load_test_definition(base)


def write_json(path: Path, data: dict) -> Path:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path
