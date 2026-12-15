# Salesforce Flow XML Metadata Gotchas

Critical XML metadata constraints and known issues when deploying flows via Metadata API.

## storeOutputAutomatically in System-Mode Flows

`storeOutputAutomatically="true"` is the default and is the right choice for user-mode flows — FLS still limits what the running user can read. The rule this skill applies everywhere: **keep `true`; set `false` with explicit `queriedFields` only when the flow runs in system mode AND the object carries sensitive fields.**

### Why system mode is different

1. **Data Leak**: `runInMode` = `SystemMode*` bypasses FLS, so sensitive fields (SSN, salary, etc.) are fetched and can surface in screens, emails or logs
2. **Performance**: Large objects with many fields impact query performance
3. **Screen Flow Exposure**: In system-mode screen flows, external users could see all data

### Recommended Pattern (system mode + sensitive fields)

**Specify only the fields you need:**

```xml
<recordLookups>
    <name>Get_Account</name>
    <!-- Specify exact fields needed -->
    <queriedFields>Id</queriedFields>
    <queriedFields>Name</queriedFields>
    <queriedFields>Industry</queriedFields>
    <!-- Store in explicit variable -->
    <outputReference>rec_Account</outputReference>
</recordLookups>
```

**Avoid in system-mode flows with sensitive fields** (fine elsewhere):

```xml
<recordLookups>
    <name>Get_Account</name>
    <!-- Retrieves ALL fields regardless of FLS when runInMode is SystemMode* -->
    <storeOutputAutomatically>true</storeOutputAutomatically>
</recordLookups>
```

---

## Relationship Fields Not Supported in recordLookups (CRITICAL)

**⚠️ DEPLOYMENT BLOCKER**: Flow's Get Records (recordLookups) CANNOT query parent relationship fields.

### What Doesn't Work

```xml
<!-- ❌ THIS WILL FAIL DEPLOYMENT -->
<recordLookups>
    <name>Get_User</name>
    <object>User</object>
    <queriedFields>Id</queriedFields>
    <queriedFields>Name</queriedFields>
    <queriedFields>Manager.Name</queriedFields>  <!-- FAILS! -->
</recordLookups>
```

**Error**: `field integrity exception: unknown (The field "Manager.Name" for the object "User" doesn't exist.)`

### Why It Fails

- Flow's recordLookups only supports direct fields on the queried object
- Parent relationship traversal (dot notation like `Parent.Field`) is NOT supported
- This is different from SOQL in Apex which supports relationship queries

### Fields That WON'T Work

| Object      | Invalid Field         | Error                             |
| ----------- | --------------------- | --------------------------------- |
| User        | `Manager.Name`        | Manager.Name doesn't exist        |
| Contact     | `Account.Name`        | Account.Name doesn't exist        |
| Case        | `Account.Owner.Email` | Account.Owner.Email doesn't exist |
| Opportunity | `Account.Industry`    | Account.Industry doesn't exist    |

### Correct Solution: Two-Step Query

```xml
<!-- Step 1: Get the child record with lookup ID -->
<recordLookups>
    <name>Get_User</name>
    <object>User</object>
    <queriedFields>Id</queriedFields>
    <queriedFields>Name</queriedFields>
    <queriedFields>ManagerId</queriedFields>  <!-- ✅ Get the ID only -->
    <outputReference>rec_User</outputReference>
</recordLookups>

<!-- Step 2: Query parent record using the lookup ID -->
<recordLookups>
    <name>Get_Manager</name>
    <object>User</object>
    <filters>
        <field>Id</field>
        <operator>EqualTo</operator>
        <value>
            <elementReference>rec_User.ManagerId</elementReference>
        </value>
    </filters>
    <queriedFields>Id</queriedFields>
    <queriedFields>Name</queriedFields>
    <outputReference>rec_Manager</outputReference>
</recordLookups>
```

### Flow Routing

Ensure your flow checks for null before using the parent record:

```xml
<decisions>
    <name>Check_Manager_Exists</name>
    <rules>
        <conditions>
            <leftValueReference>rec_Manager</leftValueReference>
            <operator>IsNull</operator>
            <rightValue><booleanValue>false</booleanValue></rightValue>
        </conditions>
    </rules>
</decisions>
```

