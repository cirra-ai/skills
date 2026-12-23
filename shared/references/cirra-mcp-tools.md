# Cirra AI MCP Server — tool signatures

The single source of truth for how Cirra skills call the Cirra AI MCP Server.
Every example in a SKILL.md or reference must match these shapes;
`scripts/check_mcp_signatures.py` (run by `scripts/validate-skills.sh`) fails
CI on the most common mistakes and checks every call against the server's live
tool catalog: pull requests against the develop server, publishing against
prod. This page describes the develop server. When the server schema and this
page disagree, the server schema wins — update this page.

All tools take the same connection selectors: `context_handle` (recommended:
the value `cirra_ai_init` returns, which names the team and Salesforce
connection for the conversation), or `sf_user` (Salesforce username of the
connection to use) with `cirra_ai_team` (team that owns that connection;
only together with `sf_user`). A user with more than one team or account must
pass one of the two, or the call is refused. There is no `orgAlias`
parameter. Call `cirra_ai_init()` once before any other tool and read the
instructions it returns.

**Terms used on this page**

| Term             | Meaning                                                                                                                      |
| ---------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| connected user   | The Salesforce user the Cirra AI connection runs as. Every tool call acts as this user. Often an integration user            |
| update by filter | A `bulk_dml` update that names the records by a SOQL condition (`whereClause`) and the new values (`set`), not by record IDs |
| preview          | An update by filter without `expectedCount`: it counts the matching records and writes nothing                               |
| self-grant       | A change that widens the connected user's own access (see "Changes to the connected user's own access" below)                |

---

## Query tools

### `soql_query` — SOQL against the REST API

| Parameter      | Required | Notes                                                                                                        |
| -------------- | -------- | ------------------------------------------------------------------------------------------------------------ |
| `sObject`      | yes      | API name of the object                                                                                       |
| `fields`       | yes      | List of field names. Relationship fields and aggregates allowed                                              |
| `whereClause`  | yes      | WHERE clause text without the `WHERE` keyword. Literal values only. Use `Id != null` when you need every row |
| `orderBy`      | no       | ORDER BY clause text. Never put `ORDER BY` inside `whereClause`                                              |
| `limit`        | no       | Default **200**. Never put `LIMIT` inside `whereClause`                                                      |
| `groupBy`      | no       | GROUP BY clause for aggregate queries                                                                        |
| `havingClause` | no       | HAVING clause; requires `groupBy`                                                                            |
| `queryAll`     | no       | Also return deleted records in the Recycle Bin and archived tasks and events (with `IsDeleted = true`)       |
| `pageSize`     | no       | Page size when the response paginates                                                                        |

There is **no `query=` parameter**. A raw SOQL string is not accepted.

```
soql_query(
  sObject="Account",
  fields=["Id", "Name", "Owner.Name"],
  whereClause="Industry = 'Technology' AND CreatedDate = LAST_N_DAYS:30",
  orderBy="CreatedDate DESC",
  limit=50
)
```

Encrypted fields are masked automatically. For thousands of rows, or when a
query times out, use `bulk_query`. To read a debug log, query `ApexLog` and
include `Body` in `fields` (at most 5 logs with `Body` per call).

### `tooling_api_query` — SOQL against the Tooling API

Same parameters and rules as `soql_query` (`sObject`, `fields`, `whereClause`
required; `orderBy`, `limit`, `groupBy`, `pageSize` optional), plus:

| Parameter | Notes                                                                                                                                                                                |
| --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `format`  | `json` (default), `xml` or `source`. For metadata-backed objects (ApexClass, CustomField, Flow, Layout, PermissionSet…) `xml`/`source` attach Metadata API retrieve files per record |

```
tooling_api_query(
  sObject="ApexClass",
  fields=["Id", "Name", "ApiVersion", "Body"],
  whereClause="Name = 'AccountService'"
)
```

