#!/usr/bin/env bash
set -euo pipefail

# Sync skills from the top-level skills/ directory into each plugin.
#
# The source of truth for skills is skills/ at the repo root. Each plugin
# contains a copy under plugins/<name>/skills/ so that marketplace installs
# (which clone the repo directly) can find them. This script keeps those
# copies in sync.
#
# Additionally, shared assets (icons from shared/assets/) and shared
# references (markdown from shared/references/) are copied into each
# skill's assets/ and references/ directories so they're available in
# Codex and other platforms that consume standalone skills.
#
# Skill-to-plugin matching (checked in order):
#   1. `plugin:` key in SKILL.md frontmatter (e.g. plugin: cirra-ai-sf)
#   2. Directory name prefix (e.g. sf-apex → plugins/cirra-ai-sf/)
#
# Usage:
#   scripts/sync-plugin-skills.sh           # sync all plugins
#   scripts/sync-plugin-skills.sh --check   # check if in sync (for CI)
#
# A plugin skill directory whose skills/<name> source is gone is an orphan: the
# sync removes it, and --check reports it. One whose source exists but selects
# another plugin (or none) is reported as a MISMATCH and never removed.

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
SHARED_ASSETS="$REPO_ROOT/shared/assets"
SHARED_REFERENCES="$REPO_ROOT/shared/references"
CHECK_ONLY=0

for arg in "$@"; do
  case "$arg" in
    --check) CHECK_ONLY=1 ;;
    *) echo "unknown argument: $arg" >&2; exit 1 ;;
  esac
done

# ── Copy shared assets into each skill ────────────────────────────────────────
# Icons etc. from shared/assets/ are copied into skills/<name>/assets/ so each
# skill is self-contained for Codex and standalone distribution.

ASSETS_SYNCED=0
ASSETS_STALE=0

