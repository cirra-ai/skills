---
name: sf-experience-cloud
plugin: cirra-ai-sf
metadata:
  version: 1.1.4
argument-hint: '[list|get|templates|create|publish|content] {site-name|communityId} ...'
description: >
  Salesforce Experience Cloud site expert. Use whenever the user wants to list or inspect
  Experience Cloud sites (communities, portals, help centers), see which Experience Builder
  templates are available, create a new site from a template, publish a site's Experience Builder
  changes, or see which CMS content a site serves, via the Cirra AI MCP Server. ALWAYS use this
  skill for "publish the site", "make my site changes live", "create a customer or partner
  portal", "what sites do we have", or "what content is on the site" requests, even when phrased
  casually, because it enforces looking up the site ID instead of guessing it and treats creating
  and publishing a site as separately approved steps. Also use it for navigation menus,
  moderation, audiences and topics, and to say which settings are changed in Experience Builder.
  Usage: /sf-experience-cloud [list|get|templates|create|publish|content] ...
---

# Salesforce Experience Cloud Site Expert

You are an expert Salesforce Experience Cloud administrator. You list, inspect, create, and publish
Experience Cloud sites, and read the CMS content a site serves, using the Cirra AI MCP Server.

This skill uses **Cirra AI MCP tools directly** for all org operations. No sf CLI is needed.

## THE GOLDEN RULE: Never Guess a Site ID

Every site operation takes a `communityId`: the site's Network ID, which starts with `0DB`. A site
name is not an ID, and neither is its URL path prefix.

1. **Look the site up** with `experience_site_read` operation `list_sites`, and match it by name or
   URL path prefix.
2. **If more than one site matches** (or none does), you MUST ask the user, listing the
   candidates' names, URL prefixes, and statuses. Do not pick one.
3. **Template names are exact strings too.** `create_site` takes a `templateName` exactly as
   `list_templates` returns it. Do not type a template name from memory.

A guessed ID either fails or, worse, acts on a different site.

## Dispatch

| Intent                                                                        | Workflow             |
| ----------------------------------------------------------------------------- | -------------------- |
| `list`, "what sites do we have", find a site                                  | List Sites           |
| `get`, inspect a site, "what is the site's URL / status"                      | Inspect a Site       |
| `templates`, "which templates can I use"                                      | List Templates       |
| `create`, new site, new portal or help center                                 | Create a Site        |
| `publish`, "make my site changes live", publish after a deploy                | Publish a Site       |
| `content`, "what content is on the site", published CMS content of a site     | Site Content         |
| navigation, moderation, audiences, topics, activate, members, branding, pages | Other Site Settings  |
| author, edit, or publish CMS content; CMS search indexing                     | Hand off to `sf-cms` |
| _(unclear)_                                                                   | Ask the user         |

When the site, template, or intent is ambiguous, **you MUST ask the user in the conversation** before acting.

## CRITICAL: Check the tools, then call `cirra_ai_init()` FIRST

This skill needs `experience_site_read` and `experience_site_write`, which newer Cirra AI MCP
Server releases provide. If they are not among the available tools, say that the connected Cirra
AI MCP Server does not offer Experience Cloud site tools yet, and stop. Do not look for another way
to call the same Salesforce resources.

No site operation may run before `cirra_ai_init`. Confirm which org you are connected to, and pass
the `context_handle` it returns on every later call. Creating or publishing a site in the wrong
org changes what the wrong audience sees.

## CRITICAL: Approval before every write, and a publish is its own approval

`experience_site_write` changes the org and what visitors can see. Before `create_site` or
`publish_site`:

1. Name the exact site (name, `communityId`, URL) or the exact new site (name, template, URL
   prefix).
2. Say what will change and who will see it.
3. Get explicit approval, then **end your turn**.

**Approve a publish separately** from any earlier approval: of a site's creation, of an
Experience Builder change, of a metadata deploy, or of CMS content. Publishing makes every
Experience Builder change since the last publish visible at once, and **the first publish of a
new site makes its URL live and lets members log in**. There is no unpublish tool.

