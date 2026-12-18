#!/usr/bin/env python3
"""Validate dist/openai against ChatGPT/Codex packaging rules.

dist/openai-directory, the same tree under the published plugin's package
name, is the package uploaded to the OpenAI plugin directory, so this enforces
the directory's final-submission rules too: an upload can pass
the portal's package validation and still fail at "Submit for review".
Rules and limits come from
https://developers.openai.com/plugins/deploy/submission-errors and
https://developers.openai.com/plugins/deploy/submission#manifest-fields
"""

from __future__ import annotations

import argparse
import json
import re
import struct
import sys
import zlib
from pathlib import Path
from urllib.parse import urlsplit

try:
    import yaml
except ImportError:
    yaml = None

REPO_ROOT = Path(__file__).resolve().parent.parent
DIST = REPO_ROOT / "dist" / "openai"
CONFIG_PATH = REPO_ROOT / "scripts" / "openai-package-config.yaml"

ALLOWED_FM_KEYS = {"name", "description"}
UNSUPPORTED_FM_KEYS = {"plugin", "argument-hint", "hooks", "metadata"}
# Each skill ships assets/icon-small.png, the Cirra AI logo, and nothing else
# of the icon set. A root-only check misses files under assets/.
SKILL_ICON = "icon-small.png"
FORBIDDEN_FILE_NAMES = frozenset({"README.md", "icon-large.png", "icon.svg"})
FORBIDDEN_DIR_NAMES = frozenset({"tests", "fixtures"})
# Tools that exist only in Claude. A skill that tells the model to call one
# sends ChatGPT and Codex after a tool they don't have; skills ask the user
# in the conversation instead.
CLAUDE_ONLY_TOOLS = ("AskUserQuestion",)

# --- OpenAI plugin directory rules (see module docstring for sources) -------
PLUGIN_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$"
)
CATEGORIES = frozenset(
    {
        "Productivity",
        "Creativity",
        "Developer Tools",
        "Business & Operations",
        "Data & Analytics",
        "Communication",
        "Education & Research",
        "Security",
        "Finance",
        "Healthcare",
        "Travel",
        "Entertainment",
        "Other",
    }
)
# Final-submission limits; the portal accepts longer text at upload time.
LISTING_TEXT_LIMITS = {
    "displayName": 30,
    "shortDescription": 30,
    "longDescription": 4000,
    "developerName": 80,
}
SINGLE_LINE_FIELDS = frozenset({"displayName", "shortDescription", "developerName"})
# All four are required for a plugin with a remote MCP server.
LISTING_URL_FIELDS = ("websiteURL", "supportURL", "privacyPolicyURL", "termsOfServiceURL")
MAX_URL = 1024
MAX_PLUGIN_NAME = 64
MAX_PLUGIN_DESCRIPTION = 1024
MAX_KEYWORDS = 25
MAX_CAPABILITIES = 20
MAX_CAPABILITY = 120
MAX_PROMPTS = 3
MAX_PROMPT = 128
MIN_BRAND_CONTRAST = 2.0
MIN_ICON_PX = 48
MAX_ICON_PX = 4096
MAX_ICON_BYTES = 5 * 1024 * 1024
MAX_SKILL_DESCRIPTION = 1024
# "plugin-name:skill-name"
MAX_SKILL_IDENTITY = 64
AUTH_TYPES = frozenset({"oauth", "mixed", "none"})
OAUTH_CLIENT_MODES = frozenset({"provided", "dcr", "cimd"})


def load_budgets() -> dict:
    text = CONFIG_PATH.read_text()
    if yaml is not None:
        return (yaml.safe_load(text) or {}).get("budgets", {})
    budgets = {}
    in_budgets = False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if line.strip() == "budgets:":
            in_budgets = True
            continue
        if in_budgets:
            if line and not line[0].isspace():
                break
            if ":" in line:
                k, v = line.strip().split(":", 1)
                budgets[k.strip()] = int(v.strip())
    return budgets


