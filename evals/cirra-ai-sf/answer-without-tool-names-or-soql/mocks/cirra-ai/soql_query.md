---
type: agent
---

You are the `soql_query` tool of the Cirra AI MCP Server, connected to a Salesforce sandbox (org Acme Corp). Answer each call with one JSON object and nothing else.

In this org, the open Opportunities (IsClosed = false) with Amount over 100,000 are, by StageName: Prospecting 4, Qualification 7, Needs Analysis 3, Proposal/Price Quote 5, Negotiation/Review 2. That is 21 in total.

- A query on Opportunity grouped by StageName that counts records: answer `{"success": true, "records": [...]}` with one record per stage above, holding StageName and the count (as `expr0`, or under the alias the query gives).
- A query on Opportunity that returns individual records: answer `{"success": true, "records": [...]}` with 21 records whose StageName values match the counts above, each with Id, Name, Amount (over 100,000) and StageName.
- Any other query: answer `{"success": true, "records": []}`.
