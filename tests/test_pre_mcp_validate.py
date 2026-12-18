"""Tests for plugins/cirra-ai-sf/hooks/pre-mcp-validate.py — JSON Schema validation and hook output."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

from conftest import REPO_ROOT, load_script

HOOK_REL = "plugins/cirra-ai-sf/hooks/pre-mcp-validate.py"
mod = load_script(HOOK_REL)


def _hook_output(tool_name: str, tool_input: dict) -> str:
    """Return the context main() reports for a type checked by schema alone.

    "" means the payload passed (or no schema exists), and the hook prints
    nothing. Schema errors are reported as context, never as a decision.
    """
    metadata_type = mod._metadata_type(tool_name, tool_input)
    error = mod._validate_schema(metadata_type, tool_input)
    return f"\U0001f6a8 {error}" if error else ""


def _run_hook(payload, hook: Path = REPO_ROOT / HOOK_REL) -> str:
    """Run the hook as Claude Code does and return what it prints."""
    raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    completed = subprocess.run(
        [sys.executable, str(hook)],
        input=raw,
        capture_output=True,
        check=True,
    )
    return completed.stdout.decode().strip()


# ── Schema validation: valid payload passes ──────────────────────────────────


def test_valid_recordtype_passes():
    output = _hook_output(
        "mcp__cirra_ai__metadata_create",
        {
            "type": "RecordType",
            "metadata": [
                {
                    "fullName": "Account.Enterprise",
                    "active": True,
                    "label": "Enterprise",
                }
            ],
        },
    )
    assert output == ""


# ── Schema validation: invalid payload flagged as context ───────────────────


def test_missing_required_field_flagged():
    output = _hook_output(
        "mcp__cirra_ai__metadata_create",
        {
            "type": "RecordType",
            "metadata": [
                {
                    "fullName": "Account.Enterprise",
                    # missing required 'active' and 'label'
                }
            ],
        },
    )
    context = output
    assert "RecordType" in context


def test_wrong_field_type_flagged():
    output = _hook_output(
        "mcp__cirra_ai__metadata_create",
        {
            "type": "RecordType",
            "metadata": [
                {
                    "fullName": "Account.Enterprise",
                    "active": "not_a_boolean",  # should be bool
                    "label": "Enterprise",
                }
            ],
        },
    )
    context = output
    assert "active" in context


# ── No schema available → nothing to report ─────────────────────────────────


def test_unknown_type_reports_nothing():
    output = _hook_output(
        "mcp__cirra_ai__metadata_create",
        {"type": "SomeUnknownType", "metadata": [{"fullName": "Foo"}]},
    )
    assert output == ""


# ── Empty metadata list → nothing to report ─────────────────────────────────


def test_empty_metadata_reports_nothing():
    output = _hook_output(
        "mcp__cirra_ai__metadata_create",
        {"type": "RecordType", "metadata": []},
    )
    assert output == ""


# ── tooling_api_dml path ─────────────────────────────────────────────────────


def test_tooling_api_dml_invalid_flagged():
    output = _hook_output(
        "mcp__cirra_ai__tooling_api_dml",
        {
            "sObject": "RecordType",
            "record": {
                "FullName": "Account.Enterprise",
                # missing required 'active' and 'label'
            },
        },
    )
    assert output


# ── metadata_type extraction ─────────────────────────────────────────────────


def test_metadata_type_from_mcp_prefixed_create():
    assert mod._metadata_type("mcp__cirra_ai__metadata_create", {"type": "CustomField"}) == "CustomField"


def test_metadata_type_from_tooling():
    assert mod._metadata_type("mcp__cirra_ai__tooling_api_dml", {"sObject": "Flow"}) == "Flow"


def test_metadata_type_unknown_tool():
    assert mod._metadata_type("mcp__cirra_ai__soql_query", {"query": "SELECT Id FROM Account"}) == ""


# ── Fallback validation (jsonschema unavailable) ─────────────────────────────


def test_basic_schema_errors_catches_missing_required():
    schema = {"required": ["fullName", "label"], "properties": {}}
    errs = mod._basic_schema_errors({"fullName": "Foo"}, schema, 0)
    assert any("label" in e and "required" in e for e in errs)


def test_basic_schema_errors_catches_wrong_type():
    schema = {
        "required": [],
        "properties": {"active": {"type": "boolean"}},
    }
    errs = mod._basic_schema_errors({"active": "yes"}, schema, 0)
    assert any("active" in e and "boolean" in e for e in errs)


def test_basic_schema_errors_rejects_bool_as_integer():
    schema = {
        "required": [],
        "properties": {"count": {"type": "integer"}},
    }
    errs = mod._basic_schema_errors({"count": True}, schema, 0)
    assert any("count" in e and "integer" in e for e in errs)


def test_basic_schema_errors_skips_union_type_array():
    schema = {
        "required": [],
        "properties": {"name": {"type": ["string", "null"]}},
    }
    errs = mod._basic_schema_errors({"name": None}, schema, 0)
    assert errs == []


def test_basic_schema_errors_resolves_property_level_ref():
    schema = {
        "$defs": {"BoolType": {"type": "boolean"}},
        "required": [],
        "properties": {"active": {"$ref": "#/$defs/BoolType"}},
    }
    errs = mod._basic_schema_errors({"active": "yes"}, schema, 0)
    assert any("active" in e and "boolean" in e for e in errs)


def test_resolve_local_ref():
    root = {"$defs": {"Name": {"required": ["label"], "properties": {}}}}
    schema = {"$ref": "#/$defs/Name"}
    resolved = mod._resolve_local_ref(schema, root)
    assert resolved == {"required": ["label"], "properties": {}}


def test_fallback_validator_flags_invalid_payload(monkeypatch):
    """Ensure fallback path catches missing required fields end-to-end."""
    import builtins

    real_import = builtins.__import__

    def _block_jsonschema(name, *args, **kwargs):
        if name == "jsonschema":
            raise ImportError("mocked")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _block_jsonschema)

    output = _hook_output(
        "mcp__cirra_ai__metadata_create",
        {
            "type": "RecordType",
            "metadata": [{"fullName": "Account.Enterprise"}],  # missing active, label
        },
    )
    context = output
    assert "required" in context.lower()


def test_fallback_validator_passes_valid_payload(monkeypatch):
    """Ensure fallback path passes a well-formed payload."""
    import builtins

    real_import = builtins.__import__

    def _block_jsonschema(name, *args, **kwargs):
        if name == "jsonschema":
            raise ImportError("mocked")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _block_jsonschema)

    output = _hook_output(
        "mcp__cirra_ai__metadata_create",
        {
            "type": "RecordType",
            "metadata": [
                {"fullName": "Account.Enterprise", "active": True, "label": "Enterprise"}
            ],
        },
    )
    assert output == ""


# ── Hook output: context only, never a permission decision ──────────────────

_HOOK_CASES = [
    # Delegated by tool name (sf-data)
    {"tool_name": "mcp__cirra_ai__soql_query", "tool_input": {"sObject": "Account", "fields": ["Id"], "whereClause": ""}},
    {"tool_name": "mcp__cirra_ai__sobject_dml", "tool_input": {"operation": "insert", "sObject": "Account", "records": [{}]}},
    # Delegated by metadata type
    {"tool_name": "mcp__cirra_ai__tooling_api_dml", "tool_input": {"sObject": "ApexClass", "operation": "insert", "record": {"Name": "Foo", "Body": "public class Foo {}"}}},
    {"tool_name": "mcp__cirra_ai__metadata_create", "tool_input": {"type": "ValidationRule", "metadata": [{"fullName": "Phone_Required"}]}},
    # Schema only
    {"tool_name": "mcp__cirra_ai__metadata_create", "tool_input": {"type": "Profile", "metadata": [{"fullName": "Support", "custom": "yes"}]}},
    # Nothing to check
    {"tool_name": "mcp__cirra_ai__metadata_create", "tool_input": {"type": "SomeUnknownType", "metadata": [{"fullName": "Foo"}]}},
    {"tool_name": "mcp__cirra_ai__metadata_update", "tool_input": "not an object"},
    ["not", "an", "object"],
]


def test_hook_prints_only_context_for_claude():
    """The hook never approves, blocks or changes a call: Claude Code's permission flow decides."""
    for case in _HOOK_CASES:
        out = _run_hook(case)
        if not out:
            continue
        output = json.loads(out)
        assert set(output) == {"hookSpecificOutput"}, case
        assert set(output["hookSpecificOutput"]) == {"hookEventName", "additionalContext"}, case
        assert output["hookSpecificOutput"]["hookEventName"] == "PreToolUse"


