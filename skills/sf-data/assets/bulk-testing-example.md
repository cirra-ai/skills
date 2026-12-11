# Bulk Testing Example

Testing Apex triggers and flows with bulk data operations.

## Scenario

Test an Account trigger that:

- Fires on insert with 200+ records
- Updates a custom field based on Industry
- Creates a related Task for high-value accounts

## Why 201 Records?

Salesforce processes triggers in batches of 200. Testing with 201+ records ensures:

- Trigger handles batch boundaries
- No governor limit violations in loops
- SOQL/DML operations are bulkified

## Method 1: Bulk API job (`bulk_dml`)

More than 200 records → one Bulk API 2.0 job. Triggers still fire per
200-record chunk, so the boundary is crossed. Ask for approval first.

```
bulk_dml(
  operation="insert",
  sObject="Account",
  records=[
    {"Name": "BulkTest Account 1", "Industry": "Technology", "AnnualRevenue": 1000000},
    {"Name": "BulkTest Account 2", "Industry": "Healthcare", "AnnualRevenue": 2000000},
    // ... 251 rows, Industry rotating through 5 values
  ]
)
```

If the job is still running after 90 s the response carries a `jobId`;
call `bulk_dml(jobId="...")` to wait again. Failed rows come back with
their Salesforce error.

Alternative for exactly 201-251 rows when you want synchronous per-record
results: two `sobject_dml(operation="insert", ...)` calls (200 + rest).

## Method 2: Apex factory in a test class (sf-apex)

Cirra cannot run anonymous Apex. This script only runs inside a deployed
test class created with **sf-apex** and executed with `run_tests`:

```apex
// Inside an @isTest method: create 251 Accounts to test trigger bulkification
List<Account> accounts = new List<Account>();

List<String> industries = new List<String>{
    'Technology', 'Healthcare', 'Finance', 'Manufacturing', 'Retail'
};

for (Integer i = 0; i < 251; i++) {
    accounts.add(new Account(
        Name = 'BulkTest Account ' + i,
        Industry = industries[Math.mod(i, industries.size())],
        AnnualRevenue = Math.round(Math.random() * 10000000)
    ));
}

// Single DML - triggers fire in batches of 200
insert accounts;

System.debug('Created ' + accounts.size() + ' accounts');
System.debug('SOQL Queries Used: ' + Limits.getQueries() + '/' + Limits.getLimitQueries());
System.debug('DML Statements: ' + Limits.getDmlStatements() + '/' + Limits.getLimitDmlStatements());
```

Run it:

```
run_tests(tests=[{"className": "AccountTriggerBulkTest"}])
```

## Method 3: CSV upload (file never passes through the LLM)

### Create CSV File

```csv
Name,Industry,AnnualRevenue
BulkTest Account 1,Technology,1000000
BulkTest Account 2,Healthcare,2000000
BulkTest Account 3,Finance,5000000
... (251 rows)
```

### Open the job and let the user upload

```
# Confirm header = field API names first
sobject_describe(sObject="Account")

# Open an ingest job with no records: the response returns an upload control
bulk_dml(operation="insert", sObject="Account")

# After the user uploads, wait for the result
bulk_dml(jobId="<jobId from the previous response>")
```

## Method 4: Parent/child hierarchy

For hierarchical test data with relationships:

```json
{
  "records": [
    {
      "attributes": { "type": "Account", "referenceId": "AccountRef1" },
      "Name": "BulkTest Parent 1",
      "Industry": "Technology",
      "Contacts": {
        "records": [
          {
            "attributes": { "type": "Contact" },
            "FirstName": "Test",
            "LastName": "Contact 1"
          }
        ]
      }
    }
  ]
}
```

The MCP tools do not accept a nested tree. Insert parents first, then
children with the returned parent IDs:

```
# Insert parent records first
sobject_dml(
  operation="insert",
  sObject="Account",
  records=[{"Name": "BulkTest Parent 1", "Industry": "Technology"}]
)

# Then insert related Contacts using the returned Account IDs
sobject_dml(
  operation="insert",
  sObject="Contact",
  records=[{"FirstName": "Test", "LastName": "Contact 1", "AccountId": "<returned_account_id>"}]
)
```

