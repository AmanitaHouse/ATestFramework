"""Test definitions shown in the consumer documentation must stay valid and runnable."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import atestframework
from atestframework.adapt.factory import create_adapter
from atestframework.cli import load_suite_manifest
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


@pytest.mark.parametrize(
    "doc", ["quick-start.md", "installation-and-suites.md"],
)
def test_documented_suite_manifests_validate(tmp_path, doc):
    manifests = [b for b in _json_blocks(doc) if isinstance(b, dict) and "tests" in b]
    assert manifests
    for i, manifest in enumerate(manifests):
        path = tmp_path / f"{i}.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        load_suite_manifest(path)


DEV_ONLY_COMMANDS = ("atest --version", "atest list-capabilities")
BASH_BLOCK = re.compile(r"```bash\n(.*?)```", re.S)


def test_install_instructions_match_the_installed_version():
    quick_start = (DOCS / "quick-start.md").read_text(encoding="utf-8")
    every_source = BASH_BLOCK.search(quick_start, quick_start.index("work with every source")).group(1)
    assert not any(cmd in every_source for cmd in DEV_ONLY_COMMANDS), every_source
    assert "### If you installed `0.1.0rc1`" in quick_start
    readme = (DOCS.parents[1] / "README.md").read_text(encoding="utf-8")
    readme_quick_start = BASH_BLOCK.search(readme, readme.index("## Quick start for consumers")).group(1)
    if any(cmd in readme_quick_start for cmd in DEV_ONLY_COMMANDS):
        assert atestframework.__version__ != "0.1.0rc1"
        assert "@v0.1.0rc1\"" not in readme_quick_start, readme_quick_start
        if ".dev" in atestframework.__version__:
            # During post-release development cycles, consumer quick-start remains pinned
            # to the latest published tag rather than referencing an unpublished .dev tag.
            assert "@v0.1.0rc2\"" in readme_quick_start, readme_quick_start
            assert f"@v{atestframework.__version__}\"" not in readme_quick_start
        else:
            # The package version may be set before its tag exists. The quick
            # start then keeps the published tag and says the new version is
            # not published, instead of advertising a tag that does not exist.
            proposed = f"@v{atestframework.__version__}\""
            if proposed not in readme_quick_start:
                assert "@v0.1.0rc2\"" in readme_quick_start, readme_quick_start
                assert "not published" in readme.lower()
            else:
                assert proposed in readme_quick_start


def test_quick_start_target_configuration_is_valid():
    target = next(b for b in _json_blocks("quick-start.md") if "adapter" in b)
    assert set(target) <= set(TargetConfig().to_dict()) | {"extensions", "adapter_options"}
    assert target["adapter"] == "simulated"