### `tooling_api_search` — SOSL against the Tooling API

Finds Apex, Flows and other Tooling records that reference a string. Data SOSL
(against regular sObjects) is **not** available through the server; use SOQL
`LIKE` filters instead.

### `bulk_query` — Bulk API 2.0 query job

| Parameter     | Required          | Notes                                                                                                            |
| ------------- | ----------------- | ---------------------------------------------------------------------------------------------------------------- |
| `sObject`     | to start a job    |                                                                                                                  |
| `fields`      | to start a job    | Child-to-parent fields allowed; no subqueries or aggregates                                                      |
| `whereClause` | no                | Omit to export every row                                                                                         |
| `orderBy`     | no                | Disables PK chunking; avoid for large extracts                                                                   |
| `limit`       | no                | Also disables PK chunking; omit for bulk extracts                                                                |
| `queryAll`    | no                | Include deleted and archived rows                                                                                |
| `jobId`       | to wait           | Pass back the id returned when the job was still running after the 90 s wait. To cancel the job, use `job_abort` |
| `locator`     | for the next part | With `jobId`: the `nextLocator` of the previous reply                                                            |

Not supported: `GROUP BY`, aggregates, `OFFSET`, `TYPEOF`, parent-to-child
subqueries.

Large results come back in parts, each sized to fit one file. A reply with
`nextLocator` has more records: call again with the same `jobId` and `locator`
set to that value, until a reply has no `nextLocator`. Do not split an export
into filtered queries to get past the size of one part.

### `fetch_more` — next page of a large response

`fetch_more(artifactId=<artifactAccess.artifactId>, cursor=<_pagination.nextCursor>)`.
Prefer the artifact download URL when the response offers one; `fetch_more`
loads data into the context window. See `mcp-pagination.md`.

---

## Record DML

### `sobject_dml` — up to ~200 records

| Parameter         | Required                    | Notes                                                                                                                        |
| ----------------- | --------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| `operation`       | yes                         | `insert`, `update`, `upsert`, `delete`, `undelete`, `merge`, `convert`. (Not `create`.) Ask for explicit user approval first |
| `sObject`         | yes                         | API name. (Not `sobjectType`.)                                                                                               |
| `records`         | insert/update/upsert, merge | Array of records. `update` needs `Id`; `insert`/`upsert` must not carry `Id`. For one `merge`, exactly the main record kept  |
| `recordIds`       | delete, undelete, merge     | Records to delete, to restore from the Recycle Bin (at most 200), or the 1–2 records merged into the main record             |
| `externalIdField` | upsert                      | External ID field API name                                                                                                   |
| `mergeRequests`   | several merges              | Instead of `records` + `recordIds`: up to 50 `{record, recordIds}` merges of the same object, each its own transaction       |
| `leadConverts`    | convert                     | Up to 100 lead conversions; each needs `leadId` and a converted `convertedStatus`                                            |
| `dmlOptions`      | no                          | `{ "allOrNone": true }` makes the whole batch fail on any error (default `false`)                                            |

```
sobject_dml(operation="insert", sObject="Contact", records=[{ "LastName": "Ng", "AccountId": "001..." }])
sobject_dml(operation="delete", sObject="Contact", recordIds=["003...", "003..."])
```

`merge` (Lead, Contact, Account, Individual) deletes the merged records and
moves their related records to the main one. `undelete` cannot restore
records that were permanently deleted (find candidates with `soql_query`
`queryAll=true` and `IsDeleted = true`). Treat a lead `convert` as permanent.
For more than ~200 records use `bulk_dml`, which cannot merge, undelete or
convert.

### `bulk_dml` — Bulk API 2.0 ingest job

