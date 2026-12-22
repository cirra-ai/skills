# CLAUDE.md

## General principles

- **Always fix pre-existing errors.** If you encounter failing tests, lint errors, or broken imports that existed before your change, fix them as part of your work. Do not dismiss them as "pre-existing" or "not related to my change."
- **Always reply to every PR review comment.** When addressing PR review feedback, you are NOT DONE until every single review comment has a reply on GitHub (via `add_reply_to_pull_request_comment`). Do not just fix the code — you must also post a reply to each comment explaining what you did or why no change is needed. Then resolve the threads if possible.
- **Always bump skill versions on any PR that modifies a skill.** Any PR that adds, removes, or changes files under `skills/<skill-name>/` MUST bump that skill's `metadata.version` in `skills/<skill-name>/SKILL.md` (patch bump by default; minor for new features; major for breaking changes). **Do not edit `plugins/cirra-ai-sf/skills/<skill-name>/SKILL.md` directly** — it is a generated mirror and `sync-plugins.yml` propagates the bump after merge. Do this on every skill the PR touches. The `publish-skill.yml` workflow is manual-only (`workflow_dispatch`) and does not run on PR merges, so it cannot be relied on to bump versions for routine PRs.

## Publishing (how a skill reaches the marketplace)

`skills/` is the source of truth; `plugins/cirra-ai-sf/skills/` is a generated mirror.
`scripts/sync-plugin-skills.sh` copies each skill (plus shared `assets/` and `references/`)
into both the mirror and the skill's own source dir. **Every workflow that commits after a
sync stages `plugins/` AND `skills/`** — staging only `skills/*/assets/` used to leave
`skills/*/references/` uncommitted, which kept the mirror perpetually "out of sync" and broke
`Publish All`.

Two manual `workflow_dispatch` publish paths, both of which run the sync, commit, and cut a
GitHub release `v<version>` (the release event triggers `package-plugins.yml` to build the
`.skill`/`.zip` artifacts and deploy the production downloads site):

- **Publish All** (`publish-all.yml`) — bumps the plugin/marketplace version and publishes the
  whole `cirra-ai-sf` plugin. It performs the sync itself, so it works even if the mirror
  drifted. Use this as the default "just publish everything" button.
- **Publish Skill** (`publish-skill.yml`) — bumps one skill + the plugin patch and publishes.
  The `skill` input is free text (any directory under `skills/`), validated by a step; there is
  no hardcoded dropdown to keep in sync.

After a PR merges, `sync-plugins.yml` also runs the sync on `main` and commits any mirror/asset/
reference updates automatically.

## Skill authoring — avoid these shipped-broken mistakes

These have broken published skills. Verify every one before pushing a skill change:

