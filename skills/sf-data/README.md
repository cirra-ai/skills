# sf-data

Salesforce data and SOQL expert skill for AI coding tools. Build, optimize, and execute SOQL queries, manage data operations, generate test data, and validate operations via the Cirra AI MCP Server.

> **Note**: This skill covers all SOQL and data operation capabilities. Use `/sf-data` for any data-related work — querying, DML, validation, and object discovery.

## Features

- **Natural Language to SOQL**: Convert plain English requests to optimized queries
- **SOQL Query Building & Review**: Build, optimize, and validate queries — with or without executing them
- **Query Optimization**: Analyze selectivity, indexing, and performance
- **Relationship Queries**: Parent-child, child-parent, polymorphic, semi-joins, anti-joins
- **Aggregate Functions**: COUNT, SUM, AVG, MIN, MAX with GROUP BY
- **CRUD Operations**: Create, read, update, delete records via Cirra AI MCP Server
- **Bulk Operations (Bulk API 2.0)**: `bulk_dml` for loads, mass updates, deletes and CSV uploads beyond 200 records; `bulk_query` for exports of thousands of rows
- **Chatter with @mentions**: `chatter_write` posts on a record's, user's or group's feed, or comments on a post, and notifies the people it mentions
- **Test Data Seeding**: Seed records through `sobject_dml`/`bulk_dml`; Apex factory templates for sf-apex test classes (Cirra cannot run anonymous Apex)
- **Record Tracking & Cleanup**: Cleanup queries and delete-order guidance
- **Pre-Flight Validation**: Lightweight pass/fail checks for data operations (PII detection, missing params, syntax errors)

## Installation

For full installation instructions (various AI tools), see the [root README](../../../../README.md).

## Usage

#### Installation

Invoke the unified skill:

```
/sf-data
/sf-data query SELECT Id FROM Account LIMIT 10
/sf-data insert Account records
/sf-data bulk insert Account from accounts.csv
/sf-data export Opportunity closed this year
```

#### In other tools

Invoke the skill:

```
Skill: sf-data
Request: "Create 251 test Account records with varying Industries for trigger testing in my dev sandbox"
```

### Common Operations

| Operation        | Example Request                                                                        |
| ---------------- | -------------------------------------------------------------------------------------- |
| Build Query      | "Write a SOQL query to get accounts with their contacts"                               |
| Optimize Query   | "Optimize this SOQL query for performance"                                             |
| Natural Language | "Who are our top 10 customers by revenue?"                                             |
| Execute Query    | "Query all Accounts with related Contacts"                                             |
| Create           | "Create 10 test Opportunities at various stages"                                       |
| Bulk Insert      | "Insert 500 accounts from accounts.csv" (`bulk_dml` CSV upload)                        |
| Bulk Export      | "Export all Contacts with their Account name" (`bulk_query`)                           |
| Update           | "Update Account 001xxx with new Industry"                                              |
| Bulk Update      | "Set Region to EMEA on every Contact in the Netherlands" (`bulk_dml` update by filter) |
| Delete           | "Delete all test records with Name LIKE 'Test%'"                                       |
| Chatter          | "Post on the Acme account asking Dana Lee to review the renewal" (`chatter_write`)     |
| Cleanup          | "Generate cleanup queries for all records created today"                               |

## Execution Modes

Every query and DML call goes through the Cirra AI MCP Server in every mode —
no mode is "faster" for data. The mode only changes what happens around the
call: whether large results can be downloaded to disk and post-processed, or
must be paged in context.

| Mode                      | When                                              | What it adds for sf-data                                              |
| ------------------------- | ------------------------------------------------- | --------------------------------------------------------------------- |
| `sfdx-repo`               | Working directory is an SFDX project              | Filesystem + code execution; local metadata for context               |
| `cli`                     | Salesforce CLI installed and authed               | Filesystem + code execution                                           |
| `mcp-plus-code-execution` | MCP + filesystem + code execution (Cowork, Codex) | Download `artifactAccess.downloadUrl`, write exports/CSVs             |
| `mcp-core`                | MCP only, no filesystem (chat interfaces)         | Page large results with `fetch_more`; CSV loads via `bulk_dml` upload |

See `references/execution-modes.md` and `references/mcp-pagination.md`.

## Related Skills