| Parameter         | Required                   | Notes                                                                                                                                                                              |
| ----------------- | -------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `operation`       | to start a job             | `insert`, `update`, `upsert`, `delete`, `hardDelete` (needs the Bulk API Hard Delete permission). Ask for approval first                                                           |
| `sObject`         | to start a job             |                                                                                                                                                                                    |
| `records`         | no                         | Inline rows. Omit `records` and `recordIds` to open a job the user fills by uploading a CSV from chat (the file never passes through the LLM)                                      |
| `recordIds`       | delete/hardDelete          | Takes precedence over `records`                                                                                                                                                    |
| `externalIdField` | upsert                     |                                                                                                                                                                                    |
| `whereClause`     | update by filter           | `update` only. A SOQL condition without `WHERE`, `ORDER BY` or `LIMIT`. Requires `set`                                                                                             |
| `set`             | update by filter           | Field API names and the values (string, number, boolean or `null`) written to every matching record. Cannot include `Id`                                                           |
| `expectedCount`   | to run an update by filter | The count the preview reported and the user approved. Without it the call is a preview and writes nothing                                                                          |
| `jobId`           | to wait                    | A Salesforce job id, a CSV upload handle (`bih_...`), or an update job (`buw_...`). Returned when the job is still running after the 90 s wait. To cancel the job, use `job_abort` |

#### Update by filter

When every record that matches a condition gets the same new values, name the
records by the condition instead of listing their IDs. You pass no record
IDs: the preview shows at most five matching records (each one's Id, name and
current values), and the update runs only for the count the user approved.

```
# 1. Preview: counts the matching records, writes nothing
bulk_dml(
  operation="update",
  sObject="Contact",
  whereClause="MailingCountry = 'NL' AND Region__c = null",
  set={"Region__c": "EMEA"}
)

# 2. After the user approves that count: the same call plus expectedCount
bulk_dml(
  operation="update",
  sObject="Contact",
  whereClause="MailingCountry = 'NL' AND Region__c = null",
  set={"Region__c": "EMEA"},
  expectedCount=250
)
```

- **Approval names the count.** Show the object, the condition, the new
  values and the preview's count, and ask. Approval is the user's reply in the
  conversation, or the instructions of a scheduled task they wrote that spell
  out this change and allow this many records.
- **The count is checked again when it runs.** If the condition no longer
  matches exactly `expectedCount` records, nothing is written. Preview again,
  show the new count and ask again. Never pass a count the user has not
  approved.
- **More than 10,000 matching records:** the run returns an update job id
  (`buw_...`). Cirra AI keeps sending the records to Salesforce on its own.
  Call `bulk_dml(jobId="buw_...")` to see how far it got, until the result no
  longer has `timedOut: true`. `job_abort(kind="bulk_dml", jobId="buw_...")`
  stops it; changes already made stay.
- **Only for the same values on every record, and only for `update`.**
  Different values per record need `records` or a CSV upload. Delete and
  hardDelete still take `recordIds`.
- **Not every server has it.** A server without update by filter does not list
  `whereClause`, `set` and `expectedCount` among the `bulk_dml` parameters.
  Check the tool's parameters before you choose; sf-data's
  `bulk-operations-guide.md` says what to do without them.

### `job_abort` — cancel a running bulk job

| Parameter | Required | Notes                                                                                                                                        |
| --------- | -------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| `kind`    | yes      | The name of the tool that returned the `jobId`: `bulk_query` or `bulk_dml`. Job ids do not show the kind, so always pass it                  |
| `jobId`   | yes      | The `jobId` the bulk tool returned: a Salesforce job id, or for `bulk_dml` also a CSV upload handle (`bih_...`) or an update job (`buw_...`) |

```
job_abort(kind="bulk_query", jobId="7508b00000ABCDEAA5")
job_abort(kind="bulk_dml", jobId="7508b00000ABCDEAA4")
```

Abort only a job the user asked to stop. Aborting a query job discards its
results and changes no records. Aborting an ingest job stops the records not
yet processed; changes Salesforce already made stay. The user can abort a job
they created, or any job with the Manage Data Integrations permission.

