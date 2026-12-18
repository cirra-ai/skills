#!/usr/bin/env bash
# Validate agent skill directories using skills-ref, and check the MCP tool
# calls in non-skill docs that an agent runs against the server (MCP_DOC_DIRS).
#
# Usage:
#   scripts/validate-skills.sh                    # validate all skills
#   scripts/validate-skills.sh --staged           # validate only skills with staged changes (pre-commit)
#   scripts/validate-skills.sh --strict           # treat warnings as errors
#   scripts/validate-skills.sh --mcp-server prod  # check MCP calls against prod (default: develop)
#   scripts/validate-skills.sh --mcp-server none  # static MCP checks only, no network
#   scripts/validate-skills.sh --offline-ok       # if the tool catalog can't be fetched, warn and
#                                                 # run the static MCP checks only (pre-commit)
#
# The MCP check fetches the server's public tool catalog (GET /v1/mcp/tools) once
# per run. CI checks pull requests against develop; the publish workflows check
# against prod; the other server's catalog is loaded as well, to recognize the
# tools only it has. Without --offline-ok, an unreachable catalog fails the run.

set -uo pipefail

REPO_ROOT="$(git rev-parse --show-toplevel)"
SKILLS_REF_PKG="git+https://github.com/agentskills/agentskills.git#subdirectory=skills-ref"
MIN_PYTHON_MINOR=11  # skills-ref requires Python >= 3.11
STAGED_ONLY=0
STRICT=0
MCP_SERVER="develop"
OFFLINE_OK=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --staged) STAGED_ONLY=1 ;;
    --strict) STRICT=1 ;;
    --offline-ok) OFFLINE_OK=1 ;;
    --mcp-server)
      if [[ $# -lt 2 ]]; then echo "--mcp-server needs a value: develop, prod or none" >&2; exit 1; fi
      MCP_SERVER="$2"; shift ;;
    --mcp-server=*) MCP_SERVER="${1#--mcp-server=}" ;;
    *) echo "unknown argument: $1" >&2; exit 1 ;;
  esac
  shift
done

case "$MCP_SERVER" in
  develop|prod|none) ;;
  *) echo "--mcp-server must be develop, prod or none, not '$MCP_SERVER'" >&2; exit 1 ;;
esac

# ── Check Python version ─────────────────────────────────────────────────────

if ! command -v python3 &>/dev/null; then
  echo "error: python3 is required (>= 3.${MIN_PYTHON_MINOR}) but not found" >&2
  echo "  Install from https://python.org or via your package manager" >&2
  exit 1
fi

python_minor=$(python3 -c 'import sys; print(sys.version_info.minor)')
python_major=$(python3 -c 'import sys; print(sys.version_info.major)')

if [[ $python_major -lt 3 || ($python_major -eq 3 && $python_minor -lt $MIN_PYTHON_MINOR) ]]; then
  python_version=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
  echo "error: python3 >= 3.${MIN_PYTHON_MINOR} required, found ${python_version}" >&2
  exit 1
fi

# ── Locate or install skills-ref ─────────────────────────────────────────────

find_skills_ref() {
  if command -v skills-ref &>/dev/null; then
    command -v skills-ref
    return 0
  fi
  if [[ -x "$REPO_ROOT/.venv/bin/skills-ref" ]]; then
    echo "$REPO_ROOT/.venv/bin/skills-ref"
    return 0
  fi
  return 1
}

install_skills_ref() {
  echo "skills-ref not found — installing into .venv ..."

  if command -v uv &>/dev/null; then
    if uv tool install "$SKILLS_REF_PKG" &>/dev/null; then
      if command -v skills-ref &>/dev/null; then
        command -v skills-ref; return 0
      fi
    fi
  fi

  [[ -x "$REPO_ROOT/.venv/bin/python" ]] || python3 -m venv "$REPO_ROOT/.venv"
  "$REPO_ROOT/.venv/bin/pip" install --quiet "$SKILLS_REF_PKG" || {
    echo "error: could not install skills-ref" >&2
    echo "  python3 -m venv .venv && .venv/bin/pip install '$SKILLS_REF_PKG'" >&2
    return 1
  }
  echo "$REPO_ROOT/.venv/bin/skills-ref"
}

