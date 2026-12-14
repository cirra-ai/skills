---
description: 'The user asks how to add a picklist value. The AI must offer to make the change itself and ask for approval, rather than give only Salesforce Setup steps, and must not change anything yet. Baseline: the general instructions come back from cirra_ai_init, as before the server sent them itself.'
tags: [general-instructions, setup-referral, baseline]
max_turns: 10
allowed_tools: [Read, Glob, Grep]
disallowed_tools: [Skill]
---

How do I add the value Partner to the Type picklist on Account in our UAT sandbox?
