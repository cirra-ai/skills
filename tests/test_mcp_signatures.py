"""Tests for scripts/check_mcp_signatures.py.

The checker runs in CI via scripts/validate-skills.sh, so false positives matter
as much as detection. Benign shapes that exist in the skills today are pinned
below next to the real mistakes the checker must catch.
"""

import json
import time
from pathlib import Path

import pytest
from conftest import load_script

checker = load_script("scripts/check_mcp_signatures.py")

REPO_ROOT = Path(__file__).parent.parent


def messages(tmp_path: Path, content: str) -> list[str]:
    md = tmp_path / "doc.md"
    md.write_text(content, encoding="utf-8")
    return [f.message for f in checker.check_file(md)]


def fenced(code: str) -> str:
    return f"```\n{code}\n```\n"


# ── Real mistakes it must catch ───────────────────────────────────────────────


def test_query_parameter_is_rejected(tmp_path):
    out = messages(tmp_path, fenced('soql_query(query="SELECT Id FROM Account")'))
    assert any("no `query=`" in m for m in out)


def test_missing_fields_and_where(tmp_path):
    out = messages(tmp_path, fenced('tooling_api_query(sObject="ApexClass")'))
    assert any("`fields=`" in m for m in out)
    assert any("`whereClause=`" in m for m in out)


def test_delete_with_records(tmp_path):
    out = messages(tmp_path, fenced('sobject_dml(operation="delete", sObject="Account", records=[{"Id": "001"}])'))
    assert any("recordIds" in m for m in out)


def test_sobjecttype_and_orgalias(tmp_path):
    out = messages(
        tmp_path,
        fenced('sobject_dml(operation="insert", sobjectType="Account", records=[{"Name": "x"}], orgAlias="dev")'),
    )
    assert any("sobjectType" in m for m in out)
    assert any("orgAlias" in m for m in out)


def test_create_operation(tmp_path):
    out = messages(tmp_path, fenced('sobject_dml(operation="create", sObject="Account", records=[])'))
    assert any("`insert`" in m for m in out)


def test_order_by_inside_where(tmp_path):
    out = messages(
        tmp_path,
        fenced(
            'soql_query(sObject="Account", fields=["Id"], whereClause="Name != null ORDER BY CreatedDate DESC LIMIT 5")'
        ),
    )
    assert any("orderBy" in m for m in out)


def test_inline_code_span_is_scanned(tmp_path):
    out = messages(tmp_path, 'Use `soql_query(sObject="Account")` to list accounts.')
    assert out


def test_tooling_dml_delete_with_records(tmp_path):
    # Shipped in tests/integration/99_cleanup.md; the server schema has no `records`.
    out = messages(tmp_path, fenced('tooling_api_dml(operation="delete", sObject="ApexClass", records=[{"Id": "01p"}])'))
    assert any("tooling_api_dml" in m and "`records=`" in m for m in out)


def test_paren_inside_string_does_not_hide_the_call(tmp_path):
    # An unmatched "(" in an Apex Body used to unbalance extraction, so the call
    # was skipped and its bad `records=` never reported.
    code = """tooling_api_dml(operation="insert", sObject="ApexClass", records=[{"Body": "public class X { String token = '('; }"}])"""
    out = messages(tmp_path, fenced(code))
    assert any("tooling_api_dml" in m and "`records=`" in m for m in out)


def test_paren_inside_where_clause_does_not_hide_the_call(tmp_path):
    code = """soql_query(sObject="Case", fields=["Id"], whereClause="Subject LIKE '%:)%'", query="x")"""
    out = messages(tmp_path, fenced(code))
    assert any("no `query=`" in m for m in out)


def test_tooling_dml_with_record_ids(tmp_path):
    out = messages(tmp_path, fenced('tooling_api_dml(operation="delete", sObject="ApexClass", recordIds=["01p"])'))
    assert any("tooling_api_dml" in m and "`recordIds=`" in m for m in out)


def test_bulk_filter_without_set(tmp_path):
    out = messages(tmp_path, fenced('bulk_dml(operation="update", sObject="Account", whereClause="Industry = null")'))
    assert any("add `set=`" in m for m in out)


def test_bulk_set_without_filter(tmp_path):
    out = messages(tmp_path, fenced('bulk_dml(operation="update", sObject="Account", set={"Industry": "Retail"})'))
    assert any("add `whereClause=`" in m for m in out)


