# Cleanup — Remove All Test Artifacts

Run after all phases complete (or at any point to reset the org).

## Design Principles

1. **Pattern-based:** All queries use `LIKE 'CirraTest_%'` — no hardcoded IDs
2. **Idempotent:** Deleting zero matches is safe — queries that match nothing
   return empty results, and DML on an empty list is a no-op
3. **Dependency-ordered:** Children are deleted before parents to avoid
   relationship constraint errors
4. **Soft delete:** All deletes go to the Salesforce Recycle Bin by default.
   Salesforce may reject deleting a class that is referenced by a trigger —
   delete test classes first, then handlers, then triggers

---

## Step 1: Delete Test Data (Dependency Order)

Delete in this order to respect lookup/master-detail relationships:

### 1a. Delete Events

```
soql_query(sObject="Event", fields=["Id"], whereClause="Subject LIKE 'CirraTest_%'")
sobject_dml(operation="delete", sObject="Event", recordIds=[...ids...])
```

### 1b. Delete Tasks

```
soql_query(sObject="Task", fields=["Id"], whereClause="Subject LIKE 'CirraTest_%'")
sobject_dml(operation="delete", sObject="Task", recordIds=[...ids...])
```

### 1c. Delete Cases

```
soql_query(sObject="Case", fields=["Id"], whereClause="Subject LIKE 'CirraTest_%'")
sobject_dml(operation="delete", sObject="Case", recordIds=[...ids...])
```

### 1d. Delete Opportunities

```
soql_query(sObject="Opportunity", fields=["Id"], whereClause="Name LIKE 'CirraTest_%'")
sobject_dml(operation="delete", sObject="Opportunity", recordIds=[...ids...])
```

### 1e. Delete Contacts

```
soql_query(sObject="Contact", fields=["Id"], whereClause="LastName LIKE 'CirraTest_%' OR Account.Name LIKE 'CirraTest_%'")
sobject_dml(operation="delete", sObject="Contact", recordIds=[...ids...])
```

### 1f. Delete Leads

```
soql_query(sObject="Lead", fields=["Id"], whereClause="LastName LIKE 'CirraTest_%' OR Company LIKE 'CirraTest_%'")
sobject_dml(operation="delete", sObject="Lead", recordIds=[...ids...])
```

### 1g. Delete Accounts (parents last)

The 251 `CirraTest_Bulk_*` Accounts are left for Step 2: there are more of them
than `sobject_dml` handles in one call (~200) and than the `soql_query` default
`limit` (200) returns.

```
soql_query(sObject="Account", fields=["Id"], whereClause="Name LIKE 'CirraTest_%' AND (NOT Name LIKE 'CirraTest_Bulk_%')")
sobject_dml(operation="delete", sObject="Account", recordIds=[...ids...])
```

| Check                     | Expected                            | Result |
| ------------------------- | ----------------------------------- | ------ |
| All Events deleted        | 0 remaining with CirraTest\_ prefix |        |
| All Tasks deleted         | 0 remaining                         |        |
| All Cases deleted         | 0 remaining                         |        |
| All Opportunities deleted | 0 remaining                         |        |
| All Contacts deleted      | 0 remaining                         |        |
| All Leads deleted         | 0 remaining                         |        |
| All Accounts deleted      | 0 remaining (except 251 bulk)       |        |

---

## Step 2: Delete Bulk Test Data

Step 1g skipped the 251 bulk-insert Accounts. Delete them with the Bulk API:

```
bulk_query(sObject="Account", fields=["Id"], whereClause="Name LIKE 'CirraTest_Bulk_%'")
bulk_dml(operation="delete", sObject="Account", recordIds=[...ids...])
```

Then sweep the hierarchy and upsert Accounts. Step 1g already removed them, so
these normally match nothing:

```
soql_query(sObject="Account", fields=["Id"], whereClause="Name LIKE 'CirraTest_Hierarchy_%'")
sobject_dml(operation="delete", sObject="Account", recordIds=[...ids...])
```