def parse_frontmatter(skill_md: Path) -> tuple[set[str], dict]:
    content = skill_md.read_text()
    if not content.startswith("---\n"):
        raise ValueError("missing frontmatter")
    end = content.index("\n---\n", 4)
    fm_text = content[4:end]
    keys = {
        line.split(":")[0].strip()
        for line in fm_text.splitlines()
        if line and not line[0].isspace() and ":" in line
    }
    data = yaml.safe_load(fm_text) or {}
    if not isinstance(data, dict):
        raise ValueError("frontmatter is not a mapping")
    return keys, data


def referenced_paths(skill_dir: Path, skill_md: Path) -> list[str]:
    """Collect relative paths referenced from SKILL.md and openai.yaml."""
    refs: list[str] = []
    text = skill_md.read_text()
    # markdown links and bare path mentions to references/ scripts/ assets/
    for match in re.finditer(
        r"(?:references|scripts|assets)/[A-Za-z0-9_./\-]+", text
    ):
        start = match.start()
        # Skip a suffix of a URL or a cross-skill path (../sf-apex/references/...).
        if start > 0 and text[start - 1] == "/":
            continue
        refs.append(match.group(0).rstrip(").,;`\"'"))
    yaml_path = skill_dir / "agents" / "openai.yaml"
    if yaml_path.exists():
        for match in re.finditer(r"\./(assets/[A-Za-z0-9_./\-]+)", yaml_path.read_text()):
            refs.append(match.group(1))
    return sorted(set(refs))


def _is_https_url(value: object) -> bool:
    if not isinstance(value, str) or len(value) > MAX_URL:
        return False
    parts = urlsplit(value)
    return (
        parts.scheme == "https"
        and bool(parts.hostname)
        and parts.username is None
        and parts.password is None
        and not parts.fragment
    )


