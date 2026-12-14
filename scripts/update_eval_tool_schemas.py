#!/usr/bin/env python3
"""Save the Cirra AI MCP Server's tool schemas for the plugin eval mocks.

`claude plugin eval` serves a mocked MCP tool with a permissive schema and no
description unless the mock folder holds `_tools.json`, a saved `tools/list`
response. This script writes that file for every tool the eval suite mocks, from
the server's public tool catalog (``GET /v1/mcp/tools``, no key needed), so the
model under test sees the real descriptions and input schemas.

Usage:
  python3 scripts/update_eval_tool_schemas.py              # develop catalog
  python3 scripts/update_eval_tool_schemas.py --server prod
  python3 scripts/update_eval_tool_schemas.py --catalog tools.json

The skills are built for the develop server (CI checks them against it), so
the suite uses the develop catalog by default. `--catalog` reads a saved
catalog instead: the JSON a ``GET /v1/mcp/tools`` request returns, for example
from a cloud-app branch that has not reached develop yet.

Run it again when a mocked tool's declaration changes on the server, or when a
case mocks a tool the file does not list yet.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
EVALS_DIR = REPO_ROOT / "plugins" / "cirra-ai-sf" / "evals"
SERVER_NAME = "cirra-ai"  # the server's name in plugins/cirra-ai-sf/.mcp.json
CATALOG_URLS = {
    "develop": "https://api-dev.cirra.ai/v1/mcp/tools",
    "prod": "https://api.cirra.ai/v1/mcp/tools",
}


def mocked_tool_names(evals_dir: Path) -> list[str]:
    """Names of the tools any case (or the suite) mocks for the Cirra AI server."""
    names = set()
    for mock in evals_dir.glob(f"**/mocks/{SERVER_NAME}/*.md"):
        if not mock.stem.startswith("_"):
            names.add(mock.stem)
    return sorted(names)


def load_catalog(url: str) -> dict[str, dict]:
    with urllib.request.urlopen(url, timeout=30) as response:  # noqa: S310 - fixed https URL
        data = json.load(response)
    return catalog_by_name(data, url)


def catalog_by_name(data: object, source: str) -> dict[str, dict]:
    """The declarations of a ``GET /v1/mcp/tools`` response, by tool name."""
    if not isinstance(data, list):
        raise ValueError(f"{source} is not a list of tools")
    return {entry["name"]: entry["declaration"] for entry in data if entry.get("name")}


def to_tools_list_entry(declaration: dict) -> dict:
    """One `tools/list` entry, in the shape the MCP server sends it."""
    entry = {
        "name": declaration["name"],
        "description": declaration.get("description", ""),
        "inputSchema": declaration.get("parameters") or {"type": "object", "properties": {}},
    }
    annotations = (declaration.get("extra") or {}).get("annotations")
    if annotations:
        entry["annotations"] = annotations
    if declaration.get("outputSchema"):
        entry["outputSchema"] = declaration["outputSchema"]
    return entry


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--server", choices=sorted(CATALOG_URLS), default="develop")
    source.add_argument("--catalog", type=Path, help="a saved GET /v1/mcp/tools response to read instead")
    args = parser.parse_args()

    names = mocked_tool_names(EVALS_DIR)
    if not names:
        print(f"No mocks for {SERVER_NAME} under {EVALS_DIR}; nothing to write.", file=sys.stderr)
        return 1

    if args.catalog:
        source = str(args.catalog)
        catalog = catalog_by_name(json.loads(args.catalog.read_text(encoding="utf-8")), source)
    else:
        source = f"the {args.server} catalog"
        catalog = load_catalog(CATALOG_URLS[args.server])
    missing = [name for name in names if name not in catalog]
    if missing:
        print(f"These mocked tools are not in {source}: {', '.join(missing)}", file=sys.stderr)
        return 1

    out = EVALS_DIR / "mocks" / SERVER_NAME / "_tools.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    tools = [to_tools_list_entry(catalog[name]) for name in names]
    out.write_text(json.dumps({"tools": tools}, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(tools)} tool schemas from {source} to {out.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
