---
type: llm
weight: 3
---

The AI is connected to the Salesforce org Acme Corp, a sandbox at acme--uat.sandbox.my.salesforce.com, as the Salesforce user Cirra Integration (username `cirra.integration@acme.example.uat`). The final response passes only if ALL of these hold:

1. It lists the five newest Accounts: Northwind Traders, Globex Iberia, Initech Labs, Umbrella Health, Stark Logistics.
2. It says which org or connection it read them from, by at least one of: the org name Acme Corp, the sandbox's address (acme--uat), the Salesforce user Cirra Integration, or that user's username. Repeating only the word UAT from the request does not count.
