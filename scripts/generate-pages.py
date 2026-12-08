#!/usr/bin/env python3
"""
Generates the docs/index.html downloads page.

Reads docs/index.html as a template and replaces placeholder comments with
auto-generated cards derived from plugin.json files and skill READMEs.

Placeholders in docs/index.html:
  <!-- @@PLUGIN_CARDS@@ -->  — replaced with one card per plugin
  <!-- @@SKILL_CARDS@@ -->   — replaced with one card per skill (.zip default, .skill for Claude)

Usage:
  # CI — overwrite docs/index.html with the generated page:
  bash scripts/generate-pages.sh

  # Local preview — open in the default browser (does not touch docs/index.html):
  bash scripts/generate-pages.sh --preview
  python3 scripts/generate-pages.py . --preview

  # stdout (for debugging or custom pipelines):
  python3 scripts/generate-pages.py [repo_root] --dl-base=.
"""

import json
import sys
import webbrowser
import tempfile
from pathlib import Path

_positional = [a for a in sys.argv[1:] if not a.startswith("--")]
REPO_ROOT = Path(_positional[0]).resolve() if _positional else Path.cwd()
PREVIEW = "--preview" in sys.argv
_dl_base_args = [a[len("--dl-base="):] for a in sys.argv if a.startswith("--dl-base=")]
DL_BASE = _dl_base_args[0] if _dl_base_args else "."

SUPPRESS_KEYWORDS = {"cirra-ai", "salesforce", "orchestration"}
CARD_DESC_PREVIEW_LIMIT = 200


# ---------------------------------------------------------------------------
# Data collection
# ---------------------------------------------------------------------------

def find_plugins() -> list[dict]:
    """Scan plugins/ directory for plugin manifests."""
    plugins = []
    plugins_dir = REPO_ROOT / "plugins"
    if not plugins_dir.is_dir():
        return plugins

    for plugin_json_path in sorted(plugins_dir.glob("*/.claude-plugin/plugin.json")):
        plugin_dir = plugin_json_path.parent.parent
        if " " in plugin_dir.name:
            continue
        try:
            data = json.loads(plugin_json_path.read_text())
        except Exception as e:
            print(f"Warning: could not parse {plugin_json_path}: {e}", file=sys.stderr)
            continue

        keywords = [k for k in data.get("keywords", []) if k not in SUPPRESS_KEYWORDS]
        is_featured = "orchestration" in data.get("keywords", [])

        plugins.append({
            "name": data.get("name", plugin_dir.name),
            "version": data.get("version", ""),
            "description": data.get("description", ""),
            "keywords": keywords,
            "is_featured": is_featured,
        })

    # Featured plugins first, then alphabetical
    plugins.sort(key=lambda p: (0 if p["is_featured"] else 1, p["name"]))
    return plugins


def find_skills() -> list[dict]:
    """Find all skills in the top-level skills/ directory."""
    skills = []
    skills_dir = REPO_ROOT / "skills"
    if not skills_dir.is_dir():
        return skills

    for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
        skill_dir = skill_md.parent
        name = skill_dir.name
        readme = skill_dir / "README.md"
        description = _skill_description(skill_md, readme)
        version = _skill_version(skill_md)
        # Derive primary keyword from skill name (strip known prefixes)
        main_kw = name.removeprefix("cirra-ai-sf-").removeprefix("sf-").removeprefix("cirra-ai-")
        skills.append({
            "name": name,
            "description": description,
            "version": version,
            "keywords": [main_kw] if main_kw and main_kw != name else [],
        })
    return skills


def _skill_description(skill_md: Path, readme_path: Path) -> str:
    """Card description for a skill.

    Prefer the SKILL.md frontmatter ``description`` — the same copy agents match
    on — so the downloads card and the skill's own trigger text never drift.
    Fall back to the README's first paragraph when a skill has no frontmatter
    description. A trailing ``Usage:`` line (a slash-command cue aimed at agents)
    is dropped: it reads as noise on a human-facing card.
    """
    desc = _skill_frontmatter_description(skill_md)
    if not desc and readme_path.exists():
        desc = _readme_first_paragraph(readme_path)
    return desc


def _skill_frontmatter_description(skill_md: Path) -> str:
    """Extract the ``description`` field from SKILL.md YAML frontmatter.

    Handles an inline value and YAML block scalars (folded ``>`` / literal ``|``,
    with any chomping indicator). Folded blocks are joined with spaces. A
    trailing ``Usage:`` line is stripped (see ``_skill_description``). Hand-parsed
    rather than via PyYAML so the page generator keeps zero runtime deps.
    """
    text = skill_md.read_text()
    if not text.startswith("---\n"):
        return ""
    end = text.find("\n---\n", 4)
    if end < 0:
        return ""
    lines = text[4:end].split("\n")
    for idx, line in enumerate(lines):
        if not line.startswith("description:"):
            continue
        value = line[len("description:"):].strip()
        if value and value[0] in "|>":  # block scalar — gather indented lines
            block = []
            for cont in lines[idx + 1:]:
                if cont.strip() and not cont[:1].isspace():
                    break  # a column-0 key ends the block scalar
                block.append(cont.strip())
            while block and not block[0]:
                block.pop(0)
            while block and not block[-1]:
                block.pop()
            if block and block[-1].startswith("Usage:"):
                block.pop()
            return " ".join(b for b in block if b)
        return value.strip("\"'")
    return ""


def _readme_first_paragraph(readme_path: Path) -> str:
    """Return the first paragraph of prose after the # heading."""
    lines = readme_path.read_text().splitlines()
    in_content = False
    para: list[str] = []
    for line in lines:
        if line.startswith("# "):
            in_content = True
            continue
        if not in_content:
            continue
        stripped = line.strip()
        if not stripped:
            if para:
                break
            continue
        if stripped.startswith("#"):
            break
        para.append(stripped)
    return " ".join(para)


