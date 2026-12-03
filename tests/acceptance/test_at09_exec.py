from __future__ import annotations

import pytest

from atestframework.validate import ValidationError, validate_test_definition
from conftest import make_test


def test_at09_physical_exec_blocked():
    with pytest.raises(ValidationError, match="Area C"):
        validate_test_definition(make_test(execute=[{"op": "amiga_exec"}]))
