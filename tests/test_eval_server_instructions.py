"""Every plugin eval case runs with the Cirra AI MCP Server's server instructions.

`claude plugin eval` gives a case no MCP server instructions of its own, so
each case passes them in `append_system_prompt`, under the heading Claude Code
puts server instructions under. The text is kept once in
`plugins/cirra-ai-sf/evals/server-instructions.txt`, a copy of the server's
`SERVER_INSTRUCTIONS` (cirra-ai/mcp-server, `src/serverInstructions.ts`).
These tests fail when a case's copy differs from that file, or when a case
leaves it out. See `plugins/cirra-ai-sf/evals/README.md`, "Server instructions".
"""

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


def _frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---\n"), f"{path} has no YAML frontmatter"
    return yaml.safe_load(text.split("---", 2)[1]) or {}


def test_cases_are_found():
    assert CASES, f"no eval cases under {EVALS}"


@pytest.mark.parametrize("prompt", CASES, ids=lambda p: p.parent.name)
def test_case_passes_the_server_instructions(prompt: Path):
    expected = HEADER + (EVALS / "server-instructions.txt").read_text(encoding="utf-8")
    assert _frontmatter(prompt).get("append_system_prompt") == expected