---

## Compound Fields Cannot Be Used in Formulas (CRITICAL)

**⚠️ DEPLOYMENT BLOCKER**: Salesforce compound fields can't be referenced in a
formula expression except inside `ISBLANK`, `ISNULL`, or `ISCHANGED`. The most
common offender is the person **`Name`** field on Contact and Lead.

**Compound fields**: person `Name` (Contact, Lead, person accounts), Address
fields (`BillingAddress`, `ShippingAddress`, `MailingAddress`, `OtherAddress`,
`Address`), and Geolocation fields.

### What Doesn't Work

```xml
<!-- ❌ THIS WILL FAIL — Contact.Name is a compound field -->
<formulas>
    <name>Full_Name</name>
    <dataType>String</dataType>
    <expression>"Hello " &amp; {!$Record.Name}</expression>
</formulas>
```

**Error**: The formula is rejected at save/deploy — surfaced by the agent as
_"Contact formulas can't use the compound Name — using First/Last instead."_

### Why It Fails

- A compound field groups several primitive components (Name = Salutation +
  FirstName + MiddleName + LastName + Suffix; Address = Street + City + State +
  PostalCode + Country + geocode).
- The formula engine supports only `ISBLANK`, `ISCHANGED`, and `ISNULL` on
  compound fields — **not** concatenation (`&`, `+`), `TEXT()`, `CASE()`,
  `BLANKVALUE()`, `PRIORVALUE()`, or comparison operators.
