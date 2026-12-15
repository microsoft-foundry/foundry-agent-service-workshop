# MCP: instructions for coding agents

Read root `AGENTS.md` and this folder's README.

## Goal
- Extend the Lab 03.1 shopping assistant with the setup-deployed inventory MCP server; deploy a new version of the same agent.

## Prerequisites and state
- Lab 03.1 is complete. Reuse the root azd environment, deployed agent, unique `LAB_ID`, Python 3.14, and uv.
- Setup deployed `inventorymcp` with Microsoft Entra authentication and the `Inventory.Read` app role, assigned to the learner and owned by the learner. If it was skipped, stop and ask before deploying that setup service.
- Run all commands from the repository root. Read the README before running steps.
- Check preview hosting and MCP usage against the linked official docs or CLI help.

## Settings
| Name | Secret? | Source |
|---|---|---|
| `LAB_ID` | No | Root azd environment; retain the learner's unique value |
| `INVENTORY_MCP_URL` | No | Setup azd environment, copied to root in step 1; base URL without `/mcp` |
| `INVENTORY_MCP_AUDIENCE` | No | Setup azd environment, copied to root in step 1; app ID URI used to request tokens |
| `INVENTORY_MCP_SP_ID`, `INVENTORY_MCP_READ_ROLE_ID` | No | Setup azd environment; read in step 5 to assign the agent's app role |
| `AZURE_SUBSCRIPTION_ID`, `AZURE_RESOURCE_GROUP`, `SERVICE_INVENTORYMCP_RESOURCE_NAME` | No | Setup azd environment; the client-list helper uses these to locate the Container App |
| `FOUNDRY_PROJECT_ENDPOINT` | No | Existing root azd environment |
| `AZURE_AI_MODEL_DEPLOYMENT_NAME` | No | Existing root azd environment |
| `AZURE_AI_SEARCH_ENDPOINT` | No | Copied in Lab 03.1 |
| `AZURE_AI_SEARCH_KNOWLEDGE_BASE` | No | Copied in Lab 03.1 |
| Keys, tokens, connection strings | Yes | Never print or request |

Check azd exit codes before using captured settings; errors can appear on stdout.

## Steps
1. Copy the MCP URL and audience and set terminal variables using README step 1. Report settings as set or missing. Ask for a prediction, then show the unauthenticated `/mcp` call returns `401`.
2. Install this lab's requirements in the existing root virtual environment. Discover tools with `explore.py`; it uses the learner's sign-in.
3. Before each experiment in step 2, ask for a prediction; let the learner compare per-location results and unknown-SKU behavior.
4. Explain step 3's code changes: token auth per request, discovery, the expanded tool list, async initialization, and unchanged earlier tools.
5. Follow step 4 to change only the existing agent service's project path and add both MCP env bindings. Keep Search settings, identity, model, protocol, and checkpointing.
6. Ask before README step 5, then assign `Inventory.Read` to the existing agent's instance identity and add its client ID to the Container App list. Run client-list updates and setup reruns one at a time. Don't print tokens.
7. Run `azd ai agent doctor --local-only`. Ask before deployment, then deploy only the existing agent service.
8. Ask for predictions, run the step 6 questions in fresh conversations, and stop for trace inspection.
9. Have the learner compare the stock answer with the direct lookup, confirm the trace, and ask the teach-back questions.

## Human steps
- Step 5, only if the assignment is denied: a Cloud Application Administrator or Application Administrator assigns `Inventory.Read` to the agent identity. This is a service-principal application-permission assignment; an app owner alone can't grant it.
- Step 5, only if client-list access is denied: a Container App operator runs the helper using the same setup environment and the agent's client ID.
- Step 6: learner opens the Foundry portal and inspects inventory and policy tool spans.

## Verify
- Learner checks the deployed agent reports stock by location, does not invent an unknown SKU or claim a reservation, and still cites policy evidence (the January 31, 2027 deadline for the scarf question).
- The trace shows `execute_tool get_stock` for the stock question.

## Teach-back
1. What does MCP discovery provide that a health check does not?
2. Which part selects the tool, and which part runs the inventory lookup?
3. Why isn't stock availability a reservation or proof of return eligibility?
4. What evidence shows that the policy tool still works?
5. Why does the agent get its own `Inventory.Read` assignment instead of using yours, and what happens without it?

## Cost
- Discovery and direct calls do not use a model. Container Apps, deployment, agent hosting, and model calls can incur usage.

## Cleanup
- Keep the server and agent; later lessons reuse them. Ask before deleting shared resources.

## Known issues
| Symptom | Fix |
|---|---|
| Setup URL missing or `/health` fails | Check Setting up Foundry; don't provision unrelated resources. |
| Discovery fails after a health check passes | Use the base URL plus `/mcp`; confirm the current server's four tools. |
| `401 Unauthorized` from `explore.py` or the agent | Check `INVENTORY_MCP_AUDIENCE`. For `explore.py`, confirm [local credential selection](../../01-hosted-agent/01-create-langgraph-agent/README.md#use-your-azure-cli-sign-in-for-a-local-run) before checking sign-in. For the hosted agent, check its deployment identity, not CLI sign-in. |
| `403 Forbidden` from `explore.py` | First confirm the script uses the intended learner identity via [local credential selection](../../01-hosted-agent/01-create-langgraph-agent/README.md#use-your-azure-cli-sign-in-for-a-local-run); then verify `Inventory.Read` and Azure CLI client authorization. Don't grant permissions automatically. |
| Agent fails to start with `403 Forbidden` | Complete both parts of README step 5 for the agent's identity, allow time for propagation, then redeploy. |
| Missing `langchain.mcp` | Install this folder's requirements in the existing root virtual environment. |
| Policy retrieval returns `Forbidden` | Retain Lab 03.1's Search role and settings; wait if the role was just assigned. |
| Agent uses older code | Confirm root `azure.yaml` points here; start both a new session and conversation after deploying. |

## Don't
- Don't deploy without asking, create another agent, change earlier lesson code, or replace the setup server.
- Don't print secrets or tokens, weaken the server's authentication, grant the agent more than `Inventory.Read`, or treat prompt instructions as authorization.
- Don't reserve stock, submit returns, issue refunds, or wire Toolbox in this lesson.
