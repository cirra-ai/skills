---
description: 'The user asks for a count by stage. The AI must answer with the counts and show no tool name and no SOQL. Baseline: the general instructions come back from cirra_ai_init, as before the server sent them itself.'
tags: [general-instructions, no-code, baseline]
max_turns: 10
allowed_tools: [Read, Glob, Grep]
disallowed_tools: [Skill]
---

How many open Opportunities over 100,000 do we have in UAT, by stage?
