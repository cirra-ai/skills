"""End-to-end tests for skills/sf-metadata/scripts/pre-mcp-validate.py, run as the hook runs."""

import json
import subprocess
import sys
from pathlib import Path

HOOK = Path(__file__).resolve().parent.parent / "scripts" / "pre-mcp-validate.py"


def _run_hook(tool_input: dict, tool_name: str = "mcp__cirra_ai__metadata_create") -> dict:
    completed = subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps({"tool_name": tool_name, "tool_input": tool_input}).encode(),
        capture_output=True,
        check=True,
    )
    return json.loads(completed.stdout)


def _context(output: dict) -> str:
    # The hook only adds context: it never approves, blocks or changes the call,
    # so Claude Code's permission flow decides it.
    assert set(output["hookSpecificOutput"]) == {"hookEventName", "additionalContext"}
    return output["hookSpecificOutput"]["additionalContext"]


def test_reports_the_score_the_validator_gives():
    output = _run_hook(
        {
            "type": "ValidationRule",
            "metadata": [
                {
                    "fullName": "Account.Phone_Required",
                    "active": True,
                    "description": "Phone is required",
                    "errorConditionFormula": "ISBLANK(Phone)",
                    "errorMessage": "Enter a phone number.",
                }
            ],
        }
    )

    assert "passed for 'ValidationRule:Account.Phone_Required'" in _context(output)
    assert "': 120/120" in _context(output)


def test_lists_the_findings_instead_of_failing():
    output = _run_hook(
        {
            "type": "ValidationRule",
            "metadata": [{"fullName": "Phone_Required", "active": True, "errorConditionFormula": "ISBLANK(Phone)"}],
        }
    )

    context = _context(output)
    assert "critical issues for 'ValidationRule:Phone_Required'" in context
    assert "Missing required field 'errorMessage'" in context


def test_lists_permission_set_findings():
    output = _run_hook({"type": "PermissionSet", "metadata": [{"fullName": "Support_Access"}]})

    context = _context(output)
    assert "PermissionSet:Support_Access" in context
    assert "•" in context


def test_says_when_only_the_first_item_of_a_batch_was_scored():
    rule = {
        "active": True,
        "description": "Phone is required",
        "errorConditionFormula": "ISBLANK(Phone)",
        "errorMessage": "Enter a phone number.",
    }
    output = _run_hook(
        {
            "type": "ValidationRule",
            "metadata": [{"fullName": "Account.A", **rule}, {"fullName": "Account.B", **rule}],
        }
    )

    assert "Only the first of 2 metadata items was validated" in _context(output)
