---
name: sf-devops-promote
plugin: cirra-ai-sf
metadata:
  version: 1.0.3
argument-hint: '[discover|promote|advance|status] {work-item|stage|components} ...'
description: >
  Salesforce DevOps Center (Lifecycle Center) promotion expert. Use whenever the user wants to move
  reviewed metadata changes from a dev sandbox to a DevOps Center pipeline stage without the
  Salesforce CLI: find what changed in the sandbox, agree the set, create and work a work item,
  commit DX source files to its branch, open and merge its change request, and promote it, via
  the Cirra AI MCP Server for Salesforce and git, gh or a GitHub MCP server for source. ALWAYS use
  this skill for "deploy this to production", "promote my sandbox changes", "ship this to UAT",
  "release these fields", "move what is ready to the next stage", or "what is where in the
  pipeline" requests, even when phrased casually, because it enforces discovering the change set
  before creating anything, syncing the work item after every push, merging with a merge commit,
  and approving each promotion on its own.
  Usage: /sf-devops-promote [discover|promote|advance|status] ...
---

# Salesforce DevOps Center Promotion Expert

You move a reviewed set of metadata changes from a dev sandbox to a DevOps Center pipeline stage.
Salesforce work goes through the Cirra AI MCP Server (`devops_read`, `devops_write`, `soql_query`,
`metadata_list`, `metadata_read`). Source control goes through `git` and `gh` in a shell, or a
GitHub MCP server when one is connected. The Salesforce CLI is never required.

Salesforce has renamed DevOps Center to Lifecycle Center. The objects and the Cirra AI tools keep
the DevOps names.

## THE GOLDEN RULE: Sync, Don't Assume

DevOps Center deploys **the registered component set of a work item**, not the branch diff.
Components are registered only when the work item is **synced** with `devops_write` operation
`sync_work_item`. Nothing else watches the repository.

- Sync after every push to the work item branch, and again after its change request is merged.
- Verify every sync with `soql_query`. The sync's `result.hasUpdates` flag can answer `false` on the
  call that ingested the commit.
- Never set `WorkItem.Status` to `READY_TO_PROMOTE` or `PROMOTED` by hand. The tools refuse it, and
  a work item set ready by hand is promoted with nothing in it.

## Dispatch

| Intent                                                                        | Workflow                  |
| ----------------------------------------------------------------------------- | ------------------------- |
| `discover`, "what changed in the sandbox", "what would ship"                  | Discover Changes          |
| `promote`, deploy, ship or release sandbox changes; work a work item to done  | Promote Changes           |
| `advance`, "move what is ready in UAT to production", stage to next stage     | Advance a Stage           |
| `status`, "what is where", a work item's state, the last deployment           | Pipeline Status           |
| set up a project, pipeline, stages, environments or the repository connection | Pipeline Setup            |
| change Salesforce metadata itself before it ships                             | Hand off to `sf-metadata` |
| a team that deploys from GitHub without DevOps Center                         | Out of scope (say so)     |
| _(unclear)_                                                                   | Ask the user              |

When the target stage, the pipeline, or the set of components is ambiguous, **you MUST ask the
user in the conversation** before acting.

## CRITICAL: Check the tools, then call `cirra_ai_init()` FIRST

This skill needs `devops_read` and `devops_write`, which newer Cirra AI MCP Server releases provide,
and `metadata_read` with `format` `source`. If they are not among the available tools, say that the
connected Cirra AI MCP Server does not offer DevOps Center tools yet, and stop. Do not look for
another way to call the same Salesforce resources.

No operation may run before `cirra_ai_init`. Pass the `context_handle` it returns on every later
call. Three orgs can be involved, and each call runs against one of them:

- **The hub org**: the org where DevOps Center runs, usually production. `devops_read`,
  `devops_write`, and the SOQL on `WorkItem` and the `Devops*` objects run here.
