"""Tests for the MCP server entries this repository ships.

Claude Code reads a server entry with no `type` as a local (stdio) server, so an
entry that has a `url` but no `type` is skipped at load with a configuration
error. A plugin that ships such an entry installs without its MCP server. See
https://code.claude.com/docs/en/mcp#option-1-add-a-remote-http-server:

    "A JSON entry that has a `url` but no `type` is a configuration error,
    because Claude Code reads an entry with no `type` as a stdio server."
"""

import json
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent

# Transport types Claude Code accepts for a remote server. `streamable-http` is
# a documented alias for `http`.
REMOTE_TYPES = {"http", "streamable-http", "sse", "ws"}

PLUGIN_MCP = REPO_ROOT / "plugins" / "cirra-ai-sf" / ".mcp.json"
CIRRA_AI_URL = "https://mcp.cirra.ai/mcp"

_SKIP_DIRS = {".git", "node_modules"}


def _config_files():
    """Every `.mcp.json`, and every plugin manifest, in the repository."""
    files = []
    for pattern in (".mcp.json", "plugin.json"):
        for path in REPO_ROOT.rglob(pattern):
            if _SKIP_DIRS.intersection(path.relative_to(REPO_ROOT).parts):
                continue
            files.append(path)
    return sorted(files)


def _server_entries():
    """One test case per server entry in those files."""
    entries = []
    for path in _config_files():
        servers = json.loads(path.read_text()).get("mcpServers", {})
        if not isinstance(servers, dict):
            continue
        rel = path.relative_to(REPO_ROOT)
        for name, entry in servers.items():
            entries.append(pytest.param(rel, name, entry, id=f"{rel}:{name}"))
    return entries


def test_finds_the_plugin_config():
    assert PLUGIN_MCP in _config_files()


@pytest.mark.parametrize(("path", "name", "entry"), _server_entries())
def test_remote_server_entry_declares_its_type(path, name, entry):
    if "url" not in entry:
        return
    assert entry.get("type") in REMOTE_TYPES, (
        f'{path}: server "{name}" has a "url" but its "type" is '
        f"{entry.get('type')!r}. Claude Code skips it at load. "
        f'Add "type": "http" (or "sse" / "ws").'
    )


def test_plugin_ships_the_cirra_ai_server():
    servers = json.loads(PLUGIN_MCP.read_text())["mcpServers"]
    assert servers["cirra-ai"] == {"type": "http", "url": CIRRA_AI_URL}
