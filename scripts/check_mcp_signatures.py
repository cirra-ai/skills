#!/usr/bin/env python3
"""Flag MCP tool calls in skill Markdown that do not match the Cirra AI MCP Server schemas.

``scripts/validate-skills.sh`` runs this on every skill and on ``tests/integration/``.

Checks (all inside Markdown under the given roots, default ``skills/``):

1. ``soql_query`` / ``tooling_api_query`` called with a ``query=`` argument.
   Both tools take ``sObject``, ``fields`` and ``whereClause`` (all required);
   there is no ``query`` parameter.
2. ``soql_query(...)`` / ``tooling_api_query(...)`` calls that omit ``fields`` or
   ``whereClause``.
3. ``sobject_dml(...)`` delete calls that pass ``records`` instead of ``recordIds``.
4. ``sobject_dml`` / ``soql_query`` / ``tooling_api_query`` called with ``sobjectType=``
   (the parameter is ``sObject``).
5. ``sobject_dml(...)`` with ``operation="create"`` (the enum is ``insert``).
6. ``whereClause`` values that smuggle ``ORDER BY`` / ``LIMIT`` / ``GROUP BY`` in; those
   belong in ``orderBy=`` / ``limit=`` / ``groupBy=``.
7. Any of the checked tools called with ``orgAlias=`` (the connection selector is ``sf_user=``).
8. ``bulk_dml(...)`` update by filter that is incomplete: ``whereClause`` without ``set``
   (or the reverse), ``expectedCount`` without both, or a filter on an operation other
   than ``update`` (the server only updates by filter).
9. ``tooling_api_dml(...)`` called with ``records=`` / ``recordIds=``. It handles one
   record: ``record=`` for insert/update/upsert, ``recordId=`` for delete.

Only fenced code blocks and inline code spans are scanned, since prose never
carries a literal call. Put ``<!-- mcp-signatures: allow -->`` on the line
above a call (or above the opening fence, for the first call in a block) to opt
out, e.g. for an example that shows the *wrong* call on purpose.

Exit status is 1 when any finding is reported, so the script doubles as a CI check.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

QUERY_TOOLS = ("soql_query", "tooling_api_query")
ALLOW_MARKER = "mcp-signatures: allow"

FENCE_RE = re.compile(r"^(```|~~~)")
CALL_RE = re.compile(r"\b(soql_query|tooling_api_query|sobject_dml|bulk_dml|tooling_api_dml)\s*\(")
KWARG_RE = re.compile(r"\s*(\w+)\s*=(?!=)")


class Finding:
    def __init__(self, path: Path, line: int, message: str) -> None:
        self.path = path
        self.line = line
        self.message = message

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


def _code_regions(text: str) -> list[tuple[int, str]]:
    """Return (start_line_number, code_text) for every fenced block and inline span."""
    regions: list[tuple[int, str]] = []
    lines = text.split("\n")
    in_fence = False
    fence_start = 0
    buf: list[str] = []
    for i, line in enumerate(lines, start=1):
        if FENCE_RE.match(line.strip()):
            if in_fence:
                regions.append((fence_start, "\n".join(buf)))
                buf = []
                in_fence = False
            else:
                in_fence = True
                fence_start = i + 1
            continue
        if in_fence:
            buf.append(line)
        else:
            for m in re.finditer(r"`([^`\n]+)`", line):
                regions.append((i, m.group(1)))
    if in_fence and buf:
        regions.append((fence_start, "\n".join(buf)))
    return regions


def _extract_call(code: str, start: int) -> tuple[str, int] | None:
    """Given index of the opening paren, return (argument text, end index).

    Parentheses inside quoted strings (``whereClause="Name LIKE '%)%'"``) do not
    open or close the call.
    """
    depth = 0
    quote: str | None = None
    escaped = False
    i = start
    while i < len(code):
        ch = code[i]
        if quote:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
        elif ch in "\"'":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return code[start + 1 : i], i
        i += 1
    return None


def _top_level_args(args: str) -> dict[str, str]:
    """Return the top-level keyword arguments of a call as ``{name: value text}``.

    Splits only on commas outside quoted strings and outside ``()``, ``[]`` and
    ``{}``, so `whereClause="Name LIKE '%query=%'"` does not yield a `query`
    argument, record keys are not mistaken for arguments, and text such as
    ``operation='update'`` inside another argument's value is not read as the
    call's own ``operation``. Quoted values are returned without their quotes.
    """
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    quote: str | None = None
    escaped = False
    for ch in args:
        if quote:
            buf.append(ch)
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
            continue
        if ch in "\"'":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            parts.append("".join(buf))
            buf = []
            continue
        buf.append(ch)
    parts.append("".join(buf))

    found: dict[str, str] = {}
    for part in parts:
        m = KWARG_RE.match(part)
        if not m:
            continue
        value = part[m.end() :].strip()
        if len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0]:
            value = value[1:-1]
        found[m.group(1)] = value
    return found


def _kwargs(args: str) -> set[str]:
    """Return the top-level keyword-argument names in a call's argument text."""
    return set(_top_level_args(args))


