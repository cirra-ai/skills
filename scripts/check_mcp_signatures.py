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
9. ``tooling_api_dml(...)`` called with ``records=`` / ``recordIds=``, or a delete that
   passes ``record=``. It handles one record: ``record=`` for insert/update/upsert,
   ``recordId=`` for delete.

With ``--server develop`` or ``--server prod`` the calls are also checked against that
server's live tool catalog (``GET /v1/mcp/tools``, public, no key needed):

10. A call to, or an inline-code mention of, a tool the server does not have (for
    example ``connect_rest``, which was removed, or a develop-only tool on prod). A
    bare name counts when some server has (or had) that tool; a name behind a Cirra AI
    client prefix (``mcp__cirra-ai__metadata_creat``) counts whatever it is.
11. A keyword argument the tool's schema does not define.
12. A required parameter that is left out of a call in a fenced code block. Inline
    code in prose (`` `metadata_read(type, fullNames)` ``) is shorthand, and a call
    with a sketch marker (``...``, ``…`` or ``**``) outside a quoted string is a
    sketch, so neither is held to this rule. The same characters inside a quoted
    value (``"<targetConfigs>...</targetConfigs>"``) are part of that value.
13. A quoted literal outside a parameter's ``enum`` (placeholders such as
    ``"[operation]"`` are skipped).
14. An operation named in prose that the server does not offer: an inline code span
    that holds just an operation name (`` `get_space_channels` ``) or
    ``operation="..."``. Right after a tool's inline-code name, in the same sentence
    or table cell, it must be an operation of that tool:
    `` `cms_content_read` `get_space_channels` ``,
    `` `cms_content_read` with operation `list_spaces` ``,
    `` `cms_content_write` (`create_space`, `update_space`) ``. Anywhere else it must be an
    operation of some tool. A name counts only when some loaded catalog has it as a
    value of a tool's ``operation`` enum, so ordinary inline code (`` `spaceId` ``,
    `` `Status` ``) is never read as one.

A client prefix (``mcp__cirra-ai__soql_query(...)``) does not hide a call from any check.

CI checks pull requests against ``develop``; the publish workflows check against
``prod``. The other server's catalog is loaded too, to recognize the tools and
operations only it has. If a catalog cannot be fetched the run fails (exit 2), unless
``--offline-ok`` is given: then a missing other catalog is a warning, and a missing
target catalog leaves only the static checks. ``--catalog-dir`` caches the catalogs
(or supplies fixture copies): ``<dir>/<server>.json`` is used when present and written
after a fetch.

In Markdown only fenced code blocks and inline code spans are scanned, since prose
never carries a literal call. The text between two inline spans is read only to tell
whether an operation follows the tool it belongs to (rule 14). Apex and SOQL templates
(``*.apex``, ``*.soql``) carry their example calls in comments, so the whole file is
scanned. Put ``<!-- mcp-signatures: allow -->`` on the line above a call or a prose
mention (or above the opening fence, for the first call in a block) to opt out, e.g.
for an example that shows the *wrong* call on purpose.

A copy of a ``shared/references/`` file inside a skill (``skills/<name>/references/``)
is skipped: ``scripts/sync-plugin-skills.sh`` generates it, so the ``shared/`` original
is the one to check.

Exit status is 1 when any finding is reported, so the script doubles as a CI check.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

QUERY_TOOLS = ("soql_query", "tooling_api_query")
ALLOW_MARKER = "mcp-signatures: allow"

REPO_ROOT = Path(__file__).resolve().parent.parent

# Public tool catalogs of the Cirra AI MCP Server (no key needed).
CATALOG_URLS = {
    "develop": "https://api-dev.cirra.ai/v1/mcp/tools",
    "prod": "https://api.cirra.ai/v1/mcp/tools",
}
# Registered by the MCP server itself, so they are not in the catalog.
LOCAL_TOOLS = frozenset({"logout"})
# Removed from the server. Listed so a call to one is still recognized as a tool call
# (and flagged) once neither catalog has it any more.
RETIRED_TOOLS = frozenset({"connect_rest"})
USER_AGENT = "cirra-skills-schema-check"
# The client prefix of the Cirra AI MCP Server's tools (``mcp__cirra-ai__``,
# ``mcp__Cirra_AI__``, ``mcp__Cirra_AI_Dev__``, ...).
CIRRA_PREFIX = r"mcp__[\w-]*?(?i:cirra)[\w-]*?__"
FETCH_TIMEOUT = 30
# A literal starting with one of these is a placeholder, not a value.
PLACEHOLDER_START = ("[", "<", "{")
# One quoted string and nothing else (``"json"|"xml"`` is a list of choices, not a literal).
# A backslash is consumed only by the escape branch, so each character matches one way
# and a long unterminated string cannot backtrack exponentially.
LITERAL_RE = re.compile(r"""^(["'])((?:\\.|(?!\1)[^\\])*)\1$""", re.S)