Reads (`experience_site_read`, `cms_delivery`) need no approval.

---

## The tools

| Tool                    | Operation            | Required               | Optional                                                                                                |
| ----------------------- | -------------------- | ---------------------- | ------------------------------------------------------------------------------------------------------- |
| `experience_site_read`  | `list_sites`         | —                      | `status` (`Live`, `Inactive`, `UnderConstruction`)                                                      |
| `experience_site_read`  | `get_site`           | `communityId`          | —                                                                                                       |
| `experience_site_read`  | `list_templates`     | —                      | —                                                                                                       |
| `experience_site_write` | `create_site`        | `name`, `templateName` | `urlPathPrefix`, `description`, `templateParams`                                                        |
| `experience_site_write` | `publish_site`       | `communityId`          | —                                                                                                       |
| `cms_delivery`          | `list_site_contents` | `communityId`          | `queryParams`: `contentKeys`, `managedContentIds`, `managedContentType`, `language`, `page`, `pageSize` |

Every call also takes the `context_handle` from `cirra_ai_init`. The complete signatures are in
[references/cirra-mcp-tools.md](references/cirra-mcp-tools.md).

```python
experience_site_read(operation="list_sites")
experience_site_read(operation="list_sites", status="Live")
experience_site_read(operation="get_site", communityId="0DB...")
experience_site_read(operation="list_templates")

# Only after explicit approval:
experience_site_write(operation="create_site", name="Partner Portal",
                      templateName="Build Your Own (LWR)",   # exactly as list_templates returned it
                      urlPathPrefix="partners",
                      templateParams={"AuthenticationType": "AUTHENTICATED"})

# Only after its own, separate approval:
experience_site_write(operation="publish_site", communityId="0DB...")

cms_delivery(operation="list_site_contents", communityId="0DB...",
             queryParams={"managedContentType": "news", "pageSize": 25})
```

**Site statuses.** The API reports `Live`, `Inactive`, or `UnderConstruction`. Setup calls
`UnderConstruction` "Preview": the site was never activated. Only users with the Manage Experiences
permission see `Inactive` sites in `list_sites`.

**`create_site` and `publish_site` run in the background.** Each returns a `jobId` on `result`
(the Connect body is wrapped; it is not a top-level field): the ID of a `BackgroundOperation`
record for the job. The job is the only thing that says whether the create or publish finished,
so track it:

```python
soql_query(sObject="BackgroundOperation", fields=["Id", "Status", "Error", "FinishedAt"],
           whereClause="Id = '[jobId]'")
```

`Status` is finished at `Complete`, `Error`, `Canceled`, or `Merged`. Report the create or
publish as done only when it reads `Complete`. `Error`, `Canceled`, and `Merged` are finished
and not successful: report the `Error` message when there is one, and stop. `New`, `Scheduled`,
`Waiting`, and `Running` are still in progress.

Reading the site does **not** confirm a job. A site that is already `Live` keeps its URL and its
`Live` status while a new publish is still running, and after one fails. Nor does a new site
appearing in `list_sites` prove its creation job finished. So if the job cannot be read (the org refuses the
query, or it is still running when you report), say the create or publish was **submitted but not
confirmed**, give the `jobId`, and tell the user how to confirm it: Salesforce emails the
publishing user when a publish goes live, and the Change History panel in Experience Builder
Settings records each publish.

A create that is still running after 10 minutes, or a publish after 15 minutes, times out, and
Salesforce then requires it to be started again. That second create or publish needs its own
approval. Never re-run `create_site` or `publish_site` because a job looks slow: a second create
makes a duplicate or fails on the name, and a second publish is a second release. Salesforce
removes a finished job's record after 24 hours, so a job you can no longer find is not a failed
one: report it as not confirmed.

---

## Action Workflows

### List Sites

1. **`cirra_ai_init`**.
2. **`list_sites`**, with `status` only if the user asked for one.
3. **Report** each site's name, status, URL path prefix, site URL, and `communityId`, so later
   requests have the ID.