| Skill          | When to Use                                              |
| -------------- | -------------------------------------------------------- |
| sf-apex        | Create and validate Apex code, triggers, test classes    |
| sf-flow        | Create and validate Salesforce Flows                     |
| sf-metadata    | Describe objects, fields, permission sets, profiles etc. |
| sf-permissions | Permission analysis queries                              |
| sf-diagram     | Visualize query results as diagrams                      |

## Validation

This skill includes validation scripts that check SOQL queries and data operations for common issues like unbounded queries, hardcoded IDs, non-indexed filter fields, and missing LIMIT clauses. See the [For Contributors](#for-contributors) section for details on the available scripts and hook integration.

## Requirements

- An AI coding tool with skill/plugin support
- Cirra AI MCP Server
- Target Salesforce org

## Cirra AI MCP Tools — for developers

> This section is for Salesforce developers building integrations. Admins can skip it.

Authoritative signatures: `../../shared/references/cirra-mcp-tools.md`.

| Operation             | MCP Tool                                                                                                                          |
| --------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| Query                 | `soql_query(sObject="Account", fields=["Id", "Name"], whereClause="Id != null", limit=200)`                                       |
| Create                | `sobject_dml(operation="insert", sObject="Account", records=[...])`                                                               |
| Update                | `sobject_dml(operation="update", sObject="Account", records=[{"Id": "...", ...}])`                                                |
| Delete                | `sobject_dml(operation="delete", sObject="Account", recordIds=["...", "..."])`                                                    |
| Upsert                | `sobject_dml(operation="upsert", sObject="Account", externalIdField="ExternalId__c", records=[...])`                              |
| Bulk DML              | `bulk_dml(operation="insert", sObject="Account", records=[...])` — omit `records` to open a CSV-upload job                        |
| Bulk update by filter | `bulk_dml(operation="update", sObject="Account", whereClause="...", set={...})` previews the count; add `expectedCount` to run it |
| Bulk export           | `bulk_query(sObject="Contact", fields=["Id", "Name", "Account.Name"])`                                                            |
| Chatter post          | `chatter_write(operation="create_post", subjectId="001...", message="Please review, @[005...].")`                                 |
| Describe              | `sobject_describe(sObject="Account")`                                                                                             |
| Tooling               | `tooling_api_query(sObject="CustomField", fields=["Id", "DeveloperName"], whereClause="TableEnumOrId='Account'")`                 |

`sobject_dml` takes up to 200 records per call; `bulk_dml`/`bulk_query` are Bulk API 2.0
jobs that wait 90 s and then return a `jobId` to re-poll; `job_abort` cancels a running job.

## For Contributors

### Validation Scripts

This skill ships Python validation scripts in `scripts/` for SOQL and data operation validation. These are available for manual use and can be integrated with plugin hooks.

| Script                       | Purpose                                                        |
| ---------------------------- | -------------------------------------------------------------- |
| `soql_validator.py`          | SOQL syntax validation, selectivity checks, optimization hints |
| `validate_data_operation.py` | 130-point data operation scoring across 7 categories           |
| `mcp_validator.py`           | MCP parameter validation (Tier 1 data, Tier 2 code)            |
| `mcp_validator_cli.py`       | CLI wrapper for manual pre-flight checks                       |
| `post-write-validate.py`     | Post-write hook for local file validation                      |

### SOQL Validator Checks

For `.soql` and `.apex` files containing SOQL, `soql_validator.py` checks:

| Check                    | What it catches                                                |
| ------------------------ | -------------------------------------------------------------- |
| Syntax errors            | Malformed SOQL                                                 |
| Missing WHERE            | Unbounded queries on large objects                             |
| Missing LIMIT            | Queries without limits that could hit governor limits          |
| Hardcoded IDs            | `WHERE Id = '001...'` — brittle, breaks on org refresh         |
| Non-indexed fields       | WHERE on non-indexed fields causing full table scans           |
| Optimization suggestions | SELECT \* patterns, missing ORDER BY, relationship query hints |

### Manual MCP pre-flight

Validate a data operation payload before calling the MCP tool:

```bash
echo '{"tool":"soql_query","params":{"sObject":"Account","fields":["Id","Name"],"whereClause":"Industry = '\''Technology'\''"}}' \
  | python scripts/mcp_validator_cli.py --format report
```

## License

MIT License — see [LICENSE](LICENSE) for details.

This plugin is designed for use with Cirra AI, a commercial product developed by Cirra AI, Inc. The plugin and its contents are provided independently and are not part of the Cirra AI product itself. Use of Cirra AI is subject to its own separate terms and conditions.

For credits see [CREDITS](CREDITS.md)