```
soql_query(sObject="Account", fields=["Id"], whereClause="Name LIKE 'CirraTest_Upsert_%'")
sobject_dml(operation="delete", sObject="Account", recordIds=[...ids...])
```

| Check                      | Expected    | Result |
| -------------------------- | ----------- | ------ |
| Bulk accounts deleted      | 251 removed |        |
| Hierarchy accounts deleted | 0 remaining |        |
| Upsert accounts deleted    | 0 remaining |        |

---

## Step 3: Delete Flows

Delete flows before Apex since flows may reference Apex invocable methods.

```
metadata_delete(type="Flow", fullNames=[
  "CirraTest_Account_Before_Save",
  "CirraTest_Opp_After_Save_Task",
  "CirraTest_Case_Intake_Screen",
  "CirraTest_VIP_Contact_Tasks",
  "CirraTest_Stale_Opp_Cleanup",
  "CirraTest_Order_Event_Handler"
])
```

| Check               | Expected                      | Result |
| ------------------- | ----------------------------- | ------ |
| All 6 flows deleted | No CirraTest\_\* flows remain |        |

### Verify

```
metadata_list(type="Flow")
```

Filter for CirraTest\_ — expect zero results.

---

## Step 4: Delete LWC Components

```
metadata_delete(type="LightningComponentBundle", fullNames=[
  "c/cirraTestAccountDashboard",
  "c/cirraTestAccountForm",
  "c/cirraTestRecordSelector",
  "c/cirraTestConfirmModal",
  "c/cirraTestContactList"
])
```

| Check                    | Expected                         | Result |
| ------------------------ | -------------------------------- | ------ |
| All 5 components deleted | No cirraTest\* components remain |        |

### Verify

```
tooling_api_query(sObject="LightningComponentBundle", fields=["Id", "DeveloperName"], whereClause="DeveloperName LIKE 'cirraTest%'")
```

Expect zero results.

---

## Step 5: Delete Apex Classes and Triggers

Delete test classes first (they reference main classes), then main classes,
then triggers.

### 5a. Delete Test Classes

```
tooling_api_query(sObject="ApexClass", fields=["Id", "Name"], whereClause="Name LIKE 'CirraTest_%Test'")
```

For each: `tooling_api_dml(operation="delete", sObject="ApexClass", recordId="...")`

### 5b. Delete Main Classes

```
tooling_api_query(sObject="ApexClass", fields=["Id", "Name"], whereClause="Name LIKE 'CirraTest_%' OR Name LIKE 'TA_CirraTest_%'")
```

For each: `tooling_api_dml(operation="delete", sObject="ApexClass", recordId="...")`

### 5c. Delete Triggers

```
tooling_api_query(sObject="ApexTrigger", fields=["Id", "Name"], whereClause="Name LIKE 'CirraTest_%'")
```

For each: `tooling_api_dml(operation="delete", sObject="ApexTrigger", recordId="...")`

| Check                    | Expected    | Result |
| ------------------------ | ----------- | ------ |
| All test classes deleted | 0 remaining |        |
| All main classes deleted | 0 remaining |        |
| All triggers deleted     | 0 remaining |        |

### Verify

```
tooling_api_query(sObject="ApexClass", fields=["Id", "Name"], whereClause="Name LIKE 'CirraTest_%' OR Name LIKE 'TA_CirraTest_%'")
tooling_api_query(sObject="ApexTrigger", fields=["Id", "Name"], whereClause="Name LIKE 'CirraTest_%'")
```

Both expect zero results.

---

## Step 6: Delete the Test External ID Field

Step 1b.18 created `Account.CirraTest_Ext_Id__c`. A field delete without
`confirmDelete` deletes nothing and lists what uses the field, so make the
call twice: this cleanup script is the approval to delete it whatever uses it.

