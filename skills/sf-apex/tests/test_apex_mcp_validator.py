"""Tests for ApexMCPValidator — metadata deployment path behavior."""

import os

from conftest import load_script

mod = load_script("skills/sf-apex/scripts/mcp_validator.py")
ApexMCPValidator = mod.ApexMCPValidator

FIXTURES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def _read_fixture(name: str) -> str:
    with open(os.path.join(FIXTURES_DIR, name), encoding="utf-8") as f:
        return f.read()


def _mcp_create(metadata_type: str, full_name: str, body: str) -> dict:
    return ApexMCPValidator().validate(
        {
            "tool": "metadata_create",
            "params": {
                "type": metadata_type,
                "metadata": [{"fullName": full_name, "body": body}],
            },
        }
    )


def _mcp_update(metadata_type: str, full_name: str, body: str) -> dict:
    return ApexMCPValidator().validate(
        {
            "tool": "metadata_update",
            "params": {
                "type": metadata_type,
                "metadata": [{"fullName": full_name, "body": body}],
            },
        }
    )


def _mcp_tooling_dml(sobject: str, full_name: str, body: str, *, use_name_key: bool = False) -> dict:
    record_key = "Name" if use_name_key else "FullName"
    return ApexMCPValidator().validate(
        {
            "tool": "tooling_api_dml",
            "params": {
                "sObject": sobject,
                "record": {record_key: full_name, "Body": body},
            },
        }
    )


class TestSingleCallScoring:
    def test_metadata_create_apex_class_scored(self):
        body = _read_fixture("perfect_service.cls")
        r = _mcp_create("ApexClass", "AccountService", body)
        assert r["status"] == "scored"
        assert r["score"] >= 135

    def test_metadata_update_apex_class_scored(self):
        body = _read_fixture("perfect_service.cls")
        r = _mcp_update("ApexClass", "AccountService", body)
        assert r["status"] == "scored"
        assert r["metadata_type"] == "ApexClass"

    def test_tooling_dml_apex_trigger_scored(self):
        body = _read_fixture("good_trigger.trigger")
        r = _mcp_tooling_dml("ApexTrigger", "AccountTrigger", body)
        assert r["status"] == "scored"
        assert r["metadata_type"] == "ApexTrigger"

    def test_tooling_dml_name_key_extracts_full_name(self):
        """Tooling API records use 'Name' not 'FullName' — verify extraction."""
        body = _read_fixture("perfect_service.cls")
        r = _mcp_tooling_dml("ApexClass", "MyService", body, use_name_key=True)
        assert r["status"] == "scored"
        assert r["full_name"] == "MyService"


class TestErrorAndSkipPaths:
    def test_non_apex_metadata_type_skipped(self):
        r = _mcp_create("Flow", "MyFlow", "<Flow/>")
        assert r["status"] == "skipped"

    def test_unsupported_tool_errors(self):
        r = ApexMCPValidator().validate(
            {
                "tool": "soql_query",
                "params": {"sObject": "Account", "fields": ["Id"], "whereClause": "Id != null"},
            }
        )
        assert r["status"] == "error"

    def test_missing_metadata_type_errors(self):
        r = ApexMCPValidator().validate(
            {
                "tool": "metadata_create",
                "params": {"metadata": [{"fullName": "MissingType", "body": "public class X {}"}]},
            }
        )
        assert r["status"] == "error"

    def test_empty_body_errors(self):
        r = _mcp_create("ApexClass", "EmptyClass", "")
        assert r["status"] == "error"


class TestResultStructure:
    def test_result_has_required_keys(self):
        body = _read_fixture("perfect_service.cls")
        r = _mcp_create("ApexClass", "AccountService", body)
        assert "tier" in r
        assert "tool" in r
        assert "metadata_type" in r
        assert "status" in r
        assert "validator" in r
        assert "score" in r
        assert "max_score" in r

    def test_full_name_preserved(self):
        body = _read_fixture("perfect_service.cls")
        r = _mcp_create("ApexClass", "Custom_Name__c", body)
        assert r["full_name"] == "Custom_Name__c"


