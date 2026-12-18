"""Tests for scripts/pull_schema.py: splitting a large schema into part files.

The Claude plugin directory asks for every file that isn't an image or font to
be under 256 KiB, so write_schema_files splits a schema's $defs across part
files and load_schema_file merges them back.
"""

import json

import pytest
from conftest import load_script

mod = load_script("scripts/pull_schema.py")


def _schema(defs: int, filler: int) -> dict:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Test",
        "type": "object",
        "$defs": {f"Type{i}": {"type": "object", "description": "x" * filler} for i in range(defs)},
        "$ref": "#/$defs/Type0",
    }


def test_small_schema_is_one_file(tmp_path):
    out = tmp_path / "test-metadata-schema.json"
    written = mod.write_schema_files(_schema(3, 10), out, max_bytes=10_000)
    assert written == [out]
    assert mod.PARTS_KEY not in json.loads(out.read_text())
    assert mod.load_schema_file(out) == _schema(3, 10)


def test_large_schema_splits_under_the_limit_and_loads_back(tmp_path):
    out = tmp_path / "test-metadata-schema.json"
    schema = _schema(40, 500)
    written = mod.write_schema_files(schema, out, max_bytes=5_000)
    assert len(written) > 2
    for path in written:
        assert path.stat().st_size <= 5_000, path.name
    main = json.loads(out.read_text())
    assert main[mod.PARTS_KEY] == [p.name for p in written[1:]]
    assert list(main)[:3] == ["$schema", "title", "type"]
    assert mod.load_schema_file(out) == schema


def test_stale_parts_are_removed(tmp_path):
    out = tmp_path / "test-metadata-schema.json"
    mod.write_schema_files(_schema(40, 500), out, max_bytes=5_000)
    assert list(tmp_path.glob("test-metadata-schema-part*.json"))
    mod.write_schema_files(_schema(3, 10), out, max_bytes=5_000)
    assert not list(tmp_path.glob("test-metadata-schema-part*.json"))
    assert mod.load_schema_file(out) == _schema(3, 10)


def test_a_definition_over_the_limit_is_refused(tmp_path):
    out = tmp_path / "test-metadata-schema.json"
    with pytest.raises(ValueError):
        mod.write_schema_files(_schema(2, 6_000), out, max_bytes=5_000)
    assert not out.exists()
