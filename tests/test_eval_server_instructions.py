"""Every plugin eval case gets the Cirra AI MCP Server's guidance as production sends it.

Production sends its guidance in two places:

- Its MCP server instructions (cirra-ai/mcp-server, `SERVER_INSTRUCTIONS` in
  `src/serverInstructions.ts`). `claude plugin eval` gives a case no MCP server
  instructions of its own, so each case passes them in `append_system_prompt`,
  under the heading Claude Code puts server instructions under. The text is
  kept once in `plugins/cirra-ai-sf/evals/server-instructions.txt`.
- The general text in every `cirra_ai_init` reply, under `context`
  (cirra-ai/cloud-app, `files/mcp/instructions_simplified.md`). The shared
  `cirra_ai_init` mock carries a copy, and no case answers `cirra_ai_init` with
  a mock of its own.

These tests fail when a case's copy of the server instructions drifts from the
file, when a case leaves them out, or when a case replaces the shared
`cirra_ai_init` mock. See `plugins/cirra-ai-sf/evals/README.md`, "Server
instructions and general text".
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


def test_no_case_overrides_the_cirra_ai_init_mock():
    overrides = sorted(p.parent.parent.parent.name for p in EVALS.glob("*/mocks/cirra-ai/cirra_ai_init.md"))
    assert not overrides, f"these cases answer cirra_ai_init without the general text: {overrides}"


def test_cirra_ai_init_mock_carries_the_general_text():
    reply = json.loads(INIT_MOCK.read_text(encoding="utf-8"))
    assert "\n## CRITICAL SAFETY PROTOCOL\n" in reply["context"], "context has no safety section"
    assert reply["context_handle"], "the mock reports no context_handle"
