"""Smoke tests for the ChatGPT/Codex packaging pipeline."""

from __future__ import annotations

import json
import shutil
import struct
import subprocess
import sys
import zlib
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


def test_openai_skills_ship_logo_and_openai_yaml(openai_dist: Path):
    logo = (REPO_ROOT / "shared" / "assets" / "icon-small.png").read_bytes()
    for skill_dir in (openai_dist / "skills").iterdir():
        if not skill_dir.is_dir():
            continue
        assert (skill_dir / "assets" / "icon-small.png").read_bytes() == logo
        yaml_text = (skill_dir / "agents" / "openai.yaml").read_text()
        assert 'icon_small: "./assets/icon-small.png"' in yaml_text
        assert 'icon_large: "./assets/icon-small.png"' in yaml_text
        assert not (skill_dir / "README.md").exists()
        assert not (skill_dir / "tests").exists()
        assert not (skill_dir / "assets" / "icon-large.png").exists()
        assert not (skill_dir / "assets" / "icon.svg").exists()


def test_openai_manifest_carries_directory_listing(openai_dist: Path):
    listing = json.loads((REPO_ROOT / "scripts" / "openai-listing.json").read_text())
    data = json.loads((openai_dist / ".codex-plugin" / "plugin.json").read_text())
    for field, value in listing["interface"].items():
        assert data["interface"][field] == value, field
    assert data["interface"]["logo"] == "./assets/icon-large.png"
    assert data["interface"]["composerIcon"] == "./assets/icon-small.png"
    assert (openai_dist / "assets" / "icon-large.png").is_file()
    # Left out so an upload keeps the review cases and notes saved in the portal.
    assert "extensions" not in data


def test_directory_upload_differs_from_public_zip_only_in_package_name(openai_dist: Path):
    """The OpenAI directory refuses an update named differently from the
    published plugin (plugin_name_mismatch), so its upload carries that name;
    everything else must match the public package."""
    listing = json.loads((REPO_ROOT / "scripts" / "openai-listing.json").read_text())
    subprocess.check_call(
        [sys.executable, str(REPO_ROOT / "scripts" / "package_openai.py"), "--directory"],
        cwd=REPO_ROOT,
    )
    upload = REPO_ROOT / "dist" / "openai-directory"
    assert validator.validate(dist=upload) == 0

    name = listing["directoryPackageName"]
    public_files = sorted(p.relative_to(openai_dist) for p in openai_dist.rglob("*") if p.is_file())
    upload_files = sorted(p.relative_to(upload) for p in upload.rglob("*") if p.is_file())
    assert public_files == upload_files

    renamed = {Path(".codex-plugin/plugin.json"), Path("manifest.json")}
    for rel in public_files:
        if rel not in renamed:
            assert (openai_dist / rel).read_bytes() == (upload / rel).read_bytes(), rel

    plugin = json.loads((openai_dist / ".codex-plugin" / "plugin.json").read_text())
    assert plugin["name"] == "cirra-ai-sf"
    assert json.loads((upload / ".codex-plugin" / "plugin.json").read_text()) == {**plugin, "name": name}

    manifest = json.loads((openai_dist / "manifest.json").read_text())
    expected = {**manifest, "plugin": {**manifest["plugin"], "name": name}}
    assert json.loads((upload / "manifest.json").read_text()) == expected


def test_openai_mcp_config_declares_oauth(openai_dist: Path):
    servers = json.loads((openai_dist / ".mcp.json").read_text())["mcpServers"]
    assert list(servers) == ["cirra-ai"]
    server = servers["cirra-ai"]
    assert server["url"] == "https://mcp.cirra.ai/mcp"
    auth = server["extensions"]["com.openai"]["auth"]
    assert auth["type"] == "oauth"
    assert auth["client"] == {"mode": "cimd"}
    assert validator.check_mcp_manifest({"mcpServers": servers}) == []


def test_validator_rejects_listing_over_directory_limits(openai_dist: Path, tmp_path: Path):
    clone = tmp_path / "openai"
    shutil.copytree(openai_dist, clone)
    manifest = clone / ".codex-plugin" / "plugin.json"
    data = json.loads(manifest.read_text())
    data["interface"]["shortDescription"] = "Salesforce admin skills powered by Cirra AI"
    del data["interface"]["privacyPolicyURL"]
    manifest.write_text(json.dumps(data))
    errors = validator.check_plugin_manifest(data, clone)
    assert any("shortDescription is 43 characters" in e for e in errors)
    assert any("privacyPolicyURL" in e for e in errors)
    assert validator.validate(dist=clone) == 1


def test_packaged_skills_name_no_claude_only_tools(openai_dist: Path):
    for skill_dir in (openai_dist / "skills").iterdir():
        assert validator.claude_only_tool_mentions(skill_dir) == [], skill_dir.name


