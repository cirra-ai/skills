"""Smoke tests for the ChatGPT/Codex packaging pipeline."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from conftest import load_script

REPO_ROOT = Path(__file__).resolve().parents[1]
validator = load_script("scripts/validate_openai_dist.py")


@pytest.fixture(scope="module")
def openai_dist(tmp_path_factory):
    """Build dist/openai once for this module (writes under repo dist/)."""
    # Package script owns dist/openai; run it.
    subprocess.check_call(
        [sys.executable, str(REPO_ROOT / "scripts" / "package_openai.py")],
        cwd=REPO_ROOT,
    )
    dist = REPO_ROOT / "dist" / "openai"
    assert dist.is_dir()
    return dist


def test_openai_dist_has_codex_manifest(openai_dist: Path):
    plugin_json = openai_dist / ".codex-plugin" / "plugin.json"
    data = json.loads(plugin_json.read_text())
    assert data["name"] == "cirra-ai-sf"
    assert data["skills"] == "./skills/"
    assert (openai_dist / ".mcp.json").exists()
    assert (openai_dist / "manifest.json").exists()


def test_openai_skills_have_minimal_frontmatter(openai_dist: Path):
    for skill_md in (openai_dist / "skills").glob("*/SKILL.md"):
        text = skill_md.read_text()
        assert text.startswith("---\n")
        end = text.index("\n---\n", 4)
        fm = text[4:end]
        keys = {
            line.split(":")[0].strip()
            for line in fm.splitlines()
            if line and not line[0].isspace() and ":" in line
        }
        assert keys <= {"name", "description"}, f"{skill_md}: {keys}"
        assert "plugin" not in keys
        assert "metadata" not in keys
        assert "argument-hint" not in keys


def test_openai_skills_ship_svg_icon_and_openai_yaml(openai_dist: Path):
    for skill_dir in (openai_dist / "skills").iterdir():
        if not skill_dir.is_dir():
            continue
        assert (skill_dir / "assets" / "icon.svg").is_file()
        assert (skill_dir / "agents" / "openai.yaml").is_file()
        assert not (skill_dir / "README.md").exists()
        assert not (skill_dir / "tests").exists()
        assert not (skill_dir / "assets" / "icon-large.png").exists()
        assert not (skill_dir / "assets" / "icon-small.png").exists()


def test_packaged_skills_include_files_the_instructions_name(openai_dist: Path):
    """Skill bodies tell the model to open these; the zip must contain them."""
    flow = openai_dist / "skills" / "sf-flow"
    lwc = openai_dist / "skills" / "sf-lwc"
    data = openai_dist / "skills" / "sf-data"
    assert (flow / "assets" / "json-deployment-reference.md").is_file()
    assert (flow / "assets" / "elements").is_dir()
    assert (flow / "assets" / "subflows").is_dir()
    assert (flow / "assets" / "apex-action-template.xml").is_file()
    assert (lwc / "assets" / "flow-integration-guide.md").is_file()
    assert (lwc / "assets" / "triangle-pattern.md").is_file()
    assert (lwc / "assets" / "lwc-best-practices.md").is_file()
    assert (data / "assets" / "factories").is_dir()


def test_validator_rejects_png_icon_under_assets(openai_dist: Path, tmp_path: Path):
    clone = tmp_path / "openai"
    shutil.copytree(openai_dist, clone)
    png = clone / "skills" / "sf-apex" / "assets" / "icon-large.png"
    png.write_bytes(b"not-a-real-png")
    result = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts" / "validate_openai_dist.py"),
            "--dist",
            str(clone),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "icon-large.png" in result.stdout


def test_help_fetch_has_openai_yaml_in_source():
    path = REPO_ROOT / "skills" / "sf-help-fetch" / "agents" / "openai.yaml"
    assert path.is_file()
    text = path.read_text()
    assert "icon.svg" in text
    assert "display_name" in text


def test_forbidden_leftovers_catch_icons_under_assets(tmp_path: Path):
    skill = tmp_path / "sf-example"
    (skill / "assets").mkdir(parents=True)
    (skill / "assets" / "icon-large.png").write_bytes(b"png")
    (skill / "assets" / "icon-small.png").write_bytes(b"png")
    (skill / "assets" / "icon.svg").write_text("<svg/>")
    (skill / "README.md").write_text("readme")
    (skill / "tests").mkdir()
    found = set(validator.forbidden_leftovers(skill))
    assert found == {
        "assets/icon-large.png",
        "assets/icon-small.png",
        "README.md",
        "tests",
    }


def test_lite_frontmatter_keeps_metadata_as_a_dict():
    """Without PyYAML, nested metadata must stay a dict or packaging crashes."""
    packager = load_script("scripts/package_openai.py")
    for skill_md in sorted((REPO_ROOT / "skills").glob("*/SKILL.md")):
        content = skill_md.read_text()
        end = content.index("\n---\n", 4)
        lite = packager._parse_frontmatter_lite(content[4:end])
        meta = lite.get("metadata")
        assert isinstance(meta, dict), skill_md.name
        assert meta.get("version"), skill_md.name
        assert isinstance(lite.get("description"), str) and lite["description"].strip()
        assert lite.get("name")


def test_read_frontmatter_without_pyyaml(monkeypatch):
    packager = load_script("scripts/package_openai.py")
    monkeypatch.setattr(packager, "yaml", None)
    skill_md = REPO_ROOT / "skills" / "sf-apex" / "SKILL.md"
    fm, body = packager.read_frontmatter(skill_md)
    assert isinstance(fm["metadata"], dict)
    # Compare with the version line itself, not a pinned value that every bump breaks.
    version_line = next(
        line for line in skill_md.read_text(encoding="utf-8").splitlines() if line.strip().startswith("version:")
    )
    assert fm["metadata"]["version"] == version_line.split(":", 1)[1].strip().strip("'\"")
    assert "Apex" in fm["description"]
    assert body.lstrip().startswith("#")


def test_validate_openai_dist_passes(openai_dist: Path):
    subprocess.check_call(
        [sys.executable, str(REPO_ROOT / "scripts" / "validate_openai_dist.py")],
        cwd=REPO_ROOT,
    )


def test_every_flow_schema_file_is_excluded_however_many_parts():
    # pull_schema.py writes as many part files as the schema needs, so the
    # sf-flow exclusion has to cover part numbers that don't exist yet.
    packager = load_script("scripts/package_openai.py")
    config = packager.load_config()
    excludes = config["exclude_always"] + config["exclude_by_skill"]["sf-flow"]
    names = ["flow-metadata-schema.json"] + [f"flow-metadata-schema-part{i}.json" for i in range(2, 21)]
    for name in names:
        assert packager.should_exclude(Path("references") / name, excludes), name
    assert not packager.should_exclude(Path("references/flow-element-snippets.md"), excludes)
    assert list((REPO_ROOT / "skills" / "sf-flow").glob("references/flow-metadata-schema*.json"))
