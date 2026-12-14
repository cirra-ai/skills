"""scripts/update_eval_tool_schemas.py reads a tool catalog from the server or from a saved file."""

import pytest
from conftest import load_script

script = load_script("scripts/update_eval_tool_schemas.py")


def test_catalog_by_name_keys_declarations_by_tool_name():
    data = [
        {"name": "soql_query", "declaration": {"name": "soql_query", "description": "Query"}},
        {"declaration": {"name": "unnamed"}},
    ]

    assert script.catalog_by_name(data, "tools.json") == {
        "soql_query": {"name": "soql_query", "description": "Query"}
    }


def test_catalog_by_name_refuses_a_file_that_is_not_a_list():
    with pytest.raises(ValueError, match="tools.json is not a list of tools"):
        script.catalog_by_name({"tools": []}, "tools.json")


def test_tools_list_entry_has_the_shape_the_server_sends():
    entry = script.to_tools_list_entry(
        {
            "name": "soql_query",
            "description": "Query",
            "parameters": {"type": "object", "properties": {"sObject": {"type": "string"}}},
            "extra": {"annotations": {"readOnlyHint": True}},
        }
    )

    assert entry == {
        "name": "soql_query",
        "description": "Query",
        "inputSchema": {"type": "object", "properties": {"sObject": {"type": "string"}}},
        "annotations": {"readOnlyHint": True},
    }