- Source: [Compound Field Considerations and Limitations](https://developer.salesforce.com/docs/atlas.en-us.object_reference.meta/object_reference/compound_fields_limitations.htm)

### What Works — Reference the Component Fields

```xml
<!-- ✅ CORRECT — build the name from FirstName / LastName -->
<formulas>
    <name>Full_Name</name>
    <dataType>String</dataType>
    <expression>"Hello " &amp; {!$Record.FirstName} &amp; " " &amp; {!$Record.LastName}</expression>
</formulas>
```

### Compound Field → Component Field Cheat Sheet

| Object         | Compound field    | Use these components instead                                                          |
| -------------- | ----------------- | ------------------------------------------------------------------------------------- |
| Contact, Lead  | `Name`            | `FirstName`, `LastName`, `Salutation`                                                 |
| Contact        | `MailingAddress`  | `MailingStreet`, `MailingCity`, `MailingState`, `MailingPostalCode`, `MailingCountry` |
| Contact        | `OtherAddress`    | `OtherStreet`, `OtherCity`, `OtherState`, …                                           |
| Account        | `BillingAddress`  | `BillingStreet`, `BillingCity`, `BillingState`, …                                     |
| Account        | `ShippingAddress` | `ShippingStreet`, `ShippingCity`, `ShippingState`, …                                  |
| Lead           | `Address`         | `Street`, `City`, `State`, `PostalCode`, `Country`                                    |
| _(custom geo)_ | `Location__c`     | `Location__Latitude__s`, `Location__Longitude__s`                                     |

### Not Compound — Safe in Formulas

- **`Account.Name`, `Opportunity.Name`, `Case.Subject`** and similar standard
  text fields are **plain text**, not compound — use them freely.
- `ISBLANK({!$Record.MailingAddress})` and `ISCHANGED({!$Record.Name})` are
  **allowed** (those three functions are the exception).

The flow validator (`validate_flow.py`) flags compound-field misuse in formulas
as a **CRITICAL** issue. It resolves the object of every `{!ref.Field}` merge
field (via `$Record`, SObject variables, and Get Records outputs), so plain-text
`Name` fields on other objects are never false-flagged.

---

## $Record vs $Record\_\_c Confusion (Record-Triggered Flows)

**⚠️ COMMON MISTAKE**: Confusing Flow's `$Record` with Process Builder's `$Record__c`.

### What's the Difference?

| Variable     | Context                 | Usage                                  |
| ------------ | ----------------------- | -------------------------------------- |
| `$Record`    | Flow (Record-Triggered) | Single record that triggered the flow  |
| `$Record__c` | Process Builder         | Collection of records in trigger batch |

### The Mistake

Trying to create a loop over `$Record__c` in a Flow:

```xml
<!-- ❌ THIS DOES NOT EXIST IN FLOWS -->
<loops>
    <collectionReference>$Record__c</collectionReference>  <!-- INVALID! -->
</loops>
```

### Why This Happens

- Process Builder used `$Record__c` to represent the batch of triggering records
- Developers migrating from Process Builder assume Flows work the same way
- In Flows, `$Record` is always a **single record**, not a collection
- The platform handles bulk batching automatically

### Correct Approach in Record-Triggered Flows

**Use `$Record` directly without loops:**

```xml
<!-- ✅ CORRECT: Direct access to triggered record -->
<decisions>
    <conditions>
        <leftValueReference>$Record.StageName</leftValueReference>
        <operator>EqualTo</operator>
        <rightValue><stringValue>Closed Won</stringValue></rightValue>
    </conditions>
</decisions>

<!-- ✅ Build task using $Record fields -->
<assignments>
    <assignmentItems>
        <assignToReference>rec_Task.WhatId</assignToReference>
        <value><elementReference>$Record.Id</elementReference></value>
    </assignmentItems>
</assignments>
```

### When You DO Need Loops

Only when processing **related records**, not the triggered record:

```xml
<!-- ✅ CORRECT: Loop over RELATED records -->
<recordLookups>
    <filters>
        <field>AccountId</field>
        <value><elementReference>$Record.AccountId</elementReference></value>
    </filters>
    <outputReference>col_RelatedContacts</outputReference>
</recordLookups>

<loops>
    <collectionReference>col_RelatedContacts</collectionReference>  <!-- ✅ Valid -->
</loops>
```

---

## recordLookups Conflicts

**NEVER use both** `<storeOutputAutomatically>` AND `<outputReference>` together.

**Choose ONE approach:**

```xml
<!-- Option 1: Auto-store (creates variable automatically) - NOT RECOMMENDED -->
<storeOutputAutomatically>true</storeOutputAutomatically>

<!-- Option 2: Explicit variable - RECOMMENDED -->
<outputReference>rec_AccountRecord</outputReference>
```

## Element Ordering in recordLookups

Elements must follow this order:

1. `<name>` 2. `<label>` 3. `<locationX>` 4. `<locationY>` 5. `<assignNullValuesIfNoRecordsFound>` 6. `<connector>` 7. `<filterLogic>` 8. `<filters>` 9. `<getFirstRecordOnly>` 10. `<object>` 11. `<outputReference>` OR `<storeOutputAutomatically>` 12. `<queriedFields>`

## Transform Element

**Recommendation**: Create Transform elements in Flow Builder UI, then deploy - do NOT hand-write.

Issues with hand-written Transform:

- Complex nested XML structure with strict ordering
- `inputReference` placement varies by context
- Multiple conflicting rules in Metadata API

## Subflow Calling Limitation (Metadata API Constraint)

**Record-triggered flows (`processType="AutoLaunchedFlow"`) CANNOT call subflows via XML deployment.**

**Root Cause**: Salesforce Metadata API does not support the "flow" action type for AutoLaunchedFlow process types.

**Valid action types for AutoLaunchedFlow**: apex, chatterPost, emailAlert, emailSimple, and platform-specific actions - but NOT "flow".

**Error message**: "You can't use the Flows action type in flows with the Autolaunched Flow process type"

**Screen Flows (`processType="Flow"`) CAN call subflows** successfully via XML deployment.

**UI vs XML**: Flow Builder UI may use different internal mechanisms - UI capabilities may differ from direct XML deployment.

### Recommended Solution for Record-Triggered Flows

Use **inline orchestration** instead of subflows:

1. Organize logic into clear sections with descriptive element naming
2. Pattern: `Decision_CheckCriteria` → `Assignment_SetFields` → `Create_Record`
3. Add XML comments to delineate sections: `<!-- Section 1: Contact Creation -->`

**Benefits**: Single atomic flow, no deployment dependencies, full execution control.

**Reference**: [Salesforce Help Article 000396957](https://help.salesforce.com/s/articleView?id=000396957&type=1)

## Subflow Elements Cannot Have a faultConnector (CRITICAL)

**⚠️ DEPLOYMENT BLOCKER**: A `<subflows>` element does **not** accept a
`<faultConnector>`. A subflow handles its own faults internally; adding a fault
path to the subflow call fails deployment.

### What Doesn't Work

```xml
<!-- ❌ THIS WILL FAIL — FlowSubflow has no faultConnector -->
<subflows>
    <name>Call_Child</name>
    <label>Call Child</label>
    <flowName>Child_Flow</flowName>
    <faultConnector>
        <targetReference>Handle_Error</targetReference>  <!-- INVALID -->
    </faultConnector>
</subflows>
```

### What Works

```xml
<!-- ✅ CORRECT — no faultConnector on the subflow call -->
<subflows>
    <name>Call_Child</name>
    <label>Call Child</label>
    <flowName>Child_Flow</flowName>
    <connector>
        <targetReference>Next_Element</targetReference>
    </connector>
</subflows>
```

Handle errors **inside** the child flow (fault paths on its own DML/actions),
or return a status output variable from the child and branch on it in the
parent with a Decision. `FlowSubflow` valid properties: `connector`,
`flowName`, `inputAssignments`, `outputAssignments`, `storeOutputAutomatically`.

## Picklist Choice Sets Must Not Carry Record-Mode Properties (CRITICAL)

**⚠️ DEPLOYMENT BLOCKER**: A `<dynamicChoiceSets>` is either **record-based**
(`object` + `displayField` + `valueField` + `filters`) **or** **picklist-based**
(`picklistObject` + `picklistField`). A picklist choice set that also carries
`object` (even an empty `<object/>`), `displayField`, or `filters` is rejected
by Salesforce.

### What Doesn't Work

```xml
<!-- ❌ THIS WILL FAIL — picklist choice set with a stray empty <object/> -->
<dynamicChoiceSets>
    <name>CS_Origin</name>
    <dataType>String</dataType>
    <object></object>              <!-- REMOVE -->
    <displayField>Name</displayField>  <!-- REMOVE -->
    <picklistField>Origin</picklistField>
    <picklistObject>Case</picklistObject>
</dynamicChoiceSets>
```

### What Works

```xml
<!-- ✅ CORRECT — picklist mode carries only picklistObject/picklistField -->
<dynamicChoiceSets>
    <name>CS_Origin</name>
    <dataType>String</dataType>
    <picklistField>Origin</picklistField>
    <picklistObject>Case</picklistObject>
</dynamicChoiceSets>
```

Common offenders seen in generated flows: `CS_Origin`, `CS_Range`, `CS_SLA`.
Strip `object`, `displayField`, and `filters` from any picklist-type choice
set. The flow validator flags this as a CRITICAL issue.

**Cirra `metadata_read` / `metadata_update` `patch` inject these empty fields.**
A read-back of a valid picklist choice set returns `"object": ""` and
`"displayField": ""`. Redeploying that payload (or applying a JSON Patch that
re-fetches the object server-side) fails. Author full-object Flow updates
fresh; never round-trip a raw read-back. See SKILL.md Lesson 4 / 4.5.

## Updating an Active Flow Requires `upsert=True` (CRITICAL)

**⚠️ DEPLOYMENT BLOCKER**: When the flow's latest version is **Active**, a plain
`metadata_update` fails with _"active can't be overwritten."_ You cannot
overwrite an active version in place.

```
# ❌ Fails when latest version is Active (a plain update, upsert=False):
metadata_update(type="Flow", metadata=[{...}], upsert=False)

# ✅ Creates a NEW version instead of overwriting the active one:
metadata_update(type="Flow", metadata=[{...}], upsert=True)
```

Keep the same `fullName` — Salesforce manages version numbers automatically.
In production, deploy the new version as `status: Draft` and ask the user to
activate it manually.

## Fault Connectors Cannot Self-Reference (CRITICAL)

**⚠️ DEPLOYMENT BLOCKER**: An element CANNOT have a fault connector pointing to itself.

### What Doesn't Work

```xml
<!-- ❌ THIS WILL FAIL DEPLOYMENT -->
<recordUpdates>
    <name>Update_Account</name>
    <label>Update Account</label>
    <connector>
        <targetReference>Next_Element</targetReference>
    </connector>
    <faultConnector>
        <targetReference>Update_Account</targetReference>  <!-- FAILS! Self-reference -->
    </faultConnector>
    <!-- ... -->
</recordUpdates>
```

**Error**: `The element "Update_Account" cannot be connected to itself.`

### Why This Matters

- Self-referencing fault connectors would create infinite loops on failure
- Salesforce validates this during deployment and blocks it
- This applies to ALL connector types (faultConnector, connector, nextValueConnector, etc.)

### Correct Fault Handling Patterns

**Option 1: Route to dedicated error handler:**

```xml
<recordUpdates>
    <name>Update_Account</name>
    <faultConnector>
        <targetReference>Handle_Update_Error</targetReference>  <!-- ✅ Different element -->
    </faultConnector>
</recordUpdates>

<assignments>
    <name>Handle_Update_Error</name>
    <!-- Log error, set flag, etc. -->
</assignments>
```

**Option 2: Route to error logging assignment:**

```xml
<recordUpdates>
    <name>Update_Account</name>
    <faultConnector>
        <targetReference>Log_Error_And_Continue</targetReference>  <!-- ✅ -->
    </faultConnector>
</recordUpdates>
```

**Option 3: Omit fault connector (flow will terminate on error):**

```xml
<recordUpdates>
    <name>Update_Account</name>
    <connector>
        <targetReference>Next_Element</targetReference>
    </connector>
    <!-- No faultConnector - flow terminates on failure -->
</recordUpdates>
```

### Best Practice

- Always route fault connectors to a dedicated error handling element
- Use an assignment to capture `{!$Flow.FaultMessage}` before logging
- Consider whether the flow should continue or terminate on failure

---

## Root-Level Element Ordering (CRITICAL)

Salesforce Metadata API requires **strict alphabetical ordering** at root level.

### Complete Element Type List (Alphabetical Order)

All elements of the same type MUST be grouped together. You CANNOT have elements of one type scattered across the file.

```
1.  <apiVersion>
2.  <assignments>         ← ALL assignments together
3.  <constants>
4.  <decisions>           ← ALL decisions together
5.  <description>
6.  <environments>
7.  <formulas>
8.  <interviewLabel>
9.  <label>
10. <loops>               ← ALL loops together
11. <processMetadataValues>
12. <processType>
13. <recordCreates>       ← ALL recordCreates together
14. <recordDeletes>       ← ALL recordDeletes together
15. <recordLookups>       ← ALL recordLookups together
16. <recordUpdates>       ← ALL recordUpdates together
17. <runInMode>
18. <screens>             ← ALL screens together
19. <start>
20. <status>
21. <subflows>            ← ALL subflows together
22. <textTemplates>
23. <variables>           ← ALL variables together
24. <waits>
```

### The Grouping Rule (CRITICAL)

**Wrong** - Assignment after loops section:

```xml
<assignments>
    <name>Set_Initial_Values</name>
    <!-- ... -->
</assignments>
<loops>
    <name>Loop_Contacts</name>
    <!-- ... -->
</loops>
<assignments>  <!-- ❌ FAILS: Can't have assignments after loops! -->
    <name>Increment_Counter</name>
    <!-- ... -->
</assignments>
```

**Error**: `Element assignments is duplicated at this location in type Flow`

**Correct** - All assignments together:

```xml
<assignments>  <!-- ✅ All assignments grouped -->
    <name>Increment_Counter</name>
    <!-- ... -->
</assignments>
<assignments>
    <name>Set_Initial_Values</name>
    <!-- ... -->
</assignments>
<loops>
    <name>Loop_Contacts</name>
    <!-- ... -->
</loops>
```

### Why This Happens

When generating flows programmatically or manually editing XML:

- Easy to add a new element near related logic
- Salesforce requires ALL elements of same type to appear consecutively
- The "duplicate" error is misleading - it means elements aren't grouped

**Note**: API 60.0+ does NOT use `<bulkSupport>` - bulk processing is automatic.

## Common Deployment Errors

| Error                                       | Cause                                      | Solution                                        |
| ------------------------------------------- | ------------------------------------------ | ----------------------------------------------- |
| "Element X is duplicated"                   | Elements not alphabetically ordered        | Reorder elements                                |
| "Element bulkSupport invalid"               | Using deprecated element (API 60.0+)       | Remove `<bulkSupport>`                          |
| "Error parsing file"                        | Malformed XML                              | Validate XML syntax                             |
| "field 'X.Y' doesn't exist"                 | Relationship field in queriedFields        | Use two-step query pattern                      |
| "can't use the compound Name/field"         | Compound field in a formula expression     | Use component fields (FirstName/LastName, …)    |
| "active can't be overwritten"               | Updating a flow whose latest ver is Active | Deploy with `upsert=True` (creates new version) |
| Subflow deploy rejected (faultConnector)    | `faultConnector` on a `<subflows>` element | Remove it — subflows handle their own faults    |
| Choice set deploy rejected                  | Picklist choice set carries object/filters | Strip object/displayField/filters               |
| "$Record\_\_Prior can only be used..."      | Using $Record\_\_Prior with Create trigger | Change to Update or CreateAndUpdate             |
| "You can't use the Flows action type..."    | Subflow in AutoLaunchedFlow                | Use inline logic instead                        |
| "nothing is connected to the Start element" | Empty flow with no elements                | Add at least one assignment connected to start  |

---

## Start Element Must Have Connector (For Agentforce Flow Actions)

**⚠️ DEPLOYMENT BLOCKER**: Flows used as Agent Script actions MUST have at least one element connected to the Start element.

### What Doesn't Work

```xml
<!-- ❌ THIS WILL FAIL DEPLOYMENT -->
<Flow xmlns="http://soap.sforce.com/2006/04/metadata">
    <apiVersion>67.0</apiVersion>
    <label>My Agent Flow</label>
    <processType>AutoLaunchedFlow</processType>
    <status>Active</status>

    <variables>
        <name>inp_SearchQuery</name>
        <dataType>String</dataType>
        <isInput>true</isInput>
        <isOutput>false</isOutput>
    </variables>

    <start>
        <locationX>50</locationX>
        <locationY>50</locationY>
        <!-- No connector! -->
    </start>
</Flow>
```

**Error**: `field integrity exception: unknown (The flow can't run because nothing is connected to the Start element.)`

### Why This Happens

- Minimal flows with only inputs/outputs and no logic still need at least one element
- Salesforce validates that the flow has something to execute
- This is especially common when creating stub/mock flows for testing

### Correct Pattern: Add Assignment Element

Even for simple pass-through flows, add at least one assignment:

```xml
<Flow xmlns="http://soap.sforce.com/2006/04/metadata">
    <apiVersion>67.0</apiVersion>
    <label>My Agent Flow</label>
    <processType>AutoLaunchedFlow</processType>
    <status>Active</status>

    <variables>
        <name>inp_SearchQuery</name>
        <dataType>String</dataType>
        <isInput>true</isInput>
        <isOutput>false</isOutput>
    </variables>
    <variables>
        <name>out_Result</name>
        <dataType>String</dataType>
        <isInput>false</isInput>
        <isOutput>true</isOutput>
    </variables>

    <!-- ✅ Start connected to assignment -->
    <start>
        <locationX>50</locationX>
        <locationY>50</locationY>
        <connector>
            <targetReference>Set_Result</targetReference>
        </connector>
    </start>

    <!-- ✅ At least one element required -->
    <assignments>
        <name>Set_Result</name>
        <label>Set Result</label>
        <locationX>176</locationX>
        <locationY>158</locationY>
        <assignmentItems>
            <assignToReference>out_Result</assignToReference>
            <operator>Assign</operator>
            <value>
                <stringValue>Success</stringValue>
            </value>
        </assignmentItems>
    </assignments>
</Flow>
```

### When Creating Agentforce Flow Actions

1. **Define inputs** matching Agent Script action `inputs:`
2. **Define outputs** matching Agent Script action `outputs:`
3. **Add at least one assignment** to set output values
4. **Connect start to assignment** via `<connector>`
5. **Set status to Active** for agent to invoke

---

## Summary: Lessons Learned

### Fault Connector Self-Reference

- **Problem**: Fault connector pointing to the same element
- **Error**: "The element cannot be connected to itself"
- **Solution**: Route fault connectors to a dedicated error handler element

### XML Element Grouping

- **Problem**: Elements of same type scattered across the file
- **Error**: "Element X is duplicated at this location"
- **Solution**: Group ALL elements of same type together, in alphabetical order by type

### Relationship Fields

- **Problem**: Querying `Parent.Field` in Get Records
- **Solution**: Two separate queries - child first, then parent by ID

### Record-Triggered Flow Architecture

- **Problem**: Creating loops over triggered records
- **Solution**: Use `$Record` directly - platform handles batching

### Deployment

- **Problem**: Using direct CLI commands
- **Solution**: Deploy through the Cirra AI MCP Server — `metadata_create` / `metadata_update`, verify with `tooling_api_query` on `Flow`, activate via `metadata_update` on `FlowDefinition`

### $Record Context

- **Problem**: Confusing Flow's `$Record` with Process Builder's `$Record__c`
- **Solution**: `$Record` is single record, use without loops

### Standard Objects for Testing

- **Problem**: Custom objects may not exist in target org
- **Solution**: When testing flow generation/deployment, prefer standard objects (Account, Contact, Opportunity, Task) for guaranteed deployability

---

## Date Field Assignment Values

**⚠️ SERIALIZATION ERROR**: Using `<stringValue>` for a Date-type field in an assignment causes the API to reject the entire flow with a serialization error.

### What Doesn't Work

```xml
<!-- ❌ THIS WILL FAIL — Date fields require dateValue, not stringValue -->
<assignments>
    <assignmentItems>
        <assignToReference>$Record.CloseDate</assignToReference>
        <operator>Assign</operator>
        <value>
            <stringValue>2025-12-31</stringValue>  <!-- WRONG type for Date field -->
        </value>
    </assignmentItems>
</assignments>
```

**Error**: The API returns a serialization error and the flow is NOT created.

### What Works

```xml
<!-- ✅ CORRECT — use dateValue for Date type fields -->
<assignments>
    <assignmentItems>
        <assignToReference>$Record.CloseDate</assignToReference>
        <operator>Assign</operator>
        <value>
            <dateValue>2025-12-31</dateValue>
        </value>
    </assignmentItems>
</assignments>
```

### Rule

| Field Type         | Correct XML Element |
| ------------------ | ------------------- |
| Text, Picklist, Id | `<stringValue>`     |
| Number, Currency   | `<numberValue>`     |
| Boolean            | `<booleanValue>`    |
| Date               | `<dateValue>`       |
| DateTime           | `<dateTimeValue>`   |

- The element name must match the Salesforce field type exactly.
- Mismatched value types cause a serialization error at deploy time, not an `InvalidDraft` status.

---

## Scheduled Flow: `startDate` and `startTime` Must Be Inside `<schedule>`

**⚠️ DEPLOYMENT BLOCKER**: Placing `startDate` and `startTime` as direct children of `<start>` causes a serialization error. They must be nested inside a `<schedule>` sub-element.

### What Doesn't Work

```xml
<!-- ❌ THIS WILL FAIL — startDate/startTime are NOT direct children of <start> -->
<start>
    <object>Opportunity</object>
    <triggerType>Scheduled</triggerType>
    <startDate>2025-01-01</startDate>    <!-- WRONG location -->
    <startTime>08:00:00.000Z</startTime> <!-- WRONG location -->
    <frequency>Daily</frequency>         <!-- WRONG location -->
</start>
```

**Error**: The API returns a serialization error and the flow is NOT created.

### What Works

```xml
<!-- ✅ CORRECT — startDate, startTime, frequency go inside <schedule> -->
<start>
    <object>Opportunity</object>
    <triggerType>Scheduled</triggerType>
    <schedule>
        <frequency>Daily</frequency>
        <startDate>2025-01-01</startDate>
        <startTime>08:00:00.000Z</startTime>
    </schedule>
</start>
```

### Notes

- The `<schedule>` element is required for all scheduled flows (`triggerType: Scheduled`).
- Child elements inside `<schedule>` must be in alphabetical order: `frequency`, `startDate`, `startTime`.
- `startTime` must be in `HH:mm:ss.000Z` format.
- Omitting `<schedule>` entirely causes a serialization error (flow NOT created).
- Omitting `triggerType: Scheduled` on a scheduled flow causes a serialization error on API 62.0+. On earlier API versions, the flow may instead be created with `Status: "InvalidDraft"`.
