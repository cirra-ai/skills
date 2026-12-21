# sf-devops-promote

Salesforce DevOps Center (Lifecycle Center) skill for AI coding tools. Find what changed in a dev sandbox, agree the set to ship, work a DevOps Center work item, and promote it through a pipeline stage, via the Cirra AI MCP Server for Salesforce and git, gh or a GitHub MCP server for source. The Salesforce CLI is not needed.

## Features

- **Discover changes**: Reads the sandbox's Setup Audit Trail and the metadata changed since the last successful deployment, and reconciles it with what was changed in the conversation, so nothing is shipped by accident and nothing is missed.
- **Work items**: Creates the work item, sets its status, commits the components to its branch as DX source files, and opens its change request.
- **Sync and verify**: Syncs the work item after every push and after the merge, and checks that Salesforce registered every component before promoting.
- **Promote**: Promotes one work item, or everything ready in a stage, to the next stage, and follows the deployment until it succeeds or fails.
- **Failure loop**: Reads the deployment error, adds the missing component to the same work item, and promotes again.
- **Two approvals**: The set is approved before anything is created; the diff and the promotion are approved before the merge. A production stage always gets its own approval.

## Installation

For full installation instructions (various AI tools), see the [root README](../../../../README.md).

## Usage

### 1. Invoke the skill

```
Skill: sf-devops-promote
Request: "Promote my sandbox changes to UAT"
```

Or in CLIs:

```
/sf-devops-promote discover what changed in the dev sandbox since the last release
/sf-devops-promote promote the new Region field on Account to UAT
/sf-devops-promote advance everything ready in UAT to production
/sf-devops-promote status what is where in the pipeline
```

### 2. The set is agreed before anything is created

The skill lists what changed in the sandbox, what it would include and exclude and why, and what it would delete, and waits for your approval before it creates a work item.

### 3. Each promotion is approved on its own

Before the merge, the skill shows the change request, its files, the pipeline, the target stage and the test level. An approval for one stage never carries over to the next.

### Common Operations

| Operation         | Example Request                                           |
| ----------------- | --------------------------------------------------------- |
| Discover changes  | "What changed in the dev sandbox since the last release?" |
| Promote changes   | "Ship the new Account fields to UAT"                      |
| Advance a stage   | "Move everything ready in UAT to production"              |
| Pipeline status   | "Which work items are waiting in UAT?"                    |
| Fix a failed push | "The promotion failed, fix it and try again"              |

## Related Skills

| Skill          | When to Use                                                  |
| -------------- | ------------------------------------------------------------ |
| sf-metadata    | Build or fix the metadata in the sandbox before it ships     |
| sf-permissions | Find who has the DevOps Center permission sets               |
| sf-apex        | Apex test classes for a test level that runs specified tests |
| sf-help-fetch  | Current Salesforce Help steps for setting up a pipeline      |

## Cirra AI MCP Tools — for developers

> This section is for Salesforce developers building integrations. Admins can skip it.

| Operation                         | MCP Tool                                                                         |
| --------------------------------- | -------------------------------------------------------------------------------- |
| Read a pipeline or a work item    | `devops_read` (`get_pipeline`, `get_work_item`)                                  |
| Create and work a work item       | `devops_write` (`create_work_item`, `update_work_item_status`, `sync_work_item`) |
| Open the change request           | `devops_write` (`open_review`)                                                   |
| Validate or run a promotion       | `devops_write` (`validate_promotion`, `promote`)                                 |
| Find projects, stages, work items | `soql_query` on `DevopsProject`, `DevopsPipelineStage`, `WorkItem`               |
| Source files for the branch       | `metadata_read` with `format` `source`                                           |

Each operation maps to one fixed Salesforce resource: no tool takes a free-form path or HTTP method.

## Requirements

- An AI coding tool with skill/plugin support
- Cirra AI MCP Server, in a release that provides `devops_read` and `devops_write`, with DevOps write access on the hub org's connection
- A next-gen DevOps Center pipeline connected to a GitHub repository
- `git` and `gh` in a shell, or a GitHub MCP server
- The DevOps Center permission sets for the Salesforce user the hub connection runs as

## License

Cirra AI License — see [LICENSE](LICENSE) for details.

This plugin is designed for use with Cirra AI, a commercial product developed by Cirra AI, Inc. The plugin and its contents are provided independently and are not part of the Cirra AI product itself. Use of Cirra AI is subject to its own separate terms and conditions.