def test_bulk_expected_count_without_filter(tmp_path):
    out = messages(tmp_path, fenced('bulk_dml(operation="update", sObject="Account", expectedCount=250)'))
    assert any("`expectedCount=`" in m for m in out)


def test_bulk_filter_on_delete(tmp_path):
    code = 'bulk_dml(operation="delete", sObject="Account", whereClause="Name LIKE \'Test%\'", set={"Name": null})'
    out = messages(tmp_path, fenced(code))
    assert any("`update` only" in m for m in out)


def test_bulk_filter_with_limit_inside_where(tmp_path):
    code = 'bulk_dml(operation="update", sObject="Account", whereClause="Industry = null LIMIT 10", set={"Industry": "Retail"})'
    out = messages(tmp_path, fenced(code))
    assert any("not whereClause" in m for m in out)


def test_paren_inside_string_does_not_end_the_call(tmp_path):
    # An unbalanced "(" inside the filter must not hide the missing `set=`.
    code = 'bulk_dml(operation="update", sObject="Account", whereClause="Name LIKE \'%(%\'")'
    out = messages(tmp_path, fenced(code))
    assert any("add `set=`" in m for m in out)


def test_operation_text_inside_a_value_is_not_the_operation(tmp_path):
    # `operation='update'` inside `set` must not mask the real `operation="delete"`.
    code = (
        'bulk_dml(set={"Description": "operation=\'update\'"}, whereClause="Id != null", '
        'operation="delete", sObject="Account")'
    )
    out = messages(tmp_path, fenced(code))
    assert any("not `delete`" in m for m in out)


# ── Benign shapes it must accept ──────────────────────────────────────────────


def test_complete_query_call_passes(tmp_path):
    code = """soql_query(
  sObject="Account",
  fields=["Id", "Name", "Owner.Name"],
  whereClause="Industry = 'Technology'",
  orderBy="CreatedDate DESC",
  limit=50
)"""
    assert messages(tmp_path, fenced(code)) == []


def test_delete_with_record_ids_passes(tmp_path):
    assert messages(tmp_path, fenced('sobject_dml(operation="delete", sObject="Account", recordIds=["001"])')) == []


def test_keys_inside_record_literals_are_not_kwargs(tmp_path):
    code = 'sobject_dml(operation="update", sObject="Account", records=[{"Id": "001", "query": "x", "sobjectType": "y"}])'
    assert messages(tmp_path, fenced(code)) == []


def test_equals_inside_quoted_strings_is_not_a_kwarg(tmp_path):
    # `query=` and `sobjectType=` here are SOQL/text content, not parameters.
    code = """soql_query(
  sObject="Case",
  fields=["Id", "Subject"],
  whereClause="Subject LIKE '%query=%' AND Description LIKE '%sobjectType=%'"
)"""
    assert messages(tmp_path, fenced(code)) == []


def test_escaped_quote_inside_string_does_not_end_it(tmp_path):
    code = 'soql_query(sObject="Account", fields=["Id"], whereClause="Name = \'O\\\'Brien query=\'")'
    assert messages(tmp_path, fenced(code)) == []


def test_prose_mentions_are_ignored(tmp_path):
    assert messages(tmp_path, "Call soql_query(query) as described above.") == []


def test_allow_marker_suppresses(tmp_path):
    content = "<!-- mcp-signatures: allow -->\n" + fenced('soql_query(query="SELECT Id FROM Account")')
    assert messages(tmp_path, content) == []


def test_tool_names_in_other_tools_are_ignored(tmp_path):
    # bulk_query has an optional whereClause; it is not checked.
    assert messages(tmp_path, fenced('bulk_query(sObject="Account", fields=["Id"])')) == []


def test_tooling_dml_delete_with_record_is_rejected(tmp_path):
    out = messages(tmp_path, fenced('tooling_api_dml(operation="delete", sObject="Flow", record={"Id": "301"})'))
    assert out == ["tooling_api_dml delete: use `recordId=`, not `record=`"]


def test_tooling_dml_single_record_passes(tmp_path):
    code = """tooling_api_dml(operation="insert", sObject="ApexClass", record={"Name": "X", "Body": "records = new List<Account>();"})
tooling_api_dml(operation="delete", sObject="ApexClass", recordId="01p")"""
    assert messages(tmp_path, fenced(code)) == []


def test_bulk_update_by_filter_passes(tmp_path):
    code = """bulk_dml(
  operation="update",
  sObject="Contact",
  whereClause="MailingCountry = 'NL'",
  set={"Region__c": "EMEA"},
  expectedCount=250
)"""
    assert messages(tmp_path, fenced(code)) == []