### `tooling_api_dml` — one Tooling API record

`operation` (`insert`/`update`/`delete`/`upsert`), `sObject`, and either
`record` (single object; `update` needs `Id`) or `recordId` (delete only).
Used for `ApexClass`, `ApexTrigger`, `TraceFlag`, `DebugLevel`, and other
Tooling objects. For `TraceFlag` prefer `LogType = USER_DEBUG`.

---

## Metadata API

| Tool                | Required                                    | Notes                                                                                                                                                                                                                                                                                                 |
| ------------------- | ------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `metadata_describe` | —                                           | Lists the metadata types the org supports                                                                                                                                                                                                                                                             |
| `metadata_list`     | `type`                                      | Lists components of a type (optionally by folder)                                                                                                                                                                                                                                                     |
| `metadata_read`     | `type`, `fullNames`                         | `format` = `json` (default), `xml` (retrieve files) or `source` (DX source files). Reading a parent (`CustomObject:Obj`) returns its children                                                                                                                                                         |
| `metadata_create`   | `type`, `metadata` (array)                  | Each record needs `fullName`. **Not for CustomField** — use `sobject_field_create` so FLS is granted                                                                                                                                                                                                  |
| `metadata_update`   | `type` + `metadata` or `fullName` + `patch` | `metadata` **replaces the whole component** for ApprovalProcess, Layout, Flow, StandardValueSet, GlobalValueSet: read, merge, resend — or use `patch` (JSON Patch, applied server-side). Pass `upsert` explicitly: `false` updates, `true` creates a missing component and gives a Flow a new version |
| `metadata_delete`   | `type`, `fullNames`                         | Destructive. `CustomField` and `CustomObject` also take `confirmDelete`: see below                                                                                                                                                                                                                    |

JSON Patch paths may address array children by `name` or `fullName`
(`/decisions/My_Decision`, `/fields/My_Field__c`); numeric indices always work.

### Deleting a field or an object: `confirmDelete`

A `metadata_delete` call for `CustomField` or `CustomObject` without
`confirmDelete` **deletes nothing**. It returns `DELETE_NOT_CONFIRMED` with the
components that use each item: reports, flows, Apex classes and others. A
report that groups by a field loses that grouping when the field goes.

1. Call `metadata_delete` without `confirmDelete`. This is the usage check.
2. Show the user what uses each item, and ask whether to delete it anyway.
3. Only after the user approves, repeat the same call with `confirmDelete=true`.

```
metadata_delete(type="CustomField", fullNames=["Account.Old_Field__c"])
# -> DELETE_NOT_CONFIRMED, with what uses Account.Old_Field__c; the user approves
metadata_delete(type="CustomField", fullNames=["Account.Old_Field__c"], confirmDelete=true)
```

Never set `confirmDelete` on your own, for example to save a call. Set it on
the first call only when the user explicitly asked to delete the items whatever
uses them. Do not pass it for other metadata types.

---

## sObject and field metadata

| Tool                                        | Purpose                                                                                         |
| ------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| `sobjects_list`                             | List objects in the org (`customObjectsOnly` is required: `false` lists every object)           |
| `sobject_describe`                          | Fields, relationships and record types of one object (`sObject` = API name, label or ID)        |
| `sobject_create`                            | Create a custom object (regular objects; CMDT and Custom Settings go through `metadata_create`) |
| `sobject_update`                            | Update object properties (label, description, sharing model…)                                   |
| `sobject_field_create`                      | Create a custom field **and** grant FLS to the connected user                                   |
| `sobject_field_update`                      | Update a custom field                                                                           |
| `record_type_create` / `record_type_update` | Record types including layout assignment and profile availability                               |
| `value_set_create` / `value_set_update`     | Global value sets                                                                               |
| `page_layout_clone` / `page_layout_update`  | Page layouts                                                                                    |
| `tooling_api_describe`                      | Describe a Tooling API object                                                                   |