def test_validator_rejects_claude_only_tool(openai_dist: Path, tmp_path: Path, capsys):
    clone = tmp_path / "openai"
    shutil.copytree(openai_dist, clone)
    skill_md = clone / "skills" / "sf-flow" / "SKILL.md"
    skill_md.write_text(skill_md.read_text() + "\nUse AskUserQuestion to pick one.\n")
    assert validator.validate(dist=clone) == 1
    assert "names a Claude-only tool (SKILL.md:" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("auth", "expected"),
    [
        (None, "auth is required"),
        ({"type": "api_key"}, "auth.type must be one of"),
        (
            {"type": "oauth", "authorizationUrl": "https://x.test/a", "tokenUrl": "https://x.test/t", "client": {"mode": "dcr"}},
            "registrationUrl is required",
        ),
        (
            {"type": "oauth", "authorizationUrl": "https://x.test/a", "tokenUrl": "https://x.test/t", "client": {"mode": "provided"}},
            "clientId is required",
        ),
        (
            {
                "type": "oauth",
                "authorizationUrl": "https://x.test/a",
                "tokenUrl": "https://x.test/t",
                "client": {"mode": "cimd", "clientId": "x"},
            },
            "must contain only mode",
        ),
        (
            {"type": "oauth", "authorizationUrl": "http://x.test/a", "tokenUrl": "https://x.test/t", "client": {"mode": "cimd"}},
            "authorizationUrl must be an HTTPS URL",
        ),
    ],
)
def test_validator_mcp_auth_rules(auth, expected):
    server = {"type": "http", "url": "https://x.test/mcp"}
    if auth is not None:
        server["extensions"] = {"com.openai": {"auth": auth}}
    errors = validator.check_mcp_manifest({"mcpServers": {"x": server}})
    assert any(expected in e for e in errors), errors


def test_validator_requires_exactly_one_mcp_server():
    server = {"url": "https://x.test/mcp", "extensions": {"com.openai": {"auth": {"type": "none"}}}}
    assert validator.check_mcp_manifest({"mcpServers": {"a": server}}) == []
    assert validator.check_mcp_manifest({"mcpServers": {"a": server, "b": server}})


def test_logo_files_meet_directory_image_rules():
    for name in ("icon-large.png", "icon-small.png"):
        width, height = validator.image_dimensions(REPO_ROOT / "shared" / "assets" / name)
        assert width == height
        assert 48 <= width <= 4096


def _png_chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def _png(width: int = 64, height: int = 64) -> bytes:
    """A complete grayscale PNG of the given size."""
    ihdr = _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0))
    pixels = zlib.compress(b"".join(b"\x00" + b"\x80" * width for _ in range(height)))
    return validator.PNG_SIGNATURE + ihdr + _png_chunk(b"IDAT", pixels) + _png_chunk(b"IEND", b"")


def test_png_dimensions_read_a_complete_png():
    assert validator.png_dimensions(_png(64, 48)) == (64, 48)


@pytest.mark.parametrize(
    "mangle",
    [
        # Header only: IHDR names a size, but there are no pixels.
        lambda png: png[:33] + _png_chunk(b"IEND", b""),
        # Cut off inside the IHDR size fields.
        lambda png: png[:16],
        # Cut off inside the pixel data.
        lambda png: png[:50],
        # Missing IEND.
        lambda png: png[:-12],
        # A flipped byte in the pixel data fails the chunk CRC.
        lambda png: png[:45] + bytes([png[45] ^ 0xFF]) + png[46:],
        # Data after IEND.
        lambda png: png + b"extra",
        lambda png: b"not-a-real-png",
    ],
    ids=["header-only", "truncated-header", "truncated-pixels", "no-iend", "bad-crc", "trailing-data", "not-png"],
)
def test_png_dimensions_reject_incomplete_or_corrupt_png(mangle):
    assert validator.png_dimensions(mangle(_png())) is None


def test_check_icon_reports_a_header_only_png(tmp_path: Path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "logo.png").write_bytes(_png()[:33] + _png_chunk(b"IEND", b""))
    errors = validator.check_icon(tmp_path, "logo", "./assets/logo.png")
    assert len(errors) == 1
    assert "incomplete or corrupt" in errors[0]
    (tmp_path / "assets" / "logo.png").write_bytes(_png())
    assert validator.check_icon(tmp_path, "logo", "./assets/logo.png") == []


def test_validator_requires_pyyaml(openai_dist: Path, monkeypatch, capsys):
    """Without PyYAML the skill checks would read nothing and pass."""
    monkeypatch.setattr(validator, "yaml", None)
    assert validator.validate(dist=openai_dist) == 1
    assert "PyYAML is required" in capsys.readouterr().err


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
    # icon-small.png is the logo every packaged skill ships.
    assert found == {
        "assets/icon-large.png",
        "assets/icon.svg",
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
