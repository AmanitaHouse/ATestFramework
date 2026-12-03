from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from atestframework.validate.validate import load_and_validate

from .types import TestDefinition


def load_test_definition(data: dict[str, Any]) -> TestDefinition:
    """Load and validate a test definition (single path for CLI and programmatic use)."""
    return load_and_validate(data)


def load_test_file(path: str | Path) -> TestDefinition:
    text = Path(path).read_text(encoding="utf-8")
    data = json.loads(text)
    return load_test_definition(data)


def load_test_file_with_raw(path: str | Path) -> tuple[TestDefinition, dict[str, Any]]:
    text = Path(path).read_text(encoding="utf-8")
    data = json.loads(text)
    return load_test_definition(data), data