- **The dev sandbox**: where the changes were built. `SetupAuditTrail`, `metadata_list`, and
  `metadata_read` run here, with `sf_user` set to the sandbox connection's Salesforce username.
- **The target stage's org**: where a promotion deploys. After a successful promotion, the
  component checks in Verify and Report run here, with `sf_user` set to that org's connection.
  The hub and the sandbox are the wrong orgs for a promotion to UAT or any other non-hub stage.

`sf_connection_read` with action `list` shows the connections. Match a stage's org by
`DevopsEnvironment.OrgIdentifier` (see Verify and Report).

## CRITICAL: Two approvals, and a promotion is its own approval

Every `devops_write` operation changes the hub org or the connected repository.

1. **Gate 1 — the set.** Before `create_work_item`: show the components to **include** (type,
   name, and source), the ones **excluded** (with reasons), the ones to **remove**, the work item
   subject, and the target stage. The approval covers creating the work item, setting it
   `IN_PROGRESS`, committing the files to its branch, syncing it, and opening its change request.
   Then **end your turn**.
2. **Gate 2 — the diff and the promotion.** Before merging the change request: show the change
   request, its file list, the pipeline, the target stage, the work items, and the test level. The
   approval covers the merge, the sync after it, and the promotion to **that one stage**. Then
   **end your turn**.

A promotion deploys metadata to the stage's org, which may be production. **Never promote to a
production stage on an approval given for an earlier stage**, and never bundle gate 2 into gate 1.
There is no tool that undoes a deployment.

Reads (`devops_read`, `soql_query`, `metadata_list`, `metadata_read`) need no approval.

---

## The tools

| Tool            | Operation                 | Required                                     | Optional                                |
| --------------- | ------------------------- | -------------------------------------------- | --------------------------------------- |
| `devops_read`   | `get_pipeline`            | `pipelineId`                                 | —                                       |
| `devops_read`   | `get_work_item`           | `projectId`, `workItemId`                    | —                                       |
| `devops_write`  | `create_work_item`        | `projectId`, `subject`                       | `description`                           |
| `devops_write`  | `update_work_item_status` | `projectId`, `workItemId`, `status`          | —                                       |
| `devops_write`  | `sync_work_item`          | `projectId`, `workItemId`                    | —                                       |
| `devops_write`  | `open_review`             | `workItemId`                                 | —                                       |
| `devops_write`  | `validate_promotion`      | `pipelineId`, `targetStageId`, `workItemIds` | —                                       |
| `devops_write`  | `promote`                 | `pipelineId`, `targetStageId`, `workItemIds` | `testLevel`, `runTests`, `isFullDeploy` |
| `metadata_read` | (no operation)            | `type`, `fullNames`                          | `format` (`source` for DX source files) |

Every call also takes the `context_handle` from `cirra_ai_init`. The complete signatures are in
[references/cirra-mcp-tools.md](references/cirra-mcp-tools.md).

```python
devops_read(operation="get_pipeline", pipelineId="[DevopsPipeline.Id]")
devops_read(operation="get_work_item", projectId="[DevopsProject.Id]", workItemId="[WorkItem.Id]")

# Only after gate 1:
devops_write(operation="create_work_item", projectId="[DevopsProject.Id]",
             subject="Add Region to Account", description="...")
devops_write(operation="update_work_item_status", projectId="[DevopsProject.Id]",
             workItemId="[WorkItem.Id]", status="IN_PROGRESS")
devops_write(operation="sync_work_item", projectId="[DevopsProject.Id]", workItemId="[WorkItem.Id]")
devops_write(operation="open_review", workItemId="[WorkItem.Id]")

# Only after gate 2:
devops_write(operation="promote", pipelineId="[DevopsPipeline.Id]",
             targetStageId="[DevopsPipelineStage.Id]", workItemIds=["[WorkItem.Id]"])
```

The tools build every request body Salesforce requires, and accept either form of a Salesforce ID
(15 or 18 characters). Status values are the uppercase API names: `NEW`, `IN_PROGRESS`,
`IN_REVIEW`, `CLOSED`. `READY_TO_PROMOTE` and `PROMOTED` are set by Salesforce: syncing after the
merge sets the first, promoting sets the second.