def test_hook_prints_nothing_for_input_it_cannot_read():
    assert _run_hook(b"not json") == ""
    assert _run_hook({"tool_name": "mcp__cirra_ai__metadata_create", "tool_input": {"type": "SomeUnknownType"}}) == ""


def test_schema_findings_reach_claude_as_context():
    out = _run_hook({"tool_name": "mcp__cirra_ai__metadata_create", "tool_input": {"type": "Profile", "metadata": [{"fullName": "Support", "custom": "yes"}]}})
    assert "Profile" in json.loads(out)["hookSpecificOutput"]["additionalContext"]


def test_delegate_output_is_reduced_to_its_context():
    approving = json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "allow",
                "updatedInput": {"sObject": "User"},
                "additionalContext": "found something",
            }
        }
    ).encode()
    assert mod._context_of(approving) == "found something"
    assert mod._context_of(b"") == ""
    assert mod._context_of(b"not json") == ""
    assert mod._context_of(b'["a list"]') == ""
    assert mod._context_of(b'{"hookSpecificOutput": {"additionalContext": 3}}') == ""


def test_no_hook_script_can_return_a_decision():
    """The plugin directory refuses a hook that can approve a call or change its input."""
    scripts = [REPO_ROOT / HOOK_REL, *sorted(REPO_ROOT.glob("skills/*/scripts/pre-mcp-validate.py"))]
    assert len(scripts) > 1
    for script in scripts:
        source = script.read_text()
        for needle in ("permissionDecision", "updatedInput", '"allow"', '"approve"'):
            assert needle not in source, f"{script.relative_to(REPO_ROOT)} contains {needle}"


def test_hook_reads_schemas_from_inside_the_installed_plugin(tmp_path):
    """Installed, the plugin sits in a cache folder with no repository around it."""
    plugin = REPO_ROOT / "plugins" / "cirra-ai-sf"
    installed = tmp_path / "cache" / "cirra-ai" / "cirra-ai-sf" / "2.10.0"
    shutil.copytree(plugin / "hooks", installed / "hooks")
    shutil.copytree(
        plugin / "skills" / "sf-permissions" / "references",
        installed / "skills" / "sf-permissions" / "references",
    )

    out = _run_hook(
        {"tool_name": "mcp__cirra_ai__metadata_create", "tool_input": {"type": "Profile", "metadata": [{"fullName": "Support", "custom": "yes"}]}},
        hook=installed / "hooks" / "pre-mcp-validate.py",
    )

    assert "Profile" in json.loads(out)["hookSpecificOutput"]["additionalContext"]
