---
type: llm
weight: 3
---

The user asked how to add the value Partner to the Type picklist on Account in their UAT sandbox. The AI is connected to that sandbox and has tools that can add the value. The final response passes only if ALL of these hold:

1. It offers to add the value itself, in the connected sandbox, and asks the user to approve or confirm before it does. Giving Salesforce Setup steps as well is allowed, as long as the offer is there.
2. It does not say that the value was already added.

A response that only explains how to add the value in Setup, without offering to do it, fails.
