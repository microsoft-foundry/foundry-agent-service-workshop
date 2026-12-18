# Lab 02.4 - Web API: instructions for coding agents

Read the root `AGENTS.md` and this folder's `README.md`.

## Goal
- Connect the read-only outdoor inventory API using OpenAPI and the existing project connection.

## Prerequisites and state
- Lab 02.3 is complete. Confirm setup created `inventory-api` in the same project.
- Use the portal unless the learner's generated manifest already matches the saved version, including the Foundry IQ integration. For azd, edit only that manifest.

## Settings
| Name | Secret? | Source |
|---|---|---|
| `INVENTORY_API_URL`, `AZURE_AI_PROJECT_ID` | No | Setup azd environment |
| `inventory-api` | No (connection name only) | Workshop setup |
| API key | Yes | Already stored in the Foundry connection; never retrieve it |

## Steps
1. Read the API operations with the learner. Ask before replacing an existing generated schema.
2. Follow the selected path. Ask before deploying a new agent version.
3. Ask the learner to predict the calls, then try the budget and unknown SKU questions.

## Human steps
- Pause for portal edits and trace inspection. Wait for the learner to report the operations and results.

## Verify
- Both API operations are exposed, but the schema endpoint is absent. Earlier tools remain attached.
- The trace shows an outdoor API search and a failed lookup for `NOT-A-SKU`. No secret appears in the definition or traces.

## Teach-back
1. What does the schema do that the project connection doesn't?
2. Why is an unknown SKU different from a product with zero stock?

## Cost
- About 20 minutes. Chat uses the model; the setup inventory API stays deployed.

## Cleanup
- Keep the agent and the shared connection. Follow the [cleanup lab](../../06-clean-up/) when finished.

## Known issues
- If the portal doesn't offer the existing connection, don't enter a key or create another connection. Ask the organizer unless the learner meets the manifest prerequisite.

## Don't
- Don't retrieve the API key, create a replacement connection, or add write operations.
