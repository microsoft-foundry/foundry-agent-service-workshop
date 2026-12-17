# Lab 02.5 - Toolbox: instructions for coding agents

Read the root `AGENTS.md` and this folder's `README.md`.

## Goal
- Replace the three direct integrations with the setup Toolbox and compare traces.

## Prerequisites and state
- Lab 02.4 is complete. Confirm the Toolbox exists in this project and the learner has a unique `LAB_ID` and Foundry Project Manager access to create a connection.
- Use the portal unless the learner's generated manifest already matches the saved version, including the Foundry IQ integration. For azd, edit only that manifest.

## Settings
| Name | Secret? | Source |
|---|---|---|
| `FOUNDRY_PROJECT_ENDPOINT` | No | Setup azd environment |
| Toolbox version and MCP URL | No | `azd ai toolbox show` |
| `LAB_ID` | No | Learner's unique workshop identifier |

## Steps
1. Read the Toolbox version and explain the versioned endpoint.
2. Ask before creating the learner-scoped connection. Don't overwrite a connection.
3. Follow the selected path. Keep the instructions, Web Search, and approval requirement. Ask before deploying.
4. Ask the learner to predict the tool calls before the three questions.

## Human steps
- Pause for portal edits, each tool approval, and trace inspection.

## Verify
- The direct knowledge base and inventory tools are detached only from the agent. Its Toolbox MCP URL matches its connection target exactly.
- The trace shows the three source-prefixed operations and the replies meet the checks.

## Teach-back
1. What changed in the agent definition when you moved to a Toolbox?
2. Whose sign-in authenticates the Toolbox call?

## Cost
- About 20 minutes. Chat and policy retrieval use the model; the setup resources stay deployed.

## Cleanup
- Keep the agent for [Lab 03 - Evaluations](../../03-evaluations/) and the connection until [Lab 06 - Clean up](../../06-clean-up/). Never delete the shared Toolbox.

## Known issues
- For a forbidden call, verify the target and ask the organizer to check the learner's Foundry User access.

## Don't
- Don't replace shared connections, authorize as a different user, disable approval, or change roles.
