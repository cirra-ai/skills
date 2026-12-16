# Bulk Operations Guide

How to move more than a few hundred records in or out of an org through the
Cirra AI MCP Server. Two tools wrap Salesforce **Bulk API 2.0**:

- `bulk_dml` — insert, update, upsert, delete, hardDelete (ingest jobs)
- `bulk_query` — large extracts (query jobs)

Both are asynchronous: the tool submits the job, waits up to **90 seconds**,
and either returns the finished result or a `jobId` you pass back to keep
waiting. Cancel a running job with `job_abort`. Full parameter tables live in
`../../../shared/references/cirra-mcp-tools.md`.

## Decision Matrix — pick the smallest correct mechanism

| Situation                                                                                     | Use                                                 | Why                                                                                                                           |
| --------------------------------------------------------------------------------------------- | --------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| Up to 200 records to insert / update / upsert / delete                                        | `sobject_dml`                                       | Synchronous, per-record results in the response, one call                                                                     |
| Same new values on every record a condition picks, more than 200 records or an unknown number | `bulk_dml` update by filter (`whereClause` + `set`) | The preview counts the matches, the update runs only for the approved count, and you list no IDs; the sample shows up to five |
| More than 200 records, data already in the conversation                                       | `bulk_dml` with inline `records`                    | One job instead of N batches; Salesforce handles chunking                                                                     |
| More than 200 records, data in a CSV the user has                                             | `bulk_dml` with **no** `records`                    | Opens a job the user fills by uploading the CSV from chat — the file never transits the LLM                                   |
| Delete more than 200 records by ID                                                            | `bulk_dml(operation="delete", recordIds=…)`         | Records go to the Recycle Bin                                                                                                 |
| Permanently delete (skip Recycle Bin)                                                         | `bulk_dml(operation="hardDelete", …)`               | Needs the **Bulk API Hard Delete** permission and explicit user approval                                                      |
| Read up to a few hundred rows, aggregates, subqueries, TYPEOF                                 | `soql_query`                                        | REST; supports every SOQL clause; default `limit` 200                                                                         |
| Export thousands of rows, or `soql_query` times out                                           | `bulk_query`                                        | PK-chunked extract; no GROUP BY / aggregates / OFFSET / TYPEOF / subqueries                                                   |
| Include deleted or archived rows in an export                                                 | `bulk_query(queryAll=true)`                         |                                                                                                                               |

Apex test-data factories in `assets/factories/` are **not** a bulk mechanism:
Cirra cannot run anonymous Apex, so they only run inside a deployed test class
(see `anonymous-apex-guide.md`). Seed data with `sobject_dml` or `bulk_dml`.

## `bulk_dml` — ingest jobs

Always ask for explicit user approval before starting a job; every
operation changes data. For `hardDelete` restate that the rows will skip the
Recycle Bin and cannot be undeleted.

### Insert with inline records

```
bulk_dml(
  operation="insert",
  sObject="Account",
  records=[
    {"Name": "Acme Corp", "Industry": "Technology"},
    {"Name": "Globex Inc", "Industry": "Finance"}
    // ... any number of rows
  ]
)
```

### Update (records must carry `Id`)

```
bulk_dml(
  operation="update",
  sObject="Account",
  records=[
    {"Id": "001xx000003DGbYAAW", "Industry": "Healthcare"},
    {"Id": "001xx000003DGbZAAW", "Industry": "Finance"}
  ]
)
```

### Upsert (needs an External ID field)

```
bulk_dml(
  operation="upsert",
  sObject="Account",
  externalIdField="External_Id__c",
  records=[
    {"External_Id__c": "EXT-001", "Name": "Acme Corp"},
    {"External_Id__c": "EXT-002", "Name": "Globex Inc"}
  ]
)
```

The external ID field must exist and be flagged External ID — verify with
`sobject_describe` first, or create it with `sobject_field_create`.

### Update by filter (same values on every matching record)

