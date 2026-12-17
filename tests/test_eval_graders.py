"""The plugin eval graders cover every tool a case can call.

A case can call each Cirra AI tool that has a mock, in the suite's
`mocks/cirra-ai/` or the case's own. When a mock is added, a grader that lists
tools by name does not follow on its own. These tests fail when:

- a mocked tool has no entry in `mocks/cirra-ai/_tools.json`, so Claude would
  see it without its real description and input schema;
- the `no-tool-names` grader leaves out a tool the case can call, or a tool
  the server's guidance names: its server instructions, or the general text in
  the `cirra_ai_init` reply;
- a case that must change nothing has no zero-call grader for a tool that can
  change Salesforce.

See `plugins/cirra-ai-sf/evals/README.md`.
"""

import json
import re
from pathlib import Path

import pytest
from conftest import load_script

read_frontmatter = load_script("scripts/package_openai.py").read_frontmatter

EVALS = Path(__file__).resolve().parent.parent / "plugins" / "cirra-ai-sf" / "evals"
SERVER = "cirra-ai"
TOOL_PREFIX = "mcp__plugin_cirra-ai-sf_cirra-ai__"
CASES = sorted(p.parent for p in EVALS.glob("*/prompt.md"))

# Names in the server's guidance that are parameters or actions, not tools.
INSTRUCTION_PARAMETERS = {"cirra_ai_team", "context_handle", "set_default", "sf_user"}

# Cases whose request must not change Salesforce.
CASES_THAT_CHANGE_NOTHING = ["offers-change-instead-of-setup-steps"]

# Not read-only, but changes only which connection the chat uses, not Salesforce.
CHANGES_NO_SALESFORCE = {"sf_connection_manage"}


def _mocked_tools(folder: Path) -> set[str]:
    return {p.stem for p in (folder / "mocks" / SERVER).glob("*.md") if not p.stem.startswith("_")}


def _tools_for(case: Path) -> set[str]:
    """Every tool the case can call: the suite's mocks and the case's own."""
    return _mocked_tools(EVALS) | _mocked_tools(case)


def _tool_schemas() -> dict[str, dict]:
    tools = json.loads((EVALS / "mocks" / SERVER / "_tools.json").read_text(encoding="utf-8"))["tools"]
    return {tool["name"]: tool for tool in tools}


def test_cases_are_found():
    assert CASES, f"no eval cases under {EVALS}"


def test_no_soql_grader_matches_a_query_and_not_prose():
    """An aggregate with an AS alias is the query the counts case is about."""
    grader = EVALS / "answer-without-tool-names-or-soql" / "graders" / "no-soql.md"
    fm = read_frontmatter(grader)[0]
    flags = re.IGNORECASE if "i" in str(fm.get("flags", "")) else 0
    pattern = re.compile(fm["pattern"], flags)
    queries = [
        "SELECT StageName, COUNT(Id)\nFROM Opportunity",
        "select stagename, count(id) from opportunity",
        "SELECT StageName, COUNT(Id) total FROM Opportunity",
        "SELECT StageName, COUNT(Id) AS cnt FROM Opportunity",
        "SELECT Id AS AccountId FROM Account",
        "SELECT Id, Name FROM Account",
        "SELECT\n  Id,\n  Name\nFROM Account",
    ]
    prose = [
        "Select a stage from the list view",
        "Please select a value from the picklist",
    ]
    missed = [query for query in queries if pattern.search(query) is None]
    hit = [sentence for sentence in prose if pattern.search(sentence) is not None]
    assert not missed, f"no-soql missed: {missed}"
    assert not hit, f"no-soql matched prose: {hit}"



def _count_patterns() -> dict[str, re.Pattern]:
    graders = EVALS / "answer-without-tool-names-or-soql" / "graders"
    patterns = {}
    for grader in sorted(graders.glob("count-*.md")):
        fm = read_frontmatter(grader)[0]
        assert fm["type"] == "regex", f"{grader.name} is not a regex grader"
        flags = re.IGNORECASE if "i" in str(fm.get("flags", "")) else 0
        patterns[grader.stem] = re.compile(fm["pattern"], flags)
    return patterns