# Files scanned when a directory is given: Markdown, plus the Apex/SOQL templates
# whose comments show the Cirra AI call to run them with.
SCANNED_SUFFIXES = (".md", ".apex", ".soql")
FENCE_RE = re.compile(r"^(```|~~~)")
# An optional client prefix (``mcp__cirra-ai__soql_query``) is part of the call.
CALL_RE = re.compile(r"(?:\bmcp__[\w-]+?__|\b)(soql_query|tooling_api_query|sobject_dml|bulk_dml|tooling_api_dml)\s*\(")
KWARG_RE = re.compile(r"\s*(\w+)\s*=(?!=)")
INLINE_SPAN_RE = re.compile(r"`([^`\n]+)`")

# Rule 14: operations named in prose.
# The parameter whose enum lists a tool's operations.
OPERATION_PARAM = "operation"
# ``operation="add"`` (or ``operation='add'``, ``operation=add``) in a span names an operation.
OPERATION_SPAN_RE = re.compile(r"""operation\s*=\s*(["']?)(\w+)\1""")
# The text between a tool's span and the operation span right after it, with whitespace
# collapsed to one space. Anything else (a period, a table cell's `|`, other words)
# leaves the operation unattached, so it is checked against every tool instead.
TOOL_OP_GAP_RE = re.compile(
    r"""[*_]*\ ?                              # emphasis closing the tool, a space
    (?:                                       #   `cms_content` `get`
      | \(\ ?(?:operations?\ )?               #   `cms_content` (`get`   (operation `get`
      | (?:with\ )?(?:the\ )?operations?\     #   `cms_content` operation `get`   with operation
      | with\ (?:the\ )?                      #   `cms_content` with `get`
      | ,\ operations?\                        #   `cms_content`, operation `get`
    )
    [*_]*                                     # emphasis opening the operation
    """,
    re.X,
)
# The text between two operations of one list after a tool: `get`, `update`; `get` /
# `update`; `get` or `update`; `get`, and `update`.
OP_LIST_GAP_RE = re.compile(r"[*_]* ?(?:,|/|,? or|,? and) ?[*_]*")
# A blank line ends a paragraph, so nothing is attached across one.
BLANK_LINE_RE = re.compile(r"\n[ \t]*\n")


class Finding:
    def __init__(self, path: Path, line: int, message: str) -> None:
        self.path = path
        self.line = line
        self.message = message

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


def _code_regions_typed(text: str) -> list[tuple[int, str, bool]]:
    """Return (start_line_number, code_text, is_inline_span) for every code region."""
    regions: list[tuple[int, str, bool]] = []
    lines = text.split("\n")
    in_fence = False
    fence_start = 0
    buf: list[str] = []
    for i, line in enumerate(lines, start=1):
        if FENCE_RE.match(line.strip()):
            if in_fence:
                regions.append((fence_start, "\n".join(buf), False))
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
                regions.append((i, m.group(1), True))
    if in_fence and buf:
        regions.append((fence_start, "\n".join(buf), False))
    return regions


def _prose_spans(text: str) -> list[tuple[int, int, int, str]]:
    """Return (line_number, start, end, code_text) for every inline code span.

    ``start`` and ``end`` are offsets in ``text`` of the opening and past the closing
    backtick, so the prose between two spans is ``text[a_end:b_start]``. Spans inside
    fenced blocks are left out, as in ``_code_regions_typed``.
    """
    spans: list[tuple[int, int, int, str]] = []
    offset = 0
    in_fence = False
    for i, line in enumerate(text.split("\n"), start=1):
        if FENCE_RE.match(line.strip()):
            in_fence = not in_fence
        elif not in_fence:
            for m in INLINE_SPAN_RE.finditer(line):
                spans.append((i, offset + m.start(), offset + m.end(), m.group(1)))
        offset += len(line) + 1
    return spans


