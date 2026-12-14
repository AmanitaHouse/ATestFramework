"""Lock the ApolloOS Search unterminated-line oracle. No target contact."""

from __future__ import annotations

import json
from pathlib import Path

RECORD = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "discovery"
    / "fixtures"
    / "apolloos-search-unterminated-line"
    / "expected.json"
)

HAYSTACK = b"needle"
EXPECTED = b"     1 needle\n"


def test_unterminated_final_line_oracle_is_independent_of_a_run():
    record = json.loads(RECORD.read_text(encoding="utf-8"))
    haystack = bytes.fromhex(record["haystack_hex"])
    expected = bytes.fromhex(record["expected_stdout_hex"])
    assert haystack == HAYSTACK
    assert b"\n" not in haystack
    assert record["haystack_terminating_newline"] is False
    assert expected == EXPECTED
    assert record["expected_stdout_bytes"] == len(EXPECTED)
    assert record["expected_return_value"] == 0
    assert record["version_string"] == "$VER: Search 42.4 (6.4.2008)"
    binary = record["distributed_binary"]
    assert binary["status"] == "measured"
    assert binary["byte_length"] == 8856
    assert binary["sha256"] == (
        "71948c64928ff9867a1c612a607464aecd1d39fef907390d3733484b93001eb5"
    )
    assert binary["version_string"] == "$VER: Search 42.4 (6.4.2008)"
    assert record["not_the_subject"] == "Commodore AmigaOS 3.1 C:Search"
    assert record["source_commit"] == "d08427416c7ce7676b06941d3a8994c9d05d69db"