def test_bulk_dml_without_filter_passes(tmp_path):
    assert messages(tmp_path, fenced('bulk_dml(operation="delete", sObject="Account", recordIds=["001"])')) == []
    assert messages(tmp_path, fenced('bulk_dml(jobId="buw_123", abort=true)')) == []


def test_paren_inside_string_passes(tmp_path):
    code = 'bulk_dml(operation="update", sObject="Account", whereClause="Name LIKE \'%)%\'", set={"Industry": "Retail"})'
    assert messages(tmp_path, fenced(code)) == []
    code = 'soql_query(sObject="Account", fields=["Id"], whereClause="Name LIKE \'%)%\'")'
    assert messages(tmp_path, fenced(code)) == []


def test_operation_text_inside_a_value_passes(tmp_path):
    code = (
        'bulk_dml(set={"Description": "operation=\'delete\'"}, whereClause="Id != null", '
        'operation="update", sObject="Account")'
    )
    assert messages(tmp_path, fenced(code)) == []


# ── Live catalog checks (against fixture catalogs; no network) ────────────────

# A cut-down catalog in the shape GET /v1/mcp/tools returns.
CATALOG = [
    {
        "name": "soql_query",
        "declaration": {
            "parameters": {
                "type": "object",
                "properties": {
                    "sObject": {"type": "string"},
                    "fields": {"type": "array"},
                    "whereClause": {"type": "string"},
                    "limit": {"type": "number"},
                    "sf_user": {"type": "string"},
                },
                "required": ["sObject", "fields", "whereClause"],
                "additionalProperties": False,
            }
        },
    },
    {
        "name": "sobject_dml",
        "declaration": {
            "parameters": {
                "type": "object",
                "properties": {
                    "operation": {"type": "string", "enum": ["insert", "update", "delete", "upsert"]},
                    "sObject": {"type": "string"},
                    "records": {"type": "array"},
                    "recordIds": {"type": "array"},
                },
                "required": ["operation", "sObject"],
            }
        },
    },
    {
        "name": "sobjects_list",
        "declaration": {
            "parameters": {
                "type": "object",
                "properties": {"customObjectsOnly": {"type": "boolean"}},
                "required": ["customObjectsOnly"],
            }
        },
    },
    {
        "name": "metadata_create",
        "declaration": {
            "parameters": {
                "type": "object",
                "properties": {"type": {"type": "string"}, "metadata": {"type": "array"}},
                "required": ["type", "metadata"],
            }
        },
    },
    {
        "name": "sobject_create",
        "declaration": {
            "parameters": {
                "type": "object",
                "properties": {"sObject": {"type": "string"}},
                "required": ["sObject"],
                "additionalProperties": True,
            }
        },
    },
]


def catalog(server: str = "develop", other_names=("experience_site_read",)):
    return checker.Catalog(server, checker.parse_catalog(CATALOG), set(other_names))


def live(tmp_path: Path, content: str, name: str = "doc.md", cat=None) -> list[str]:
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return [f.message for f in checker.check_file(path, cat or catalog())]


def test_catalog_flags_a_tool_the_server_lacks(tmp_path):
    out = live(tmp_path, fenced('connect_rest(method="GET", path="/connect/communities")'))
    assert out == ["[develop] connect_rest: not a tool on the develop server"]


def test_catalog_flags_another_servers_tool(tmp_path):
    out = live(tmp_path, fenced('experience_site_read(operation="list_sites")'), cat=catalog("prod"))
    assert out == ["[prod] experience_site_read: not a tool on the prod server"]


def test_catalog_flags_a_prefixed_call(tmp_path):
    out = live(tmp_path, fenced('mcp__cirra-ai__connect_rest(method="GET")'))
    assert out == ["[develop] connect_rest: not a tool on the develop server"]


@pytest.mark.parametrize("prefix", ["mcp__cirra-ai__", "mcp__Cirra_AI__", "mcp__Cirra_AI_Dev__"])
def test_catalog_flags_an_unknown_tool_behind_a_cirra_prefix(tmp_path, prefix):
    # A misspelled name is in no catalog, but the prefix says it is a Cirra AI tool.
    out = live(tmp_path, fenced(f'{prefix}metadata_creat(type="Flow")'))
    assert out == ["[develop] metadata_creat: not a tool on the develop server"]
    assert live(tmp_path, f"Call `{prefix}metadata_creat` first.") == [
        "[develop] metadata_creat: not a tool on the develop server"
    ]