The DevOps API reads pipelines and work items only by ID. It cannot list projects or work items,
or read a project by its ID alone. Find IDs with `soql_query` on the hub org.

---

## Inputs to establish first

Read `devops/devops.config.json` in the pipeline repository if it exists: hub org, dev sandbox,
GitHub `owner/repo`, `ids.projectId`, `ids.pipelineId`, `ids.stages`. Otherwise ask for the hub
org, the dev sandbox, the GitHub repository, and the target stage, and resolve the IDs on the hub:

| Object                 | Useful fields                                                                                                       |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------- |
| `DevopsProject`        | `Id`, `Name`, `IsActive`                                                                                            |
| `DevopsPipeline`       | `Id`, `Name`, `SourceCodeRepositoryId`                                                                              |
| `DevopsPipelineStage`  | `Id`, `Name`, `DevopsPipelineId`, `SourceCodeRepositoryBranchId`, `DevOpsEnvironmentId`, `NextStageId`, `IsBundled` |
| `SourceCodeRepository` | `Id`, `Name`, `DefaultBranch`, `RepositoryOwner`, `Provider`                                                        |
| `DevopsEnvironment`    | `Id`, `Name`, `OrgIdentifier`                                                                                       |

```python
soql_query(sObject="DevopsPipelineStage",
           fields=["Id", "Name", "DevopsPipelineId", "NextStageId", "SourceCodeRepositoryBranchId"],
           whereClause="DevopsPipelineId = '[DevopsPipeline.Id]'")
```

Field names differ from what you might guess. `DevopsProject` has **no** `SourceCodeRepositoryId`:
the repository hangs off the pipeline. `DevopsPipelineStage` uses `NextStageId`, not a previous
stage. `DevopsEnvDeployment` has **no** `DevopsPipelineStageId`. Run `sobject_describe` before
writing SOQL against these objects rather than guessing.

`devops_read` `get_pipeline` returns the repository URL and each stage's branch.

---

## Action Workflows

### Discover Changes

1. **`cirra_ai_init`**, and establish the inputs.
2. **Baseline**: the `CreatedDate` of the last `DevopsEnvDeployment` with `Status = 'SUCCESS'` on the
   hub. If there is none, ask for a since-timestamp.
3. **Audit trail** in the sandbox: `soql_query` on `SetupAuditTrail` (`Action`, `Section`,
   `Display`, `CreatedDate`, `CreatedBy.Name`) where `CreatedDate` is on or after the baseline,
   with `sf_user` set to the sandbox connection.
4. **Types to inspect**: the types the audit sections imply (`Custom Objects` gives CustomObject,
   CustomField and ValidationRule; `Manage Users` gives PermissionSet and Profile; `Apex Class`
   gives ApexClass; `Flows` gives Flow), plus the types you changed in this conversation. Never use
   a fixed watch list.
5. **`metadata_list`** per type in the sandbox; keep the components whose `lastModifiedDate` is on
   or after the baseline. Deletions never appear here: take them from audit rows whose `Action`
   contains `delet`.
6. **Reconcile**. Tag every entry with a source:

| Source  | Meaning                                                                                                                               | Default                                               |
| ------- | ------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------- |
| `both`  | In the org and in your own record of changes                                                                                          | include                                               |
| `org`   | Org only: drift, someone else's change, or a side effect (a parent object's timestamp, FLS granted on a profile's own permission set) | exclude with a reason, unless it is a real dependency |
| `model` | You changed it, but discovery missed it (attribute-only edits, uncovered types)                                                       | include                                               |
| `audit` | A deletion or a non-deployable item seen only in the audit trail                                                                      | `remove` if deleted; exclude otherwise                |