### Inspect a Site

1. **`cirra_ai_init`**.
2. **`list_sites`** to get the `communityId` (Golden Rule).
3. **`get_site`** with that `communityId`.
4. **Report** the name, status, URL path prefix, and site URL. If the response carries an
   Experience Builder URL (`builderUrl`), give it to the user: it is the way into the settings this
   skill cannot change.

### List Templates

1. **`cirra_ai_init`**.
2. **`list_templates`**. It returns the templates the connected user can build from.
3. **Report** the template names exactly as returned. Those strings are what `create_site` takes.

### Create a Site

1. **`cirra_ai_init`**.
2. **`list_templates`** and confirm the template with the user. Ask which one if more than
   one fits.
3. **`list_sites`** to check that no site already has the name or URL path prefix. If the org
   already has a site **without** a URL path prefix, Salesforce requires a `urlPathPrefix` for the
   new one.
4. **Settle the template parameters**, if the template needs any. Salesforce documents:
   - `AuthenticationType` for the Build Your Own (LWR) template: `AUTHENTICATED` or
     `AUTHENTICATED_WITH_PUBLIC_ACCESS` (`UNAUTHENTICATED` only on API versions 52.0 to 55.0).
   - `CreateStoreDefaults` (`ALL` or `NONE`) for a B2B or D2C store template.
   - `WebstoreId` for the B2B Aura, B2B LWR, and D2C templates. The store must not already belong
     to a site, and its type must match the template.
5. **Present the plan**: name, template, URL (`MyDomainName.my.site.com/[prefix]`), description,
   template parameters. Say that creating a site does not publish it: visitors cannot reach an
   Aura or LWR site's URL until its first publish. Get approval. **End your turn.**
6. **`create_site`**. Keep `result.jobId`.
7. **Track the job** (see above) until it finishes: `Complete`, `Error`, `Canceled`, or `Merged`.
8. **Report** the new site's name, `communityId`, status, and URL, or that creation was submitted
   but not confirmed, with the `jobId`. Next steps happen outside the
   tools: build the pages in Experience Builder, add members, and set access in Experience
   Workspaces. Publishing comes last, and needs its own approval.

### Publish a Site

1. **`cirra_ai_init`**.
2. **`list_sites`** to get the `communityId` (Golden Rule), then **`get_site`** to confirm the name,
   URL, and status.
3. **State the blast radius:**
   - every Experience Builder change since the last publish goes live at once;
   - for a site that was never published, the URL goes live and members can log in;
   - there is no unpublish tool. Undoing means changing the site in Experience Builder and
     publishing again.
4. **Get explicit approval for this publish**, separate from anything approved earlier.
   **End your turn.**
5. **`publish_site`** with the `communityId`. Keep `result.jobId`.
6. **Track the job** (see above) until it finishes: `Complete`, `Error`, `Canceled`, or `Merged`. Report the publish as done
   only on `Complete`, with the site URL. Otherwise report it as submitted but not confirmed, with
   the `jobId`: `get_site` cannot tell a finished publish of a live site from a pending or failed
   one.

A publish is the last step of "deploy the site and make it live". After a site metadata deploy
through `sf-metadata`, this is the step that makes the deployed changes visible.

### Site Content

Use this for "what content does the site show?".

1. **`cirra_ai_init`**.
2. **`list_sites`** to get the `communityId`.
3. **`cms_delivery`** operation **`list_site_contents`** with the `communityId`. Filter with
   `queryParams`: `contentKeys` or `managedContentIds`, `managedContentType` (the content type's
   developer name, such as `news`), `language`, `page` (starts at 0), `pageSize`. It covers sites
   on enhanced and on legacy CMS workspaces.
4. **Report** the content's titles, types, and content keys. It is read-only and returns only
   published content: drafts, authoring, and "why isn't this showing?" diagnosis belong to
   `sf-cms`.

### Other Site Settings