def _code_regions(text: str) -> list[tuple[int, str]]:
    """Return (start_line_number, code_text) for every fenced block and inline span."""
    return [(line, code) for line, code, _ in _code_regions_typed(text)]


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
    found: dict[str, str] = {}
    for name, value in _top_level_args_raw(args).items():
        if len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0]:
            value = value[1:-1]
        found[name] = value
    return found


def _top_level_args_raw(args: str) -> dict[str, str]:
    """Like ``_top_level_args`` but values keep their quotes, so a literal is recognizable."""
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
        found[m.group(1)] = part[m.end() :].strip()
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


# ── Live tool catalog ─────────────────────────────────────────────────────────


class CatalogError(Exception):
    """The tool catalog could not be fetched or read."""


def _tool_name(m: re.Match) -> str:
    """The tool a ``Catalog.call_re`` / ``mention_re`` match names."""
    return m.group("cirra") or m.group("known")


def operations(tools: dict[str, dict]) -> dict[str, frozenset[str]]:
    """Return ``{tool: its operation enum}`` for the tools in ``tools`` that have one."""
    found: dict[str, frozenset[str]] = {}
    for name, schema in tools.items():
        props = schema.get("properties")
        prop = props.get(OPERATION_PARAM) if isinstance(props, dict) else None
        enum = prop.get("enum") if isinstance(prop, dict) else None
        values = frozenset(v for v in enum if isinstance(v, str)) if isinstance(enum, list) else frozenset()
        if values:
            found[name] = values
    return found


class Catalog:
    """One server's tools, plus every tool name and operation known on any server.

    ``other_ops`` maps a tool to the operations the other servers give it, so an
    operation only another server has is recognized as one (rule 14).
    """

    def __init__(
        self,
        server: str,
        tools: dict[str, dict],
        other_names: set[str] | frozenset[str] = frozenset(),
        other_ops: dict[str, set[str] | frozenset[str]] | None = None,
    ):
        self.server = server
        self.tools = tools
        self.known = set(tools) | set(other_names) | LOCAL_TOOLS | RETIRED_TOOLS
        # The operations of each tool on this server, and their union.
        self.ops = operations(tools)
        self.server_ops: frozenset[str] = frozenset().union(*self.ops.values())
        # The operations of each tool on any server, and their union.
        self.any_ops: dict[str, frozenset[str]] = dict(self.ops)
        for tool, values in (other_ops or {}).items():
            self.any_ops[tool] = self.any_ops.get(tool, frozenset()) | frozenset(values)
        self.known_ops: frozenset[str] = frozenset().union(*self.any_ops.values())
        names = "|".join(sorted((re.escape(n) for n in self.known), key=len, reverse=True))
        # A name behind a Cirra AI client prefix (``mcp__cirra-ai__``, ``mcp__Cirra_AI__``)
        # is a Cirra tool whatever it is, so a misspelled one is caught too. A bare name, or
        # one behind another prefix, counts only when it is a known tool name.
        tool = rf"(?:{CIRRA_PREFIX}(?P<cirra>[a-z]\w*)|(?:mcp__[\w-]+?__)?(?P<known>{names}))"
        self.call_re = re.compile(rf"(?<![\w.]){tool}\(")
        self.mention_re = re.compile(rf"{tool}(?:\(\))?")

    def has(self, tool: str) -> bool:
        return tool in self.tools or tool in LOCAL_TOOLS


def parse_catalog(data: object) -> dict[str, dict]:
    """Turn a ``/v1/mcp/tools`` response into ``{tool name: parameters schema}``."""
    if not isinstance(data, list) or not data:
        raise CatalogError("catalog is not a non-empty list of tools")
    tools: dict[str, dict] = {}
    for entry in data:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            raise CatalogError("catalog entry without a name")
        declaration = entry.get("declaration") or {}
        params = declaration.get("parameters") if isinstance(declaration, dict) else None
        tools[entry["name"]] = params if isinstance(params, dict) else {}
    return tools


def _fetch(url: str) -> object:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT) as response:
        return json.load(response)