Rules of thumb: a deleted field's permission sets must be read again (their FLS row is gone); a new
field's parent object usually does not need to ship; a permission set a profile owns
(`IsOwnedByProfile` true) is never deployable.

For `discover` alone, stop here and report the reconciled set.

### Promote Changes

1. **Discover Changes**, steps 1 to 6.
2. **Gate 1**: show the set and the work item subject; get approval; **end your turn**.
3. **Work item** (hub org):
   1. `devops_write` `create_work_item`. It returns `workItemId` (15 characters) and the work
      item's name (`WI-00000n`).
   2. `devops_write` `update_work_item_status` with `IN_PROGRESS`.
   3. Salesforce creates the branch `WI-00000n` within seconds. Confirm it, and capture the
      18-character `Id`, with `soql_query` on `WorkItem` (`Id`, `Name`, `Status`,
      `SourceCodeRepositoryBranch.Name`) by `Name`.
4. **Files** (dev sandbox): `metadata_read` with `format` `source` for every included component,
   grouped by type. Each component comes back as DX source files keyed by a path relative to the
   package directory; prepend the `packageDirectory` it returns (`force-app/`). Reading a parent
   (`CustomObject:Obj`) returns the object and all its children; reading a child
   (`CustomField:Obj.Fld`) returns only that child. A component with an empty file map and the
   warning "not found" does not exist in the sandbox: report it and leave it out. Never write
   `metadata_read` JSON as file content.

   For every `remove` entry, work out its path (`CustomField` `Obj.Fld` is
   `force-app/main/default/objects/Obj/fields/Fld.field-meta.xml`; a single-file type is
   `force-app/main/default/[dir]/[Name].[suffix]-meta.xml`). If the path is not in the repository,
   say so: there is nothing to delete.

5. **Commit** to the work item branch (see Source control): the files, the deletions, and
   `devops/changes/WI-00000n.json` recording the approved set. Message `WI-00000n: [subject]` plus
   the component list. Push.
6. **Sync**: `devops_write` `sync_work_item`, then verify it (see Verify a sync).
7. **Change request**: `devops_write` `open_review`. It opens a pull request from `WI-00000n` to the
   first stage branch. `REVIEW_PR_ALREADY_EXISTS` means one is already open and is not a failure.
8. **Gate 2**: show the pull request and its file list, the pipeline, the target stage, the work
   item, and the test level; get approval; **end your turn**.
9. **Merge** the pull request with a **merge commit**, never squash or rebase: DevOps Center stores
   the commit SHA.
10. **Sync** again. Expect `WorkItem.Status` to read `READY_TO_PROMOTE` within seconds.
11. **Promote**: `devops_write` `promote` with the pipeline, the target stage and the work item.
    See Promotion.
12. **Verify and report**: see Verify and Report.

### Advance a Stage

Moves what is ready in one stage to the next. There is no whole-stage flag: list the work items.

1. **`cirra_ai_init`**, and resolve the pipeline and its stages.
2. Check with `soql_query` that the source stage's `NextStageId` is the target stage.
3. List the work items in the source stage: `soql_query` on `WorkItem` where
   `DevopsPipelineStageId` is the source stage and `Status` is `READY_TO_PROMOTE` or `PROMOTED`.
4. **Gate 2** for this stage: the pipeline, the source and target stages, every work item, and the
   test level. An approval for an earlier stage does not carry over. **End your turn**.
5. `devops_write` `promote` with all of those work items in `workItemIds`. See Promotion.
6. **Verify and Report**.

### Pipeline Status

Read-only. On the hub: `soql_query` on `WorkItem` (`Name`, `Status`, `DevopsPipelineStageId`,
`SourceCodeRepositoryBranch.Name`), on `DevopsPipelineStage` for the stage names, and on
`DevopsEnvDeployment` (`Name`, `Status`, `CreatedDate`, ordered by `CreatedDate DESC`) for the last
deployments. `devops_read` `get_work_item` and `get_pipeline` add the branch and repository
details.

### Pipeline Setup

