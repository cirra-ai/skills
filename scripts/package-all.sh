#!/usr/bin/env bash
set -euo pipefail

# Package all Cirra AI plugins and skills for distribution.
#
# Skills live at the repo root (skills/) and are copied into each plugin
# (plugins/<name>/skills/) so marketplace installs work. This script syncs
# them before zipping to ensure the zips are up to date.
#
# Skill zips are also packaged individually from skills/.
#
# Usage:
#   scripts/package-all.sh          # warn on skill issues, fail on errors
#   scripts/package-all.sh --strict # also fail on skill warnings

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PLUGINS_OUT_DIR="$REPO_ROOT/install/plugins"
STRICT=0

for arg in "$@"; do
  case "$arg" in
    --strict) STRICT=1 ;;
    *) echo "unknown argument: $arg" >&2; exit 1 ;;
  esac
done

rm -rf "$PLUGINS_OUT_DIR"
mkdir -p "$PLUGINS_OUT_DIR"

# ── Assemble shared content into target files ─────────────────────────────────
# Run before any packaging so both plugin and skill zips get assembled content.

echo "=== Assembling Shared Content ==="
echo ""
"$SCRIPT_DIR/assemble.sh"
echo ""

# ── Sync skills into plugins ─────────────────────────────────────────────────
# Ensures the committed copies in plugins/<name>/skills/ match the source of
# truth in skills/.

echo "=== Syncing Plugin Skills ==="
echo ""
"$SCRIPT_DIR/sync-plugin-skills.sh"
echo ""

# Directories to exclude from zips — built as an array to avoid glob expansion
EXCLUDE_ARGS=()
for _pat in "*.DS_Store" "*__MACOSX*" "*.pyc" "*__pycache__*" "*.ruff_cache*" "*/tests/*" "*/fixtures/*" "*/evals/*"; do
  EXCLUDE_ARGS+=(-x "$_pat")
done

echo "=== Packaging Cirra AI Plugins ==="
echo ""

# Find all plugin directories (contain .claude-plugin/plugin.json)
PLUGIN_COUNT=0

for plugin_json in "$REPO_ROOT"/plugins/*/.claude-plugin/plugin.json; do
  [[ -f "$plugin_json" ]] || continue

  plugin_dir="$(dirname "$(dirname "$plugin_json")")"
  plugin_name="$(basename "$plugin_dir")"

  # Skip directories with spaces — likely artifacts
  if [[ "$plugin_name" == *" "* ]]; then
    echo "  Skipping '$plugin_name' (contains spaces, likely artifact)"
    continue
  fi

  PLUGIN_COUNT=$((PLUGIN_COUNT + 1))

  echo "  Packaging $plugin_name..."

  (cd "$REPO_ROOT/plugins" && zip -r -q "$PLUGINS_OUT_DIR/$plugin_name.zip" "$plugin_name" "${EXCLUDE_ARGS[@]}")
done

echo ""
echo "  Packaged $PLUGIN_COUNT individual plugins"
echo ""
echo "=== Done ==="
echo ""
echo "Output in $PLUGINS_OUT_DIR/:"
ls -lh "$PLUGINS_OUT_DIR"/*.zip

echo ""

# Package skills
skills_args=()
[[ $STRICT -eq 1 ]] && skills_args+=(--strict)
"$SCRIPT_DIR/package-skills.sh" ${skills_args[@]+"${skills_args[@]}"}

echo ""

# ChatGPT / Codex + portable Agent Plugins distros (slimmed skill payloads)
"$SCRIPT_DIR/package-openai.sh"
echo ""
"$SCRIPT_DIR/package-agent-plugins.sh"
