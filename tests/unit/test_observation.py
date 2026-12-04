"""Unit tests for provider-independent directory listing observations."""

from __future__ import annotations

import pytest

from atestframework.adapt.observation import (
    ObservationError,
    bind_observation_to_request,
    public_directory_listing_observation,
    validate_public_directory_listing_observation,
)
from atestframework.model.load import load_test_definition
from atestframework.validate import ValidationError


def test_public_observation_omits_entry_bodies():
    obs = public_directory_listing_observation(
        path="RAM:atest/fixture/",
        recursive=False,
        empty_directory=False,
        entry_count=2,
    )
    assert "entries" not in obs
    assert obs["raw_listing_redacted"] is True
    assert obs["entry_count"] == 2


def test_validate_rejects_sensitive_fields():
    obs = public_directory_listing_observation(
        path="RAM:atest/fixture/",
        recursive=False,
        empty_directory=False,
        entry_count=2,
    )
    bad = dict(obs)
    bad["entry_names"] = ["x"]
    with pytest.raises(ObservationError, match="unknown fields|non-public"):
        validate_public_directory_listing_observation(bad)


def test_validate_does_not_coerce_entry_count_string():
    obs = public_directory_listing_observation(
        path="RAM:atest/fixture/",
        recursive=False,
        empty_directory=False,
        entry_count=2,
    )
    bad = dict(obs)
    bad["entry_count"] = "2"
    with pytest.raises(ObservationError, match="entry_count"):
        validate_public_directory_listing_observation(bad)


def test_bind_rejects_path_mismatch():
    obs = public_directory_listing_observation(
        path="RAM:atest/fixture/",
        recursive=False,
        empty_directory=False,
        entry_count=2,
    )
    with pytest.raises(ObservationError, match="path"):
        bind_observation_to_request(
            obs,
            requested_path="RAM:atest/other/",
            requested_recursive=False,
        )


def test_observation_definition_requires_zero_scratch_and_evidence():
    with pytest.raises(ValidationError, match="max_scratch_bytes"):
        load_test_definition(
            {
                "id": "x",
                "description": "d",
                "environment": "cli_without_workbench",
                "required_capabilities": ["obs.directory_listing", "sim.baseline"],
                "resources": {"min_free_bytes": 0, "max_scratch_bytes": 1},
                "safety": {"write_scope": "none"},
                "execute": [
                    {
                        "op": "observe_directory_listing",
                        "path": "RAM:atest/fixture/",
                        "recursive": False,
                    }
                ],
                "assertions": [
                    {"kind": "observation_entry_count_equals", "value": 2},
                ],
                "evidence": [{"kind": "directory_listing_observation"}],
            }
        )
