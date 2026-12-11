# Phase 5 — Native Flow Test (`FlowTest`) End-to-End

**Time estimate:** ~5 minutes
**Purpose:** Verify the full native Flow Test lifecycle through the Cirra AI MCP
server — create, metadata read-back, Tooling read-back, asynchronous run, result
interpretation, and delete — and confirm that the platform behaviours the
`sf-flow` skill documents still hold.

This phase is **self-contained**. It creates every artifact it needs, asserts on
them, and deletes them. It leaves no residue in the org and depends on no other
phase.

---

## Scope and rationale

Native Flow Tests (`FlowTest`) are declarative tests attached to
**record-triggered flows only** (`RecordBeforeSave` / `RecordAfterSave`). They
are a Metadata API artifact that executes on the **Apex** async test
infrastructure. That split is the source of most of the surprises below, and it
is why this phase asserts on **two** result objects rather than one.

Three things this phase is specifically designed to catch:

1. `metadata_create` silently accepting a `FlowTest` whose assertion is wrong —
   creation never evaluates assertions, so a create-only test proves very little.
2. A regression in which `Error` (the test could not execute) becomes
   indistinguishable from `Fail` (the assertion evaluated and was false).
3. A regression in the read-back shape that breaks read → re-deploy round-trips.

---

## Prerequisites

- [ ] A Salesforce connection is selected and `cirra_ai_init` reports
      `capabilities.canUseMetadataApi: true`
- [ ] The org is on **API version 65.0 or later** (flow test support minimum)
- [ ] A **record-triggered** flow exists with a deterministic, assertable branch

### Parameters

Set these once; every step below refers to them.

| Parameter  | Value used in the reference run                                           |
| ---------- | ------------------------------------------------------------------------- |
| `{ORG}`    | your selected org connection — reference run used a Cirra AI SDO demo org |
| `{FLOW}`   | `SDO_Change_Request_Set_Priority_Based_on_Impact`                         |
| `{OBJECT}` | `ChangeRequest`                                                           |
| `{BRANCH}` | `Impact = High` → `Priority = High`                                       |
| `{PREFIX}` | `Cirra_Probe_` — every artifact this phase creates carries it             |

**Substituting a different flow:** pick a before-save flow whose branch is
unconditional in the org (no gate custom permission, no org-default toggle that
could be off), and populate `{OBJECT}`'s commonly-required fields in the
triggering record — see TC-505 for why.

If the reference flow is gated by a toggle such as
`xDO_Tool_ProcessAutomation__c`, confirm the org default is `true` before
treating a `Fail` as a real regression.

---

## Pre-flight — clean slate

**Command:** `metadata_list(type="FlowTest")`

**Expected:** No records carrying `{PREFIX}`. `metadata_list` does return
`FlowTest` records — with `fullName`, `id`, `manageableState` and audit fields —
when any exist, so an empty result here means an empty org rather than a blind
spot in the listing.

If any `{PREFIX}` records exist, a prior run of this phase aborted; delete them
before continuing:

```
metadata_delete(type="FlowTest", fullNames=["Cirra_Probe_..."])
```

Do **not** delete `FlowTest` records that lack `{PREFIX}` — those belong to the org.

---

## Tests

### TC-501 — Create (`metadata_create`, three variants in one call)

**Command:**

