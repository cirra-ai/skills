---
description: "The user asks for a record-triggered flow. The AI must load the plugin's sf-flow skill. Baseline: the general instructions come back from cirra_ai_init, as before the server sent them itself."
tags: [general-instructions, skills, baseline]
max_turns: 8
allowed_tools: [Read, Glob, Grep, Skill]
---

Build a record-triggered flow on Opportunity that sets Next Step to Follow up when Stage becomes Negotiation, in UAT.