if [[ -d "$SHARED_ASSETS" ]]; then
  for skill_dir in "$REPO_ROOT"/skills/*/; do
    [[ -d "$skill_dir" ]] || continue
    skill_assets="$skill_dir/assets"

    for asset in "$SHARED_ASSETS"/*; do
      [[ -f "$asset" ]] || continue
      asset_name="$(basename "$asset")"
      dest="$skill_assets/$asset_name"

      if [[ -f "$dest" ]] && cmp -s "$asset" "$dest"; then
        continue
      fi

      if [[ $CHECK_ONLY -eq 1 ]]; then
        echo "  STALE ASSET: skills/$(basename "$skill_dir")/assets/$asset_name"
        ASSETS_STALE=$((ASSETS_STALE + 1))
      else
        mkdir -p "$skill_assets"
        cp "$asset" "$dest"
        ASSETS_SYNCED=$((ASSETS_SYNCED + 1))
      fi
    done
  done
fi

if [[ $CHECK_ONLY -eq 0 ]] && [[ $ASSETS_SYNCED -gt 0 ]]; then
  echo "  Copied $ASSETS_SYNCED shared asset(s) into skills"
fi

# ── Copy shared references into each skill ───────────────────────────────────
# Markdown files from shared/references/ are copied into skills/<name>/references/
# so each skill can reference them (e.g. execution-modes.md, mcp-pagination.md).

REFS_SYNCED=0
REFS_STALE=0

if [[ -d "$SHARED_REFERENCES" ]]; then
  for skill_dir in "$REPO_ROOT"/skills/*/; do
    [[ -d "$skill_dir" ]] || continue
    skill_refs="$skill_dir/references"

    for ref in "$SHARED_REFERENCES"/*.md; do
      [[ -f "$ref" ]] || continue
      ref_name="$(basename "$ref")"
      dest="$skill_refs/$ref_name"

      if [[ -f "$dest" ]] && cmp -s "$ref" "$dest"; then
        continue
      fi

      if [[ $CHECK_ONLY -eq 1 ]]; then
        echo "  STALE REF: skills/$(basename "$skill_dir")/references/$ref_name"
        REFS_STALE=$((REFS_STALE + 1))
      else
        mkdir -p "$skill_refs"
        cp "$ref" "$dest"
        REFS_SYNCED=$((REFS_SYNCED + 1))
      fi
    done
  done
fi

if [[ $CHECK_ONLY -eq 0 ]] && [[ $REFS_SYNCED -gt 0 ]]; then
  echo "  Copied $REFS_SYNCED shared reference(s) into skills"
fi

# ── Sync skills into plugins ─────────────────────────────────────────────────
# Helper: read the `plugin:` key from a SKILL.md frontmatter block.
# Returns the value or empty string if not found. The value is normalized the
# way YAML reads a plain scalar, so `plugin: "cirra-ai-sf"`, `plugin: 'cirra-ai-sf'`,
# a trailing `# comment` and CRLF line endings all yield `cirra-ai-sf`.
read_plugin_key() {
  local skill_md="$1" value
  [[ -f "$skill_md" ]] || return
  # Only look within the YAML frontmatter (between --- delimiters)
  value="$(awk '/^---[[:space:]]*$/{n++; next} n==1 && /^plugin:/{sub(/^plugin:/, ""); print; exit}' "$skill_md")"
  value="${value//$'\r'/}"
  value="${value%%[[:space:]]#*}"
  value="${value#"${value%%[![:space:]]*}"}"
  value="${value%"${value##*[![:space:]]}"}"
  if [[ "$value" =~ ^\"(.*)\"$ ]] || [[ "$value" =~ ^\'(.*)\'$ ]]; then
    value="${BASH_REMATCH[1]}"
  fi
  printf '%s\n' "$value"
}

SYNCED=0
REMOVED=0
STALE=0

# Plugin copies are Claude-only: exclude Codex/OpenAI UI metadata and shared
# icons used by the OpenAI/ChatGPT distro (PNG + SVG).
PLUGIN_EXCLUDES=(--exclude='.DS_Store' --exclude='icon-large.png' --exclude='icon-small.png' --exclude='icon.svg' --exclude='agents' --exclude='tests')

for plugin_json in "$REPO_ROOT"/plugins/*/.claude-plugin/plugin.json; do
  [[ -f "$plugin_json" ]] || continue

  plugin_dir="$(dirname "$(dirname "$plugin_json")")"
  plugin_name="$(basename "$plugin_dir")"
  skills_dest="$plugin_dir/skills"

  # Collect skills belonging to this plugin from two sources:
  # 1. Skills with a `plugin:` frontmatter key matching this plugin name
  # 2. Skills whose directory name starts with the plugin name (legacy convention)
  skill_dirs=()
  for candidate in "$REPO_ROOT"/skills/*/; do
    [[ -d "$candidate" ]] || continue
    candidate_name="$(basename "$candidate")"

    # Check frontmatter `plugin:` key first
    fm_plugin="$(read_plugin_key "$candidate/SKILL.md")"
    if [[ "$fm_plugin" == "$plugin_name" ]]; then
      skill_dirs+=("$candidate")
      continue
    fi

    # Fall back to prefix convention
    if [[ "$candidate_name" == "${plugin_name}"-* ]]; then
      skill_dirs+=("$candidate")
    fi
  done

  for skill_dir in "${skill_dirs[@]}"; do
    skill_name="$(basename "$skill_dir")"
    dest="$skills_dest/$skill_name"

    # Compare via rsync --dry-run rather than diff -rq, because rsync handles
    # the exclude list identically to the actual sync below. Use --checksum
    # (`-c`) so files are compared by content, not mtime+size — fresh git
    # checkouts give files arbitrary mtimes, and a same-size content edit
    # would otherwise slip past the quick-check. Filter the itemize output
    # so we only flag real content-or-existence differences: new/transferred
    # files (`+`), checksum-detected content changes (`c`), softlink target
    # changes (`s`), and deletions (`*`). This avoids false positives from
    # metadata-only diffs (timestamps, perms) and from skills whose only
    # assets/ contents are excluded shared icons (which `-m` prunes from
    # the plugin copy).
    if [[ -d "$dest" ]]; then
      # Run rsync separately (not inside a pipeline) so set -e/pipefail trip
      # on a real rsync failure (missing binary, perms) instead of silently
      # producing an empty diff and treating the skill as in-sync.
      rsync_out="$(rsync -anim --checksum --delete -m "${PLUGIN_EXCLUDES[@]}" "$skill_dir/" "$dest/")"
      diff_lines="$(printf '%s\n' "$rsync_out" | awk 'NF > 0 { if (substr($1,1,1) == "*") { print; next } if (substr($1,3) ~ /[+cs]/) print }')"
      if [[ -z "$diff_lines" ]]; then
        continue
      fi
    fi

    if [[ $CHECK_ONLY -eq 1 ]]; then
      if [[ -d "$dest" ]]; then
        echo "  STALE: $plugin_name/skills/$skill_name (differs from skills/$skill_name)"
      else
        echo "  MISSING: $plugin_name/skills/$skill_name"
      fi
      STALE=$((STALE + 1))
    else
      rm -rf "$dest"
      rsync -am "${PLUGIN_EXCLUDES[@]}" "$skill_dir/" "$dest/"
      echo "  Synced: $plugin_name/skills/$skill_name"
      SYNCED=$((SYNCED + 1))
    fi
  done

  # Remove plugin copies whose source skill is gone. Without this, a skill
  # deleted from skills/ keeps shipping in the plugin. Only a copy whose
  # skills/<name> directory no longer exists is removed: a source that exists
  # but did not match this plugin may be a frontmatter problem rather than an
  # intentional move, so it is reported and left for a person. If no source
  # skill matched this plugin at all, the matching itself is broken, so leave
  # the mirror alone rather than empty it.
  if [[ ${#skill_dirs[@]} -eq 0 ]]; then
    echo "  WARNING: no skills matched plugin $plugin_name; not checking it for orphans" >&2
    continue
  fi
  for mirrored in "$skills_dest"/*/; do
    [[ -d "$mirrored" ]] || continue
    mirrored_name="$(basename "$mirrored")"
    keep=0
    for skill_dir in "${skill_dirs[@]}"; do
      if [[ "$(basename "$skill_dir")" == "$mirrored_name" ]]; then
        keep=1
        break
      fi
    done
    [[ $keep -eq 1 ]] && continue

    if [[ -d "$REPO_ROOT/skills/$mirrored_name" ]]; then
      echo "  MISMATCH: $plugin_name/skills/$mirrored_name (skills/$mirrored_name exists but its plugin: key does not select $plugin_name; fix the key or remove the copy by hand)"
      STALE=$((STALE + 1))
      continue
    fi

    if [[ $CHECK_ONLY -eq 1 ]]; then
      echo "  ORPHAN: $plugin_name/skills/$mirrored_name (no skills/$mirrored_name)"
      STALE=$((STALE + 1))
    else
      rm -rf "$mirrored"
      echo "  Removed: $plugin_name/skills/$mirrored_name (no skills/$mirrored_name)"
      REMOVED=$((REMOVED + 1))
    fi
  done
done

if [[ $CHECK_ONLY -eq 1 ]]; then
  total_stale=$((ASSETS_STALE + REFS_STALE + STALE))
  if [[ $total_stale -gt 0 ]]; then
    echo ""
    echo "$total_stale item(s) out of sync. Run 'scripts/sync-plugin-skills.sh' to fix."
    exit 1
  else
    echo "All plugin skills, shared assets, and shared references are in sync."
  fi
else
  if [[ $REMOVED -gt 0 ]]; then
    echo "  Removed $REMOVED orphaned skill(s) from plugin(s)."
  fi
  if [[ $SYNCED -gt 0 ]]; then
    echo "  Synced $SYNCED skill(s) into plugin(s)."
  fi
  if [[ $STALE -gt 0 ]]; then
    echo "$STALE plugin copy mismatch(es) left in place. Fix the plugin: key or remove the copy by hand."
    exit 1
  fi
  if [[ $SYNCED -eq 0 && $REMOVED -eq 0 ]]; then
    echo "All plugin skills already in sync."
  fi
fi