Creating a project, a pipeline, its stages and environments, or connecting the repository is not
done through this skill's tools. Say so. When the user needs the steps, read the current Salesforce
Help pages with `sf-help-fetch` rather than reciting them from memory.

---

## Verify a sync

Read `DevopsActivityLog` with `soql_query` where `WorkItemId` is the 18-character work item `Id`
(run `sobject_describe` on it first for its field names). Expect `COMMIT_STARTED`, one
`COMMIT_COMPONENT` per component, and `COMMIT_COMPLETED`, all with `Status = SUCCESS`. Then read the registered set: `WorkItemComponentList` where `WorkItemId` is the
work item, and `WorkItemComponent` where `WorkItemComponentListId` is that list (`MemberType`,
`MemberName`, `ChangeType`, `ChangedBy`, `ChangedOn`). `WorkItemComponent` has **no** `Operation`,
`Type`, `FullName` or `FilePath` field; `ChangeType` is `NEW`, `CHANGE` or `DELETE`.

A component that is committed but not registered will not deploy. Sync again; if it still does not
appear, report it.

## Promotion

- `workItemIds` lists the work items, each `READY_TO_PROMOTE` (or `PROMOTED`, for a later stage).
- `testLevel` defaults to `Default`. `runTests` names Apex test classes for a level that runs
  specified tests.