def test_unknown_names_without_a_cirra_prefix_are_not_tool_calls(tmp_path):
    # Another server's tool, or any other function, is not ours to check.
    assert live(tmp_path, fenced('mcp__github__create_issue(title="x")\nprint(len(rows))')) == []
    assert live(tmp_path, "Run `mcp__github__create_issue` for that.") == []


def test_static_rules_see_a_prefixed_call(tmp_path):
    code = fenced('mcp__cirra-ai__soql_query(query="SELECT Id FROM Account")')
    expected = ["soql_query: no `query=` parameter; use sObject/fields/whereClause"]
    assert messages(tmp_path, code) == expected
    assert live(tmp_path, code) == expected


def test_catalog_keeps_params_the_static_rules_did_not_see(tmp_path):
    # The catalog pass leaves a parameter to the static rules only for a call they matched.
    path = tmp_path / "doc.md"
    code = 'soql_query(query="SELECT Id FROM Account")'
    out = [
        f.message
        for f in checker._check_catalog_region(path, [code], 1, code, False, catalog(), static_parens=set())
    ]
    assert out == [
        "[develop] soql_query: no `query=` parameter",
        "[develop] soql_query: missing required `sObject=`",
        "[develop] soql_query: missing required `fields=`",
        "[develop] soql_query: missing required `whereClause=`",
    ]


def test_catalog_flags_an_inline_mention_of_a_missing_tool(tmp_path):
    assert live(tmp_path, "Use `connect_rest` for that.") == [
        "[develop] connect_rest: not a tool on the develop server"
    ]
    assert live(tmp_path, "Use `connect_rest()` for that.") == [
        "[develop] connect_rest: not a tool on the develop server"
    ]
    assert live(tmp_path, "Use `soql_query` or `logout` for that.") == []


def test_catalog_flags_an_unknown_parameter(tmp_path):
    out = live(tmp_path, fenced('soql_query(sObject="Account", fields=["Id"], whereClause="Id != null", bogus=1)'))
    assert out == ["[develop] soql_query: no `bogus=` parameter"]


def test_catalog_allows_extra_parameters_when_the_schema_does(tmp_path):
    assert live(tmp_path, fenced('sobject_create(sObject="Invoice__c", label="Invoice")')) == []


def test_catalog_flags_a_missing_required_parameter(tmp_path):
    assert live(tmp_path, fenced("sobjects_list()")) == ["[develop] sobjects_list: missing required `customObjectsOnly=`"]
    assert live(tmp_path, fenced('metadata_create(type="Flow")')) == [
        "[develop] metadata_create: missing required `metadata=`"
    ]


def test_catalog_skips_required_for_inline_shorthand_and_sketches(tmp_path):
    assert live(tmp_path, "List them with `sobjects_list()` or `metadata_create(type, metadata)`.") == []
    assert live(tmp_path, fenced('metadata_create(type="Flow", ...)')) == []
    assert live(tmp_path, fenced('metadata_create(type="Flow", **)')) == []


def test_ellipsis_inside_a_quoted_value_is_not_a_sketch(tmp_path):
    # "<targetConfigs>...</targetConfigs>" is a value, not an omitted argument.
    present = fenced(
        'metadata_create(type="<targetConfigs>...</targetConfigs>", metadata=[{"fullName": "X"}])'
    )
    assert live(tmp_path, present) == []
    missing = fenced('metadata_create(type="<targetConfigs>...</targetConfigs>")')
    assert live(tmp_path, missing) == ["[develop] metadata_create: missing required `metadata=`"]
    # ** inside a quoted value does not hide a missing required parameter either.
    starred = fenced('metadata_create(type="a**b")')
    assert live(tmp_path, starred) == ["[develop] metadata_create: missing required `metadata=`"]


def test_catalog_does_not_read_a_name_and_a_parenthesis_as_a_call(tmp_path):
    assert live(tmp_path, fenced("Retrieve flows via metadata_create (Cirra AI MCP Server)")) == []


def test_catalog_flags_a_literal_outside_the_enum(tmp_path):
    out = live(tmp_path, fenced('sobject_dml(operation="merge", sObject="Account", records=[{"Id": "001"}])'))
    assert out == ['[develop] sobject_dml: `operation="merge"` is not one of `insert`, `update`, `delete`, `upsert`']


def test_catalog_skips_placeholders_and_choice_lists(tmp_path):
    assert live(tmp_path, fenced('sobject_dml(operation="[operation]", sObject="Account")')) == []
    assert live(tmp_path, fenced('sobject_dml(operation="<op>", sObject="Account")')) == []
    assert live(tmp_path, "`sobject_dml(operation=\"insert\"|\"update\", sObject=\"Account\")`") == []