1. **`SKILL.md` `description` must be plain text — NO XML/HTML tags or angle brackets `<…>`.** The skill loader rejects a description containing `<…>` with the error "SKILL.md description cannot contain XML tags", and the downloads page then renders a blank description. Use `[…]` or `{…}` for placeholders in both `description` and `argument-hint` (e.g. `[article-url|topic-id]`), never `<…>`. Note: `scripts/validate-skills.sh` does NOT catch this today — check it by eye.
2. **Every new skill must be added to the top-level `README.md` skills table** (with a link to the skill's own `README.md`), and must ship a `skills/<skill-name>/README.md`. A skill missing from the README is effectively invisible to users.
3. **Never write a bare `Object__c` / `Field__c` / `__r` / `__mdt` in Markdown prose or tables.** A pair of `__` is Markdown strong-emphasis, so `prettier --write` (which every push runs) silently rewrites `Amount__c to Invoice__c` into `Amount**c to Invoice**c` — a wrong API name, rendered as bold. This has shipped broken API names in published docs more than once. Prefer backticks (`` `Invoice__c` `` — emphasis doesn't apply inside a code span, so prettier leaves it alone); in plain text, escape both pairs (`Invoice\_\_c`). Re-run `npx prettier --write` after editing and confirm nothing turned into `**`. **This one is enforced:** `scripts/validate-skills.sh` fails on a corrupted name anywhere under `skills/`, so CI catches it. Check a tree yourself with `python3 scripts/check_md_api_names.py` (defaults to `skills/`; pass `.` for the whole repo). The checker reads prose only — matches inside code spans and fenced blocks are ignored, since emphasis doesn't apply there — and honors an `md-api-names: allow` HTML comment on the offending line or the one above.
4. **Every MCP tool call in a skill must match the Cirra AI MCP Server schema.** `soql_query` and `tooling_api_query` take `sObject`, `fields` and `whereClause` (all required; `orderBy`/`limit`/`groupBy` are separate parameters and there is no `query=` string); `sobject_dml` delete takes `recordIds`, not `records`; `tooling_api_dml` takes one `record` (or `recordId` for delete), never `records`/`recordIds`; a `bulk_dml` update by filter takes `whereClause` and `set` together (plus `expectedCount` to run it) and only for `update`; there is no `orgAlias` parameter. The canonical signatures live in `shared/references/cirra-mcp-tools.md` — link it from the skill rather than re-describing tools. The same rules apply to the integration test plans under `tests/integration/`. **Enforced:** `scripts/validate-skills.sh` runs `scripts/check_mcp_signatures.py` on every skill, on `tests/integration/` and on `shared/references/` (Markdown fenced blocks and inline code, plus whole `.apex`/`.soql` templates; skill copies of `shared/references/` are skipped) and checks every call against the server's live, public tool catalog: unknown tools and parameters, missing required parameters, values outside an enum. Operations named in prose are checked too: an operation in inline code right after its tool (`cms_content_read` `get_space_channels`, `cms_content_read` with operation `list_spaces`, `cms_content_write` (`update_space`, `set_space_channels`)) must be one of that tool's operations on the server, and an operation name in inline code anywhere else must be an operation of some tool there. **Build for the develop server:** CI checks pull requests against develop (`--mcp-server develop`, the default); the `Publish Skill` / `Publish All` workflows check against prod (`--server prod`) and refuse to publish a call or an operation prod does not support yet. Offline, run `bash scripts/validate-skills.sh --offline-ok` (static checks only); the pre-commit hook does this. An example that shows a wrong call on purpose can carry an `mcp-signatures: allow` HTML comment on the line above.
5. **Ask the user in the conversation; never name a Claude-only tool such as `AskUserQuestion`.** The skills also ship to ChatGPT and Codex, which have no such tool. Write "ask the user in the conversation" and put the question in a `text` block. **Enforced** for the OpenAI package: `scripts/validate_openai_dist.py` (run by `scripts/package-openai.sh`) fails on a packaged skill that names one.

(`AGENTS.md` carries the same authoring checklist for non-Claude agents — keep the two in sync.)

## Version bumping for PRs that modify skills

When a PR modifies one or more skills under `skills/`, before pushing:

1. For each modified skill, edit `skills/<skill-name>/SKILL.md` and bump `metadata.version` in the YAML frontmatter:
   - **Patch** (`2.0.2` → `2.0.3`) — bug fixes, validator improvements, documentation, new tests.
   - **Minor** (`2.0.2` → `2.1.0`) — new functionality, new workflows, new reference docs.
   - **Major** (`2.0.2` → `3.0.0`) — breaking changes to the public skill contract (renamed commands, removed features, incompatible input formats).
2. **Do not edit the plugin mirror** at `plugins/cirra-ai-sf/skills/<skill-name>/SKILL.md`. That tree is generated — the `sync-plugins.yml` workflow runs after merge to `main`, executes `scripts/sync-plugin-skills.sh`, and propagates the version bump (and any other source changes) into `plugins/` automatically. Direct edits will be overwritten and add noise to PR diffs.
3. Do **not** bump the top-level plugin version in `plugins/cirra-ai-sf/.claude-plugin/plugin.json` from a routine PR — that's owned by the manual `publish-skill.yml` / `publish-all.yml` workflows.

## Always reply to PR review comments

When a reviewer (human or bot, including Copilot) leaves a review comment on a
PR, **always post a reply** explaining what was done — even when:

- the comment was addressed in a follow-up commit,
- the comment was rejected with reasoning,
- the comment is a non-actionable nit and just needs acknowledgement,
- I can't resolve the thread myself.

A code change alone is not a reply. Use
`mcp__github__add_reply_to_pull_request_comment` (with the original comment's
ID) for every thread, before considering the review handled. Batch replies for
the same review into a single tool-call message when possible.

If a comment doesn't need code changes, still reply briefly stating why (e.g.
"intentional — see X", "out of scope for this PR, tracked in #N").

## Setup

Before running tests, ensure Python dev dependencies from `requirements-dev.txt` are installed:

```sh
python3 -m pip install -r requirements-dev.txt
uv tool install pytest --with jsonschema   # alternative: adds pytest to PATH via uv
```

## Repository structure

- `skills/` — **Source of truth** for all skill code (scripts, assets, references, tests).
- `plugins/` — **Generated copies** of skills packaged for Claude. Do NOT edit files here directly; changes will be overwritten. Always edit in `skills/` and let the build step copy to `plugins/`.
- `evals/cirra-ai-sf/` — the plugin's `claude plugin eval` cases. Hand-written, not generated: edit them here. They live outside `plugins/` so they don't ship with the plugin; `scripts/run-plugin-evals.sh` runs them. See its `README.md`.
- `dist/openai/` — Generated ChatGPT Work / Codex plugin (`scripts/package-openai.sh`). Not committed; published as `cirra-ai-sf-openai.zip`. `dist/openai-directory/` is the same tree under the published OpenAI directory plugin's package name, zipped to `install/openai-directory/` for upload to the OpenAI plugin directory listing. Listing text, links, that package name and MCP OAuth settings live in `scripts/openai-listing.json`; see "OpenAI plugin directory listing" in `AGENTS.md`.
- `dist/agent-plugins/` — Generated Agent Plugins 1.0 package (`scripts/package-agent-plugins.sh`). **Beta** for non-OpenAI clients. Extension namespace `ai.cirra`. Validated against vendored schemas in `scripts/schemas/agent-plugins/1.0.0/`. Published separately from the Claude and OpenAI zips (AGENT-3).
- `tests/` — Repo-root test directory for cross-skill tests (conftest.py lives here).
- `skills/<skill-name>/tests/` — Skill-specific tests. These import `conftest.load_script()` from the repo root.

## Before every push

1. Run `npm run lint` and fix any issues (`npx prettier --write <files>` / `ruff check --fix .`)
2. Run `pytest tests/ -v` and `pytest skills/*/tests/ -v` and ensure all tests pass
