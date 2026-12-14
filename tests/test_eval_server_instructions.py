"""Every plugin eval case gets the Cirra AI MCP Server's guidance as the server sends it.

The server sends its guidance in two places (cirra-ai/mcp-server,
`src/serverInstructions.ts`):

- All of it, `CIRRA_AI_INIT_GUIDANCE`, after its own reply in every successful
  `cirra_ai_init` result. The eval suite keeps a copy in
  `plugins/cirra-ai-sf/evals/cirra-ai-init-guidance.txt`, and the shared
  `cirra_ai_init` mock answers with the mocked reply followed by that text.
- The opening paragraph and "Changes to Salesforce", `SERVER_INSTRUCTIONS`, as
  its MCP server instructions. `claude plugin eval` gives a case no MCP server
  instructions of its own, so each case passes them in `append_system_prompt`,
  under the heading Claude Code puts server instructions under. The text is
  kept once in `plugins/cirra-ai-sf/evals/server-instructions.txt`.

These tests fail when a copy drifts from its file, when a case leaves the
server instructions out, or when the server instructions stop being the
guidance's opening paragraph and "Changes to Salesforce" section. See
`plugins/cirra-ai-sf/evals/README.md`, "Server instructions and guidance".
"""

import json
from pathlib import Path

import pytest
import yaml

EVALS = Path(__file__).resolve().parent.parent / "plugins" / "cirra-ai-sf" / "evals"
HEADER = (
    "# MCP Server Instructions\n"
    "\n"
    "The following MCP servers have provided instructions for how to use their tools and resources:\n"
    "\n"
    "## cirra-ai\n"
)
CASES = sorted(EVALS.glob("*/prompt.md"))
GUIDANCE = EVALS / "cirra-ai-init-guidance.txt"
SERVER_INSTRUCTIONS = EVALS / "server-instructions.txt"
INIT_MOCK = EVALS / "mocks" / "cirra-ai" / "cirra_ai_init.md"


def _frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), f"{path} has no YAML frontmatter"
    return yaml.safe_load(text.split("---", 2)[1]) or {}


def test_cases_are_found():
    assert CASES, f"no eval cases under {EVALS}"


@pytest.mark.parametrize("prompt", CASES, ids=lambda p: p.parent.name)
def test_case_passes_the_server_instructions(prompt: Path):
    expected = HEADER + SERVER_INSTRUCTIONS.read_text(encoding="utf-8")
    assert _frontmatter(prompt).get("append_system_prompt") == expected


def test_server_instructions_are_the_opening_and_the_changes_section():
    sections = GUIDANCE.read_text(encoding="utf-8").rstrip("\n").split("\n\n")
    changes = [s for s in sections if s.startswith("## Changes to Salesforce")]
    assert len(changes) == 1, "the guidance has no single 'Changes to Salesforce' section"
    expected = f"{sections[0]}\n\n{changes[0]}\n"
    assert SERVER_INSTRUCTIONS.read_text(encoding="utf-8") == expected


def test_no_case_overrides_the_cirra_ai_init_mock():
    overrides = sorted(p.parent.parent.parent.name for p in EVALS.glob("*/mocks/cirra-ai/cirra_ai_init.md"))
    assert not overrides, f"these cases answer cirra_ai_init without the guidance: {overrides}"


def test_cirra_ai_init_mock_ends_with_the_guidance():
    # A mock answers with one body, so the server's two text blocks (its reply,
    # then the guidance) are joined by a blank line.
    reply, sep, rest = INIT_MOCK.read_text(encoding="utf-8").partition("\n}\n\n")
    assert sep, f"{INIT_MOCK} has no JSON reply followed by a blank line"
    json.loads(reply + "\n}")
    assert rest == GUIDANCE.read_text(encoding="utf-8")