---

## Users, profiles, permissions

| Tool                                              | Required                                                                | Notes                                                                                                                                                                                                |
| ------------------------------------------------- | ----------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `user_describe`                                   | `user`                                                                  | The User record (`ProfileId`, `UserRoleId`, locale settings, `IsActive`) and `IsFrozen` / `IsPasswordLocked`, by name, username, email or ID. No profile name, license or permission set assignments |
| `user_create`                                     | `firstName`, `lastName`, `email`, `username`                            | Create a user (optionally cloned from a `template` user)                                                                                                                                             |
| `user_update`                                     | `user`, `operation`                                                     | `activate`, `deactivate`, `freeze`, `unfreeze`, `reset_password`, `unlock_password`, `update` (+ `properties`)                                                                                       |
| `profile_describe`                                | `profile`, `permissionTypes`, `sObject`                                 |                                                                                                                                                                                                      |
| `profile_update`                                  | `profile`, `patch` (JSON Patch)                                         | Object permissions, FLS, tab visibility, system permissions                                                                                                                                          |
| `profile_clone`                                   | `profile`, `clonedProfileName`                                          |                                                                                                                                                                                                      |
| `permission_set_update`                           | `permissionSet`, `patch` (JSON Patch)                                   | Object and field access, system permissions. Prefer over raw `ObjectPermissions`/`FieldPermissions` DML                                                                                              |
| `permission_set_assignments`                      | `operation` (`add`/`remove`), `permissionSets`, `users`                 | Names, labels or IDs accepted                                                                                                                                                                        |
| `group_create` / `group_update` / `group_members` | `name` + `type`; `group` + `properties`; `operation`, `groups`, `users` | Public groups and queues                                                                                                                                                                             |

### Changes to the connected user's own access

A change that widens the connected user's access is a change the user must
ask for. Never make one to get another task past an error. That covers adding
object, field, tab or system access to a permission set, permission set group
or profile the connected user holds, and assigning the connected user a
permission set.

- **A call fails for lack of access** (`INVALID_FIELD` on a field that is in
  the schema, `INVALID_FIELD_FOR_INSERT_UPDATE`,
  `INSUFFICIENT_ACCESS_OR_READONLY`, or `bulk_dml` refusing the job with
  `CSV_FLS_HIDDEN_COLUMNS` or `CSV_NOT_WRITABLE_COLUMNS`): Tell the user which access is missing and which Salesforce user lacks it, and end your turn. Do not grant the access unless the user asks for it and approves the change. That covers an object, a field or a system permission.
- **Never add access to a permission set, group or profile the user did not
  name.** Everyone who holds it gets the access too.
- **The user's approval is the only guard.** No tool takes an argument that
  confirms a self-grant, and the server does not refuse one. Make the change
  only when the user asked for this change to the connected user's access and
  approved the plan that names it. A request for something else (a data load,
  a layout change) is not approval of a grant it turns out to need.
- **The one exception: a field you create.** `sobject_field_create` gives the
  new field read access on the connected user's profile and on System
  Administrator by default, and `defaultFLS` / `flsOverrides` can widen it.
  That access is part of creating the field: list in the plan which profiles
  get read or edit access, the connected user's included, and get it approved
  with the field. It covers only the field being created. Access to an
  existing field is a separate change the user must ask for.

---

## Other

