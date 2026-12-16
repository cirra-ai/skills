#!/usr/bin/env python3
"""
PreToolUse hook adapter for metadata MCP deployment validation.

Fires before metadata_create, metadata_update, or tooling_api_dml calls
targeting supported metadata types (CustomObject, CustomField, ValidationRule,
RecordType, PermissionSet).

Runs the MetadataOperationValidator scoring pipeline and converts results
to context for Claude.

Output (context for Claude only; the hook never approves or blocks the call):
  - Critical issues (schema/required-field failures)  → critical warning
  - Score < 67%                                       → warning
  - Pass                                              → score summary
  - Unsupported type or validator unavailable          → no output
"""

import json
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

THRESHOLD_PCT = 67  # advisory warning below this percentage


def _emit(context: str = "") -> None:
    """Print the hook's output: context for Claude, or nothing at all.

    The hook only reports what it found. It never decides whether the call
    runs, so Claude Code's own permission flow still applies to every call.
    """
    if context:
        output = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": context}}
        print(json.dumps(output))


def _with_batch_warning(context: str, batch_warning: str) -> str:
    """Say when only the first item of a batch was scored."""
    return f"{context}\n\n{batch_warning}" if batch_warning else context


def main() -> int:
    try:
        hook_input = json.load(sys.stdin)
    except (json.JSONDecodeError, Exception):
        _emit()
        return 0

    tool_name = hook_input.get("tool_name", "")
    tool_input = hook_input.get("tool_input", {})

    # Strip mcp__<server>__ prefix → base tool name.
    parts = tool_name.split("__", 2)
    base_tool = parts[2] if tool_name.startswith("mcp__") and len(parts) > 2 else tool_name

    validator_input = {"tool": base_tool, "params": tool_input}

    try:
        from mcp_validator import MetadataMCPValidator

        result = MetadataMCPValidator().validate(validator_input)
    except (ImportError, Exception):
        _emit()
        return 0

    status = result.get("status", "")

    # Not a supported metadata type — skip
    if status in ("skipped", "error"):
        _emit()
        return 0

    # Scored result. MetadataOperationValidator reports the total as `overall_score`, and each
    # finding once in `issues` as {category, severity, message, points}. The per-category
    # `issues` lists hold the same findings as bare strings, so they are not read here.
    score = result.get("overall_score", 0)
    max_score = result.get("max_score", 1)
    full_name = result.get("full_name") or "metadata"
    metadata_type = result.get("metadata_type", "")
    batch_warning = result.get("batch_warning", "")

    pct = (score / max_score * 100) if max_score > 0 else 0

    all_issues = [i for i in result.get("issues", []) if isinstance(i, dict)]

    # Critical issues → prominent warning (never blocks the call)
    critical = [i for i in all_issues if i.get("severity") == "critical"]
    if critical:
        lines = [f"• {i['message']}" for i in critical[:5]]
        if len(critical) > 5:
            lines.append(f"• ...and {len(critical) - 5} more critical issues")

        context = (
            f"🚨 Metadata validation found critical issues for "
            f"'{metadata_type}:{full_name}' "
            f"(score: {score}/{max_score}, {pct:.0f}%).\n\n"
            f"Critical issues to fix:\n"
            + "\n".join(lines)
        )
        _emit(_with_batch_warning(context, batch_warning))
        return 0

    # Below threshold — advisory warning
    if pct < THRESHOLD_PCT:
        top = all_issues[:4]
        issue_lines = [f"• {i['message']}" for i in top]
        if len(all_issues) > 4:
            issue_lines.append(f"• ...and {len(all_issues) - 4} more issues")
        summary = "\n".join(issue_lines)

        context = (
            f"⚠️ Metadata score below threshold for "
            f"'{metadata_type}:{full_name}': "
            f"{score}/{max_score} ({pct:.0f}% — threshold is {THRESHOLD_PCT}%). "
            f"Consider fixing before deploying:\n{summary}"
        )
        _emit(_with_batch_warning(context, batch_warning))
        return 0

    # Pass — score summary
    if pct >= 90:
        stars = "⭐⭐⭐⭐⭐"
    elif pct >= 75:
        stars = "⭐⭐⭐⭐"
    else:
        stars = "⭐⭐⭐"

    label = f"{metadata_type}:{full_name}" if metadata_type else full_name
    context = f"✅ Metadata validation passed for '{label}': {score}/{max_score} {stars}"
    if all_issues:
        notes = [f"• {i['message']}" for i in all_issues[:4]]
        if len(all_issues) > 4:
            notes.append(f"• ...and {len(all_issues) - 4} more")
        context += "\nWorth a look:\n" + "\n".join(notes)
    _emit(_with_batch_warning(context, batch_warning))
    return 0


if __name__ == "__main__":
    sys.exit(main())
