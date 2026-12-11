"""Tests for scripts/check_mcp_signatures.py.

The checker runs in CI via scripts/validate-skills.sh, so false positives matter
as much as detection. Benign shapes that exist in the skills today are pinned
below next to the real mistakes the checker must catch.
"""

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


# ── The repo itself must be clean ─────────────────────────────────────────────


# tests/integration/ holds the agent-run integration test plans; their calls go to
# the live server just like a skill's, so they are held to the same schema.
@pytest.mark.parametrize("tree", ["skills", "tests/integration"])
def test_tree_is_clean(tree):
    found = []
    for md in sorted((REPO_ROOT / tree).rglob("*.md")):
        if "__pycache__" in md.parts:
            continue
        found.extend(str(f) for f in checker.check_file(md))
    assert not found, "\n".join(found)