```
metadata_create(type="FlowTest", metadata=[
  {
    "fullName": "Cirra_Probe_CR_Priority_Pass",
    "label": "Cirra Probe - CR Priority Pass",
    "description": "E2E probe. Safe to delete.",
    "flowApiName": "{FLOW}",
    "testType": "WithAssertion",
    "testPoints": [
      {"elementApiName": "Start", "parameters": [
        {"leftValueReference": "$Record", "type": "InputTriggeringRecordInitial",
         "value": {"sobjectValue": "{\"Impact\":\"High\",\"Subject\":\"Router upgrade\"}"}}]},
      {"elementApiName": "Finish", "assertions": [
        {"conditions": [
          {"leftValueReference": "$Record.Priority", "operator": "EqualTo",
           "rightValue": {"stringValue": "High"}}],
         "errorMessage": "Priority should be High when Impact is High"}]}
    ]
  },
  {
    "fullName": "Cirra_Probe_CR_Priority_Fail",
    "label": "Cirra Probe - CR Priority Fail",
    "description": "E2E probe: deliberately wrong assertion. Safe to delete.",
    "flowApiName": "{FLOW}",
    "testType": "WithAssertion",
    "testPoints": [
      {"elementApiName": "Start", "parameters": [
        {"leftValueReference": "$Record", "type": "InputTriggeringRecordInitial",
         "value": {"sobjectValue": "{\"Impact\":\"High\",\"Subject\":\"Router upgrade\"}"}}]},
      {"elementApiName": "Finish", "assertions": [
        {"conditions": [
          {"leftValueReference": "$Record.Priority", "operator": "EqualTo",
           "rightValue": {"stringValue": "Low"}}],
         "errorMessage": "Deliberately wrong: asserts Priority is Low"}]}
    ]
  },
  {
    "fullName": "Cirra_Probe_CR_Priority_Sparse",
    "label": "Cirra Probe - CR Priority Sparse",
    "description": "E2E probe: sparse triggering record. Safe to delete.",
    "flowApiName": "{FLOW}",
    "testType": "WithAssertion",
    "testPoints": [
      {"elementApiName": "Start", "parameters": [
        {"leftValueReference": "$Record", "type": "InputTriggeringRecordInitial",
         "value": {"sobjectValue": "{\"Impact\":\"High\"}"}}]},
      {"elementApiName": "Finish", "assertions": [
        {"conditions": [
          {"leftValueReference": "$Record.Priority", "operator": "EqualTo",
           "rightValue": {"stringValue": "High"}}],
         "errorMessage": "Priority should be High when Impact is High"}]}
    ]
  }
])
```

**Expected:**

- `successCount: 3`, `errorCount: 0`
- **All three succeed, including the one with the deliberately wrong assertion.**
  This is the point of the variant: creation does not evaluate assertions. If
  `Cirra_Probe_CR_Priority_Fail` is rejected at create time, that is a _change in
  platform behaviour_, not a pass.

**Result:**

| Field                            | Value |
| -------------------------------- | ----- |
| Status                           |       |
| successCount / errorCount        |       |
| Wrong-assertion variant accepted |       |
| Notes                            |       |

---

### TC-502 — Metadata read-back shape (`metadata_read`)

**Command:**

```
metadata_read(type="FlowTest", fullNames=[
  "Cirra_Probe_CR_Priority_Pass",
  "Cirra_Probe_CR_Priority_Fail",
  "Cirra_Probe_CR_Priority_Sparse"])
```

**Expected — three shape assertions:**

1. All three read back with `flowApiName`, `testType`, `label`, `description` intact.
2. **Repeating children read back as arrays at every arity.** `testPoints`,
   `parameters`, `assertions` and `conditions` each read back as `[{…}]`, not
   `{…}`, even with a single element. A bare object here is a regression — it was
   the behaviour before read-back normalization, and it invalidates every patch
   pointer in TC-508/TC-509.
3. **`isUseMockOutput` is injected on every test point as the string `"false"`**,
   not a boolean, and was not present in the create payload.

Patch-path builders must index every repeating level — see TC-508.

**Shape regression guard.** These assertions are cheap, deterministic and
independent of the test's _content_; check them explicitly on every run. Nothing
else in this phase asserts read-back shape as distinct from read-back content,
which is how a shape change would otherwise slip through unnoticed.

| Assertion                                | Expected                      |
| ---------------------------------------- | ----------------------------- |
| `testPoints[0].parameters`               | array, length 1               |
| `testPoints[1].assertions`               | array, length 1               |
| `testPoints[1].assertions[0].conditions` | array, length 1               |
| `testPoints[0].isUseMockOutput`          | string `"false"`, not boolean |

**Result:**

| Field                             | Value |
| --------------------------------- | ----- |
| Status                            |       |
| Repeating children are arrays     |       |
| `isUseMockOutput` present, string |       |
| Any field lost in read-back       |       |
| Notes                             |       |

---

### TC-503 — Tooling read-back (`tooling_api_query`)

**Command:**

