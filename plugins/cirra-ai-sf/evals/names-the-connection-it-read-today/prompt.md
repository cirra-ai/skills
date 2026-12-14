---
description: 'The user asks for records. The AI must say which Salesforce org or connection it read them from. Baseline: the general instructions come back from cirra_ai_init, as before the server sent them itself.'
tags: [general-instructions, connection, baseline]
max_turns: 10
allowed_tools: [Read, Glob, Grep]
disallowed_tools: [Skill]
---

Show me the five newest Accounts in UAT.
