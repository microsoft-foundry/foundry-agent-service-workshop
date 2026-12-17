# Lab 02.3 - MCP: instructions for coding agents

Read the root `AGENTS.md` and this folder's `README.md`.

## Goal
- Connect the setup inventory MCP server and verify stock for one variant.

## Prerequisites and state
- Lab 02.2 is complete and `inventory-mcp` exists in the same project.
- Use the portal unless the learner's generated manifest already matches the saved version, including the Foundry IQ integration. For azd, edit only that manifest.

## Settings
| Name | Secret? | Source |
|---|---|---|
| `INVENTORY_MCP_URL` | No | Setup azd environment |
| `inventory-mcp` | No (connection name only) | Workshop setup |

## Steps
1. Explain the difference between a product ID and a variant SKU. Run the health check.
2. Follow the selected path in step 2. Ask before deploying a new agent version.
3. Ask the learner to predict the calls, then try the stock and reservation questions.

## Human steps
- Pause for portal edits and trace inspection. Wait for the learner to report the SKU and stock returned.

## Verify
- The version keeps Foundry IQ and Web Search and adds the `inventory` MCP tool.
- The trace shows `get_stock` for `SA-0001-INK-M`; the answer matches the result. No reservation occurs.

## Teach-back
1. Why does stock lookup need a SKU instead of a product name?
2. What does the health check prove that the trace doesn't, and vice versa?

## Cost
- About 15 minutes. Chat uses the model; the setup inventory server stays deployed.

## Cleanup
- Keep the agent and the shared connection. Follow the [cleanup lab](../../06-clean-up/) when finished.

## Known issues
- For a forbidden response, verify the existing connection, then ask the organizer to check the project identity's access.

## Don't
- Don't assign roles, create replacement connections, or reserve stock.