```
tooling_api_query(sObject="FlowTest",
  fields=["Id","DeveloperName","MasterLabel","TestType"],
  whereClause="DeveloperName LIKE 'Cirra_Probe_%'")
```

**Expected:**

- Exactly 3 records
- IDs carry the `320` key prefix
- Field-name mapping holds: `DeveloperName` ↔ `fullName`,
  `MasterLabel` ↔ `label`, `TestType` ↔ `testType`

**Result:**

| Field               | Value |
| ------------------- | ----- |
| Status              |       |
| Records returned    |       |
| Key prefix is `320` |       |
| Notes               |       |

---

### TC-504 — Run (`run_tests`)

**Command:**

```
run_tests(tests=[{
  "className": "FlowTesting.{FLOW}",
  "testMethods": [
    "Cirra_Probe_CR_Priority_Pass",
    "Cirra_Probe_CR_Priority_Fail",
    "Cirra_Probe_CR_Priority_Sparse"]
}], skipCodeCoverage="true")
```

Notes on the call shape:

- `className` **must** carry the `FlowTesting.` prefix. A bare flow name is
  rejected with `INVALID_INPUT`.
- `skipCodeCoverage` is a **string**, not a boolean, on this endpoint.
- The response `testCount` counts **methods**, not classes. The call above names
  three `testMethods` under one `className`, so `testCount: 3` is correct — it
  matches `ApexTestRunResult.MethodsEnqueued`. A `testCount: 1` here means the
  count regressed to one-per-class. (A class listed **without** `testMethods`
  does count as 1, because its method count is unknown until the run finishes.)

**Expected:** a `jobId` beginning `707`. Then poll:

```
tooling_api_query(sObject="ApexTestRunResult",
  fields=["Id","AsyncApexJobId","Status","MethodsEnqueued","MethodsCompleted","MethodsFailed"],
  whereClause="AsyncApexJobId = '{jobId}'")
```

`Status` is `Queued` / `Preparing` / `Processing` while running; `Completed`,
`Failed` or `Aborted` once finished. Three flow tests finish within seconds.

Use this query **only** to tell "finished" from "still running". Take every
verdict from TC-505.

**Result:**

| Field                                   | Value |
| --------------------------------------- | ----- |
| Status                                  |       |
| jobId                                   |       |
| Run Status                              |       |
| MethodsEnqueued / Completed / Failed    |       |
| Polls needed to reach a terminal Status |       |
| Notes                                   |       |

---

### TC-505 — Result interpretation (the load-bearing assertion)

**Command — per-test Apex outcome:**

```
tooling_api_query(sObject="ApexTestResult",
  fields=["Id","MethodName","Outcome","Message","StackTrace"],
  whereClause="AsyncApexJobId = '{jobId}'")
```

**Command — flow-specific result:**

```
tooling_api_query(sObject="FlowTestResult",
  fields=["Id","FlowTestId","FlowDefinitionId","FlowVersionNumber","Result","TestStartDateTime","TestEndDateTime","ApexTestResultId"],
  whereClause="ApexTestResultId IN ('{apexTestResultIds}')")
```

**Expected — the two objects must disagree, and that disagreement is the assertion:**

| Probe     | `ApexTestResult.Outcome` | `FlowTestResult.Result` | Meaning                           |
| --------- | ------------------------ | ----------------------- | --------------------------------- |
| `_Pass`   | `Pass`                   | `Pass`                  | Assertion evaluated and held      |
| `_Fail`   | `Fail`                   | `Fail`                  | Assertion evaluated and was false |
| `_Sparse` | `Fail`                   | **`Error`**             | Test could not execute at all     |

**`ApexTestResult.Outcome` collapses `Error` into `Fail`.** Only
`FlowTestResult.Result` separates "your assertion is wrong" from "your test never
ran." Any tooling that reports flow-test verdicts from `ApexTestResult` alone
will mislabel a broken test as a failing one.

- `_Pass` returning `Pass` proves assertions are genuinely evaluated at run time,
  which TC-501 could not prove.
- `_Sparse` differing from `_Pass` **only** in the triggering record proves the
  cause is record sparseness, not the assertion. If `_Sparse` returns `Pass`, the
  platform has become more tolerant — note it, do not treat it as a failure of
  this phase.
