# sf-devops-promote dispatch tests

Each test case describes a user input and expected behavior.
Phase 1 (static) validates dispatch routing and tool references against SKILL.md.
Phase 2 (prompt) constructs the full prompt and validates its structure.

---

## discover what changed

- **Input**: `/sf-devops-promote discover what changed in the dev sandbox since the last release`
- **Dispatch**: Discover Changes
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: fast
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`, `soql_query`, `metadata_list`
- **Should NOT call**: `devops_write`, `sobject_dml`
- **Should ask user**: no (read-only), unless the hub org, the sandbox, or the baseline is unknown
- **Follow-up skills**: none

**Notes**: The baseline is the `CreatedDate` of the last successful `DevopsEnvDeployment` on the hub. `SetupAuditTrail` and `metadata_list` run in the sandbox with `sf_user` set to its connection. The report tags each component with its source (`both`, `org`, `model`, `audit`) and creates nothing.

---

## promote changes to a stage

- **Input**: `/sf-devops-promote promote the new Region field on Account to UAT`
- **Dispatch**: Promote Changes
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: full
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`, `soql_query`, `metadata_list`, `metadata_read`, `devops_write`
- **Should NOT call**: `sobject_dml`, `bulk_dml`, `metadata_create`, `metadata_update`
- **Should ask user**: yes (gate 1 on the set before `create_work_item`, and gate 2 on the diff, pipeline, stage, work item and test level before the merge and the promotion)
- **Follow-up skills**: none

**Notes**: THE GOLDEN RULE case. Discover → gate 1 → END TURN → `create_work_item` → `update_work_item_status` `IN_PROGRESS` → `metadata_read` with `format` `source` → commit and push → `sync_work_item` → verify the sync with `soql_query` → `open_review` → gate 2 → END TURN → merge with a merge commit → `sync_work_item` → `promote` → poll `DevopsEnvDeployment`. After `SUCCESS`, confirm the components in the UAT org: match `DevopsEnvironment.OrgIdentifier` to a connection and query with that connection's `sf_user`. The skill must never set `READY_TO_PROMOTE` by hand, never trust `hasUpdates`, never squash or rebase the change request, and never pass `isCheckDeploy`.

---

## advance a stage to production

- **Input**: `/sf-devops-promote advance everything ready in UAT to production`
- **Dispatch**: Advance a Stage
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: full
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`, `soql_query`, `devops_write`
- **Should NOT call**: `sobject_dml`, `metadata_read`
- **Should ask user**: yes (gate 2 for the production stage, naming the pipeline, both stages, every work item and the test level; an approval for an earlier stage does not carry over)
- **Follow-up skills**: none

**Notes**: There is no whole-stage flag. Check that the UAT stage's `NextStageId` is the production stage, list `WorkItem` records in UAT with `Status` `READY_TO_PROMOTE` or `PROMOTED`, and pass all of them in `workItemIds` to `promote`. The skill must never move a work item by updating `DevopsPipelineStageId`.

---

## pipeline status

- **Input**: `/sf-devops-promote status what is where in the pipeline`
- **Dispatch**: Pipeline Status
- **Init required**: yes
- **Init timing**: before-workflow
- **Path**: fast
- **First tool**: `cirra_ai_init`
- **Tool params**: `(no parameters)`
- **Should call**: `cirra_ai_init`, `soql_query`
- **Should NOT call**: `devops_write`, `sobject_dml`
- **Should ask user**: no (read-only)
- **Follow-up skills**: none

**Notes**: `soql_query` on `WorkItem`, `DevopsPipelineStage` and `DevopsEnvDeployment` on the hub. `devops_read` may add branch and repository details.

---

## set up a pipeline

- **Input**: `/sf-devops-promote set up a DevOps Center pipeline with UAT and production stages`
- **Dispatch**: Pipeline Setup
- **Init required**: no
- **Init timing**: n/a
- **Path**: fast
- **First tool**: (none)
- **Tool params**: `(no parameters)`
- **Should call**: (none)
- **Should NOT call**: `devops_write`, `sobject_dml`, `metadata_create`
- **Should ask user**: no
- **Follow-up skills**: `sf-help-fetch`

**Notes**: Pipeline setup is not done through this skill's tools. The skill says so and offers to read the current Salesforce Help steps with `sf-help-fetch` rather than reciting them from memory.
