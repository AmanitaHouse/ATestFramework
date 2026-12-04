"""Unit tests for observation provenance mapping and RAM: path admission."""

from __future__ import annotations

import pytest

from atestframework.adapt.amigent.list_map import map_amiga_list
from atestframework.adapt.observation import (
    ObservationError,
    OFFLINE_MCP_PROVENANCE_SOURCE,
    public_directory_listing_observation_from_listing,
    validate_public_directory_listing_observation,
)
from atestframework.capability.classification import CapabilityTier
from atestframework.model.load import load_test_definition
from atestframework.validate import ValidationError


def test_from_listing_public_fields_only():
    listing = map_amiga_list(
        "DIR          0 2026-11-02 10:00:00 T",
        path="RAM:",
        recursive=False,
        provenance_tier=CapabilityTier.SIMULATED_VERIFICATION,
        provenance_source=OFFLINE_MCP_PROVENANCE_SOURCE,
    )
    public = public_directory_listing_observation_from_listing(listing)
    assert public["entry_count"] == 1
    assert public["path"] == "RAM:"
    assert public["provenance_source"] == OFFLINE_MCP_PROVENANCE_SOURCE
    assert "entries" not in public
    assert "formatted_listing" not in public
    validate_public_directory_listing_observation(public)


def test_from_listing_rejects_observed_provenance():
    listing = map_amiga_list(
        "DIR          0 2026-11-02 10:00:00 T",
        path="RAM:",
        recursive=False,
        provenance_tier="observed",
        provenance_source="physical_observation",
    )
    with pytest.raises(ObservationError, match="provenance"):
        public_directory_listing_observation_from_listing(listing)


def test_observation_admits_bare_ram_path():
    defn = load_test_definition(
        {
            "id": "ram-ok",
            "description": "d",
            "environment": "cli_without_workbench",
            "required_capabilities": ["obs.directory_listing", "sim.baseline"],
            "resources": {"min_free_bytes": 0, "max_scratch_bytes": 0},
            "safety": {"write_scope": "none"},
            "execute": [
                {
                    "op": "observe_directory_listing",
                    "path": "RAM:",
                    "recursive": False,
                }
            ],
            "assertions": [{"kind": "observation_entry_count_equals", "value": 1}],
            "evidence": [{"kind": "directory_listing_observation"}],
        }
    )
    assert defn.execute[0].args["path"] == "RAM:"


def test_mutating_ops_still_refuse_bare_ram():
    with pytest.raises(ValidationError, match="workspace|RAM:atest"):
        load_test_definition(
            {
                "id": "bad-mkdir",
                "description": "d",
                "environment": "cli_without_workbench",
                "required_capabilities": ["sim.filesystem", "sim.baseline", "sim.cleanup"],
                "resources": {"min_free_bytes": 0, "max_scratch_bytes": 0},
                "safety": {"write_scope": "ram_volatile"},
                "prepare": [{"op": "mkdir", "path": "RAM:"}],
                "execute": [{"op": "echo", "text": "x"}],
                "assertions": [{"kind": "output_equals", "value": "x"}],
                "evidence": [{"kind": "stdout"}],
                "cleanup": [],
                "cleanup_verify": [],
            }
        )