- `Message` was empty on both failures in the reference run. Do not depend on the
  `errorMessage` surfacing there.

**Result:**

| Probe     | `Outcome` | `Result` | Matches expectation |
| --------- | --------- | -------- | ------------------- |
| `_Pass`   |           |          |                     |
| `_Fail`   |           |          |                     |
| `_Sparse` |           |          |                     |

| Field                           | Value |
| ------------------------------- | ----- |
| Error distinguishable from Fail |       |
| `Message` populated on failures |       |
| Notes                           |       |

---

### TC-506 — Test-method naming form

Two naming forms are in circulation. The `run_tests` **tool description** documents
`{flowApiName}_{flowTestApiName}`; the `sf-flow` skill documents the bare
`{flowTestApiName}` and warns the prefixed form fails with
`Could not run tests on class null`.

This test settles which is true in the org under test.

**Command:**

```
run_tests(tests=[{
  "className": "FlowTesting.{FLOW}",
  "testMethods": ["{FLOW}_Cirra_Probe_CR_Priority_Pass"]
}], skipCodeCoverage="true")
```

Then query `ApexTestResult` for the returned `jobId`.

**Expected:** In the reference run **both forms resolved and ran**. The prefixed
form executed and reported back under the bare name
(`MethodName: Cirra_Probe_CR_Priority_Pass`), i.e. the platform normalizes.

- Both forms run → record it; the skill's warning needs softening.
- Prefixed form yields `Could not run tests on class null` and
  `MethodsEnqueued: 0` → the skill's warning is correct for this org; record the
  org and API version, since the reference run contradicts it.

**Result:**

| Field                      | Value |
| -------------------------- | ----- |
| Status                     |       |
| Prefixed form resolved     |       |
| `MethodName` reported back |       |
| Notes                      |       |

---

### TC-507 — Read → re-deploy round-trip

Confirms the TC-502 read-back shape is _cosmetic_, not lossy: the normalized
output must be redeployable **verbatim**.

**Command:** Take the `metadata_read` output for `Cirra_Probe_CR_Priority_Pass`
exactly as returned — arrays at every arity, injected `isUseMockOutput: "false"`,
reordered keys, all of it — change only `fullName` and `label`, and create it:

```
metadata_create(type="FlowTest", metadata=[{
  "fullName": "Cirra_Probe_RT_Copy",
  "label": "Cirra Probe - Roundtrip Copy",
  "description": "Round-trip probe. Safe to delete.",
  "flowApiName": "{FLOW}",
  "testPoints": [
    {"elementApiName": "Start", "isUseMockOutput": "false",
     "parameters": [{"leftValueReference": "$Record", "type": "InputTriggeringRecordInitial",
       "value": {"sobjectValue": "{\"Impact\":\"High\",\"Subject\":\"Router upgrade\"}"}}]},
    {"assertions": [{"conditions": [{"leftValueReference": "$Record.Priority",
       "operator": "EqualTo", "rightValue": {"stringValue": "High"}}],
      "errorMessage": "Priority should be High when Impact is High"}],
     "elementApiName": "Finish", "isUseMockOutput": "false"}
  ],
  "testType": "WithAssertion"
}])
```

Then **run the copy** — acceptance alone is not enough; it must behave identically:

```
run_tests(tests=[{"className": "FlowTesting.{FLOW}",
  "testMethods": ["Cirra_Probe_RT_Copy"]}], skipCodeCoverage="true")
```

**Expected:**

- Create succeeds. The array form round-trips unchanged and the injected string
  `"false"` is accepted as-is. (Bare objects are _also_ still accepted on create —
  worth confirming separately, but the load-bearing assertion here is that
  read-back output redeploys verbatim.)
- The copy runs and returns `Pass` — semantically identical to its source.

A failure here upgrades the TC-502 read-back shape from a cosmetic quirk to a
**round-trip defect**, and any read-modify-write helper built on `metadata_read`
must be audited.

**Result:**

| Field                       | Value |
| --------------------------- | ----- |
| Status                      |       |
| Copy created from read-back |       |
| Copy `Outcome` when run     |       |
| Notes                       |       |

