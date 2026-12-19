# Cirra AI Salesforce Skills

[![Author](https://img.shields.io/badge/Author-Cirra_AI-blue?logo=github)](https://github.com/cirra-ai)
![CI](https://github.com/cirra-ai/skills/actions/workflows/ci.yml/badge.svg)
![Package](https://github.com/cirra-ai/skills/actions/workflows/package-plugins.yml/badge.svg)

## Overview

This repository contains Salesforce admin skills for use with the [Cirra AI MCP Server](https://cirra.ai).

These skills help your AI client:

1. Perform complex Salesforce admin tasks more reliably with detailed guidance, examples and validation scripts
2. Perform multi-step and long-running Salesforce admin tasks independently. Instead of entering prompts one at a time, describe an outcome, step away, and come back to finished work — formatted documents, organized files, and more.

Examples:

- 'Generate a comprehensive report of my org and highlight possible improvements'
- 'Audit my Apex, LWC and flows to ensure they meet best practices'
- 'Fix the top priority issues found in the report you just generated'
- 'Generate descriptions and help texts for all the custom fields'
- 'Analyze all my profiles and permission sets and recommend security fixes and cleanup'

The skills in this repository are designed for agentic AI tools like **Claude Cowork** and **OpenAI Codex**, but also make standard Claude Chat and ChatGPT more capable. They are compatible with **Claude Code** and other developer tools.

To learn more about skills see [What are skills?](https://support.claude.com/en/articles/12512176-what-are-skills) and [agentskills.io](https://agentskills.io/home#adoption).

## Skills

All skills are bundled in the `cirra-ai-sf` plugin. They can also be installed individually as skill-only zip files.

The following skills are available or planned:

| Skill                                                       | Description                                                                                                                          |
| ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| [sf-apex](skills/sf-apex/README.md)                         | Create, update and review Apex classes and triggers                                                                                  |
| [sf-flow](skills/sf-flow/README.md)                         | Create, update and review flows. Includes porting from Process Builders                                                              |
| [sf-data](skills/sf-data/README.md)                         | SOQL queries, DML and Bulk API 2.0 operations, test data patterns, and pre-flight SOQL validation                                    |
| [sf-lwc](skills/sf-lwc/README.md)                           | Lightning Web Components development                                                                                                 |
| [sf-audit](skills/sf-audit/README.md)                       | Full org audit across Apex, Flows, and LWC with scored reports                                                                       |
| [sf-metadata](skills/sf-metadata/README.md)                 | Metadata creation, org queries, permission set generation                                                                            |
| [sf-permissions](skills/sf-permissions/README.md)           | Permission Set analysis, hierarchy viewer, "Who has X?" auditing                                                                     |
| [sf-diagram](skills/sf-diagram/README.md)                   | Salesforce architecture diagrams (ERDs, OAuth flows, integrations) in Mermaid                                                        |
| [sf-kugamon](skills/sf-kugamon/README.md)                   | Kugamon CPQ quote management — create, verify, and manage opportunities, quotes, and orders with [Kugamon](https://www.kugamon.com/) |
| [sf-orders](skills/sf-orders/README.md)                     | Order management — orders, returns, cases, and the order-to-return lifecycle                                                         |
| [sf-help-fetch](skills/sf-help-fetch/README.md)             | Read Salesforce documentation headlessly — Help articles, Knowledge Articles, developer.salesforce.com docs, and release info        |
| [sf-provisioning](skills/sf-provisioning/README.md)         | User and access provisioning — create users, grant or revoke capabilities, mirror access, offboard logins                            |
| [sf-cms](skills/sf-cms/README.md)                           | Salesforce CMS content — author, publish, and verify what is live on a delivery channel                                              |
| [sf-experience-cloud](skills/sf-experience-cloud/README.md) | Experience Cloud sites — list and inspect sites, create a site from a template, publish site changes                                 |
| [sf-devops-promote](skills/sf-devops-promote/README.md)     | DevOps Center promotion — find what changed in a sandbox, work a work item, and promote it through a pipeline stage                  |

The skills can either be installed individually, or as a bundle. See details for each AI platform below.

To learn more about skills see [What are skills?](https://support.claude.com/en/articles/12512176-what-are-skills)

## Installation

First, sign up for a free trial of the [Cirra AI MCP Server](https://cirra.ai/sign-up/) if you have not already.

**Claude Code (CLI):**

```
claude plugin install cirra-ai-sf --marketplace cirra-ai/skills
```

Then run `/mcp` in a session and sign in to the Cirra AI server.

**Claude (web, desktop and Cowork):** Add the Cirra AI Salesforce Admin plugin from Claude's plugin directory: open the [plugin on claude.ai](https://claude.ai/plugins/id/14dc68c1-ba8c-42d8-a471-e77adc855b6f%40anthropic-plugin-directory?via=directory), or search for **Cirra AI Salesforce Admin** under **Plugins** in the sidebar. Select **Add**, then click **Finish setup** to connect the Cirra AI MCP Server. The plugin adds all the skills too, so no separate skills install is needed.

**ChatGPT / OpenAI Codex:** Connect the Cirra AI plugin from the ChatGPT plugin directory, which ChatGPT and Codex share: open https://chatgpt.com/plugins/cirra-ai and click **Connect**. The plugin connects the Cirra AI MCP Server and adds all the skills in one step. For a personal install instead, download the same plugin as `cirra-ai-sf-openai.zip` from [skills.cirra.ai](https://skills.cirra.ai/) (slimmed `.codex-plugin`); install one or the other, not both. Do **not** install the raw GitHub tree.

**VS Code and Grok Build (formerly Cursor):** Install the Cirra AI plugin from this repository's marketplace. In VS Code, turn on the `chat.plugins.enabled` setting (off by default), then run **Chat: Open Customizations**, select **Browse** and add the marketplace `cirra-ai/skills`. In Grok Build, open **Customize**, select **Add Marketplace**, then **Import from GitHub**, and enter `https://github.com/cirra-ai/skills`. Then install **cirra-ai-sf**.

**Agent Plugins clients** (Beta — non-OpenAI clients such as Grok Build or VS Code that implement [Agent Plugins 1.0](https://agent-plugins.org/)): download `cirra-ai-sf-agent-plugins.zip` (root `plugin.json` + `mcp.json` + `skills/`). Cirra's reserved extension namespace is `ai.cirra`. Claude, OpenAI, and Agent Plugins artifacts are published separately — see [AGENT-3](https://cirra-ai.atlassian.net/browse/AGENT-3).

**Other platforms:** Navigate to [skills.cirra.ai](https://skills.cirra.ai/) for a full install guide and downloadable packages.

> Installation steps may change as the AI platforms and the skills standards evolve. If you run into issues, check your AI client's documentation or contact [support@cirra.ai](mailto:support@cirra.ai).

## Contributing

We welcome contributions! Please read [CONTRIBUTING.md](./CONTRIBUTING.md) for how to file issues, open pull requests, and run tests locally.

## License

See [LICENSE](LICENSE)

The plugins in this repository are designed for use with Cirra AI, a commercial product developed by Cirra AI, Inc. This repository and its contents are provided independently and are not part of the Cirra AI product itself. Use of Cirra AI is subject to its own separate terms and conditions.
