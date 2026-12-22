# AGENTS.md

Guidance for AI coding agents (Claude Code, Codex, and others) working in this repo. Claude
Code also reads [CLAUDE.md](CLAUDE.md), which contains the full policy; keep the two in sync.

## Skill authoring — avoid these shipped-broken mistakes

These have broken published skills. Verify every one before pushing a skill change:

1. **`SKILL.md` `description` must be plain text — NO XML/HTML tags or angle brackets `<…>`.**
   The skill loader rejects a description containing `<…>` with the error "SKILL.md description
   cannot contain XML tags", and the downloads page then renders a blank description. Use `[…]`
   or `{…}` for placeholders in both `description` and `argument-hint` (e.g.
   `[article-url|topic-id]`), never `<…>`. Note: `scripts/validate-skills.sh` does NOT catch
   this today — check it by eye.
2. **Every new skill must be added to the top-level [`README.md`](README.md) skills table**
   (with a link to the skill's own `README.md`), and must ship a `skills/<skill-name>/README.md`.
   A skill missing from the README is effectively invisible to users.
3. **Bump `metadata.version`** in `skills/<skill-name>/SKILL.md` on any change to that skill.
4. **Do not edit `plugins/`** — it is generated from `skills/` by `sync-plugins.yml` after merge. The plugin's hand-written `claude plugin eval` cases live outside it, in `evals/cirra-ai-sf/` (see its `README.md`), so they don't ship with the plugin.
5. **Never write a bare `Object__c` / `Field__c` / `__r` / `__mdt` in Markdown prose or tables.**
   A pair of `__` is Markdown strong-emphasis, so `prettier --write` (which every push runs)
   rewrites `Amount__c to Invoice__c` into `Amount**c to Invoice**c` — the API name is now
   wrong and renders as bold. This is silent: prettier reports the file as merely reformatted,
   and it has already shipped broken API names in published docs more than once. Write API
   names one of two ways:
   - **Preferred: wrap in backticks** — `` `Invoice__c` ``. Emphasis does not apply inside a
     code span, so prettier leaves it alone and it renders as code, which is what an API name
     should look like anyway.
   - **Plain text: escape both pairs** — `Invoice\_\_c`, matching the existing tables.

   After editing, re-run `npx prettier --write <files>` and confirm nothing turned into `**`.

   **This one is enforced.** `scripts/validate-skills.sh` fails on a corrupted name anywhere
   under `skills/`, so CI catches it — you do not have to spot it by eye. To check a tree
   yourself:

   ```sh
   python3 scripts/check_md_api_names.py            # skills/ (what CI enforces)
   python3 scripts/check_md_api_names.py .          # whole repo
   ```

   The checker only reads prose: matches inside code spans and fenced blocks are ignored,
   because emphasis does not apply there — which is also why backticks are the better fix.
   For a deliberate case it misreads, put `md-api-names: allow` in an HTML comment on the
   offending line or the line above.

6. **Every MCP tool call in a skill must match the Cirra AI MCP Server schema.** `soql_query`
   and `tooling_api_query` take `sObject`, `fields` and `whereClause` (all required;
   `orderBy`/`limit`/`groupBy` are separate parameters and there is no `query=` string);
   `sobject_dml` delete takes `recordIds`, not `records`; `tooling_api_dml` takes one `record`
   (or `recordId` for delete), never `records`/`recordIds`; a `bulk_dml` update by filter takes
   `whereClause` and `set` together (plus `expectedCount` to run it) and only for `update`;
   there is no `orgAlias` parameter. The
   canonical signatures live in
   [`shared/references/cirra-mcp-tools.md`](shared/references/cirra-mcp-tools.md) — link it from
   the skill rather than re-describing tools. The same rules apply to the integration test plans
   under `tests/integration/`.

   **This one is enforced.** `scripts/validate-skills.sh` runs `scripts/check_mcp_signatures.py`
   on every skill, on `tests/integration/` and on `shared/references/` (Markdown fenced blocks
   and inline code spans, plus whole `.apex`/`.soql` templates; skill copies of
   `shared/references/` are skipped). It also checks every call against the server's live,
   public tool catalog (`GET /v1/mcp/tools`): unknown tools and parameters, missing required
   parameters, values outside an enum. Operations named in prose are checked too: an operation
   in inline code right after its tool (`cms_content_read` `get_space_channels`,
   `cms_content_read` with operation `list_spaces`, `cms_content_write` (`update_space`,
   `set_space_channels`)) must be
   one of that tool's operations on the server, and an operation name in inline code anywhere
   else must be an operation of some tool there. Build for the **develop** server: CI checks
   pull requests against develop; the `Publish Skill` / `Publish All` workflows check against
   prod and refuse to publish a call or an operation prod does not support yet. To check a tree
   yourself:

   ```sh
   python3 scripts/check_mcp_signatures.py --server develop                     # skills/
   python3 scripts/check_mcp_signatures.py --server develop tests/integration   # integration test plans
   python3 scripts/check_mcp_signatures.py --server prod skills shared/references   # the publish gate
   python3 scripts/check_mcp_signatures.py skills/sf-data                       # static checks only, offline
   ```

   Offline, `bash scripts/validate-skills.sh --offline-ok` warns and runs the static checks
   only; the pre-commit hook does this.

   For an example that shows a wrong call on purpose, put `mcp-signatures: allow` in an HTML
   comment on the line above it.

7. **Ask the user in the conversation; never name a Claude-only tool such as `AskUserQuestion`.**
   The skills also ship to ChatGPT and Codex, which have no such tool. Write "ask the user in
   the conversation" and put the question in a `text` block. **Enforced** for the OpenAI package:
   `scripts/validate_openai_dist.py` (run by `scripts/package-openai.sh`) fails on a packaged
   skill that names one.

## Client distributions

- `plugins/cirra-ai-sf/` — Claude Code / Cowork plugin (committed mirror; do not hand-edit). Its eval cases are in `evals/cirra-ai-sf/`.
- `dist/openai/` — generated ChatGPT Work / Codex plugin (`.codex-plugin`, slim skills). Build with `bash scripts/package-openai.sh`.
- `dist/agent-plugins/` — generated Agent Plugins 1.0 portable package (**Beta** for non-OpenAI clients). Build with `bash scripts/package-agent-plugins.sh`. Reserved Cirra extension namespace: `ai.cirra`.

**Separate artifacts (AGENT-3):** We publish distinct Claude, OpenAI/ChatGPT, and Agent Plugins zips from the same `skills/` source rather than one dual-format zip. ChatGPT and Codex users install the published Cirra AI plugin from the plugin directory (https://chatgpt.com/plugins/cirra-ai), which is built from the OpenAI package; the OpenAI zip is for a personal install (**Plugins** > **Add ZIP file** in ChatGPT on the web) and for workspace admins who upload plugins in the Admin console. The Agent Plugins zip is Beta for other Agent Plugins clients. Validate with `scripts/validate_openai_dist.py` and `scripts/validate_agent_plugins.py` (schemas vendored under `scripts/schemas/agent-plugins/1.0.0/`).

Do not install the raw `skills/` tree into ChatGPT/Codex. Install the Cirra AI plugin from the plugin directory (https://chatgpt.com/plugins/cirra-ai).

### OpenAI plugin directory listing

The public **Cirra AI** listing in the OpenAI plugin directory (the [plugin submission portal](https://platform.openai.com/plugins)) is updated by uploading `install/openai-directory/cirra-ai-sf-openai-directory.zip`, which `scripts/package-openai.sh` builds next to the public zip. It is the same tree as `cirra-ai-sf-openai.zip` under the published plugin's package name (`directoryPackageName` in `scripts/openai-listing.json`), because the portal refuses an update whose name differs from the existing plugin (`plugin_name_mismatch` in [Plugin submission errors](https://developers.openai.com/plugins/deploy/submission-errors)). The public zip keeps `cirra-ai-sf`; the directory zip is not published on the downloads site. The upload sets the listing text, links, logo and bundled skills, so they are defined here:

- `scripts/openai-listing.json` — listing text and links (`interface`) and the MCP server's URL and OAuth settings. The server entry needs `extensions["com.openai"].auth` ([Configure authentication for submission](https://developers.openai.com/plugins/deploy/submission#configure-authentication-for-submission)). It uses `client.mode: "cimd"` because ChatGPT identifies itself to `mcp.cirra.ai` with a Client ID Metadata Document.
- The logo is `shared/assets/icon-large.png`; the composer icon and every skill's icon are `shared/assets/icon-small.png`. `shared/assets/icon.svg` is a placeholder and does not ship.
- Review test cases, release notes and country targeting are not in the package. An upload that omits them keeps the values saved in the portal ([field reference](https://developers.openai.com/plugins/deploy/submission#automatically-provide-submission-and-review-information)); release notes are entered there for each version.
- `scripts/validate_openai_dist.py` enforces the directory's final-submission limits ([Plugin submission errors](https://developers.openai.com/plugins/deploy/submission-errors)), such as 30 characters for the display name and subtitle and 1,024 for a skill description, so CI fails before the portal does.

MCP tool changes do not need a new package: OpenAI rescans the live server and updates tool definitions on its own. A new package version is needed only for listing or skill changes ([How published MCP metadata versions work](https://developers.openai.com/plugins/deploy/app-review#how-published-mcp-metadata-versions-work)).

## Before every push

Run the gates and fix any issues:

- `npm run lint` (prettier `--check` + `ruff check`)
- `pytest tests/ skills/*/tests/`
- `bash scripts/validate-skills.sh`
- `bash scripts/package-openai.sh && bash scripts/package-agent-plugins.sh` (when touching packaging, manifests, or install paths)
