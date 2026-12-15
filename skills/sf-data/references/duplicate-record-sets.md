# Merge the Duplicate Groups Salesforce Already Stores

Use this recipe when the user wants to clean up duplicate Accounts, Contacts, Leads or
Individuals and the org's own duplicate management has already found them. Salesforce keeps
the groups it found in two objects, so no matching script is needed:

| Object                | One record is                | Fields used here                                                                                                                 |
| --------------------- | ---------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| `DuplicateRecordSet`  | A group of likely duplicates | `Id`, `Name`, `RecordCount` (items in the set), `DuplicateRuleId`, `ParentId` (the duplicate rule or duplicate job that made it) |
| `DuplicateRecordItem` | One record in a group        | `DuplicateRecordSetId`, `RecordId` (polymorphic: Account, Contact, Individual or Lead)                                           |

Sources: [DuplicateRecordSet](https://developer.salesforce.com/docs/atlas.en-us.object_reference.meta/object_reference/sforce_api_objects_duplicaterecordset.htm),
[DuplicateRecordItem](https://developer.salesforce.com/docs/atlas.en-us.object_reference.meta/object_reference/sforce_api_objects_duplicaterecorditem.htm).
Parameter shapes for `soql_query` and `sobject_dml` delete: `../../shared/references/cirra-mcp-tools.md`.
Merge is described here instead, because not every Cirra AI MCP Server offers it yet (step 1).

## When the org has groups to read

Salesforce creates sets in two ways:

- **A duplicate rule with the Report action.** When a user saves a record that the rule flags,
  the record and up to 100 of its duplicates per matching rule go into a new or existing set
  ([Things to Know About Duplicate Rules](https://help.salesforce.com/s/articleView?id=sales.duplicate_rules_overview.htm&type=5)).
  Report is one of the default actions of a new rule
  ([Customize Duplicate Rules](https://help.salesforce.com/s/articleView?id=sales.duplicate_rules_create.htm&type=5)).
  So a rule's sets cover only records saved while it was active.
- **A duplicate job**, which scans all existing accounts, contacts or leads. Duplicate jobs need
  Performance or Unlimited Edition, and the user who runs them needs Customize Application and
  View All Data ([Duplicate Jobs](https://help.salesforce.com/s/articleView?id=sf.duplicate_jobs.htm&type=5)).

Reading the sets needs active duplicate rules and read access to both objects, which an admin
grants ([DuplicateRecordSet](https://developer.salesforce.com/docs/atlas.en-us.object_reference.meta/object_reference/sforce_api_objects_duplicaterecordset.htm)).
If the first query below returns no rows, or fails on access, tell the user and fall back to
the export-and-match approach: `bulk_query` the records and compare them with a script.

## Steps

### 1. Can this server merge?

Read the `sobject_dml` tool's input schema before promising a merge:

- `operation` lists `merge` → the server merges, one group per call.
- It also has a `mergeRequests` property → one call merges up to 200 groups.
- `merge` is not listed → this Cirra AI MCP Server cannot merge yet. Do steps 2 to 4, then hand
  the user the list of groups. In Lightning Experience, a user with Edit and Delete on the
  object merges a set with its **Compare and Merge** action
  ([Manage Duplicates Using Duplicate Record Sets](https://help.salesforce.com/s/articleView?id=sf.duplicate_management_duplicate_record_sets.htm&type=5)).
  Never imitate a merge by updating one record and deleting the others: a delete does not move
  the duplicates' related records to the main record, as a merge does.

### 2. Count the records in groups

```
soql_query(
  sObject="DuplicateRecordItem",
  fields=["COUNT(Id)"],
  whereClause="Record.Type = 'Account'"
)
```

`RecordId` is polymorphic, so filter on `Record.Type`
([Relationship and polymorphic fields](https://developer.salesforce.com/docs/atlas.en-us.soql_sosl.meta/soql_sosl/sforce_api_calls_soql_relationships_and_polymorph_keys.htm)).
Tell the user how many records are in groups before reading them all.

### 3. Read the groups

```
soql_query(
  sObject="DuplicateRecordItem",
  fields=["Id", "DuplicateRecordSetId", "DuplicateRecordSet.Name", "RecordId"],
  whereClause="Record.Type = 'Account'",
  orderBy="Id",
  limit=2000
)
```

`limit` caps what one query returns, so read the items in pages ordered by `Id`. A page is
complete only after you have every row it returned. When the response carries `artifactAccess`,
`records` is a preview of a few rows and `_pagination.total` is the size of the page: read the
page as `references/mcp-pagination.md` describes before counting rows or taking the last `Id`.
When that full page has as many rows as `limit`, run the query again with the last row's `Id`
added to the filter, `whereClause="Record.Type = 'Account' AND Id > 'LAST_ITEM_ID'"`, and repeat
until a full page returns fewer. Salesforce's own PK chunking pages large queries by `Id` ranges the same way
([PK Chunking](https://developer.salesforce.com/docs/atlas.en-us.api_asynch.meta/api_asynch/async_api_headers_enable_pk_chunking.htm)).
The count from step 2 is items, not groups. Check that the rows you read add up to it, and keep
paging while they do not.

Read every page before grouping: the items of one set can fall on different pages. Then group
the items by `DuplicateRecordSetId` and:

- **Keep only records of the object you are merging.** A rule that matches across objects
  (for example contacts that duplicate leads) puts both in one set, and Salesforce merges only
  records of the same object ([merge()](https://developer.salesforce.com/docs/atlas.en-us.api.meta/api/sforce_api_calls_merge.htm)).
- **Drop sets with fewer than 2 such records.**
- **Re-read the records themselves.** Salesforce does not delete a set when its records stop
  matching ([Knowledge article 000382358](https://help.salesforce.com/s/articleView?id=000382358&type=1)),
  so a set can be stale. Query the records in each set with the fields the user compares
  (name, email, phone, owner, created and last modified dates), in batches of at most 200 ids:
  a duplicate job's set can be too large for one `Id IN` list. A record the query does not
  return is gone: leave it out. Then drop a group that has fewer than 2 records left. It cannot
  be merged, so do not propose it.

```
soql_query(
  sObject="Account",
  fields=["Id", "Name", "Phone", "Website", "OwnerId", "CreatedDate", "LastModifiedDate"],
  whereClause="Id IN ('001...', '001...', '001...')"
)
```

### 4. Propose the record to keep

Ask the user how to pick the main record in each group (for example the oldest, the most
recently modified, or the one with the most fields filled in), and which field values from the
duplicates should carry over. Show every group: the record kept, the records merged into it,
and the field values that change. Get the user's approval for the whole list before any merge.
Show large lists as a file or table rather than in the conversation.

### 5. Merge

Each merge keeps one main record and merges 1 or 2 others into it; Salesforce deletes those
and moves their related records to the main record. A group of more than 3 records needs
several merges into the same main record.

One group per call:

```
sobject_dml(
  operation="merge",
  sObject="Account",
  records=[{"Id": "001...main", "Phone": "+1 555 0100"}],
  recordIds=["001...dup1", "001...dup2"]
)
```

Up to 200 groups per call, when the schema has `mergeRequests`:

```
sobject_dml(
  operation="merge",
  sObject="Account",
  mergeRequests=[
    {"record": {"Id": "001...main1"}, "recordIds": ["001...dup1"]},
    {"record": {"Id": "001...main2", "Phone": "+1 555 0100"}, "recordIds": ["001...dup2", "001...dup3"]}
  ]
)
```

In one call, a record may be merged by only one entry and may not be the main record of
another entry; the same main record may repeat. Salesforce runs each entry as its own
transaction, so some can fail while others succeed. A group of more than 3 records can
therefore end up part-merged: the merges that succeeded deleted their records, and the others
did not.

### 6. Report and tidy up

Report the result of every merge, by group, and list the failures with their messages.

- **A group that needed one merge** and failed is left as it was; retry it on its own.
- **A part-merged group** must not be retried as first planned: the records already merged
  are gone, and a merge that names them fails. Re-read the group's records (step 3), then retry
  only the merges whose records all still exist.

The sets stay after their records are merged. Offer to delete only the sets whose merges all
succeeded; keep a set while any of its merges failed, so the group can be found again. Deleting
a set removes the set and its items, never the records themselves
([Knowledge article 000382358](https://help.salesforce.com/s/articleView?id=000382358&type=1)).
That is a delete, so ask first, then pass the `DuplicateRecordSetId` values from step 3:

```
sobject_dml(operation="delete", sObject="DuplicateRecordSet", recordIds=["SET_ID_1", "SET_ID_2"])
```