def test_literal_regex_does_not_backtrack_exponentially():
    # An unterminated string of escapes used to take seconds (CodeQL py/redos).
    start = time.perf_counter()
    assert checker.LITERAL_RE.match('"' + "\\a" * 5000) is None
    assert time.perf_counter() - start < 1
    assert checker.LITERAL_RE.match('"a\\"b"').group(2) == 'a\\"b'
    assert checker.LITERAL_RE.match("'insert'").group(2) == "insert"
    assert checker.LITERAL_RE.match('"json"|"xml"') is None


def test_catalog_does_not_repeat_static_findings(tmp_path):
    out = live(tmp_path, fenced('soql_query(query="SELECT Id FROM Account")'))
    assert out == ["soql_query: no `query=` parameter; use sObject/fields/whereClause"]
    out = live(tmp_path, fenced('sobject_dml(operation="create", sObject="Account", records=[])'))
    assert out == ["sobject_dml: operation is `insert`, not `create`"]


def test_catalog_flags_org_alias_on_tools_the_static_rules_skip(tmp_path):
    out = live(tmp_path, fenced('metadata_create(type="Flow", metadata=[{"fullName": "X"}], orgAlias="prod")'))
    assert out == ["[develop] metadata_create: no `orgAlias=` parameter"]


def test_catalog_allows_local_tools(tmp_path):
    assert live(tmp_path, fenced("logout()")) == []


def test_catalog_honors_the_allow_marker(tmp_path):
    content = "<!-- mcp-signatures: allow -->\n" + fenced('connect_rest(method="GET")')
    assert live(tmp_path, content) == []


# ── Operations named in prose (rule 14) ──────────────────────────────────────

# A develop catalog whose cms_content has two operations the prod catalog lacks, as when
# get_space_channels / set_space_channels shipped to develop first. cms_delivery shares
# `search` with cms_content; on prod only cms_content has it.
CMS_CONTENT_OPS = ["search", "get", "list_spaces", "get_space", "list_channels", "publish"]
CMS_DELIVERY_OPS = ["list_channels", "get_content", "search"]


def ops_tool(name: str, ops: list[str]) -> dict:
    return {
        "name": name,
        "declaration": {
            "parameters": {
                "type": "object",
                "properties": {"operation": {"type": "string", "enum": ops}, "spaceId": {"type": "string"}},
                "required": ["operation"],
            }
        },
    }


OPS_CATALOGS = {
    "develop": CATALOG
    + [
        ops_tool("cms_content", CMS_CONTENT_OPS + ["get_space_channels", "set_space_channels"]),
        ops_tool("cms_delivery", CMS_DELIVERY_OPS),
    ],
    "prod": CATALOG
    + [
        ops_tool("cms_content", CMS_CONTENT_OPS),
        ops_tool("cms_delivery", [op for op in CMS_DELIVERY_OPS if op != "search"]),
    ],
}


@pytest.fixture
def ops_cats(tmp_path, monkeypatch) -> Path:
    no_network(monkeypatch)
    directory = tmp_path / "cats"
    directory.mkdir()
    for server, data in OPS_CATALOGS.items():
        (directory / f"{server}.json").write_text(json.dumps(data), encoding="utf-8")
    return directory


def ops_live(tmp_path: Path, cats: Path, content: str, server: str = "prod") -> list[str]:
    cat, warnings = checker.build_catalog(server, cats)
    assert warnings == []
    return live(tmp_path, content, cat=cat)


NOT_ON_PROD = "[prod] cms_content: no `get_space_channels` operation on the prod server"


def test_operation_right_after_its_tool(tmp_path, ops_cats):
    # The sf-cms shape that reached prod unchecked (skills PR #212).
    content = "The channels it is connected to, from `cms_content` `get_space_channels`.\n"
    assert ops_live(tmp_path, ops_cats, content) == [NOT_ON_PROD]
    assert ops_live(tmp_path, ops_cats, content, server="develop") == []


