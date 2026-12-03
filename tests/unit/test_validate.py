from __future__ import annotations

import pytest

from atestframework.model.load import load_test_definition
from atestframework.validate import ValidationError, validate_test_definition
from conftest import make_test


def test_valid_definition_passes():
    validate_test_definition(make_test())


def test_unknown_operation_fails_closed():
    with pytest.raises(ValidationError, match="unknown operation"):
        load_test_definition({
            "id": "x", "description": "d",
            "environment": "cli_without_workbench",
            "required_capabilities": ["sim.echo", "sim.baseline"],
            "safety": {"write_scope": "none"},
            "execute": [{"op": "teleport"}],
            "assertions": [{"kind": "always_pass"}],
        })


def test_physical_exec_blocked_at_validation():
    with pytest.raises(ValidationError, match="Area C"):
        make_test(execute=[{"op": "exec", "line": "Dir"}])


def test_unclassified_write_scope_refused():
    with pytest.raises(ValidationError, match="unclassified write_scope"):
        load_test_definition({
            "id": "x", "description": "d",
            "environment": "cli_without_workbench",
            "required_capabilities": ["sim.echo", "sim.baseline"],
            "safety": {"write_scope": "mystery"},
            "execute": [{"op": "echo", "text": "a"}],
            "assertions": [{"kind": "always_pass"}],
        })


def test_missing_id_refused():
    with pytest.raises(ValidationError, match="id"):
        make_test(id="")


def test_load_roundtrip_json_object():
    defn = load_test_definition({
        "id": "x",
        "description": "d",
        "environment": "workbench",
        "required_capabilities": ["sim.echo", "sim.baseline"],
        "safety": {"write_scope": "none"},
        "resources": {"min_free_bytes": 0, "max_scratch_bytes": 0},
        "execute": [{"op": "noop"}],
        "assertions": [{"kind": "always_pass"}],
    })
    assert defn.environment == "workbench"


def test_unknown_safety_rejected_before_discard():
    with pytest.raises(ValidationError, match="unknown safety"):
        load_test_definition({
            "id": "x", "description": "d",
            "environment": "cli_without_workbench",
            "required_capabilities": ["sim.echo", "sim.baseline"],
            "safety": {"write_scope": "none", "extra_flag": True},
            "execute": [{"op": "echo", "text": "a"}],
            "assertions": [{"kind": "always_pass"}],
        })


def test_coerced_string_bytes_rejected():
    with pytest.raises(ValidationError, match="must be int"):
        load_test_definition({
            "id": "x", "description": "d",
            "environment": "cli_without_workbench",
            "required_capabilities": [
                "sim.echo", "sim.baseline", "sim.filesystem", "sim.cleanup",
            ],
            "safety": {"write_scope": "ram_volatile"},
            "resources": {"min_free_bytes": 1, "max_scratch_bytes": 100},
            "prepare": [{"op": "mkdir", "path": "RAM:atest/t/", "bytes": "64"}],
            "execute": [{"op": "echo", "text": "a"}],
            "assertions": [{"kind": "always_pass"}],
            "cleanup": [{"op": "rmdir", "path": "RAM:atest/t/"}],
            "cleanup_verify": [{"kind": "memory_restored"}],
        })


def test_ambiguous_path_rejected():
    with pytest.raises(ValidationError, match="ambiguous|empty|volume"):
        load_test_definition({
            "id": "x", "description": "d",
            "environment": "cli_without_workbench",
            "required_capabilities": [
                "sim.echo", "sim.baseline", "sim.filesystem", "sim.cleanup",
            ],
            "safety": {"write_scope": "ram_volatile"},
            "resources": {"min_free_bytes": 1, "max_scratch_bytes": 100},
            "prepare": [{"op": "mkdir", "path": "RAM:atest/../etc/"}],
            "execute": [{"op": "echo", "text": "a"}],
            "assertions": [{"kind": "always_pass"}],
            "cleanup": [{"op": "rmdir", "path": "RAM:atest/../etc/"}],
            "cleanup_verify": [{"kind": "memory_restored"}],
        })
