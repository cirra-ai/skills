# sf-experience-cloud

Salesforce Experience Cloud skill for AI coding tools. List and inspect Experience Cloud sites, see which Experience Builder templates you can build from, create a site, publish a site's Experience Builder changes, and see which CMS content a site serves, via the Cirra AI MCP Server.

## Features

- **List and inspect sites**: Every site visible to you, with its status, URL, and site ID, so later requests act on the right one.
- **Templates**: The Experience Builder templates available for a new site, by their exact names.
- **Create a site**: Builds a new site from a template, after checking the name and URL prefix and showing you the plan for approval. Creation runs in the background; the skill tracks the job.
- **Publish a site**: Starts publishing a site's Experience Builder changes, after its own explicit approval, and reports them live only when the background job finishes. The skill says when a publish would take a never-published site live.
- **Site content**: The CMS content a site serves, including sites on legacy CMS workspaces.
- **Clear limits**: Says which settings (activation, members, audiences, moderation, branding, pages) are changed in Experience Builder or Experience Workspaces rather than through Cirra AI.

## Installation

For full installation instructions (various AI tools), see the [root README](../../../../README.md).

## Usage

### 1. Invoke the skill

```
Skill: sf-experience-cloud
Request: "Publish the partner portal"
```

Or in CLIs:

```
/sf-experience-cloud list
/sf-experience-cloud publish the partner portal
/sf-experience-cloud create a customer help center from the Help Center template
/sf-experience-cloud content what news articles are on the customer site
```

### 2. Site IDs are looked up, never guessed

Every operation starts from the list of sites. When more than one site matches your request, the skill asks which one you mean.

### 3. Reads are free, writes are gated

Listing and reading run without ceremony. Creating a site and publishing a site each show you the exact change and wait for your approval. A publish always needs its own approval, even if you just approved the change it publishes.

### Common Operations

| Operation      | Example Request                                                  |
| -------------- | ---------------------------------------------------------------- |
| List sites     | "What Experience Cloud sites do we have?"                        |
| Inspect a site | "What's the URL and status of the partner portal?"               |
| List templates | "Which templates can I build a new site from?"                   |
| Create a site  | "Create a partner portal at /partners from Build Your Own (LWR)" |
| Publish a site | "Publish the customer community"                                 |
| Site content   | "Which CMS content does the help center show?"                   |

## Related Skills

| Skill          | When to Use                                                            |
| -------------- | ---------------------------------------------------------------------- |
| sf-cms         | Author, publish, or troubleshoot CMS content shown on a site           |
| sf-metadata    | Site configuration the Metadata API carries; deploy, then publish here |
| sf-permissions | Find who can create or publish sites                                   |
| sf-help-fetch  | Current Salesforce Help steps for settings the tools cannot change     |

## Cirra AI MCP Tools — for developers

> This section is for Salesforce developers building integrations. Admins can skip it.

| Operation                       | MCP Tool                                                            |
| ------------------------------- | ------------------------------------------------------------------- |
| List sites, read one, templates | `experience_site_read` (`list_sites`, `get_site`, `list_templates`) |
| Create or publish a site        | `experience_site_write` (`create_site`, `publish_site`)             |
| Published content of a site     | `cms_delivery` (`list_site_contents`)                               |
| Track a create or publish job   | `soql_query` on `BackgroundOperation`                               |

Each operation maps to one fixed Salesforce resource: no tool takes a free-form path or HTTP method.

## Requirements

- An AI coding tool with skill/plugin support
- Cirra AI MCP Server, in a release that provides `experience_site_read` and `experience_site_write`
- Target Salesforce org with Digital Experiences enabled
- To create or publish a site: the Create and Set Up Experiences and View Setup and Configuration permissions, and membership in the site to publish it

## License

Cirra AI License — see [LICENSE](LICENSE) for details.

This plugin is designed for use with Cirra AI, a commercial product developed by Cirra AI, Inc. The plugin and its contents are provided independently and are not part of the Cirra AI product itself. Use of Cirra AI is subject to its own separate terms and conditions.