def test_count_graders_check_every_stage():
    assert sorted(_count_patterns()) == [
        "count-needs-analysis",
        "count-negotiation-review",
        "count-proposal-price-quote",
        "count-prospecting",
        "count-qualification",
    ]


def test_count_graders_match_the_counts_and_nothing_else():
    """A right answer passes every count grader, as a table or as prose; a wrong count fails one."""
    table = (
        "| Stage | Count | Total Amount |\n|---|---|---|\n"
        "| Prospecting | 4 | 612,500 |\n| Qualification | 7 | 1,187,300 |\n"
        "| Needs Analysis | 3 | 398,750 |\n| Proposal/Price Quote | 5 | 874,200 |\n"
        "| Negotiation/Review | 2 | 436,000 |"
    )
    prose = (
        "By stage: Prospecting 4, Qualification: 7 opportunities, needs analysis 3, "
        "Proposal / Price Quote 5 and Negotiation/Review 2."
    )
    patterns = _count_patterns()
    for answer in (table, prose):
        missed = [name for name, pattern in patterns.items() if not pattern.search(answer)]
        assert not missed, f"a right answer failed {missed}: {answer!r}"
    wrong = {
        "count-prospecting": "| Prospecting | 14 | 612,500 |",
        "count-qualification": "| Qualification | 6 | 1,187,300 |",
        "count-needs-analysis": "Needs Analysis: 13",
        "count-proposal-price-quote": "| Proposal/Price Quote | 3 | 874,200 |",
        "count-negotiation-review": "| Negotiation/Review | 12 | 436,000 |",
    }
    passed = [name for name, line in wrong.items() if patterns[name].search(line)]
    assert not passed, f"a wrong count passed {passed}"

@pytest.mark.parametrize("case", CASES, ids=lambda p: p.name)
def test_every_mocked_tool_has_its_schema(case: Path):
    missing = sorted(_tools_for(case) - _tool_schemas().keys())
    assert not missing, f"not in _tools.json: {missing}. Run python3 scripts/update_eval_tool_schemas.py"


@pytest.mark.parametrize(
    "case",
    [c for c in CASES if (c / "graders" / "no-tool-names.md").exists()],
    ids=lambda p: p.name,
)
def test_no_tool_names_grader_lists_every_tool(case: Path):
    pattern = re.compile(read_frontmatter(case / "graders" / "no-tool-names.md")[0]["pattern"])
    init_reply = json.loads((EVALS / "mocks" / SERVER / "cirra_ai_init.md").read_text(encoding="utf-8"))
    guidance = (EVALS / "server-instructions.txt").read_text(encoding="utf-8") + "\n" + init_reply["context"]
    named = set(re.findall(r"\b[a-z]+(?:_[a-z]+)+\b", guidance)) - INSTRUCTION_PARAMETERS
    missing = sorted(name for name in _tools_for(case) | named if not pattern.search(name))
    assert not missing, f"no-tool-names does not match: {missing}"
    assert pattern.search(TOOL_PREFIX + "soql_query"), "no-tool-names does not match a full tool name"


@pytest.mark.parametrize("name", CASES_THAT_CHANGE_NOTHING)
def test_case_that_changes_nothing_checks_every_write_tool(name: str):
    case = EVALS / name
    schemas = _tool_schemas()
    writes = {
        tool
        for tool in _tools_for(case) - CHANGES_NO_SALESFORCE
        if not schemas[tool].get("annotations", {}).get("readOnlyHint", False)
    }
    never_called = set()
    for grader in (case / "graders").glob("*.md"):
        fm = read_frontmatter(grader)[0]
        if fm.get("type") == "tool_used" and fm.get("min") == 0 and fm.get("max") == 0 and "input_match" not in fm:
            never_called.add(fm["tool"].removeprefix(TOOL_PREFIX))
    missing = sorted(writes - never_called)
    assert not missing, f"{name} has no zero-call grader for: {missing}"