def _relative_luminance(hex_color: str) -> float:
    channels = []
    for i in (1, 3, 5):
        c = int(hex_color[i : i + 2], 16) / 255
        channels.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = channels
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(color_a: str, color_b: str) -> float:
    """WCAG contrast ratio between two #RRGGBB colors."""
    high, low = sorted((_relative_luminance(color_a), _relative_luminance(color_b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def png_dimensions(data: bytes) -> tuple[int, int] | None:
    """Width and height of a complete PNG, or None if it is truncated or corrupt.

    Reads every chunk and checks its CRC: IHDR first, at least one IDAT (the
    pixel data), and IEND last with nothing after it. The header alone is not
    enough, since a file cut off after IHDR still names a size.
    """
    if not data.startswith(PNG_SIGNATURE):
        return None
    pos = len(PNG_SIGNATURE)
    size: tuple[int, int] | None = None
    has_pixels = False
    while pos + 12 <= len(data):
        length, kind = struct.unpack(">I4s", data[pos : pos + 8])
        end = pos + 12 + length
        if end > len(data):
            return None
        body = data[pos + 8 : pos + 8 + length]
        (crc,) = struct.unpack(">I", data[end - 4 : end])
        if zlib.crc32(kind + body) != crc:
            return None
        if size is None:
            if kind != b"IHDR" or length != 13:
                return None
            size = struct.unpack(">II", body[:8])
        elif kind == b"IDAT":
            has_pixels = True
        elif kind == b"IEND":
            return size if has_pixels and end == len(data) else None
        pos = end
    return None


def image_dimensions(path: Path) -> tuple[float, float] | None:
    """Width and height of a PNG or SVG file, or None if they can't be read."""
    data = path.read_bytes()
    if path.suffix.lower() == ".png":
        return png_dimensions(data)
    if path.suffix.lower() == ".svg":
        match = re.search(rb'viewBox="\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)\s*"', data)
        if match:
            return float(match.group(1)), float(match.group(2))
    return None


def check_icon(root: Path, field: str, value: object) -> list[str]:
    if not isinstance(value, str) or not value.startswith("./"):
        return [f"plugin.json interface.{field} must be a ./-prefixed path"]
    path = (root / value).resolve()
    if root.resolve() not in path.parents or not path.is_file():
        return [f"plugin.json interface.{field}: {value} is not a file in the package"]
    if path.suffix.lower() not in {".png", ".svg"}:
        return [f"plugin.json interface.{field}: {value} must be a PNG or SVG"]
    if path.stat().st_size > MAX_ICON_BYTES:
        return [f"plugin.json interface.{field}: {value} exceeds 5 MiB"]
    dims = image_dimensions(path)
    if dims is None:
        return [f"plugin.json interface.{field}: {value} is incomplete or corrupt, so its size can't be read"]
    width, height = dims
    if width != height:
        return [f"plugin.json interface.{field}: {value} is {width}x{height}, not square"]
    if not MIN_ICON_PX <= width <= MAX_ICON_PX:
        return [f"plugin.json interface.{field}: {value} must be 48 to 4096 px wide"]
    return []


def check_plugin_manifest(data: dict, root: Path) -> list[str]:
    """Directory rules for .codex-plugin/plugin.json."""
    errors: list[str] = []
    name = data.get("name")
    if not isinstance(name, str) or not PLUGIN_NAME_RE.match(name) or len(name) > MAX_PLUGIN_NAME:
        errors.append("plugin.json name must be 1-64 ASCII letters, digits, '_' or '-', starting with a letter or digit")
    if not isinstance(data.get("version"), str) or not SEMVER_RE.match(data["version"]):
        errors.append(f"plugin.json version must be a semantic version, got {data.get('version')!r}")
    description = data.get("description")
    if not isinstance(description, str) or not description.strip() or len(description) > MAX_PLUGIN_DESCRIPTION:
        errors.append("plugin.json description must be 1-1024 characters")
    author = data.get("author")
    if not isinstance(author, dict) or not str(author.get("name", "")).strip():
        errors.append("plugin.json author.name is required")
    keywords = data.get("keywords", [])
    if not isinstance(keywords, list) or len(keywords) > MAX_KEYWORDS:
        errors.append(f"plugin.json keywords must be a list of at most {MAX_KEYWORDS}")

    interface = data.get("interface")
    if not isinstance(interface, dict):
        return errors + ["plugin.json interface is required"]

    for field, limit in LISTING_TEXT_LIMITS.items():
        value = interface.get(field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"plugin.json interface.{field} is required")
        elif len(value) > limit:
            errors.append(f"plugin.json interface.{field} is {len(value)} characters; the limit is {limit}")
        elif field in SINGLE_LINE_FIELDS and "\n" in value:
            errors.append(f"plugin.json interface.{field} must be one line")

    if interface.get("category") not in CATEGORIES:
        errors.append(f"plugin.json interface.category {interface.get('category')!r} is not a directory category")

    capabilities = interface.get("capabilities")
    if not isinstance(capabilities, list) or len(capabilities) > MAX_CAPABILITIES:
        errors.append(f"plugin.json interface.capabilities must be a list of at most {MAX_CAPABILITIES}")
    else:
        for cap in capabilities:
            if not isinstance(cap, str) or not cap.strip() or "\n" in cap or len(cap) > MAX_CAPABILITY:
                errors.append(f"plugin.json interface.capabilities entry {cap!r} is invalid")

    for field in LISTING_URL_FIELDS:
        if not _is_https_url(interface.get(field)):
            errors.append(f"plugin.json interface.{field} must be an HTTPS URL of at most {MAX_URL} characters")

    prompts = interface.get("defaultPrompt", [])
    if isinstance(prompts, str):
        prompts = [prompts]
    if not isinstance(prompts, list) or len(prompts) > MAX_PROMPTS:
        errors.append(f"plugin.json interface.defaultPrompt allows at most {MAX_PROMPTS} prompts")
    else:
        seen: set[str] = set()
        for prompt in prompts:
            if not isinstance(prompt, str) or not prompt.strip() or "\n" in prompt or len(prompt) > MAX_PROMPT:
                errors.append(f"plugin.json interface.defaultPrompt {prompt!r} must be one line of 1-{MAX_PROMPT} characters")
                continue
            if "@" in prompt:
                errors.append(f"plugin.json interface.defaultPrompt {prompt!r} must not @mention a server")
            key = " ".join(prompt.split()).casefold()
            if key in seen:
                errors.append(f"plugin.json interface.defaultPrompt {prompt!r} is a duplicate")
            seen.add(key)

    color = interface.get("brandColor")
    if color is not None:
        if not isinstance(color, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
            errors.append("plugin.json interface.brandColor must be #RRGGBB")
        elif contrast_ratio(color, "#FFFFFF") < MIN_BRAND_CONTRAST:
            errors.append(f"plugin.json interface.brandColor {color} has less than 2:1 contrast against white")

    for field in ("logo", "composerIcon"):
        errors.extend(check_icon(root, field, interface.get(field)))
    return errors


def check_mcp_manifest(data: dict) -> list[str]:
    """Directory rules for .mcp.json: one remote server with OAuth settings."""
    servers = data.get("mcpServers")
    if not isinstance(servers, dict) or len(servers) != 1:
        return [".mcp.json must declare exactly one server under mcpServers"]
    (server_name, server), = servers.items()
    where = f".mcp.json mcpServers.{server_name}"
    if not isinstance(server, dict):
        return [f"{where} must be an object"]
    errors: list[str] = []
    if not _is_https_url(server.get("url")):
        errors.append(f"{where}.url must be an HTTPS URL")
    if server.get("headers"):
        errors.append(f"{where}.headers must be empty: public submissions don't support fixed headers")
    auth = ((server.get("extensions") or {}).get("com.openai") or {}).get("auth")
    if not isinstance(auth, dict):
        return errors + [f'{where}.extensions["com.openai"].auth is required (mcp_auth_incomplete)']
    auth_type = auth.get("type")
    if auth_type not in AUTH_TYPES:
        return errors + [f"{where} auth.type must be one of {sorted(AUTH_TYPES)}"]
    if auth_type == "none":
        return errors
    for field in ("authorizationUrl", "tokenUrl"):
        if not _is_https_url(auth.get(field)):
            errors.append(f"{where} auth.{field} must be an HTTPS URL")
    client = auth.get("client")
    mode = client.get("mode") if isinstance(client, dict) else None
    if mode not in OAUTH_CLIENT_MODES:
        return errors + [f"{where} auth.client.mode must be one of {sorted(OAUTH_CLIENT_MODES)}"]
    if mode == "dcr" and not _is_https_url(auth.get("registrationUrl")):
        errors.append(f"{where} auth.registrationUrl is required for client mode dcr")
    if mode == "provided" and not str(client.get("clientId", "")).strip():
        errors.append(f"{where} auth.client.clientId is required for client mode provided")
    if mode in {"dcr", "cimd"} and set(client) != {"mode"}:
        errors.append(f"{where} auth.client must contain only mode for client mode {mode}")
    return errors


def check_skill_interface(skill_dir: Path) -> list[str]:
    """agents/openai.yaml needs interface.display_name and short_description."""
    rel = f"{skill_dir.name}/agents/openai.yaml"
    try:
        data = yaml.safe_load((skill_dir / "agents" / "openai.yaml").read_text()) or {}
    except (OSError, yaml.YAMLError) as exc:
        return [f"{rel}: unreadable ({exc})"]
    interface = data.get("interface") if isinstance(data, dict) else None
    if not isinstance(interface, dict):
        return [f"{rel}: interface mapping is required"]
    return [
        f"{rel}: interface.{key} is required"
        for key in ("display_name", "short_description")
        if not str(interface.get(key) or "").strip()
    ]


def dir_size(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def claude_only_tool_mentions(skill_dir: Path) -> list[str]:
    """`file:line: tool` for each Claude-only tool named in a skill's Markdown."""
    found = []
    for path in sorted(skill_dir.rglob("*.md")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            for tool in CLAUDE_ONLY_TOOLS:
                if tool in line:
                    found.append(f"{path.relative_to(skill_dir)}:{number}: {tool}")
    return found


def forbidden_leftovers(skill_dir: Path) -> list[str]:
    """Return paths that must not ship, at any depth under the skill.

    ``icon-large.png`` and ``icon-small.png`` live in ``assets/``. A check of
    only the skill root leaves those files uncaught.
    """
    found: list[str] = []
    for path in skill_dir.rglob("*"):
        rel = path.relative_to(skill_dir)
        if any(part in FORBIDDEN_DIR_NAMES for part in rel.parts[:-1]):
            continue
        if path.is_dir() and path.name in FORBIDDEN_DIR_NAMES:
            found.append(rel.as_posix())
        elif path.is_file() and path.name in FORBIDDEN_FILE_NAMES:
            found.append(rel.as_posix())
    return found


def validate(strict_lines: bool = False, dist: Path | None = None) -> int:
    """Validate dist/openai.

    SKILL.md line count defaults to warning-only: ChatGPT previously accepted
    several skills over the progressive-disclosure guideline. Size/file-count/
    frontmatter remain hard failures.
    """
    root = dist or DIST

    def display(path: Path) -> Path:
        for base in (REPO_ROOT, root):
            try:
                return path.relative_to(base)
            except ValueError:
                continue
        return path

    errors: list[str] = []
    warnings: list[str] = []
    budgets = load_budgets()
    max_lines = budgets.get("max_skill_md_lines", 550)
    max_files = budgets.get("max_files_per_skill", 80)
    max_bytes = budgets.get("max_bytes_per_skill", 900000)
    max_plugin = budgets.get("max_plugin_bytes", 6000000)

    if not root.is_dir():
        print(f"error: {root} does not exist — run scripts/package-openai.sh first", file=sys.stderr)
        return 1
    # Skill names, descriptions and agents/openai.yaml are read as YAML.
    # Without PyYAML those checks would measure nothing and pass.
    if yaml is None:
        print(
            "error: PyYAML is required to validate skills; run: python3 -m pip install -r requirements-dev.txt",
            file=sys.stderr,
        )
        return 1

    required = [
        root / ".codex-plugin" / "plugin.json",
        root / ".mcp.json",
        root / "manifest.json",
        root / "skills",
    ]
    for path in required:
        if not path.exists():
            errors.append(f"missing required path: {display(path)}")

    manifest = {}
    if (root / "manifest.json").exists():
        manifest = json.loads((root / "manifest.json").read_text())

    plugin_name = ""
    plugin_json = root / ".codex-plugin" / "plugin.json"
    if plugin_json.exists():
        plugin_data = json.loads(plugin_json.read_text())
        plugin_name = str(plugin_data.get("name", ""))
        errors.extend(check_plugin_manifest(plugin_data, root))
    if (root / ".mcp.json").exists():
        errors.extend(check_mcp_manifest(json.loads((root / ".mcp.json").read_text())))
    skill_names: set[str] = set()

    plugin_bytes = dir_size(root)
    if plugin_bytes > max_plugin:
        errors.append(
            f"plugin size {plugin_bytes} exceeds budget {max_plugin}"
        )

    skills_dir = root / "skills"
    if skills_dir.is_dir():
        for skill_dir in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
            rel = display(skill_dir)
            skill_md = skill_dir / "SKILL.md"
            if not skill_md.exists():
                errors.append(f"{rel}: missing SKILL.md")
                continue

            try:
                keys, data = parse_frontmatter(skill_md)
            except Exception as exc:
                errors.append(f"{rel}: invalid frontmatter ({exc})")
                continue

            bad = keys & UNSUPPORTED_FM_KEYS
            if bad:
                errors.append(f"{rel}: unsupported frontmatter keys: {sorted(bad)}")
            unexpected = keys - ALLOWED_FM_KEYS
            if unexpected:
                errors.append(f"{rel}: unexpected frontmatter keys: {sorted(unexpected)}")
            if "name" not in data or "description" not in data:
                errors.append(f"{rel}: frontmatter must include name and description")
            skill_name = str(data.get("name", skill_dir.name))
            description = " ".join(str(data.get("description", "")).split())
            if len(description) > MAX_SKILL_DESCRIPTION:
                errors.append(
                    f"{rel}: description is {len(description)} characters; the limit is {MAX_SKILL_DESCRIPTION}"
                )
            identity = f"{plugin_name}:{skill_name}"
            if len(identity) > MAX_SKILL_IDENTITY:
                errors.append(f"{rel}: {identity} is longer than {MAX_SKILL_IDENTITY} characters")
            if skill_name in skill_names:
                errors.append(f"{rel}: skill name {skill_name} is used twice")
            skill_names.add(skill_name)

            line_count = len(skill_md.read_text().splitlines())
            if line_count > max_lines:
                msg = f"{rel}: SKILL.md has {line_count} lines (budget {max_lines})"
                if strict_lines:
                    errors.append(msg)
                else:
                    warnings.append(msg)

            file_count = sum(1 for p in skill_dir.rglob("*") if p.is_file())
            if file_count > max_files:
                errors.append(
                    f"{rel}: {file_count} files exceeds budget {max_files}"
                )

            size = dir_size(skill_dir)
            if size > max_bytes:
                errors.append(
                    f"{rel}: size {size} bytes exceeds budget {max_bytes}"
                )

            if not (skill_dir / "assets" / SKILL_ICON).exists():
                errors.append(f"{rel}: missing assets/{SKILL_ICON}")
            if not (skill_dir / "agents" / "openai.yaml").exists():
                errors.append(f"{rel}: missing agents/openai.yaml")
            else:
                errors.extend(check_skill_interface(skill_dir))

            for ref in referenced_paths(skill_dir, skill_md):
                # Named references/ and assets/ paths must ship: the skill body
                # tells the model to open them. scripts/ links sometimes name
                # helpers the skill itself says not to run — warn instead.
                candidate = skill_dir / ref
                if candidate.exists():
                    continue
                if ref.startswith("scripts/"):
                    warnings.append(f"{rel}: referenced script not packaged: {ref}")
                    continue
                if ref.startswith(("references/", "assets/")):
                    errors.append(f"{rel}: referenced path missing: {ref}")

            for leftover in forbidden_leftovers(skill_dir):
                errors.append(f"{rel}: must not include {leftover}")

            for mention in claude_only_tool_mentions(skill_dir):
                errors.append(f"{rel}: names a Claude-only tool ({mention}); ask the user in the conversation instead")

            # Manifest entry
            skills_meta = manifest.get("skills") or {}
            if skill_dir.name not in skills_meta:
                errors.append(f"manifest.json missing skill entry: {skill_dir.name}")

    for msg in warnings:
        print(f"warn:  {msg}")
    for msg in errors:
        print(f"error: {msg}")

    if errors:
        print(f"\n{len(errors)} error(s), {len(warnings)} warning(s)")
        return 1
    print(f"✓ {display(root)} OK ({len(warnings)} warning(s))")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--strict-lines",
        action="store_true",
        help="Fail when SKILL.md exceeds the line budget (default: warn only)",
    )
    parser.add_argument(
        "--dist",
        type=Path,
        default=None,
        help="OpenAI dist directory (default: dist/openai)",
    )
    args = parser.parse_args()
    sys.exit(validate(strict_lines=args.strict_lines, dist=args.dist))


if __name__ == "__main__":
    main()