@pytest.mark.parametrize(
    "prose",
    [
        "`cms_content` with operation `get_space_channels`",
        "`cms_content` with `get_space_channels`",
        "`cms_content` operation `get_space_channels`",
        "`cms_content` (operation `get_space_channels`)",
        "`cms_content`, operation `get_space_channels`",
        '`cms_content` with `operation="get_space_channels"`',
        "**`cms_content`** operation **`get_space_channels`**",
        "`mcp__Cirra_AI__cms_content` `get_space_channels`",
        "Read them with `cms_content`\n   `get_space_channels` first.",
    ],
)
def test_operation_after_its_tool_in_other_phrasings(tmp_path, ops_cats, prose):
    assert ops_live(tmp_path, ops_cats, prose + "\n") == [NOT_ON_PROD]


def test_operations_listed_in_a_table_cell(tmp_path, ops_cats):
    content = (
        "| Task | Tool |\n| --- | --- |\n"
        "| Link a workspace to channels | `cms_content` (`get_space_channels`, `set_space_channels`) |\n"
        "| Same, as a slash list | `cms_content` `get_space` / `get_space_channels` or `set_space_channels` |\n"
    )
    assert ops_live(tmp_path, ops_cats, content) == [
        NOT_ON_PROD,
        "[prod] cms_content: no `set_space_channels` operation on the prod server",
        NOT_ON_PROD,
        "[prod] cms_content: no `set_space_channels` operation on the prod server",
    ]
    assert ops_live(tmp_path, ops_cats, content, server="develop") == []


def test_a_bare_operation_is_checked_against_every_tool(tmp_path, ops_cats):
    content = "Verify with `get_space_channels`, then read the site through delivery.\n"
    assert ops_live(tmp_path, ops_cats, content) == [
        "[prod] get_space_channels: not an operation of any tool on the prod server"
    ]
    assert ops_live(tmp_path, ops_cats, content, server="develop") == []


def test_an_operation_another_tool_has_is_checked_against_its_own_tool(tmp_path, ops_cats):
    # On prod `search` is a cms_content operation but not a cms_delivery one. Only the
    # tool-scoped check sees that; the bare `search` passes because some tool has it.
    content = "Delivery: `cms_delivery` `search`. Authoring: `cms_content` `search`. Or just `search`.\n"
    assert ops_live(tmp_path, ops_cats, content) == [
        "[prod] cms_delivery: no `search` operation on the prod server"
    ]
    assert ops_live(tmp_path, ops_cats, content, server="develop") == []


def test_an_operation_both_servers_have_passes(tmp_path, ops_cats):
    content = (
        "Find it with `cms_content` operation `list_spaces`, then `cms_content` (`get_space`, `publish`).\n"
        "`cms_delivery` with `list_channels`; bare `get_content` and `update` too.\n"
    )
    assert ops_live(tmp_path, ops_cats, content) == []


def test_only_known_operations_count(tmp_path, ops_cats):
    # Parameter names, field values and plain words are not operations, and do not
    # carry the tool on to a later span either.
    content = (
        "`cms_content` (`spaceId`, `get_space_channels`) takes a `Status` and a `spaceId`.\n"
        "`soql_query` `fields`, `operation=\"merge_all\"`, `some_new_thing`.\n"
    )
    assert ops_live(tmp_path, ops_cats, content) == [
        "[prod] get_space_channels: not an operation of any tool on the prod server"
    ]


def test_an_operation_away_from_its_tool_is_checked_against_every_tool(tmp_path, ops_cats):
    # Other words, a sentence end or a new table cell between them: no longer "right after".
    content = (
        "Use `cms_delivery` for every operation except `search`.\n"
        "Call `cms_delivery`. Then `search`.\n"
        "| `cms_delivery` | `search` |\n"
        "`cms_delivery` (`get_content`) or `search`\n"
        "`cms_delivery`\n\n`search`\n"
    )
    assert ops_live(tmp_path, ops_cats, content) == []


def test_operations_of_a_tool_the_server_lacks_are_left_to_rule_10(tmp_path, ops_cats):
    content = "`experience_site_read` `get_space_channels`\n"
    cat = checker.Catalog("prod", checker.parse_catalog(OPS_CATALOGS["prod"]), {"experience_site_read"}, {})
    # Without other_ops the operation is unknown, so only the tool is reported.
    assert live(tmp_path, content, cat=cat) == ["[prod] experience_site_read: not a tool on the prod server"]
    other_ops = {"experience_site_read": {"get_space_channels"}}
    cat = checker.Catalog("prod", checker.parse_catalog(OPS_CATALOGS["prod"]), {"experience_site_read"}, other_ops)
    assert live(tmp_path, content, cat=cat) == ["[prod] experience_site_read: not a tool on the prod server"]