```
metadata_delete(type="CustomField", fullNames=["Account.CirraTest_Ext_Id__c"])
# -> DELETE_NOT_CONFIRMED, listing what uses the field (expect nothing outside CirraTest_ artifacts)
metadata_delete(type="CustomField", fullNames=["Account.CirraTest_Ext_Id__c"], confirmDelete=true)
```

Skip this step if `sobject_describe(sObject="Account")` does not list the field
(1b was skipped, or the field is already gone).

| Check                      | Expected                               | Result |
| -------------------------- | -------------------------------------- | ------ |
| First call deletes nothing | `DELETE_NOT_CONFIRMED` with usage list |        |
| Second call deletes field  | Success                                |        |
| Field gone                 | Not in `sobject_describe` result       |        |

---

## Step 7: Clean Up Audit Output

```bash
rm -rf ./audit_output/
```

| Check                          | Expected | Result |
| ------------------------------ | -------- | ------ |
| audit_output directory removed | Yes      |        |

---

## Step 8: Final Verification

Run a comprehensive check that nothing CirraTest\_\* remains.

```
soql_query(sObject="Account", fields=["COUNT(Id)"], whereClause="Name LIKE 'CirraTest_%'")
soql_query(sObject="Contact", fields=["COUNT(Id)"], whereClause="LastName LIKE 'CirraTest_%'")
soql_query(sObject="Opportunity", fields=["COUNT(Id)"], whereClause="Name LIKE 'CirraTest_%'")
soql_query(sObject="Case", fields=["COUNT(Id)"], whereClause="Subject LIKE 'CirraTest_%'")
soql_query(sObject="Lead", fields=["COUNT(Id)"], whereClause="LastName LIKE 'CirraTest_%'")
soql_query(sObject="Task", fields=["COUNT(Id)"], whereClause="Subject LIKE 'CirraTest_%'")
soql_query(sObject="Event", fields=["COUNT(Id)"], whereClause="Subject LIKE 'CirraTest_%'")
tooling_api_query(sObject="ApexClass", fields=["Id", "Name"], whereClause="Name LIKE 'CirraTest_%' OR Name LIKE 'TA_CirraTest_%'")
tooling_api_query(sObject="ApexTrigger", fields=["Id", "Name"], whereClause="Name LIKE 'CirraTest_%'")
metadata_list(type="Flow")  -- filter for CirraTest_
tooling_api_query(sObject="LightningComponentBundle", fields=["Id", "DeveloperName"], whereClause="DeveloperName LIKE 'cirraTest%'")
tooling_api_query(sObject="CustomField", fields=["Id", "DeveloperName"], whereClause="DeveloperName = 'CirraTest_Ext_Id' AND EntityDefinition.QualifiedApiName = 'Account'")
```

| Object      | Expected Count | Actual Count | Clean? |
| ----------- | -------------- | ------------ | ------ |
| Account     | 0              |              |        |
| Contact     | 0              |              |        |
| Opportunity | 0              |              |        |
| Case        | 0              |              |        |
| Lead        | 0              |              |        |
| Task        | 0              |              |        |
| Event       | 0              |              |        |
| ApexClass   | 0              |              |        |
| ApexTrigger | 0              |              |        |
| Flow        | 0              |              |        |
| LWC         | 0              |              |        |
| CustomField | 0              |              |        |

---

## Cleanup Summary

| Category                | Items Removed                                                 |
| ----------------------- | ------------------------------------------------------------- |
| Data records            | ~400+ (Accounts, Contacts, Opps, Cases, Leads, Tasks, Events) |
| Apex classes + triggers | ~11                                                           |
| Flows                   | 6                                                             |
| LWC components          | 5                                                             |
| Custom fields           | 1 (`Account.CirraTest_Ext_Id__c`)                             |
| Audit output files      | 3 reports + intermediates                                     |
| **Total artifacts**     | **~425+**                                                     |