def load_catalog(server: str, cache_dir: Path | None = None) -> dict[str, dict]:
    """Return ``{tool name: parameters schema}`` for ``server``.

    With ``cache_dir``, ``<cache_dir>/<server>.json`` is used when present and written
    after a fetch, and a failed fetch is remembered in ``<server>.unavailable`` so the
    per-skill runs of ``validate-skills.sh`` do not each wait for the same timeout.
    """
    cached = cache_dir / f"{server}.json" if cache_dir else None
    marker = cache_dir / f"{server}.unavailable" if cache_dir else None
    if cached and cached.is_file():
        try:
            return parse_catalog(json.loads(cached.read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            raise CatalogError(f"{cached}: {exc}") from exc
    if marker and marker.is_file():
        raise CatalogError(marker.read_text(encoding="utf-8").strip())
    url = CATALOG_URLS[server]
    try:
        data = _fetch(url)
        tools = parse_catalog(data)
    except (OSError, ValueError, urllib.error.URLError, CatalogError) as exc:
        reason = f"could not load the {server} tool catalog from {url}: {exc}"
        if marker:
            marker.parent.mkdir(parents=True, exist_ok=True)
            marker.write_text(reason + "\n", encoding="utf-8")
        raise CatalogError(reason) from exc
    if cached:
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_text(json.dumps(data), encoding="utf-8")
    return tools


def build_catalog(
    server: str, cache_dir: Path | None = None, require_all: bool = True
) -> tuple[Catalog, list[str]]:
    """Load ``server``'s catalog and the other servers' tool names and operations.

    The other servers are only used to recognize their tool names as tool calls, and
    their operations as operations, so a develop-only tool or operation is still caught
    when checking against prod. Without them such a call would pass unseen, so an
    unreachable one raises ``CatalogError`` too, unless ``require_all`` is false: then
    it becomes a warning. Returns the catalog and those warnings.
    """
    tools = load_catalog(server, cache_dir)
    other: set[str] = set()
    other_ops: dict[str, set[str]] = {}
    warnings: list[str] = []
    for name in CATALOG_URLS:
        if name == server:
            continue
        try:
            other_tools = load_catalog(name, cache_dir)
        except CatalogError as exc:
            if require_all:
                raise CatalogError(f"{exc} (needed to recognize {name}-only tools and operations)") from exc
            warnings.append(f"warning: {exc} (only {server}'s tool and operation names are recognized)")
            continue
        other |= set(other_tools)
        for tool, values in operations(other_tools).items():
            other_ops.setdefault(tool, set()).update(values)
    return Catalog(server, tools, other, other_ops), warnings


def _is_placeholder(value: str) -> bool:
    return not value or value.startswith(PLACEHOLDER_START) or "..." in value or "…" in value


def _sketch_marker_outside_quotes(args: str) -> bool:
    """True when ``...``, ``…`` or ``**`` appears outside a quoted string.

    Inside a quoted value those characters are part of the value
    (``"<targetConfigs>...</targetConfigs>"``), not an omitted argument.
    """
    quote: str | None = None
    escaped = False
    i = 0
    while i < len(args):
        ch = args[i]
        if quote:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
            i += 1
            continue
        if ch in "\"'":
            quote = ch
            i += 1
            continue
        if args.startswith("...", i) or args.startswith("…", i) or args.startswith("**", i):
            return True
        i += 1
    return False


def _check_catalog(
    path: Path,
    line_no: int,
    tool: str,
    args: str,
    catalog: Catalog,
    handled: set[str],
    inline: bool = False,
) -> list[Finding]:
    """Check one call against the live catalog.

    ``handled`` names params a static rule already flagged. ``inline`` marks a call in
    an inline code span, which is prose shorthand, so required params are not checked.
    """
    where = f"[{catalog.server}] {tool}"
    if not catalog.has(tool):
        return [Finding(path, line_no, f"{where}: not a tool on the {catalog.server} server")]
    if tool in LOCAL_TOOLS:
        return []
    schema = catalog.tools[tool]
    props: dict = schema.get("properties") or {}
    raw = _top_level_args_raw(args)
    findings: list[Finding] = []
    if schema.get("additionalProperties") is not True:
        for name in sorted(set(raw) - set(props) - handled):
            findings.append(Finding(path, line_no, f"{where}: no `{name}=` parameter"))
    # A marker inside a quoted value is not a sketch. See _sketch_marker_outside_quotes.
    sketch = inline or _sketch_marker_outside_quotes(args)
    if not sketch:
        for name in schema.get("required") or []:
            if name not in raw and name not in handled:
                findings.append(Finding(path, line_no, f"{where}: missing required `{name}=`"))
    for name, value in raw.items():
        enum = (props.get(name) or {}).get("enum")
        literal_match = LITERAL_RE.match(value)
        if not enum or name in handled or not literal_match:
            continue
        literal = literal_match.group(2)
        if not _is_placeholder(literal) and literal not in enum:
            allowed = ", ".join(f"`{v}`" for v in enum)
            findings.append(Finding(path, line_no, f"{where}: `{name}=\"{literal}\"` is not one of {allowed}"))
    return findings


def is_shared_copy(path: Path) -> bool:
    """True for ``skills/<name>/references/<file>.md`` copied from ``shared/references/``."""
    try:
        rel = path.resolve().relative_to(REPO_ROOT / "skills")
    except ValueError:
        return False
    parts = rel.parts
    return len(parts) == 3 and parts[1] == "references" and (REPO_ROOT / "shared" / "references" / parts[2]).is_file()


# ── Checks ────────────────────────────────────────────────────────────────────


def check_file(path: Path, catalog: Catalog | None = None) -> list[Finding]:
    text = path.read_text(encoding="utf-8")
    lines = text.split("\n")
    findings: list[Finding] = []
    if catalog is not None and path.suffix == ".md":
        findings.extend(_check_operation_mentions(path, text, lines, catalog))
    regions = _code_regions_typed(text) if path.suffix == ".md" else [(1, text, False)]
    for region_start, code, inline in regions:
        static_calls = list(CALL_RE.finditer(code))
        if catalog is not None:
            # A static rule reports only a call it matched, so only that call's
            # parameters may be left to it (by the position of its opening paren).
            static_parens = {m.end() - 1 for m in static_calls}
            findings.extend(_check_catalog_region(path, lines, region_start, code, inline, catalog, static_parens))
        for m in static_calls:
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
                if top.get("operation") == "delete" and "record" in kw:
                    findings.append(
                        Finding(path, line_no, "tooling_api_dml delete: use `recordId=`, not `record=`")
                    )
    return findings


def _static_handled(tool: str, top: dict[str, str]) -> set[str]:
    """Params a static rule in ``check_file`` already reports, so the catalog check skips them.

    Only for a call ``CALL_RE`` matched: the static rules see no other.
    """
    handled = {"orgAlias", "sobjectType"}
    if tool in QUERY_TOOLS:
        handled |= {"query", "sObject", "fields", "whereClause"} if "query" in top else {"sObject", "fields", "whereClause"}
    elif tool == "sobject_dml" and top.get("operation") == "create":
        handled.add("operation")
    elif tool == "tooling_api_dml":
        handled |= {"records", "recordIds"}
    return handled


def _check_catalog_region(
    path: Path,
    lines: list[str],
    region_start: int,
    code: str,
    inline: bool,
    catalog: Catalog,
    static_parens: set[int] = frozenset(),
) -> list[Finding]:
    """Catalog checks for one code region: calls, plus bare inline mentions of a tool.

    ``static_parens`` holds the opening-paren positions of the calls the static rules
    matched in ``code``; the parameters those rules report are skipped only for them.
    """
    findings: list[Finding] = []
    if inline:
        m = catalog.mention_re.fullmatch(code.strip())
        if m and not catalog.has(_tool_name(m)) and not _allowed(lines, region_start):
            tool = _tool_name(m)
            findings.append(Finding(path, region_start, f"[{catalog.server}] {tool}: not a tool on the {catalog.server} server"))
            return findings
    for m in catalog.call_re.finditer(code):
        tool = _tool_name(m)
        extracted = _extract_call(code, m.end() - 1)
        if extracted is None:
            continue
        args, _ = extracted
        line_no = region_start + code.count("\n", 0, m.start())
        if _allowed(lines, line_no):
            continue
        static = m.end() - 1 in static_parens
        handled = _static_handled(tool, _top_level_args(args)) if static else set()
        findings.extend(_check_catalog(path, line_no, tool, args, catalog, handled, inline))
    return findings


def _gap_joins(gap: str, pattern: re.Pattern) -> bool:
    """True when the prose ``gap`` between two inline spans fits ``pattern``."""
    if BLANK_LINE_RE.search(gap):
        return False
    return pattern.fullmatch(re.sub(r"\s+", " ", gap)) is not None


def _operation_in(span: str) -> str:
    """The operation an inline span would name: its text, or the value of ``operation=``."""
    code = span.strip()
    m = OPERATION_SPAN_RE.fullmatch(code)
    return m.group(2) if m else code


def _check_operation_mentions(
    path: Path, text: str, lines: list[str], catalog: Catalog
) -> list[Finding]:
    """Rule 14: operations named in prose, checked against the server's catalog.

    An operation span right after a tool span (see ``TOOL_OP_GAP_RE``), or after another
    operation in that tool's list (``OP_LIST_GAP_RE``), is checked against that tool's
    ``operation`` enum. Any other operation span is checked against every tool's. A span
    that is neither a tool nor a known operation ends the list.
    """
    server = catalog.server
    findings: list[Finding] = []
    tool: str | None = None  # the tool whose operations the next span may name
    after_tool = False  # the previous span was the tool itself, not one of its operations
    prev_end: int | None = None
    for line_no, start, end, code in _prose_spans(text):
        gap = text[prev_end:start] if prev_end is not None else None
        prev_end = end
        mention = catalog.mention_re.fullmatch(code.strip())
        if mention:
            tool, after_tool = _tool_name(mention), True
            continue
        op = _operation_in(code)
        if op not in catalog.known_ops:
            tool = None
            continue
        owner = None
        joins = TOOL_OP_GAP_RE if after_tool else OP_LIST_GAP_RE
        if tool is not None and gap is not None and _gap_joins(gap, joins):
            owner, after_tool = tool, False
        else:
            tool = None
        if _allowed(lines, line_no):
            continue
        if owner is not None and owner in catalog.any_ops:
            # A tool the server lacks is reported by rule 10; its operations add nothing.
            if catalog.has(owner) and op not in catalog.ops.get(owner, ()):
                message = f"[{server}] {owner}: no `{op}` operation on the {server} server"
                findings.append(Finding(path, line_no, message))
        elif op not in catalog.server_ops:
            message = f"[{server}] {op}: not an operation of any tool on the {server} server"
            findings.append(Finding(path, line_no, message))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("roots", nargs="*", default=["skills"], help="directories or files to scan")
    parser.add_argument(
        "--server",
        choices=sorted(CATALOG_URLS),
        help="also check calls against this server's live tool catalog (CI: develop; publishing: prod)",
    )
    parser.add_argument(
        "--catalog-dir",
        type=Path,
        help="use <dir>/<server>.json when present, and save fetched catalogs there",
    )
    parser.add_argument(
        "--offline-ok",
        action="store_true",
        help="if the catalog cannot be fetched, warn and run the static checks only (default: exit 2)",
    )
    parser.add_argument(
        "--fetch-only",
        action="store_true",
        help="only load the catalogs (into --catalog-dir) and report; check no files",
    )
    ns = parser.parse_args(argv)
    if ns.fetch_only and not ns.server:
        parser.error("--fetch-only needs --server")

    catalog: Catalog | None = None
    if ns.server:
        try:
            catalog, warnings = build_catalog(ns.server, ns.catalog_dir, require_all=not ns.offline_ok)
        except CatalogError as exc:
            if not ns.offline_ok:
                print(f"error: {exc}", file=sys.stderr)
                return 2
            print(f"warning: {exc}; checking without the live catalog", file=sys.stderr)
        else:
            for warning in warnings:
                print(warning, file=sys.stderr)
            if ns.fetch_only:
                print(f"{ns.server} tool catalog: {len(catalog.tools)} tools ({CATALOG_URLS[ns.server]})")
                return 0
    if ns.fetch_only:
        return 0

    findings: list[Finding] = []
    for root in ns.roots:
        p = Path(root)
        files = (
            [p]
            if p.is_file()
            else sorted(
                f
                for f in p.rglob("*")
                if f.suffix in SCANNED_SUFFIXES and f.is_file() and "__pycache__" not in f.parts
            )
        )
        for f in files:
            if p.is_dir() and is_shared_copy(f):
                continue
            findings.extend(check_file(f, catalog))

    for finding in findings:
        print(finding)
    if findings:
        print(f"\n{len(findings)} MCP signature problem(s) found", file=sys.stderr)
        return 1
    print("MCP signatures OK" + (f" (static and {catalog.server} catalog)" if catalog else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