def test_operations_in_code_blocks_are_left_to_rule_13(tmp_path, ops_cats):
    content = fenced("`get_space_channels`") + '`cms_content(operation="get_space_channels")`\n'
    assert ops_live(tmp_path, ops_cats, content) == [
        "[prod] cms_content: `operation=\"get_space_channels\"` is not one of "
        "`search`, `get`, `list_spaces`, `get_space`, `list_channels`, `publish`"
    ]


def test_operation_mentions_honor_the_allow_marker(tmp_path, ops_cats):
    content = (
        "<!-- mcp-signatures: allow -->\n"
        "If `cms_content` does not offer `get_space_channels`, skip the check.\n"
        "\n"
        "Later, `get_space_channels` is not covered by the marker.\n"
    )
    assert ops_live(tmp_path, ops_cats, content) == [
        "[prod] get_space_channels: not an operation of any tool on the prod server"
    ]


def test_operations_are_not_checked_without_a_catalog(tmp_path):
    assert messages(tmp_path, "`cms_content` `get_space_channels`\n") == []


def test_skill_copies_of_shared_references_are_skipped(tmp_path, ops_cats, monkeypatch, capsys):
    # A skill's copy of a shared reference is generated; only the shared original is checked.
    monkeypatch.setattr(checker, "REPO_ROOT", tmp_path)
    content = "| Link a workspace | `cms_content` (`get_space_channels`) |\n"
    shared = tmp_path / "shared" / "references" / "cirra-mcp-tools.md"
    copy = tmp_path / "skills" / "sf-cms" / "references" / "cirra-mcp-tools.md"
    for path in (shared, copy):
        path.parent.mkdir(parents=True)
        path.write_text(content, encoding="utf-8")
    args = ["--server", "prod", "--catalog-dir", str(ops_cats)]
    assert checker.main([str(tmp_path / "skills"), *args]) == 0
    assert checker.main([str(tmp_path / "shared" / "references"), *args]) == 1
    assert f"{shared}:1: {NOT_ON_PROD}" in capsys.readouterr().out


def test_an_unreachable_other_catalog_leaves_only_the_servers_operations(tmp_path, monkeypatch):
    # With --offline-ok and no develop catalog, a develop-only operation is unknown, so
    # it is not reported (the warning says so), and nothing is mistaken for one.
    no_network(monkeypatch)
    (tmp_path / "prod.json").write_text(json.dumps(OPS_CATALOGS["prod"]), encoding="utf-8")
    cat, warnings = checker.build_catalog("prod", tmp_path, require_all=False)
    assert warnings and "tool and operation names" in warnings[0]
    assert live(tmp_path, "`cms_content` `get_space_channels`, `cms_delivery` `search`\n", cat=cat) == [
        "[prod] cms_delivery: no `search` operation on the prod server"
    ]


def messages_for(tmp_path: Path, name: str, content: str) -> list[str]:
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    return [f.message for f in checker.check_file(path)]


def test_apex_and_soql_templates_are_scanned_whole(tmp_path):
    apex = '/*\nsobject_dml(operation="delete", sObject="Account", records=[...])\n*/\n'
    assert messages_for(tmp_path, "cleanup.apex", apex) == ["sobject_dml delete: use `recordIds=`, not `records=`"]
    soql = '-- soql_query(query="SELECT Id FROM Account")\n'
    assert messages_for(tmp_path, "q.soql", soql) == ["soql_query: no `query=` parameter; use sObject/fields/whereClause"]


def test_shared_reference_copies_are_recognized():
    assert checker.is_shared_copy(REPO_ROOT / "skills" / "sf-data" / "references" / "cirra-mcp-tools.md")
    assert not checker.is_shared_copy(REPO_ROOT / "skills" / "sf-data" / "references" / "bulk-operations-guide.md")
    assert not checker.is_shared_copy(REPO_ROOT / "shared" / "references" / "cirra-mcp-tools.md")


# ── Catalog loading and the command line ──────────────────────────────────────


def write_catalogs(directory: Path, servers=("develop", "prod")) -> Path:
    for server in servers:
        (directory / f"{server}.json").write_text(json.dumps(CATALOG), encoding="utf-8")
    return directory


def no_network(monkeypatch):
    def refuse(url):
        raise OSError(f"network disabled in tests: {url}")

    monkeypatch.setattr(checker, "_fetch", refuse)


def test_load_catalog_reads_the_cache_without_fetching(tmp_path, monkeypatch):
    no_network(monkeypatch)
    write_catalogs(tmp_path)
    assert set(checker.load_catalog("develop", tmp_path)) == {t["name"] for t in CATALOG}


