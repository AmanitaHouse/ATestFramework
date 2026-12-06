"""Test definitions shown in the consumer documentation must stay valid and runnable."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from atestframework.adapt.factory import create_adapter
from atestframework.disposition.store import DispositionStore
from atestframework.lifecycle.runner import LifecycleRunner
from atestframework.model.load import load_test_definition
from atestframework.results.success import dimensions_fully_successful
from atestframework.target_config import TargetConfig

DOCS = Path(__file__).resolve().parents[2] / "docs" / "user"
JSON_BLOCK = re.compile(r"```json\n(.*?)```", re.S)


def _json_blocks(doc: str) -> list[dict]:
    text = (DOCS / doc).read_text(encoding="utf-8")
    return [json.loads(block) for block in JSON_BLOCK.findall(text)]


def _documented_tests() -> list[tuple[str, dict]]:
    found = []
    for path in sorted(DOCS.glob("*.md")):
        for block in _json_blocks(path.name):
            if isinstance(block, dict) and "execute" in block and "id" in block:
                found.append((f"{path.name}:{block['id']}", block))
    return found


@pytest.mark.parametrize("label,raw", _documented_tests(), ids=lambda v: v if isinstance(v, str) else "")
def test_documented_test_definition_validates(label, raw):
    load_test_definition(raw)


@pytest.mark.parametrize(
    "doc,test_id",
    [
        ("quick-start.md", "my.echo_pass"),
        ("application-lifecycle-and-managed-sessions.md", "my.app_lifecycle"),
    ],
)
def test_documented_example_passes_on_simulated_target(tmp_path, doc, test_id):
    raw = next(b for b in _json_blocks(doc) if b.get("id") == test_id)
    runner = LifecycleRunner(
        DispositionStore(tmp_path / "state"), create_adapter("simulated"), target_id="docs-sim",
    )
    result = runner.run(load_test_definition(raw), raw=raw)
    assert dimensions_fully_successful(result), result.to_dict()


def test_quick_start_target_configuration_is_valid():
    target = next(b for b in _json_blocks("quick-start.md") if "adapter" in b)
    assert set(target) <= set(TargetConfig().to_dict()) | {"extensions", "adapter_options"}
    assert target["adapter"] == "simulated"