def _allowed(lines: list[str], line_no: int) -> bool:
    # The marker may sit on the call's line, the line above it, or the line above
    # the opening fence of the block that holds it (two lines up for the first
    # statement in a fenced block).
    for n in (line_no, line_no - 1, line_no - 2):
        if 1 <= n <= len(lines) and ALLOW_MARKER in lines[n - 1]:
            return True
    return False


def _check_bulk_filter(path: Path, line_no: int, top: dict[str, str]) -> list[Finding]:
    """Check the update-by-filter parameters of one ``bulk_dml`` call."""
    findings: list[Finding] = []
    kw = set(top)
    has_where, has_set = "whereClause" in kw, "set" in kw
    if has_where != has_set:
        missing = "set" if has_where else "whereClause"
        findings.append(
            Finding(path, line_no, f"bulk_dml update by filter: `whereClause=` and `set=` go together; add `{missing}=`")
        )
    if "expectedCount" in kw and not (has_where and has_set):
        findings.append(
            Finding(path, line_no, "bulk_dml: `expectedCount=` only runs an update by filter (`whereClause=` + `set=`)")
        )
    op = top.get("operation")
    if (has_where or has_set) and op and op != "update":
        findings.append(Finding(path, line_no, f"bulk_dml: update by filter is `update` only, not `{op}`"))
    return findings


def check_file(path: Path) -> list[Finding]:
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    findings: list[Finding] = []
    for region_start, code in _code_regions(text):
        for m in CALL_RE.finditer(code):
            tool = m.group(1)
            extracted = _extract_call(code, m.end() - 1)
            if extracted is None:
                continue
            args, _ = extracted
            line_no = region_start + code.count("\n", 0, m.start())
            if _allowed(lines, line_no):
                continue
            top = _top_level_args(args)
            kw = set(top)
            if "orgAlias" in kw:
                findings.append(Finding(path, line_no, f"{tool}: no `orgAlias=` parameter; use `sf_user=`"))
            where = top.get("whereClause", "")
            if re.search(r"\b(ORDER BY|LIMIT|GROUP BY)\b", where, re.I):
                findings.append(
                    Finding(path, line_no, f"{tool}: ORDER BY/LIMIT/GROUP BY belong in orderBy=/limit=/groupBy=, not whereClause")
                )
            if "sobjectType" in kw:
                findings.append(Finding(path, line_no, f"{tool}: use `sObject=`, not `sobjectType=`"))
            if tool in QUERY_TOOLS:
                if "query" in kw:
                    findings.append(
                        Finding(path, line_no, f"{tool}: no `query=` parameter; use sObject/fields/whereClause")
                    )
                    continue
                for required in ("sObject", "fields", "whereClause"):
                    if required not in kw:
                        findings.append(Finding(path, line_no, f"{tool}: missing required `{required}=`"))
            elif tool == "sobject_dml":
                op = top.get("operation")
                if op == "delete" and "records" in kw:
                    findings.append(Finding(path, line_no, "sobject_dml delete: use `recordIds=`, not `records=`"))
                if op == "create":
                    findings.append(Finding(path, line_no, "sobject_dml: operation is `insert`, not `create`"))
            elif tool == "bulk_dml":
                findings.extend(_check_bulk_filter(path, line_no, top))
            elif tool == "tooling_api_dml":
                plural = ", ".join(f"`{k}=`" for k in sorted(kw & {"records", "recordIds"}))
                if plural:
                    findings.append(
                        Finding(
                            path,
                            line_no,
                            f"tooling_api_dml: no {plural}; it takes one `record=` (or `recordId=` for delete)",
                        )
                    )
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("roots", nargs="*", default=["skills"], help="directories or files to scan")
    ns = parser.parse_args(argv)

    findings: list[Finding] = []
    for root in ns.roots:
        p = Path(root)
        files = [p] if p.is_file() else sorted(f for f in p.rglob("*.md") if "__pycache__" not in f.parts)
        for f in files:
            findings.extend(check_file(f))

    for finding in findings:
        print(finding)
    if findings:
        print(f"\n{len(findings)} MCP signature problem(s) found", file=sys.stderr)
        return 1
    print("MCP signatures OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
