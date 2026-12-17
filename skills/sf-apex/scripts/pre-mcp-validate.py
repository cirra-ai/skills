#!/usr/bin/env python3
"""
PreToolUse hook adapter for Apex MCP deployment validation.

Fires before metadata_create, metadata_update, or tooling_api_dml calls.
Extracts the Apex code body from the MCP payload and validates it using
the 150-point static analysis pipeline.

Severity labels follow validate_apex.SEVERITY_ORDER (CRITICAL > HIGH >
MODERATE > LOW > INFO); the threshold is validate_apex.THRESHOLD_PCT (70%).

Output (context for Claude only; the hook never approves or blocks the call):
  - CRITICAL/HIGH issues (SOQL/DML in loops, injection)  → critical warning
  - Score < 70% (< 105/150)                              → warning
  - Pass                                                 → score summary
  - Non-Apex type or validator unavailable               → no output
"""

import json
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)

try:
    from validate_apex import THRESHOLD_PCT, normalize_severity
except ImportError:  # validator missing — keep the same contract locally
    THRESHOLD_PCT = 70  # block advisory below this percentage

    def normalize_severity(value, default="MODERATE"):
        return str(value or default).upper()


def _emit(context: str = "") -> None:
    """Print the hook's output: context for Claude, or nothing at all.

    The hook only reports what it found. It never decides whether the call
    runs, so Claude Code's own permission flow still applies to every call.
    """
    if context:
        output = {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": context}}
        print(json.dumps(output))


def main() -> int:
    try:
        hook_input = json.load(sys.stdin)
    except (json.JSONDecodeError, Exception):
        _emit()
        return 0

    tool_name = hook_input.get("tool_name", "")
    tool_input = hook_input.get("tool_input", {})

    # Strip mcp__<server>__  prefix → base tool name.
    # Server names may contain underscores (e.g. mcp__cirra_ai__metadata_create),
    # so split on __ with maxsplit=2 rather than using a character-class regex.
    parts = tool_name.split("__", 2)
    base_tool = parts[2] if tool_name.startswith("mcp__") and len(parts) > 2 else tool_name

    validator_input = {"tool": base_tool, "params": tool_input}

    try:
        from mcp_validator import ApexMCPValidator

        result = ApexMCPValidator().validate(validator_input)
    except (ImportError, Exception):
        # Validator unavailable — report nothing
        _emit()
        return 0

    status = result.get("status", "")

    # Not an Apex type — skip
    if status in ("skipped", "error"):
        _emit()
        return 0

    # Scored result
    score = result.get("score", result.get("overall_score", 0))
    max_score = result.get("max_score", result.get("total_max", 150))
    full_name = result.get("full_name") or "the Apex code"
    issues = result.get("issues", [])
    critical_issues = result.get("critical_issues", [])
    all_issues = critical_issues + issues
    pct = (score / max_score * 100) if max_score > 0 else 0

    # Critical/High issues → prominent warning (never blocks the call)
    blocking = [
        i for i in all_issues if normalize_severity(i.get("severity"), "INFO") in ("CRITICAL", "HIGH")
    ]
    if blocking:
        lines = []
        for issue in blocking[:5]:
            loc = f" (line {issue['line']})" if issue.get("line") else ""
            lines.append(f"• {issue['message']}{loc}")
        if len(blocking) > 5:
            lines.append(f"• ...and {len(blocking) - 5} more critical issues")

        context = (
            f"🚨 Apex validation found critical issues for '{full_name}' "
            f"(score: {score}/{max_score}, {pct:.0f}%).\n\n"
            f"Critical issues to fix:\n"
            + "\n".join(lines)
        )
        _emit(context)
        return 0

    # Below threshold — advisory warning
    if pct < THRESHOLD_PCT:
        top = all_issues[:4]
        issue_lines = [f"• {i['message']}" for i in top]
        if len(all_issues) > 4:
            issue_lines.append(f"• ...and {len(all_issues) - 4} more issues")
        summary = "\n".join(issue_lines)

        context = (
            f"⚠️ Apex score below threshold for '{full_name}': "
            f"{score}/{max_score} ({pct:.0f}% — threshold is {THRESHOLD_PCT}%). "
            f"Consider fixing before deploying:\n{summary}"
        )
        _emit(context)
        return 0

    # Pass — score summary
    if pct >= 90:
        stars = "⭐⭐⭐⭐⭐"
    elif pct >= 75:
        stars = "⭐⭐⭐⭐"
    else:
        stars = "⭐⭐⭐"

    _emit(f"✅ Apex validation passed for '{full_name}': {score}/{max_score} {stars}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