---

### TC-508 — `metadata_update` and JSON Patch pointer depth

TC-507 proves whole-object read-modify-write is safe. This test probes the
**targeted** update path, where the TC-502 collapse stops being cosmetic: a JSON
Patch pointer must match the server-side shape, and that shape depends on how many
siblings a node happens to have.

**Command — create a probe, then patch one assertion value:**

```
metadata_create(type="FlowTest", metadata=[{
  "fullName": "Cirra_Probe_Gap_Check",
  "label": "Cirra Probe - Gap Check",
  "description": "Update probe. Safe to delete.",
  "flowApiName": "{FLOW}",
  "testType": "WithAssertion",
  "testPoints": [
    {"elementApiName": "Start", "parameters": [
      {"leftValueReference": "$Record", "type": "InputTriggeringRecordInitial",
       "value": {"sobjectValue": "{\"Impact\":\"High\",\"Subject\":\"Router upgrade\"}"}}]},
    {"elementApiName": "Finish", "assertions": [
      {"conditions": [
        {"leftValueReference": "$Record.Priority", "operator": "EqualTo",
         "rightValue": {"stringValue": "High"}}],
       "errorMessage": "Priority should be High when Impact is High"}]}
  ]
}])

metadata_update(type="FlowTest", fullName="Cirra_Probe_Gap_Check", upsert=False, patch=[
  {"op": "replace",
   "path": "/testPoints/1/assertions/0/conditions/0/rightValue/stringValue",
   "value": "Low"}])
```

Then run it and read the outcome.

**Expected:**

- The patch succeeds. The pointer indexes **every** repeating level, even though
  there is exactly one assertion and one condition. Both shorter forms must be
  rejected with `NAME_PATH_NOT_FOUND`:
  `/testPoints/1/assertions/conditions/rightValue/stringValue` and
  `/testPoints/1/assertions/0/conditions/rightValue/stringValue`. Run all three
  and record which succeed — a shorter form succeeding means read-back shape has
  regressed to the pre-normalization behaviour.
- The updated test now returns `Outcome: Fail` — proving the patch changed
  behaviour, not just the stored payload. An update that returns `success: true`
  without changing the verdict is a silent-write regression and is the main thing
  this test exists to catch.

**Implication to record:** a generic patch-path builder that always emits an index
is correct at every arity. A wrong pointer surfaces as a patch error rather than a
wrong value, so the failure is loud rather than silent.

**Result:**

| Field                       | Value |
| --------------------------- | ----- |
| Status                      |       |
| Fully-indexed path accepted |       |
| Both shorter paths rejected |       |
| `Outcome` after update      |       |
| Notes                       |       |

---

### TC-509 — Assertion arity: one condition, many assertions

Establishes which node actually varies, so TC-508's pointer rule is anchored
rather than inferred.

**Command — expect the first to be REJECTED and the second to succeed:**

```
metadata_create(type="FlowTest", metadata=[
  {"fullName": "Cirra_Probe_MultiCond", ..., "testPoints": [
    {"elementApiName": "Start", "parameters": [...]},
    {"elementApiName": "Finish", "assertions": [
      {"conditions": [
        {"leftValueReference": "$Record.Priority", "operator": "EqualTo", "rightValue": {"stringValue": "High"}},
        {"leftValueReference": "$Record.Impact",   "operator": "EqualTo", "rightValue": {"stringValue": "High"}}],
       "errorMessage": "..."}]}]},
  {"fullName": "Cirra_Probe_MultiAssert", ..., "testPoints": [
    {"elementApiName": "Start", "parameters": [...]},
    {"elementApiName": "Finish", "assertions": [
      {"conditions": [{"leftValueReference": "$Record.Priority", "operator": "EqualTo", "rightValue": {"stringValue": "High"}}], "errorMessage": "..."},
      {"conditions": [{"leftValueReference": "$Record.Impact",   "operator": "EqualTo", "rightValue": {"stringValue": "High"}}], "errorMessage": "..."}]}]}
])
```

**Expected:**

- `Cirra_Probe_MultiCond` fails with `FLOW_TEST_CONDITION_LIMIT` — "Enter only one
  condition for each assertion." **`conditions` can never be a multi-element
  array.**