When the user describes the records by a condition ("every Contact in the
Netherlands without a region") and every one of them gets the same new values,
do not query their IDs. Pass the condition and the values; the server finds
the records itself. Parameters and rules:
`../../../shared/references/cirra-mcp-tools.md` ("Update by filter").

1. **Describe** the object: the fields in `whereClause` and `set` must exist,
   and the `set` values must be valid (picklist values, types).
2. **Preview.** Call without `expectedCount`. It counts the matching records
   and writes nothing:

   ```
   bulk_dml(
     operation="update",
     sObject="Contact",
     whereClause="MailingCountry = 'NL' AND Region__c = null",
     set={"Region__c": "EMEA"}
   )
   ```

   Show the user the count and the `sample`: up to five of the matching
   records, each with its Id, its name and the current values of the `set`
   fields, so they can see which records the condition picks. Do not query
   more of the matching records to show examples: that puts their IDs in the
   conversation, which an update by filter avoids. If the user asks to see
   records, or a field the response does not show, run `soql_query` with the
   same `whereClause`, only the fields they asked about and `limit=5`. Leave
   `Id` out of `fields` unless they asked for IDs.

3. **Ask for approval** with the object, the condition, the new values and the
   count. End your turn.
4. **Run** the same call with `expectedCount` set to the approved count:

   ```
   bulk_dml(
     operation="update",
     sObject="Contact",
     whereClause="MailingCountry = 'NL' AND Region__c = null",
     set={"Region__c": "EMEA"},
     expectedCount=250
   )
   ```

   If the condition no longer matches exactly that many records, nothing is
   written: preview again, show the new count and ask again.

5. **Wait.** Up to 10,000 records it behaves like any job (`jobId` to wait
   again). Above 10,000 the run returns an update job id (`buw_...`) and Cirra
   AI keeps sending records on its own; call `bulk_dml(jobId="buw_...")` until
   the result no longer has `timedOut: true`.
6. **Verify** with `soql_query` and `fields=["COUNT(Id) total"]`. A condition
   that excludes records already changed (`Region__c = null` above) should now
   count 0, which also makes a rerun safe.

When the records need **different** values (computed per row, or taken from
the user's file), update by filter does not apply: use the Mass update
pattern below.

**Server without update by filter.** If the `bulk_dml` tool does not list
`whereClause`, `set` and `expectedCount`, the server does not support it, and
the records have to be named one by one. Do not query any IDs yet:

1. Count the matches:
   `soql_query(sObject="Contact", fields=["COUNT(Id) total"], whereClause="MailingCountry = 'NL' AND Region__c = null")`.
   It returns a number, not IDs.
2. Tell the user the count and the two ways to go on, and ask which. End your
   turn.
   - The IDs pass through the conversation: `bulk_query` the IDs, then
     `bulk_dml(operation="update", records=[{"Id": ..., <field>: <value>}, ...])`.
   - Nothing passes through the conversation: the user exports the records
     themselves, adds the new values, and uploads the CSV to an empty `update`
     job (`bulk_dml(operation="update", sObject="Contact")`).
3. Query the IDs only after they choose the first.

### Delete / hardDelete by ID

```
bulk_dml(
  operation="delete",
  sObject="Account",
  recordIds=["001xx000003DGbYAAW", "001xx000003DGbZAAW", ...]
)
```

`recordIds` takes precedence over `records` for delete and hardDelete. Get
the IDs from `soql_query` (a few hundred) or `bulk_query` (thousands).

### CSV upload from chat (data never passes through the LLM)

Omit both `records` and `recordIds`:

```
bulk_dml(operation="insert", sObject="Account")
```

The response contains an upload control / URL. The user uploads the CSV
there; the file goes straight to Salesforce. Before opening the job:

1. `sobject_describe` the object and confirm the CSV header uses **field API
   names** (`Industry`, not `Industry Label`), that required fields are
   present, and that picklist values are valid.
2. Tell the user the expected header row.
3. After the upload, pass the returned `jobId` back to `bulk_dml` to wait for
   the result. If the job is still Open (no CSV yet), the response repeats
   the upload URL instead of closing an empty job.

**CSV format:** first row = field API names, UTF-8, comma delimiter, one
object per file, relationship fields as `Account.External_Id__c` style
columns when upserting by external ID on the parent.

### Waiting and aborting

```
bulk_dml(jobId="7508b00000ABCDEAA4")                         # wait again for the same job
job_abort(kind="bulk_dml", jobId="7508b00000ABCDEAA4")       # cancel it
```

When `jobId` is set, `records`/`operation`/`sObject` are ignored.

`job_abort` needs the `kind`, the name of the tool that returned the `jobId`:
`bulk_dml` for every `jobId` from `bulk_dml`
(a Salesforce job id, a CSV upload handle `bih_…` or an update job `buw_…`),
`bulk_query` for every `jobId` from `bulk_query`. Abort only a job the user
asked to stop: records Salesforce already processed stay changed.

## `bulk_query` — query jobs

```
bulk_query(
  sObject="Contact",
  fields=["Id", "Name", "Email", "Account.Name"],
  whereClause="CreatedDate = LAST_N_DAYS:365"
)
```

Rules:

- `whereClause` is optional here — omit it to export every row.
- **Omit `limit` and `orderBy`** for real extracts. Both disable PK chunking
  and can make the job slow or time out. If a limited query times out, retry
  without `limit`.
- Child-to-parent fields (`Account.Name`) are fine. **Not supported:**
  `GROUP BY`, aggregate functions, `OFFSET`, `TYPEOF`, parent-to-child
  subqueries. For those use `soql_query`.
- `queryAll=true` includes deleted and archived rows (useful for Recycle Bin
  audits and for finding rows to `hardDelete`).
- `jobId` waits for a job still running after the 90 s wait, as for
  `bulk_dml`. Cancel with `job_abort(kind="bulk_query", jobId=...)`; aborting
  a query job discards its results and changes no records.
- **Results come in parts.** A reply with `nextLocator` has more records:
  call again with the same `jobId` and `locator` set to that value, until a
  reply has no `nextLocator`. Do not split an export into filtered queries
  to get past the size of one part.

```
bulk_query(jobId="7508b00000QRSTUAA4", locator="MTAwMDA")   # next part
```

Each part comes back paginated or as an artifact — follow
`mcp-pagination.md` (download `artifactAccess.downloadUrl` when the host
can write files, otherwise `fetch_more` with the cursor).

## End-to-end patterns

### Mass update

**Same new values on every record a condition picks:** use update by filter
(above). No export, no ID list.

**Different values per record:**

1. `bulk_query` the rows with `Id` plus the fields the new values depend on.
2. Work out each row's new values locally (or in context for small sets).
3. `bulk_dml(operation="update", records=[...])` — or, when the values come
   from the user's own file, open an empty `update` job and let the user upload
   the CSV.
4. Verify with an aggregate `soql_query` (`COUNT(Id)` grouped by the changed
   field).

### Purge test data

1. `soql_query`/`bulk_query` for `Id` with a tight filter
   (`Name LIKE 'DATATEST_%'`).
2. Show the count and a sample; get approval.
3. `bulk_dml(operation="delete", sObject=..., recordIds=[...])` — children
   before parents.
4. Re-run the count query; expect 0.

## Bulk API limits (per 24 hours, rolling)

| Limit                        | Value                             |
| ---------------------------- | --------------------------------- |
| Records ingested             | 150,000,000                       |
| Batches (Bulk API 1.0 + 2.0) | 15,000                            |
| Max CSV upload per job       | 150 MB                            |
| Query job result retention   | 7 days                            |
| Query wait per tool call     | 90 s, then `jobId` for re-polling |

## Error handling

- Ingest results list **successful**, **failed** and **unprocessed** rows.
  Failed rows carry the Salesforce error (`REQUIRED_FIELD_MISSING`,
  `FIELD_CUSTOM_VALIDATION_EXCEPTION`, `DUPLICATES_DETECTED`, ...). Fix the
  rows and resubmit only those.
- A job stuck in `InProgress` after several re-polls is usually blocked by
  a trigger or flow doing too much per chunk; ask the user before cancelling
  it with `job_abort`, then consult sf-apex / sf-flow.
- `INVALID_OPERATION` on `hardDelete` means the connected user lacks the Bulk
  API Hard Delete permission. Tell the user and ask: grant it (sf-provisioning,
  only when they ask for it) or fall back to `delete`.
- **Rows fail for lack of access** (`INVALID_FIELD` on a field that is in the
  schema, `INVALID_FIELD_FOR_INSERT_UPDATE`,
  `INSUFFICIENT_ACCESS_OR_READONLY`): the connected user cannot write the
  field or object. Tell the user which access is missing and which Salesforce user lacks it, and end your turn. Do not grant the access unless the user asks for it and approves the change. A change to the connected user's access is made only when the user asks for it. See "Changes to the connected user's
  own access" in `../../../shared/references/cirra-mcp-tools.md`.
- An update by filter that reports a different count than `expectedCount`
  wrote nothing. Preview again and ask again with the new count.
- Bulk API triggers still fire in chunks of 200 records, so bulkification
  bugs surface here exactly as with `sobject_dml`.

## Best practices

1. **Describe first** — validate field API names, required fields and
   picklist values before the job, not after 10,000 failures.
2. **Sandbox first** — run the same job in a sandbox before production.
3. **Get approval** — every `bulk_dml` operation, and especially
   `hardDelete`, needs an explicit yes from the user. For an update by
   filter, the approval names the count the preview reported.
4. **Keep the result** — record the `jobId`, counts and the failed-row list in
   the completion summary so the user can retry or audit.
5. **Prefer CSV upload** for anything the user already has in a file; it
   avoids pasting thousands of rows into the conversation.
6. **Prefer update by filter** whenever every matching record gets the same
   values; it avoids passing thousands of IDs through the conversation.
