from __future__ import annotations

import pytest

from atestframework.model.load import load_test_definition
from atestframework.validate import ValidationError, validate_test_definition
from conftest import make_test


def test_valid_definition_passes():
    validate_test_definition(make_test())


def test_unknown_operation_fails_closed():
    with pytest.raises(ValidationError, match="unknown operation"):
        validate_test_definition(make_test(execute=[{"op": "teleport"}]))


def test_physical_exec_blocked_at_validation():
    with pytest.raises(ValidationError, match="Area C"):
        validate_test_definition(make_test(execute=[{"op": "exec", "line": "Dir"}]))


def test_unclassified_write_scope_refused():
    with pytest.raises(ValidationError, match="unclassified write_scope"):
        validate_test_definition(make_test(safety={"write_scope": "mystery"}))


def test_missing_id_refused():
    with pytest.raises(ValidationError, match="id"):
        validate_test_definition(make_test(id=""))


def test_load_roundtrip_json_object():
    defn = load_test_definition({
        "id": "x",
        "description": "d",
        "environment": "workbench",
        "required_capabilities": ["sim.echo"],
        "safety": {"write_scope": "none"},
        "execute": [{"op": "noop"}],
        "assertions": [{"kind": "always_pass"}],
    })
    validate_test_definition(defn)
    assert defn.environment == "workbench"