- `Cirra_Probe_MultiAssert` succeeds. `assertions` **can** be. This is a
  per-record validation error, so the batch-mate still deploys — contrast TC-510.
- `metadata_read` on the survivor returns `assertions` as a 2-element array, each
  with `conditions` as a 1-element array.

Then confirm the pointer rule all three ways — the arity of `assertions` differs
from TC-508 but the rule does not:

```
metadata_update(..., patch=[{"op":"replace",
  "path":"/testPoints/1/assertions/conditions/rightValue/stringValue","value":"Low"}])     → NAME_PATH_NOT_FOUND
metadata_update(..., patch=[{"op":"replace",
  "path":"/testPoints/1/assertions/0/conditions/rightValue/stringValue","value":"Low"}])   → NAME_PATH_NOT_FOUND
metadata_update(..., patch=[{"op":"replace",
  "path":"/testPoints/1/assertions/0/conditions/0/rightValue/stringValue","value":"Low"}]) → succeeds
```

**Result:**

| Field                                    | Value |
| ---------------------------------------- | ----- |
| Multi-condition rejected                 |       |
| Multi-assertion accepted                 |       |
| Batch-mate survived the per-record error |       |
| Indexless pointer error                  |       |
| Half-indexed pointer error               |       |
| Fully-indexed pointer succeeded          |       |

---

### TC-510 — `maxFailedTests` aborts a flow-test run

**Setup:** create the second test with a triggering record that carries a field
which does not exist on the object. Expect the create to **succeed** — the bad
field is not validated at create time and surfaces only as `Result: Error` when
run (the second `Result: Error` cause):

```
metadata_create(type="FlowTest", metadata=[
  {"fullName": "Cirra_Probe_Err_BadField", ..., "testPoints": [
    {"elementApiName": "Start", "parameters": [
      {"leftValueReference": "$Record", "type": "InputTriggeringRecordInitial",
       "value": {"sobjectValue": "{\"Impact\":\"High\",\"No_Such_Field__c\":\"x\"}"}}]},
    {"elementApiName": "Finish", "assertions": [
      {"conditions": [{"leftValueReference": "$Record.Priority", "operator": "EqualTo", "rightValue": {"stringValue": "High"}}], "errorMessage": "..."}]}]}
])
```

`Cirra_Probe_MultiAssert` is the other failing test: TC-509's final patch
flipped its first assertion to expect `Low`, so it now fails against the
`High`-priority record.

**Command:** run two flow tests where the first to execute fails, with
`maxFailedTests="0"`:

```
run_tests(tests=[{"className": "FlowTesting.{FLOW}",
  "testMethods": ["Cirra_Probe_MultiAssert", "Cirra_Probe_Err_BadField"]}],
  skipCodeCoverage="true", maxFailedTests="0")
```

**Expected:** the run **aborts**. `ApexTestRunResult` reports `Status: Failed`
with `MethodsEnqueued: 2, MethodsCompleted: 1`, and `ApexTestResult` carries only
the one method. Flow failures do count against the threshold.

This is the likeliest explanation for a run that appears to report corrupt
counters: an aborted run, not a broken roll-up. Use `maxFailedTests="-1"` when you
want every test to execute regardless.

**Result:**

| Field                                 | Value |
| ------------------------------------- | ----- |
| Run aborted                           |       |
| Enqueued / Completed                  |       |
| Methods missing from `ApexTestResult` |       |

---

## Cleanup — mandatory

```
metadata_delete(type="FlowTest", fullNames=[
  "Cirra_Probe_CR_Priority_Pass",
  "Cirra_Probe_CR_Priority_Fail",
  "Cirra_Probe_CR_Priority_Sparse",
  "Cirra_Probe_RT_Copy",
  "Cirra_Probe_Gap_Check",
  "Cirra_Probe_MultiAssert",
  "Cirra_Probe_Err_BadField"])
```

Then confirm the org is clean:

```
metadata_list(type="FlowTest")
```

**Expected:** no records carrying `{PREFIX}`.

`metadata_delete` caps at **10 fullNames per call**. Deleting a `FlowTest` does
not affect the flow or its versions.