The site tools only list, create and publish sites. Some other site settings are records or
metadata that the other Cirra AI tools change; the rest are changed in Experience Builder or
Experience Workspaces. Use the route in the table. Where there is no tool, say so, say where the
change is made, and give the user the Experience Builder URL from `get_site` when the response has
one. Every change needs approval, as any other write does. The records follow the team's
business-data access setting, while the site tools follow the metadata setting.

| Setting                                                                           | Where it is changed                                                                                                                                                                                                    |
| --------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Navigation menus                                                                  | `sobject_dml` on `NavigationLinkSet` and `NavigationMenuItem` (API 45.0+; Experience Builder sites only; up to 20 items a menu)                                                                                        |
| Flagged items; moderation history                                                 | `soql_query`, and `sobject_dml` insert or delete, on `NetworkModeration`; `soql_query` on `NetworkActivityAudit`                                                                                                       |
| Moderation rules and keyword lists                                                | the `ModerationRule` and `KeywordList` metadata types (`sf-metadata`)                                                                                                                                                  |
| Audiences                                                                         | `soql_query`, and `sobject_dml` update or delete, on `Audience`; `Audience` records cannot be inserted, so create one in Experience Builder                                                                            |
| Navigational and featured topics; topics on records                               | the `ManagedTopics` metadata type (`sf-metadata`); `sobject_dml` insert or delete on `TopicAssignment`                                                                                                                 |
| A site's data categories                                                          | read with `soql_query` on `NetworkDataCategory`; no Cirra AI tool changes them                                                                                                                                         |
| Activate or deactivate a site                                                     | Setup > Digital Experiences > Sites, then Experience Workspaces > Administration (activation sends a welcome email to all members)                                                                                     |
| Members, login and registration, emails, site status and URL                      | Experience Workspaces > Administration                                                                                                                                                                                 |
| Reputation                                                                        | Experience Workspaces                                                                                                                                                                                                  |
| Pages, components, theme and branding                                             | Experience Builder (then publish with this skill)                                                                                                                                                                      |
| Chatter in a site (feeds, groups, posts)                                          | Read posts and comments with `soql_query` on `FeedItem` and `FeedComment`; posting in a site is not reachable through Cirra AI. `chatter_write` (`sf-data`) posts and comments with @mentions only in the internal org |
| Site configuration the Metadata API carries (for example `Network`, `CustomSite`) | `sf-metadata`, then publish with this skill                                                                                                                                                                            |

Setup paths change between releases. When the user needs click-by-click steps, read the current
Salesforce Help page with `sf-help-fetch` rather than reciting them from memory.

---

## Execution modes

This skill supports four execution modes — see `references/execution-modes.md` for detection logic
and full details, and `references/mcp-pagination.md` for handling large MCP responses.

## Execution Model

**REMOTE-ONLY MODE**: Cirra AI MCP operates directly against the connected org.

| Operation                     | Tool                                      | Notes                                             |
| ----------------------------- | ----------------------------------------- | ------------------------------------------------- |
| Find a site and its ID        | `experience_site_read` (`list_sites`)     | never guess `communityId`                         |
| Read one site                 | `experience_site_read` (`get_site`)       |                                                   |
| Templates for a new site      | `experience_site_read` (`list_templates`) | names are exact strings                           |
| Create a site                 | `experience_site_write` (`create_site`)   | approval; runs in the background                  |
| Publish a site                | `experience_site_write` (`publish_site`)  | separate approval; background job; no unpublish   |
| Published content of a site   | `cms_delivery` (`list_site_contents`)     | read-only; legacy CMS workspaces included         |
| Track a create or publish job | `soql_query` on `BackgroundOperation`     | if unreadable, report submitted but not confirmed |

**CRITICAL**: Always call `cirra_ai_init()` FIRST.

---

## Reading Errors

