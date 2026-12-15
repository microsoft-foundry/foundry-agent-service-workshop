# Web API: instructions for coding agents

Read root `AGENTS.md` and this folder's README.

## Goal
- Extend the Lab 03.2 assistant with two local, read-only outdoor API tools; deploy a new version of the same agent.

## Prerequisites and state
- Lab 03.2 is complete. Reuse the root azd environment, agent, unique `LAB_ID`, Python 3.14, and uv.
- Setup deployed `inventoryapi` and `inventorymcp`. Stop if either is missing; ask before provisioning.
- Azure sign-in can read the API Container App's secret. Ask an administrator if access is denied; don't assign roles.
- Run commands from the repository root. Check preview hosting and CLI usage against official docs or command help.

## Settings
| Name | Secret? | Source |
|---|---|---|
| `LAB_ID` | No | Existing root azd environment |
| `INVENTORY_API_URL` | No | Setup azd environment, copied to root and terminal in step 1 |
| `SERVICE_INVENTORYAPI_RESOURCE_NAME` | No | Setup azd environment |
| `AZURE_RESOURCE_GROUP`, `AZURE_SUBSCRIPTION_ID` | No | Setup azd environment; scope the secret lookup explicitly |
| `INVENTORY_API_KEY` | Yes | Container App `api-key` secret; capture directly into azd and terminal, never print |
| `INVENTORY_MCP_URL`, `INVENTORY_MCP_AUDIENCE` | No | Existing root azd environment, copied in Lab 03.2 |
| `FOUNDRY_PROJECT_ENDPOINT`, `AZURE_AI_MODEL_DEPLOYMENT_NAME` | No | Existing root azd environment |
| `AZURE_AI_SEARCH_ENDPOINT`, `AZURE_AI_SEARCH_KNOWLEDGE_BASE` | No | Existing root azd environment |
| Other keys, tokens, connection strings | Yes | Never print or request |

Check CLI exit codes before using captured settings. Never run the secret-producing command alone, use debug/tracing, read the key back with azd, or dump resolved configuration.

## Steps
1. Follow README step 1 to copy the URL and capture the key without displaying it. Report only set or missing.
2. Install this folder's requirements in the existing root environment. Ask for predictions, then run step 2's `explore.py` calls: list operations, search, look up a SKU.
3. Run the 404 and 400 calls. Have the learner record price, availability, and both errors. Clear the terminal key as shown.
4. Explain the wrappers, key placement, error handling, distinct catalogs, and unchanged earlier tools.
5. Change only the existing service's project path and add API env bindings. Keep the key placeholder, Search, MCP, identity, model, hosting, and checkpointing.
6. Run `azd ai agent doctor --local-only`. Ask before deploying only the existing agent service.
7. Ask for predictions and run step 5's questions in fresh sessions and conversations. Stop for trace inspection.
8. Compare the answers with direct results, confirm earlier capabilities, and ask the teach-back questions.

## Human steps
- Step 5: learner opens Foundry Traces and inspects outdoor API, inventory MCP, and policy tool calls. Don't skip this for a successful deployment.

## Verify
- Outdoor search and exact-SKU answers match the API's price format and availability evidence.
- Unknown SKUs produce errors, not invented products or zero stock.
- Trace shows `execute_tool search_outdoor_products` and `execute_tool get_outdoor_product`; no credentials appear.
- MCP, order, and cited policy answers (the January 31, 2027 deadline for the scarf question) still work. No reservation or refund is claimed.

## Teach-back
1. Which parts of an MCP tool contract did we write ourselves for the API?
2. Who supplies the SKU, and who adds the API key?
3. How do the catalogs' price and availability formats differ?
4. The shared API key proves the agent may call the API. What doesn't it prove?

## Cost
- Direct calls don't use a model. Container Apps, deployment, agent hosting, Search, and model calls can incur usage.

## Cleanup
- Clear the terminal key after direct calls. Keep the ignored azd settings and shared services for later lessons.
- Ask before deleting resources or rotating a shared key.

## Known issues
| Symptom | Fix |
|---|---|
| Missing setup setting or app | Return to Setting up Foundry; don't create a replacement service. |
| Secret lookup denied | Ask the administrator to check access; don't print the secret or assign roles. |
| API returns 401 | Repeat step 1; don't put a key into a prompt or tool arguments. |
| `explore.py` reports missing settings | Repeat step 1 in the current terminal. |
| Wrong catalog or prices | Check the selected tool and SKU; API amounts are decimal strings, MCP amounts are cents. |
| First invoke after deploy returns HTTP 424 `session_not_ready` | Container started slowly. Wait a minute and retry once; if it fails again, run `azd ai agent monitor --session-id <id>`. |
| Agent uses older code | Check the project path; start a new session and conversation after deployment. |

## Don't
- Don't create another agent or service, or change earlier lesson code.
- Don't expose arbitrary URLs or HTTP methods, or credentials as tool arguments.
- Don't equate availability with a reservation, prompt instructions with authorization, or catalog items with order facts.