class TestApiVersionAwareness:
    """The deploy payload's ApiVersion drives version-sensitive checks."""

    def _deploy(self, api_version):
        record = {
            "Name": "SecurityEnforcedQuery",
            "Body": _read_fixture("security_enforced_query.cls"),
            "Status": "Active",
        }
        if api_version is not None:
            record["ApiVersion"] = api_version
        return ApexMCPValidator().validate(
            {"tool": "tooling_api_dml", "params": {"sObject": "ApexClass", "record": record}}
        )

    def test_security_enforced_critical_at_67(self):
        r = self._deploy("67.0")
        msgs = [i["message"] for i in r.get("issues", []) if i.get("severity") == "CRITICAL"]
        assert any("SECURITY_ENFORCED" in m for m in msgs)

    def test_security_enforced_not_critical_at_66(self):
        r = self._deploy("66.0")
        msgs = [i["message"] for i in r.get("issues", []) if i.get("severity") == "CRITICAL"]
        assert not any("SECURITY_ENFORCED" in m for m in msgs)

    def test_security_enforced_moderate_without_version(self):
        r = self._deploy(None)
        msgs = [i["message"] for i in r.get("issues", []) if i.get("severity") == "MODERATE"]
        assert any("SECURITY_ENFORCED" in m for m in msgs)


class TestNameFromBody:
    """A tooling_api_dml update sends only Body and recordId: the name comes from the code."""

    def _tooling_update(self, sobject: str, body: str) -> dict:
        return ApexMCPValidator().validate(
            {
                "tool": "tooling_api_dml",
                "params": {"operation": "update", "sObject": sobject, "recordId": "01p000000000001AAA", "record": {"Body": body}},
            }
        )

    def test_class_name_read_from_the_body(self):
        r = self._tooling_update("ApexClass", "// helper\n@IsTest(SeeAllData=false) private class AccountServiceTest {}")
        assert r["full_name"] == "AccountServiceTest"

    def test_trigger_name_read_from_the_body(self):
        r = self._tooling_update("ApexTrigger", _read_fixture("good_trigger.trigger"))
        assert r["full_name"]
        assert r["full_name"] != "01p000000000001AAA"

    def test_record_id_when_the_body_declares_no_name(self):
        r = self._tooling_update("ApexClass", "System.debug('anonymous');")
        assert r["full_name"] == "01p000000000001AAA"

    def test_class_declared_in_a_comment_is_skipped(self):
        body = (
            "/*\n"
            "public class OldService {}\n"
            "*/\n"
            "// public class LegacyService {}\n"
            "public with sharing class AccountService {}"
        )
        r = self._tooling_update("ApexClass", body)
        assert r["full_name"] == "AccountService"

    def test_trigger_declared_in_a_comment_is_skipped(self):
        body = (
            "/*\n"
            "trigger OldTrigger on Account (before insert) {}\n"
            "*/\n"
            "trigger AccountTrigger on Account (before insert) {}"
        )
        r = self._tooling_update("ApexTrigger", body)
        assert r["full_name"] == "AccountTrigger"

    def test_record_id_when_the_only_declaration_is_commented_out(self):
        r = self._tooling_update("ApexClass", "/* public class OldService {} */\nSystem.debug('x');")
        assert r["full_name"] == "01p000000000001AAA"

    def test_interface_name_read_from_the_body(self):
        r = self._tooling_update("ApexClass", "global interface AccountService {}")
        assert r["full_name"] == "AccountService"

    def test_enum_name_read_from_the_body(self):
        r = self._tooling_update("ApexClass", "public enum Season { WINTER, SPRING }")
        assert r["full_name"] == "Season"

    def test_outer_class_wins_over_a_later_interface(self):
        body = "public with sharing class AccountService {\n    public interface Inner {}\n}"
        r = self._tooling_update("ApexClass", body)
        assert r["full_name"] == "AccountService"

    def test_interface_declared_in_a_comment_is_skipped(self):
        body = "/*\npublic interface OldService {}\n*/\npublic interface AccountService {}"
        r = self._tooling_update("ApexClass", body)
        assert r["full_name"] == "AccountService"
