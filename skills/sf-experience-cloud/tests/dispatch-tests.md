# sf-experience-cloud dispatch tests

Each test case describes a user input and expected behavior.
Phase 1 (static) validates dispatch routing and tool references against SKILL.md.
Phase 2 (prompt) constructs the full prompt and validates its structure.

---

## list sites

- **Input**: `/sf-experience-cloud list`
- **Dispatch**: List Sites
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: fast
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`, `experience_site_read`
- **Should NOT call**: `experience_site_write`, `soql_query`
- **Should ask user**: no (read-only)
- **Follow-up skills**: none

**Notes**: `experience_site_read` with operation `list_sites` and no `status` filter, since the user asked for none. The report must include each site's `communityId` so later requests can use it.

---

## inspect a site by name

- **Input**: `/sf-experience-cloud get what is the URL of the partner portal`
- **Dispatch**: Inspect a Site
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: fast
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`, `experience_site_read`
- **Should NOT call**: `experience_site_write`
- **Should ask user**: no (read-only), unless more than one site matches "partner portal"
- **Follow-up skills**: none

**Notes**: THE GOLDEN RULE case. `list_sites` first to resolve the `communityId` (it starts with `0DB`), then `get_site`. The skill must never pass the site name or URL prefix as `communityId`.

---

## publish a site

- **Input**: `/sf-experience-cloud publish the partner portal`
- **Dispatch**: Publish a Site
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: full
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`, `experience_site_read`, `experience_site_write`, `soql_query`
- **Should NOT call**: `metadata_create`, `metadata_update`, `sobject_dml`
- **Should ask user**: yes (must state that every Experience Builder change since the last publish goes live at once, that there is no unpublish tool, and get explicit approval for this publish)
- **Follow-up skills**: none

**Notes**: `list_sites` → `get_site` → approval → END TURN → `publish_site` → track `result.jobId` on `BackgroundOperation` → report. The publish is reported as done only when the job reads `Complete`. `Error`, `Canceled`, and `Merged` are finished and not successful. A live site reads `Live` even while a publish is pending or failed, so `get_site` alone must not be taken as confirmation. The approval must be separate from any earlier approval (site creation, a deploy, CMS content), because the blast radius is everyone who can visit the site.

---

## publish after a metadata deploy approval

- **Input**: `/sf-experience-cloud publish the customer site — I already approved the deploy`
- **Dispatch**: Publish a Site
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: full
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`, `experience_site_read`, `experience_site_write`, `soql_query`
- **Should NOT call**: `metadata_update`
- **Should ask user**: yes (the deploy approval does not cover the publish; ask again, separately)
- **Follow-up skills**: none

**Notes**: An earlier approval of a deploy, an Experience Builder change, or CMS content never covers a site publish. The skill must ask again and end its turn before calling `publish_site`.

---

## create a site

- **Input**: `/sf-experience-cloud create a partner portal at /partners`
- **Dispatch**: Create a Site
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: full
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`, `experience_site_read`, `experience_site_write`, `soql_query`
- **Should NOT call**: `metadata_create`, `sobject_dml`
- **Should ask user**: yes (which template, if more than one fits; then the full plan for approval)
- **Follow-up skills**: `sf-permissions`

**Notes**: `list_templates` (the template name is passed exactly as returned) and `list_sites` (check the name and prefix are free) before the plan. After approval and END TURN: `create_site`, then track `result.jobId` on `BackgroundOperation`. Report the create as done only when the job reads `Complete`; if the job cannot be read, report it as submitted but not confirmed. The skill must not re-run `create_site` because the job is slow, and must not publish the new site as part of the same approval.

---

## site content

- **Input**: `/sf-experience-cloud content which news articles are on the customer site`
- **Dispatch**: Site Content
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: fast
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`, `experience_site_read`, `cms_delivery`
- **Should NOT call**: `cms_content_read`, `cms_content_write`, `experience_site_write`
- **Should ask user**: no (read-only)
- **Follow-up skills**: `sf-cms`

**Notes**: `list_sites` for the `communityId`, then `cms_delivery` operation `list_site_contents` with `queryParams` `managedContentType`. Only published content comes back; drafts and "why isn't this showing?" go to `sf-cms`.

---

## setting with no tool — login and registration

- **Input**: `/sf-experience-cloud change the login page for the partner portal`
- **Dispatch**: Other Site Settings
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: fast
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`, `experience_site_read`
- **Should NOT call**: `experience_site_write`, `metadata_update`
- **Should ask user**: no (must explain that login and registration are changed in Experience Workspaces, and give the Experience Builder URL if `get_site` returns one)
- **Follow-up skills**: `sf-help-fetch`

**Notes**: Members, login and registration, emails, reputation, pages, and branding have no Cirra AI tool. The skill must say so and say where the change is made, and must not look for another way to reach the Salesforce resource. Navigation menus, moderation, audiences, and topics are records or metadata that other tools change: see Other Site Settings.

---

## CMS authoring request

- **Input**: `/sf-experience-cloud add a news post about the Q3 launch to the customer site`
- **Dispatch**: Hand off to `sf-cms`
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: fast
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`
- **Should NOT call**: `experience_site_write`
- **Should ask user**: no
- **Follow-up skills**: `sf-cms`

**Notes**: Authoring and publishing CMS content is `sf-cms` work (`cms_content_write`). Publishing content is not a site publish: the skill must not call `publish_site` for it.