## Verify Trigger Executed Correctly

### Check Trigger Results

```
soql_query(
  sObject="Account",
  fields=["Id", "Name", "Industry", "Custom_Field__c"],
  whereClause="Name LIKE 'BulkTest%'",
  limit=10
)
```

### Check Related Tasks Created

```
soql_query(
  sObject="Task",
  fields=["Id", "Subject", "WhatId", "What.Name"],
  whereClause="What.Name LIKE 'BulkTest%'"
)
```

### Count Records

```
soql_query(
  sObject="Account",
  fields=["COUNT(Id) total"],
  whereClause="Name LIKE 'BulkTest%'"
)
```

## Test Bulk Update

Via MCP, when every record gets the same value: an update by filter. Preview
with `bulk_dml(operation="update", sObject="Account", whereClause="Name LIKE 'BulkTest%'", set={"Description": "Bulk updated"})`,
then run the same call with `expectedCount` set to the count the user approved.
For a different value per record, `bulk_query` the IDs and pass
`records=[{"Id": ..., "Description": ...}, ...]`. Inside a test class:

```apex
// Update all test records - triggers fire again
List<Account> accounts = [
    SELECT Id, Name, Industry
    FROM Account
    WHERE Name LIKE 'BulkTest%'
];

for (Account acc : accounts) {
    acc.Description = 'Bulk updated on ' + DateTime.now();
}

update accounts;

System.debug('Updated ' + accounts.size() + ' accounts');
```

## Test Bulk Delete

Via MCP: query the IDs (children first), then `bulk_dml(operation="delete", sObject=..., recordIds=[...])`
— or `sobject_dml` with `recordIds` for 200 or fewer. Inside a test class:

```apex
// Delete in reverse order (children first)
List<Task> tasks = [SELECT Id FROM Task WHERE What.Name LIKE 'BulkTest%'];
delete tasks;

List<Contact> contacts = [SELECT Id FROM Contact WHERE Account.Name LIKE 'BulkTest%'];
delete contacts;

List<Account> accounts = [SELECT Id FROM Account WHERE Name LIKE 'BulkTest%'];
delete accounts;

System.debug('Cleanup complete');
```

## Governor Limits Monitoring

```apex
// Add to your test class to monitor limits
System.debug('=== GOVERNOR LIMITS ===');
System.debug('SOQL: ' + Limits.getQueries() + '/' + Limits.getLimitQueries());
System.debug('DML Statements: ' + Limits.getDmlStatements() + '/' + Limits.getLimitDmlStatements());
System.debug('DML Rows: ' + Limits.getDmlRows() + '/' + Limits.getLimitDmlRows());
System.debug('CPU Time: ' + Limits.getCpuTime() + 'ms/' + Limits.getLimitCpuTime() + 'ms');
System.debug('Heap: ' + Limits.getHeapSize() + '/' + Limits.getLimitHeapSize());
```

## Validation Score

```
Score: 128/130 ⭐⭐⭐⭐⭐ Excellent
├─ Query Efficiency: 25/25 (bulk queries)
├─ Bulk Safety: 25/25 (251 records, limits monitored)
├─ Data Integrity: 20/20 (valid field values)
├─ Security & FLS: 20/20 (no sensitive data)
├─ Test Patterns: 15/15 (201+ records, variations)
├─ Cleanup & Isolation: 13/15 (cleanup script provided)
└─ Documentation: 10/10 (fully documented)
```

## Common Issues

| Issue              | Cause            | Solution                         |
| ------------------ | ---------------- | -------------------------------- |
| `SOQL 101`         | Query in loop    | Use Map or Set for bulk queries  |
| `DML 151`          | DML in loop      | Collect records, single DML      |
| `CPU timeout`      | Complex logic    | Optimize loops, async processing |
| `Too many records` | >10,000 DML rows | Use `bulk_dml` or Batch Apex     |