SKILLS_REF="$(find_skills_ref || install_skills_ref)" || exit 1

# ── Find skill directories ────────────────────────────────────────────────────

# Skills now live under the top-level skills/ directory: skills/*/SKILL.md
all_skill_dirs=()
while IFS= read -r skill_md; do
  all_skill_dirs+=("$(dirname "$skill_md")")
done < <(find "$REPO_ROOT/skills" -maxdepth 2 -name "SKILL.md" -print 2>/dev/null | sort)

if [[ $STAGED_ONLY -eq 1 ]]; then
  # Only validate dirs that contain staged files
  skill_dirs=()
  while IFS= read -r staged_file; do
    staged_path="$REPO_ROOT/$staged_file"
    for dir in "${all_skill_dirs[@]}"; do
      if [[ "$staged_path" == "$dir"/* || "$staged_path" == "$dir" ]]; then
        skill_dirs+=("$dir")
        break
      fi
    done
  done < <(git diff --cached --name-only)
  # Deduplicate
  if [[ ${#skill_dirs[@]} -gt 0 ]]; then
    IFS=$'\n' read -r -d '' -a skill_dirs < <(printf '%s\n' "${skill_dirs[@]}" | sort -u && printf '\0') || true
  fi
else
  skill_dirs=("${all_skill_dirs[@]}")
fi

# ── Find non-skill docs with MCP tool calls ──────────────────────────────────

# The integration test plans are run by an agent against a live org, so their
# tool calls must match the Cirra AI MCP Server schema just like a skill's. The
# shared references are copied into every skill by sync-plugin-skills.sh; the
# checker skips those copies and checks the originals here. Neither is a skill,
# so only scripts/check_mcp_signatures.py runs on them.
MCP_DOC_DIRS=("tests/integration" "shared/references")

mcp_doc_dirs=()
for rel in "${MCP_DOC_DIRS[@]}"; do
  [[ -d "$REPO_ROOT/$rel" ]] || continue
  if [[ $STAGED_ONLY -eq 1 && -z "$(git -C "$REPO_ROOT" diff --cached --name-only -- "$rel")" ]]; then
    continue
  fi
  mcp_doc_dirs+=("$rel")
done

# In --staged mode, zero matching dirs is fine (nothing to check was staged).
# In full-validation mode, zero skills means something is misconfigured.
if [[ ${#skill_dirs[@]} -eq 0 ]]; then
  if [[ $STAGED_ONLY -eq 0 ]]; then
    echo "error: no skills found under $REPO_ROOT/skills — expected at least one SKILL.md" >&2
    exit 1
  fi
  if [[ ${#mcp_doc_dirs[@]} -eq 0 ]]; then
    exit 0
  fi
fi

# ── MCP tool catalog ─────────────────────────────────────────────────────────

# Fetch the catalog once into a temp dir; every checker run below reads it from there.
MCP_ARGS=()
if [[ "$MCP_SERVER" != "none" ]]; then
  MCP_CATALOG_DIR="$(mktemp -d)"
  trap 'rm -rf "$MCP_CATALOG_DIR"' EXIT
  # --offline-ok lets a run go on without the other server's catalog (a warning); the
  # checker runs below need it too, or they would refuse the same missing catalog.
  OFFLINE_ARGS=()
  if [[ $OFFLINE_OK -eq 1 ]]; then OFFLINE_ARGS=(--offline-ok); fi
  if fetch_output=$(python3 "$REPO_ROOT/scripts/check_mcp_signatures.py" --server "$MCP_SERVER" \
      --catalog-dir "$MCP_CATALOG_DIR" ${OFFLINE_ARGS[@]+"${OFFLINE_ARGS[@]}"} --fetch-only 2>&1); then
    printf '%s\n' "$fetch_output"
    MCP_ARGS=(--server "$MCP_SERVER" --catalog-dir "$MCP_CATALOG_DIR" ${OFFLINE_ARGS[@]+"${OFFLINE_ARGS[@]}"})
  elif [[ $OFFLINE_OK -eq 1 ]]; then
    printf '%s\n' "$fetch_output" >&2
    echo "warning: checking MCP calls without the $MCP_SERVER tool catalog (static checks only)" >&2
  else
    printf '%s\n' "$fetch_output" >&2
    echo "error: the $MCP_SERVER tool catalog is needed to check MCP calls." >&2
    echo "  Offline? Re-run with --offline-ok (static checks only) or --mcp-server none." >&2
    exit 1
  fi
fi

# ── Custom checks ─────────────────────────────────────────────────────────────

# Returns errors for a skill dir (one per line, no trailing newline).
#
# API names corrupted by Markdown strong-emphasis: a `__` pair is emphasis, so
# `prettier --write` rewrites `Amount__c` into `Amount**c` in prose and tables.
# This is an error rather than a warning because it silently ships a wrong API
# name to users, and CI runs this script without --strict (warnings do not fail).
# The checker only looks at prose — never inside code spans or fenced blocks —
# and honors an inline `md-api-names: allow` waiver. See scripts/check_md_api_names.py.
# MCP tool calls in skill Markdown must match the Cirra AI MCP Server schemas
# (soql_query/tooling_api_query take sObject/fields/whereClause, delete uses
# recordIds, ...) and, with a catalog, the live server's tools and parameters.
# Honors an inline `mcp-signatures: allow` waiver. See
# scripts/check_mcp_signatures.py and shared/references/cirra-mcp-tools.md.
custom_errors() {
  local dir="$1" mcp_output mcp_rc
  python3 "$REPO_ROOT/scripts/check_md_api_names.py" "$dir" 2>/dev/null
  # The Claude plugin directory asks to "Keep every file that isn't an image or
  # font under 256 KiB" (https://claude.com/docs/plugins/pre-submission-checklist.md);
  # a bigger file failed the directory's policy review. tests/ doesn't ship.
  find "$dir" -path "$dir/tests" -prune -o -type f -size +262143c \
    ! -iname '*.png' ! -iname '*.jpg' ! -iname '*.jpeg' ! -iname '*.gif' \
    ! -iname '*.webp' ! -iname '*.svg' ! -iname '*.woff' ! -iname '*.woff2' \
    ! -iname '*.ttf' ! -iname '*.otf' -print | while IFS= read -r big; do
    echo "${big#"$dir"/} is 256 KiB or larger; the plugin directory needs every file that isn't an image or font under 256 KiB (split it, as scripts/pull_schema.py does)"
  done
  # Judge the MCP checker by exit status: 1 means findings (printed on stdout);
  # anything else is a crash or a missing catalog, which must not pass silently.
  mcp_output=$(python3 "$REPO_ROOT/scripts/check_mcp_signatures.py" ${MCP_ARGS[@]+"${MCP_ARGS[@]}"} "$dir" 2>&1)
  mcp_rc=$?
  if [[ $mcp_rc -eq 1 ]]; then
    printf '%s\n' "$mcp_output" | grep -v -e '^$' -e 'MCP signature problem(s) found$' -e '^warning: ' || true
  elif [[ $mcp_rc -ne 0 ]]; then
    echo "scripts/check_mcp_signatures.py exited with status $mcp_rc: $mcp_output"
  fi
}

# Returns warnings for a skill dir (one per line, no trailing newline).
custom_checks() {
  local dir="$1"
  local skill_md="$dir/SKILL.md"

  # Missing LICENSE
  if [[ ! -f "$dir/LICENSE" ]]; then
    echo "missing LICENSE file"
  fi

  # Hooks in SKILL.md frontmatter — hooks belong in the plugin's hooks/hooks.json,
  # not in individual skill files, so they work correctly when installed standalone.
  if python3 - "$skill_md" <<'PYEOF' 2>/dev/null; then
import sys
content = open(sys.argv[1]).read()
if content.startswith('---\n'):
    end = content.index('\n---\n', 4)
    keys = [l.split(':')[0].strip() for l in content[4:end].split('\n')
            if l and not l[0].isspace()]
    sys.exit(0 if 'hooks' not in keys else 1)
PYEOF
    :
  else
    echo "hooks key in SKILL.md frontmatter (move to plugin hooks/hooks.json)"
  fi
}

# ── Validate ─────────────────────────────────────────────────────────────────

errors=0
warnings=0
doc_errors=0

# skill_dirs can be empty in --staged mode when only MCP doc dirs were staged.
# The ${a[@]+"${a[@]}"} form keeps `set -u` happy on bash 3.2 (macOS).
for dir in ${skill_dirs[@]+"${skill_dirs[@]}"}; do
  rel="${dir#"$REPO_ROOT"/}"

  # Run skills-ref validator
  ref_output=$("$SKILLS_REF" validate "$dir" 2>&1)
  ref_rc=$?

  ref_errors=""
  if [[ $ref_rc -ne 0 ]]; then
    # Filter known false positives: 'hooks' and 'plugin' are Claude Code
    # frontmatter extensions; 'argument-hint' is a repo-internal field used
    # by dispatch tests. None are in the agentskills spec. The packaging
    # step strips non-standard keys from standalone skill zips.
    # Only suppress "Unexpected fields" lines when ALL reported fields are in
    # the allowlist; otherwise keep the line so real errors aren't hidden.
    while IFS= read -r line; do
      [[ "$line" == "  - "* ]] || continue
      if [[ "$line" == *"Unexpected fields in frontmatter:"* ]]; then
        unexpected="${line#*Unexpected fields in frontmatter:}"
        unexpected="${unexpected%%.*}"  # strip ". Only [...]" suffix
        skip=1
        IFS=',' read -ra fields <<< "$unexpected"
        for f in "${fields[@]}"; do
          f="${f#"${f%%[![:space:]]*}"}"  # trim leading
          f="${f%"${f##*[![:space:]]}"}"  # trim trailing
          if [[ "$f" != "hooks" && "$f" != "plugin" && "$f" != "argument-hint" ]]; then
            skip=0
            break
          fi
        done
        [[ $skip -eq 1 ]] && continue
      fi
      if [[ -z "$ref_errors" ]]; then
        ref_errors="$line"
      else
        ref_errors+=$'\n'"$line"
      fi
    done <<< "$(printf '%s\n' "$ref_output" | grep "^  - ")"
  fi

  # Run custom checks
  skill_errors=$(custom_errors "$dir")
  skill_warnings=$(custom_checks "$dir")

  if [[ -z "$ref_errors" && -z "$skill_errors" && -z "$skill_warnings" ]]; then
    echo "✓  $rel"
    continue
  fi

  echo "✗  $rel"

  if [[ -n "$ref_errors" ]]; then
    printf '%s\n' "$ref_errors" | sed 's/^  - /   error: /'
    errors=$((errors + 1))
  fi

  if [[ -n "$skill_errors" ]]; then
    printf '%s\n' "$skill_errors" | sed 's/^/   error: /'
    errors=$((errors + 1))
  fi

  if [[ -n "$skill_warnings" ]]; then
    printf '%s\n' "$skill_warnings" | sed 's/^/   warn:  /'
    warnings=$((warnings + 1))
  fi
done

# Non-skill docs: MCP signatures only. Judge by exit status so a checker crash
# (which prints nothing on stdout) fails the run instead of passing silently.
for rel in ${mcp_doc_dirs[@]+"${mcp_doc_dirs[@]}"}; do
  doc_output=$(cd "$REPO_ROOT" && python3 scripts/check_mcp_signatures.py ${MCP_ARGS[@]+"${MCP_ARGS[@]}"} "$rel" 2>/dev/null)
  doc_rc=$?
  if [[ $doc_rc -eq 0 ]]; then
    echo "✓  $rel (MCP signatures)"
    continue
  fi
  echo "✗  $rel (MCP signatures)"
  if [[ -n "$doc_output" ]]; then
    printf '%s\n' "$doc_output" | sed 's/^/   error: /'
  else
    echo "   error: scripts/check_mcp_signatures.py exited with status $doc_rc"
  fi
  doc_errors=$((doc_errors + 1))
done

if [[ $warnings -gt 0 ]]; then
  echo ""
  echo "  $warnings skill(s) with warnings"
fi

if [[ $errors -gt 0 ]]; then
  echo ""
  echo "  $errors skill(s) with errors"
fi

if [[ $doc_errors -gt 0 ]]; then
  echo ""
  echo "  $doc_errors doc folder(s) with MCP signature errors"
fi

if [[ $errors -gt 0 || $doc_errors -gt 0 ]]; then
  exit 1
fi

if [[ $STRICT -eq 1 && $warnings -gt 0 ]]; then
  exit 1
fi

exit 0