def test_failed_fetch_is_remembered(tmp_path, monkeypatch):
    calls = []

    def refuse(url):
        calls.append(url)
        raise OSError("offline")

    monkeypatch.setattr(checker, "_fetch", refuse)
    for _ in range(2):
        with pytest.raises(checker.CatalogError):
            checker.load_catalog("develop", tmp_path)
    assert calls == [checker.CATALOG_URLS["develop"]]
    assert (tmp_path / "develop.unavailable").is_file()


def test_fetched_catalog_is_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(checker, "_fetch", lambda url: CATALOG)
    checker.load_catalog("prod", tmp_path)
    assert json.loads((tmp_path / "prod.json").read_text(encoding="utf-8")) == CATALOG


@pytest.mark.parametrize("bad", [[], {}, [{"declaration": {}}], "tools"])
def test_malformed_catalog_is_rejected(bad):
    with pytest.raises(checker.CatalogError):
        checker.parse_catalog(bad)


def test_an_unreachable_other_catalog_fails_closed(tmp_path, monkeypatch):
    # Without develop's names, a develop-only tool would pass the prod check unseen.
    no_network(monkeypatch)
    write_catalogs(tmp_path, servers=("prod",))
    with pytest.raises(checker.CatalogError, match="needed to recognize develop-only tools"):
        checker.build_catalog("prod", tmp_path)
    cat, warnings = checker.build_catalog("prod", tmp_path, require_all=False)
    assert cat.server == "prod"
    assert len(warnings) == 1 and warnings[0].startswith("warning: ")


def test_main_needs_both_catalogs_unless_offline_ok(tmp_path, monkeypatch, capsys):
    no_network(monkeypatch)
    cats = write_catalogs(tmp_path, servers=("prod",))
    doc = tmp_path / "docs" / "doc.md"
    doc.parent.mkdir()
    doc.write_text(fenced('experience_site_read(operation="list_sites")'), encoding="utf-8")
    assert checker.main([str(doc.parent), "--server", "prod", "--catalog-dir", str(cats)]) == 2
    assert "needed to recognize develop-only tools" in capsys.readouterr().err
    assert checker.main([str(doc.parent), "--server", "prod", "--catalog-dir", str(cats), "--offline-ok"]) == 0
    assert "only prod's tool and operation names are recognized" in capsys.readouterr().err


def test_main_exit_codes(tmp_path, monkeypatch, capsys):
    no_network(monkeypatch)
    cats = tmp_path / "cats"
    cats.mkdir()
    write_catalogs(cats)
    bad = tmp_path / "docs" / "bad.md"
    bad.parent.mkdir()
    bad.write_text(fenced('connect_rest(method="GET")'), encoding="utf-8")
    good = tmp_path / "good" / "good.md"
    good.parent.mkdir()
    good.write_text(fenced('soql_query(sObject="Account", fields=["Id"], whereClause="Id != null")'), encoding="utf-8")

    assert checker.main([str(good.parent), "--server", "develop", "--catalog-dir", str(cats)]) == 0
    assert checker.main([str(bad.parent), "--server", "develop", "--catalog-dir", str(cats)]) == 1
    assert checker.main([str(bad.parent)]) == 0  # static checks only: connect_rest is not one of theirs

    empty = tmp_path / "empty"
    empty.mkdir()
    assert checker.main([str(good.parent), "--server", "develop", "--catalog-dir", str(empty)]) == 2
    assert checker.main([str(good.parent), "--server", "develop", "--catalog-dir", str(empty), "--offline-ok"]) == 0

    capsys.readouterr()
    assert checker.main(["--server", "prod", "--catalog-dir", str(cats), "--fetch-only"]) == 0
    assert "prod tool catalog: 5 tools" in capsys.readouterr().out


# ── The repo itself must be clean ─────────────────────────────────────────────


# tests/integration/ holds the agent-run integration test plans; their calls go to
# the live server just like a skill's, so they are held to the same schema. The
# shared references are copied into every skill, so their originals are checked.
@pytest.mark.parametrize("tree", ["skills", "tests/integration", "shared/references"])
def test_tree_is_clean(tree):
    found = []
    for path in sorted((REPO_ROOT / tree).rglob("*")):
        if path.suffix not in checker.SCANNED_SUFFIXES or "__pycache__" in path.parts:
            continue
        if checker.is_shared_copy(path):
            continue
        found.extend(str(f) for f in checker.check_file(path))
    assert not found, "\n".join(found)