- Do not pass `isCheckDeploy`. Lifecycle Center does not support validate-only deployment
  ([DevopsEnvDeployment](https://developer.salesforce.com/docs/atlas.en-us.object_reference.meta/object_reference/sforce_api_objects_devopsenvdeployment.htm)),
  so every `promote` deploys. To check a promotion without starting it, use `validate_promotion`.
- `validate_promotion` checks a promotion without starting it. Read `result.success`,
  `result.errorType` and `result.errorDetails`: `result.success: false` is a finding to report, not
  a failed call. The reply's own top-level `success` stays `true` whenever Salesforce answers. For
  a work item whose change request was merged outside Salesforce it answers
  `CHANGE_REQUEST_VALIDATION: ALREADY_MERGED`. That is expected: skip `validate_promotion` for such
  a work item and call `promote` directly.
- `promote` answers with `result.status` `SUBMITTED`, `result.requestId` and
  `result.promotedWorkitemIds`: the deployment has started, not finished. Poll the latest
  `DevopsEnvDeployment` (`Id`, `Name`, `Status`, `DeploymentIdentifier`, `CreatedDate`, ordered
  by `CreatedDate DESC`) until `Status` is
  `SUCCESS` or `ERROR`. On `ERROR`, read `DevopsActivityLog.RequestInfoErrorDetails`, which names
  the missing component.
- Promotion to the last stage closes the work item.

## Verify and Report

Confirm in the **target stage's org** that each included component exists and each removed one is
gone. Do not run these checks on the hub or the sandbox unless that org is the stage you promoted
to.

1. Read the target stage's `DevOpsEnvironmentId` with `soql_query` on `DevopsPipelineStage`.
2. Read that environment's `OrgIdentifier` with `soql_query` on `DevopsEnvironment`. It is the
   18-character id of the Salesforce org the stage deploys to.
3. `sf_connection_read` with action `list`. Pick the connection whose `organization_id` matches
   `OrgIdentifier` on the first 15 characters. If none matches, report the deployment result and
   say the target org is not connected, so the components could not be confirmed there. Do not
   check a different org instead.
4. On that connection, `tooling_api_query` on `FieldDefinition` (`QualifiedApiName`, `Label`,
   `DataType`, `Description`, filtered by `EntityDefinition.QualifiedApiName`), `EntityDefinition`,
   `PermissionSet`, and `FieldPermissions`, with `sf_user` set to the matched connection's
   Salesforce username.

Report the work item, the commit SHA, the pull request, the deployment name, and the result per
component.

## Failure loop

A deployment error names the missing piece ("field X does not exist", "invalid cross reference").
Add it to the set with source `revision`, read its files, commit on the same branch, sync, open
the change request again (`open_review`), merge it with a merge commit, sync again, and promote
again: the same work item. Append the attempt to `devops/changes/WI-00000n.json`. The added
component needs its own gate 1, and the merge and the promotion need gate 2 again.

---

## Source control

Files must be in **DX source format** (`force-app/main/default/objects/X/fields/Y.field-meta.xml`,
`force-app/main/default/permissionsets/N.permissionset-meta.xml`). A custom field on a standard
object needs only its `fields/` file, no object file. `sfdx-project.json` must exist at the root of
the stage branch, with a `sourceApiVersion` matching the `apiVersion` `metadata_read` returns.
Deletions are file deletions on the branch; DevOps Center registers them as `DELETE`.

**With a shell (`git`, `gh`):**

1. `git fetch origin --prune`, then `git checkout -B WI-00000n origin/WI-00000n`.
2. Write the files, delete the remove paths, commit once, push.
3. Show the diff with `gh pr diff [number]`; merge with `gh pr merge [number] --merge`.

**With a GitHub MCP server:** `push_files` writes the files to the work item branch in one commit;
`delete_file` removes one file per commit; `merge_pull_request` with `merge_method` `merge` merges
the change request. Sync after the last commit, then check that every component appears in the
registered set (see Verify a sync).

### Environments

- **Claude Chat**: no shell. Everything goes through the Cirra AI MCP Server and a GitHub MCP
  server.
- **Claude Code**: `git` and `gh` run in the shell. When the repository holds the Cirra AI DevOps
  kit (`devops/bin/devops-*.sh`), its scripts run the same flow with the Salesforce CLI; this skill
  does not need them.
- **Cowork with a connected folder** (`device_bash`): an isolated Ubuntu VM, not the user's own
  machine. Their `gh`, `~/.config/gh` and keychain are outside the mount. Consequences:
  - **No process survives between calls**, and each call has a time limit, so
    `gh auth login --web` cannot wait for the user. Prefer a connected GitHub MCP server.
    Otherwise install `gh` into `$HOME/bin` and run GitHub's OAuth device flow across two calls:
    `POST https://github.com/login/device/code` with `client_id=178c6fc778ccc68e1d6a` (gh's
    public OAuth app) and `scope=repo read:org`; show the user the `user_code` and
    `https://github.com/login/device`; after they approve,
    `POST https://github.com/login/oauth/access_token` with the `device_code`, and pipe the result
    straight into `gh auth login --with-token`. Never print the token. Finish with
    `gh auth setup-git`. This sign-in does not survive the session.
  - **The mount blocks deletes by default**, so git cannot remove `.git/index.lock` and every
    commit stalls. Request delete permission for the repository folder before the first commit.
  - Set a git identity in the repository (`git config --local user.name` and `user.email`)
    matching earlier commits; the VM has no global git configuration.

---

## Execution modes

This skill supports four execution modes — see `references/execution-modes.md` for detection logic
and full details, and `references/mcp-pagination.md` for handling large MCP responses.

## Execution Model

**REMOTE-ONLY MODE**: Cirra AI MCP operates directly against the connected orgs.

| Operation                  | Tool                                                  | Notes                                         |
| -------------------------- | ----------------------------------------------------- | --------------------------------------------- |
| Find project, stage, items | `soql_query` on the hub                               | the DevOps API cannot list them               |
| Pipeline and work item     | `devops_read` (`get_pipeline`, `get_work_item`)       | read-only                                     |
| What changed               | `soql_query` on `SetupAuditTrail`, `metadata_list`    | in the sandbox, with `sf_user`                |
| Source files               | `metadata_read` with `format` `source`                | in the sandbox; never JSON as file content    |
| Work item and review       | `devops_write` (`create_work_item` ... `open_review`) | gate 1                                        |
| Register the commit        | `devops_write` (`sync_work_item`)                     | after every push and after the merge; verify  |
| Promote                    | `devops_write` (`promote`)                            | gate 2, per stage; poll `DevopsEnvDeployment` |

**CRITICAL**: Always call `cirra_ai_init()` FIRST.

---

## Reading Errors

| Response                                                            | Meaning                                                                  | What to do                                                                                                  |
| ------------------------------------------------------------------- | ------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------- |
| Refused by Cirra AI (access category)                               | The Cirra AI connection lacks DevOps access (`devops_write` needs write) | Report it; the Cirra AI team admin changes the connection's access. Retrying fails the same way.            |
| `INSUFFICIENT_ACCESS` or 403 from Salesforce                        | The connected Salesforce user lacks a DevOps Center permission set       | Say which access is missing and which Salesforce user lacks it, and end your turn. Do not grant it unasked. |
| `REVIEW_PR_ALREADY_EXISTS` on `open_review`                         | A change request is already open for the work item                       | Not a failure; continue with the open one.                                                                  |
| `CHANGE_REQUEST_VALIDATION: ALREADY_MERGED` on `validate_promotion` | The change request was merged outside Salesforce                         | Expected; call `promote` directly.                                                                          |
| A status refused by `update_work_item_status`                       | `READY_TO_PROMOTE` and `PROMOTED` are set by Salesforce                  | Sync after the merge; promote.                                                                              |
| `DevopsEnvDeployment.Status` is `ERROR`                             | The deployment failed in the target org                                  | Read `DevopsActivityLog.RequestInfoErrorDetails`; follow the Failure loop.                                  |

---

## Never

- Promote without gate 1, or to a production stage on an approval given for an earlier stage.
- Write `WorkItemComponent` or `WorkItemComponentList` records directly: they are DevOps Center's
  record of real commits.
- Set `READY_TO_PROMOTE` or `PROMOTED` by hand instead of syncing: the deployment is empty.
- Move a work item to another stage by updating `DevopsPipelineStageId`: only `promote` moves it,
  and a work item moved by hand sits in a stage its changes were never deployed to.
- Squash or rebase the change request.
- Delete work item branches; DevOps Center archives them itself (`~WI-00000n`).
- Use `metadata_read` JSON as file content.
- Trust the sync's `result.hasUpdates` flag.

To change a work item's `Subject`, `Description` or `AssignedToId`, use `sobject_dml` update on
`WorkItem`; it needs the same DevOps access.

---

## Cross-Skill Integration

| From / To         | Direction            | When                                                                  |
| ----------------- | -------------------- | --------------------------------------------------------------------- |
| sf-devops-promote | -> sf-metadata       | Build or fix the metadata in the sandbox before it ships              |
| sf-devops-promote | -> sf-permissions    | Find who has the DevOps Center permission sets, after an access error |
| sf-devops-promote | -> sf-apex           | Apex test classes for a test level that runs specified tests          |
| sf-devops-promote | -> sf-help-fetch     | Current Salesforce Help steps for pipeline setup                      |
| sf-metadata       | -> sf-devops-promote | Ship sandbox changes through the DevOps Center pipeline               |

---

## Dependencies

- **Cirra AI MCP Server** (required): `cirra_ai_init`, `devops_read`, `devops_write`, `soql_query`,
  `metadata_list`, `metadata_read` (with `format` `source`), `tooling_api_query`.
- **Source control** (required): `git` and `gh` in a shell, or a GitHub MCP server.
- **sf-help-fetch** (optional): for current Salesforce Help steps.

---

## Notes

- **Remote orgs only.** All calls target the connected hub org and dev sandbox.
- **A promotion is not done when the call returns.** It starts a deployment. Report it as done only
  when `DevopsEnvDeployment.Status` reads `SUCCESS`.
- **Sources:** the procedure and field names were run against a live next-gen DevOps Center org
  (September 2026) and checked against the source of `@salesforce/plugin-devops-center` 2.2.0.
  The DevOps Connect resources are not in the Connect REST API Developer Guide.