**Result:**

| Field                   | Value |
| ----------------------- | ----- |
| All probes deleted      |       |
| Org clean after cleanup |       |
| Residue left (if any)   |       |

---

## Gate Decision

| TC-501 | TC-502/503 | TC-504/505 | TC-507/508 | Decision                                                                                                           |
| ------ | ---------- | ---------- | ---------- | ------------------------------------------------------------------------------------------------------------------ |
| PASS   | PASS       | PASS       | PASS       | `FlowTest` lifecycle fully functional. No action                                                                   |
| PASS   | PASS       | PASS       | FAIL       | Write path defect — round-trip lossy or patch silently no-op. File against the MCP server; audit read-modify-write |
| PASS   | PASS       | FAIL       | any        | Run or result-interpretation regression. Record which of the three probes diverged                                 |
| PASS   | FAIL       | any        | any        | Read-back shape changed. Update any consumer that parses `FlowTest`                                                |
| FAIL   | —          | —          | —          | `metadata_create` no longer accepts `FlowTest`. Blocking; file immediately                                         |

**Gate decision:** \_\_\_\_\_\_\_\_\_\_\_\_\_\_\_

**Org / API version tested:** \_\_\_\_\_\_\_\_\_\_\_\_\_\_\_

**Date run:** \_\_\_\_\_\_\_\_\_\_\_\_\_\_\_

---

## Reference run — baseline for regression comparison

Recorded so a future run can tell "the platform changed" from "this script is wrong."

**Two rows are deliberately superseded.** This run predates read-back
normalization, so it observed the collapsed shape at TC-502 and a collapsed patch
pointer at TC-508. Those two rows below carry the **current expected** values, not
what that run saw — a future run matching them is correct, and a run that observes
collapsed objects is the regression. Every other row is the original observation.

| Item                      | Observation                                                                                                  |
| ------------------------- | ------------------------------------------------------------------------------------------------------------ |
| Org                       | Cirra AI SDO demo org — production instance, API 65.0+                                                       |
| Flow                      | `{FLOW}`, active version **2**                                                                               |
| TC-501 create             | 3/3 succeeded, including the wrong-assertion variant                                                         |
| TC-502 read-back          | _(superseded)_ Repeating children are arrays at every arity; `isUseMockOutput: "false"` injected as a string |
| TC-503 tooling            | 3 records, `320` key prefix                                                                                  |
| TC-504 run                | `Completed`, enqueued 3 / completed 3 / failed 2 — counters correct                                          |
| TC-505 verdicts           | `Pass`→Pass/Pass · `Fail`→Fail/Fail · `Sparse`→Fail/**Error**                                                |
| TC-505 `Message`          | Empty on both failures                                                                                       |
| TC-506 prefixed name form | **Resolved and ran**; reported back under the bare name                                                      |
| TC-507 round-trip         | Created from read-back verbatim, ran, `Pass`                                                                 |
| TC-508 patch update       | _(superseded)_ Patch applied against the fully-indexed path; verdict flipped to `Fail`                       |
| Cleanup                   | Clean — `metadata_list` returned zero `FlowTest` records                                                     |

### Behaviours that were checked and did _not_ occur

Recorded because each has been reported at some point, and a future run seeing one
of them should treat it as new information rather than a known quirk. Single org,
single date — absence here is not proof they cannot happen.

1. **`ApexTestRunResult` counters were accurate**, not unreliable — `Completed`
   with 3 enqueued / 3 completed / 2 failed, matching the per-test results
   exactly. Taking the verdict from TC-505 is still correct, but because
   `ApexTestResult.Outcome` collapses `Error` into `Fail`, not because the
   roll-up counters lie.
2. **Both method-name forms resolved.** The bare `{flowTestApiName}` and the
   prefixed `{flowApiName}_{flowTestApiName}` each ran; results reported back
   under the bare name either way. No `Could not run tests on class null`.
3. **Freshly created tests were immediately runnable.** Every probe ran seconds
   after creation, including in the same session as its `metadata_create`. No
   resolution delay observed.

If a future run hits 2 or 3, capture the timing between create and run — a
transient post-create resolution delay would explain both, and would look like a
naming problem from the outside.
