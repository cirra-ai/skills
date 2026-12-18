"""Tests for scripts/pull_schema.py: splitting a large schema into part files.

The Claude plugin directory asks for every file that isn't an image or font to
be under 256 KiB, so write_schema_files splits a schema's $defs across part
files and load_schema_file merges them back.
"""

import json

import jsonschema
import pytest
from conftest import load_script

mod = load_script("scripts/pull_schema.py")


def _schema(defs: int, filler: int) -> dict:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Test",
        "type": "object",
        "$defs": {
            f"Type{i}": {
                "type": "object",
                "description": "x" * filler,
                # Each type points at the next, so references cross part files.
                "properties": {"next": {"$ref": f"#/$defs/Type{(i + 1) % defs}"}},
            }
            for i in range(defs)
        },
        "$ref": "#/$defs/Type0",
    }


def _standard_validator(paths, main_path):
    """A plain jsonschema validator over the files, with no merging."""
    referencing = pytest.importorskip("referencing")
    docs = {path: json.loads(path.read_text()) for path in paths}
    resources = {path: referencing.Resource.from_contents(doc) for path, doc in docs.items()}
    registry = referencing.Registry().with_resources(
        (resource.id() or path.name, resource) for path, resource in resources.items()
    )
    return jsonschema.Draft202012Validator(docs[main_path], registry=registry), docs, registry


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


@pytest.mark.parametrize("schema_id", ["https://example.com/schemas/test-metadata.json", None])
def test_a_standard_validator_resolves_the_split_files(tmp_path, schema_id):
    out = tmp_path / "test-metadata-schema.json"
    schema = _schema(40, 500)
    if schema_id:
        schema = {"$id": schema_id, **schema}
    written = mod.write_schema_files(schema, out, max_bytes=5_000)
    assert len(written) > 2
    validator, docs, registry = _standard_validator(written, out)
    # Every $ref in every file resolves, across files too.
    crossing = 0
    for path, doc in docs.items():
        resolver = registry.resolver(base_uri=doc.get("$id") or path.name)
        for ref in _refs(doc):
            resolver.lookup(ref)
            crossing += not ref.startswith("#")
    assert crossing
    # A nested instance walks through all 40 types without an unresolved $ref.
    instance = {}
    for _ in range(45):
        instance = {"next": instance}
    assert list(validator.iter_errors(instance)) == []
    assert list(validator.iter_errors({"next": {"next": 5}}))
    assert mod.load_schema_file(out) == schema


def test_the_main_file_can_hold_no_definitions(tmp_path):
    # The header and the first definition don't fit in one file together, but
    # each fits on its own.
    out = tmp_path / "test-metadata-schema.json"
    schema = _schema(2, 2_000)
    schema["description"] = "h" * 3_000
    written = mod.write_schema_files(schema, out, max_bytes=5_000)
    main = json.loads(out.read_text())
    assert main["$defs"] == {}
    assert main["$ref"] == "test-metadata-schema-part2.json#/$defs/Type0"
    for path in written:
        assert path.stat().st_size <= 5_000, path.name
    assert mod.load_schema_file(out) == schema


def _refs(node):
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str):
                yield value
            else:
                yield from _refs(value)
    elif isinstance(node, list):
        for value in node:
            yield from _refs(value)