| Tool                                                      | Notes                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |
| --------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `run_tests`                                               | Runs Apex tests and native Flow Tests asynchronously; returns a job id to poll (`AsyncApexJob` / `ApexTestQueueItem`, results in `ApexTestResult`). `tests=[{className, testMethods}]` or `testLevel` (`RunSpecifiedTests`, `RunLocalTests`, `RunAllTestsInOrg`) with `category` (`Apex`, `Flow`)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                 |
| `report_run`                                              | Run a report and return its results                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                               |
| `cms_content_read` / `cms_content_write` / `cms_delivery` | Salesforce CMS. `cms_content_read` reads content, drafts, workspaces, folders and channels; `cms_content_write` authors, publishes and administers them; `cms_delivery` reads published content. A channel's search settings take the authoring `channelId`: `cms_content_read` `get_searchable_content_types` and `get_search_indexes` read them, `cms_content_write` `set_searchable_content_type` and `run_search_index` change them. `cms_content_read` `get_space_channels` lists the channels a workspace publishes to, and `cms_content_write` `set_space_channels` (`spaceId`; `addChannelIds`, `removeChannelIds`) changes them. `cms_delivery` `list_site_contents` reads an Experience Cloud site's published content by `communityId`, legacy CMS workspaces included |
| `experience_site_read` / `experience_site_write`          | Experience Cloud sites: `list_sites` (optional `status`), `get_site`, `list_templates`; `create_site` (`name`, `templateName`; optional `urlPathPrefix`, `description`, `templateParams`) and `publish_site`. `communityId` is the site's Network ID (`0DB...`) from `list_sites`. Create and publish run in the background and return a `jobId`                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| `devops_read` / `devops_write`                            | DevOps Center: `get_pipeline`, `get_work_item`; `create_work_item`, `update_work_item_status`, `sync_work_item`, `open_review`, `validate_promotion`, `promote`. DevOps Center records (`WorkItem`, `Devops*`) follow the DevOps access setting in the record tools too, and no tool sets `WorkItem.Status` to `READY_TO_PROMOTE` or `PROMOTED`                                                                                                                                                                                                                                                                                                                                                                                                                                   |
| `agent_version_write`                                     | Activate or deactivate an Agentforce agent or Einstein bot version: `activate`, `deactivate`, each with `botVersionId` from `soql_query` on `BotVersion` (`Status`, `VersionNumber`, `BotDefinitionId`). Build or change the agent with the metadata tools                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| `chatter_write`                                           | Post on a feed or comment on a post, with @mentions that notify: `create_post` (`subjectId`: a record, user or group ID, or `me`; `message`) and `create_comment` (`feedElementId`: the post's `FeedItem` ID; `message`). Write each person as `@[user ID]` from `soql_query` on `User`, with the spaces around it; at most 25 mentions in a post or comment. Checked like an `sobject_dml` insert of a `FeedItem` or `FeedComment`, whose body stores `@Name` as plain text. Internal org feeds only, not Experience Cloud sites                                                                                                                                                                                                                                                 |
| `link_build`                                              | Build a link to a Setup page for the user: `type="setup"` and `setupConfig` (`type` = the kind of page, such as `Object`, `Field`, `Flow`, `Permission Set` or `User`; plus `sObjectNameOrId` and `artifactNameOrId`). It builds no record or Experience Cloud site links                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| `sf_connection_read` / `sf_connection_manage`             | Salesforce connections. `sf_connection_read` `list` lists them and `describe` returns one with its org's limits; `sf_connection_manage` `add`, `reauthenticate` and `remove` change them, and `switch` and `set_default` choose the one a chat or the account uses                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                |
| `logout`                                                  | End the Cirra session                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             |

**Not available:** anonymous Apex execution, Code Analyzer/PMD, source-tree deploys, data SOSL, `/query/?explain` query plans, and any generic Connect REST call: there is no passthrough tool, so the Connect directory, Personalization, Commerce, other Agentforce resources and the Chatter resources other than `chatter_write`'s two operations are not reachable. Every Connect resource a tool covers is a fixed operation above. Much of what Connect REST also exposes is records or metadata the other tools reach: Experience Cloud navigation menus, moderation, audiences and topics (the `experience_site_read` tool instructions list each), files and folders (`ContentDocument`, `ContentVersion`, `ContentFolder`), and CMS taxonomy terms (`ContentTaxonomyTerm`).