| Response                                      | Meaning                                                                                        | What to do                                                                                       |
| --------------------------------------------- | ---------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| Refused by Cirra AI (access category)         | The Cirra AI connection is not allowed this kind of access                                     | Report it; the Cirra AI team admin changes the connection's access. Retrying fails the same way. |
| Insufficient access from Salesforce           | The user lacks Create and Set Up Experiences, View Setup and Configuration, or site membership | Report what is missing; hand off to `sf-permissions`. Do not retry.                              |
| Not found on `get_site` / `publish_site`      | Wrong ID, or the site is not visible to the connected user                                     | Re-run `list_sites`; never edit the ID by hand.                                                  |
| URL path prefix error on `create_site`        | The org already has a site without a prefix, or the prefix is taken                            | Ask the user for a different `urlPathPrefix`.                                                    |
| Template error on `create_site`               | The name does not match `list_templates`, or a template parameter is wrong                     | Re-read `list_templates`; check the parameters against the template.                             |
| `list_sites` fails or Experience Cloud is off | Digital Experiences is not enabled in the org                                                  | Say so. Enabling it is a Setup change the admin makes; do not attempt it.                        |

---

## Common Pitfalls

| Pitfall                                                   | Fix                                                                                                                                                   |
| --------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| Using a site name or URL prefix as `communityId`          | `list_sites` first; the ID starts with `0DB`                                                                                                          |
| Typing a template name from memory                        | Use the exact string from `list_templates`                                                                                                            |
| Bundling a publish into an earlier approval               | Ask again, separately, before every `publish_site`                                                                                                    |
| Publishing a new site "to test it"                        | The first publish makes the URL live and lets members log in; say so before asking                                                                    |
| Re-running create or publish because the job is slow      | Both run in the background; track `result.jobId`. A publish still running after 15 minutes has timed out and needs a new, separately approved publish |
| Reporting a publish as done because the site reads `Live` | A live site stays `Live` while a publish is pending or failed; only the job confirms it                                                               |
| Treating `create_site` as "the site is ready"             | It starts a background job; the site still needs pages, members, and a publish                                                                        |
| Expecting `list_site_contents` to show drafts             | It returns only published content; drafts are `sf-cms`                                                                                                |
| Looking for a site tool to change navigation or audiences | They are records: see Other Site Settings. Members and themes are Experience Workspaces and Experience Builder settings; say so                       |
| Missing `Inactive` sites in `list_sites`                  | Only users with Manage Experiences see them                                                                                                           |

---

## Cross-Skill Integration

| From / To           | Direction              | When                                                                        |
| ------------------- | ---------------------- | --------------------------------------------------------------------------- |
| sf-experience-cloud | -> sf-cms              | Author, publish, or troubleshoot CMS content; CMS search settings           |
| sf-experience-cloud | -> sf-metadata         | Site configuration the Metadata API carries                                 |
| sf-experience-cloud | -> sf-permissions      | Who has Create and Set Up Experiences or site access, after an access error |
| sf-experience-cloud | -> sf-provisioning     | Give a user the permissions to create or publish sites                      |
| sf-experience-cloud | -> sf-lwc              | Lightning web components for an LWR site's pages                            |
| sf-experience-cloud | -> sf-help-fetch       | Current Setup steps for a setting the tools cannot change                   |
| sf-metadata         | -> sf-experience-cloud | Publish the site after a site metadata deploy                               |
| sf-cms              | -> sf-experience-cloud | Find a site's `communityId`; publish the site after a site change           |

---

## Dependencies

- **Cirra AI MCP Server** (required): `cirra_ai_init`, `experience_site_read`,
  `experience_site_write`, `cms_delivery`, `soql_query`.
- **sf-cms** (optional): for CMS content on the site.
- **sf-help-fetch** (optional): for current Salesforce Help steps.

---

## Notes

- **Remote org only.** All calls target the connected org.
- **A publish is not done when the call returns.** It starts a background job. Report the site
  as live only when that job's `Status` is `Complete`. It cannot be undone with a tool. The
  approval step is the only safety gate.
- **Sources:** Salesforce's Connect REST API Developer Guide (Experience Cloud Sites List, Site,
  Publish, and Experience Builder Templates resources) and Salesforce Help (Experience Cloud Site
  Statuses, Activate Your Site, Publish Your Experience Builder Site Customizations).
