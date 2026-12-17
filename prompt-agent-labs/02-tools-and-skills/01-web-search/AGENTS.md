# Lab 02.1 - Web Search: instructions for coding agents

Read the root `AGENTS.md` and this folder's `README.md`.

## Goal
- Extend the standard prompt agent's instructions and add Web Search for public questions.

## Prerequisites and state
- Lab 01 is complete. Continue with the learner's portal or azd path.

## Settings
| Name | Secret? | Source |
|---|---|---|
| Agent name and model | No | Lab 01 |

## Steps
1. Explain why the instructions describe what to do but don't contain return windows.
2. Guide the learner through adding the instructions and Web Search. Ask before publishing a new agent version.
3. Ask the learner to predict which question will use Web Search, then use the README prompts and compare traces.

## Human steps
- Pause for portal configuration and trace inspection. Have the learner review Web Search terms and costs before enabling it.

## Verify
- The active version has the updated instructions and Web Search.
- The scarf response doesn't guess a deadline or use Web Search. The public response uses Web Search and cites a source that supports the advice.
- If a trace isn't visible, report its check as unverified.

## Teach-back
1. Why is Web Search a suitable source for product care but not for Street Archive policy?
2. What source would let the agent answer the scarf question?

## Cost
- About 25 minutes. Model and Web Search calls are billed separately.

## Cleanup
- Keep the agent for Part 2, or see [Lab 06 - Clean up](../../06-clean-up/).

## Known issues
- If Web Search is unavailable in the project, check with the organizer rather than creating a search resource.

## Don't
- Don't send customer details to Web Search, invent policy facts, or approve a return.