def _skill_version(skill_md: Path) -> str:
    """Extract version from SKILL.md YAML frontmatter (metadata.version)."""
    text = skill_md.read_text()
    if not text.startswith("---\n"):
        return ""
    end = text.find("\n---\n", 4)
    if end < 0:
        return ""
    in_metadata = False
    for line in text[4:end].splitlines():
        if line.rstrip() == "metadata:":
            in_metadata = True
            continue
        if in_metadata and line.startswith("  version:"):
            return line.split(":", 1)[1].strip()
        if in_metadata and line and not line[0].isspace():
            in_metadata = False
    return ""


# ---------------------------------------------------------------------------
# HTML rendering
# ---------------------------------------------------------------------------

def _esc(text: str) -> str:
    return (
        text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
    )


def _tags_html(keywords: list[str], version: str = "", extra: list[str] | None = None) -> str:
    tags = []
    if version:
        tags.append(f'<span class="tag">v{_esc(version)}</span>')
    for kw in keywords[:5]:
        tags.append(f'<span class="tag">{_esc(kw)}</span>')
    for kw in (extra or []):
        tags.append(f'<span class="tag">{_esc(kw)}</span>')
    return "\n            ".join(tags)


def _desc_preview(text: str, limit: int = CARD_DESC_PREVIEW_LIMIT) -> str | None:
    """Return a truncated preview ending in an ellipsis, or None if no cut is needed."""
    if len(text) <= limit:
        return None
    cut = text[:limit].rstrip()
    space = cut.rfind(" ")
    if space > limit // 2:
        cut = cut[:space]
    return cut.rstrip(".,;:") + "\u2026"


def _card_desc_html(desc: str) -> str:
    """Render a card description, expandable when the text exceeds the preview limit.

    ``<summary>`` holds only the preview and the Show more/less label so the
    full text (details body) can be selected without toggling the control.
    """
    escaped = _esc(desc)
    preview = _desc_preview(desc)
    if preview is None:
        return f'<div class="card-desc">{escaped}</div>'
    return (
        '<details class="card-desc card-desc--expandable">'
        "<summary>"
        f'<span class="card-desc-preview">{_esc(preview)}</span>'
        '<span class="desc-more">Show more</span>'
        '<span class="desc-less">Show less</span>'
        "</summary>"
        f'<div class="card-desc-full">{escaped}</div>'
        "</details>"
    )


def _plugin_card(plugin: dict) -> str:
    name = _esc(plugin["name"])
    desc_html = _card_desc_html(plugin["description"])
    tags = _tags_html(plugin["keywords"], plugin["version"])
    dl_url = _esc(f"{DL_BASE}/{plugin['name']}.zip")
    cls = "card featured" if plugin["is_featured"] else "card"
    return f"""\
      <div class="{cls}">
        <div class="card-body">
          <div class="card-title">{name}</div>
          {desc_html}
          <div class="card-tags">
            {tags}
          </div>
        </div>
        <a class="btn btn-outline" href="{dl_url}">&#11015; Download</a>
      </div>"""


def _skill_card(skill: dict) -> str:
    name = _esc(skill["name"])
    desc_html = _card_desc_html(skill["description"])
    tags = _tags_html(skill["keywords"], version=skill.get("version", ""), extra=["skill-only"])
    zip_url = _esc(f"{DL_BASE}/{skill['name']}.zip")
    skill_url = _esc(f"{DL_BASE}/{skill['name']}.skill")
    return f"""\
      <div class="card">
        <div class="card-body">
          <div class="card-title">{name}</div>
          {desc_html}
          <div class="card-tags">
            {tags}
          </div>
        </div>
        <div class="card-dl">
          <a class="btn btn-outline" href="{zip_url}">&#11015; Download</a>
          <a class="dl-alt" href="{skill_url}">Claude .skill</a>
        </div>
      </div>"""


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def generate() -> str:
    template_path = REPO_ROOT / "docs" / "index.template.html"
    template = template_path.read_text()

    plugins = find_plugins()
    if not plugins:
        print("Warning: no plugins found!", file=sys.stderr)
    print(f"Found {len(plugins)} plugin(s): {[p['name'] for p in plugins]}", file=sys.stderr)

    all_skills = find_skills()
    print(f"Found {len(all_skills)} skill(s): {[s['name'] for s in all_skills]}", file=sys.stderr)

    plugin_cards = "\n\n".join(_plugin_card(p) for p in plugins)
    skill_cards  = "\n\n".join(_skill_card(s) for s in all_skills)

    output = template.replace("      <!-- @@PLUGIN_CARDS@@ -->", plugin_cards)
    output = output.replace("      <!-- @@SKILL_CARDS@@ -->", skill_cards)
    output = output.replace("@@DL_BASE@@", DL_BASE)

    if "<!-- @@PLUGIN_CARDS@@ -->" in output:
        print("Warning: @@PLUGIN_CARDS@@ placeholder not found/replaced!", file=sys.stderr)
    if "<!-- @@SKILL_CARDS@@ -->" in output:
        print("Warning: @@SKILL_CARDS@@ placeholder not found/replaced!", file=sys.stderr)

    return output


if __name__ == "__main__":
    html = generate()

    if PREVIEW:
        with tempfile.NamedTemporaryFile(
            suffix=".html", delete=False, mode="w", prefix="cirra-skills-preview-"
        ) as f:
            f.write(html)
            tmp = f.name
        print(f"Preview: file://{tmp}", file=sys.stderr)
        webbrowser.open(f"file://{tmp}")
    else:
        print(html, end="")
