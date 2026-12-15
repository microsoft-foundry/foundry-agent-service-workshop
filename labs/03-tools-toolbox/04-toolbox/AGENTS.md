# Toolbox: instructions for coding agents

Read root `AGENTS.md` and this folder's README.

## Goal
- Connect the Lab 03.3 assistant to the setup-published `shopping-assistant-toolbox`, deploy a new version of the same agent, then publish a Toolbox version with web search that the customer approves before each search.

## Prerequisites and state
- Lab 03.3 is complete. Reuse the root azd environment, agent, unique `LAB_ID`, Python 3.14, and uv.
- Setup published the Toolbox (policy knowledge base, inventory MCP server, inventory API). Stop if it's missing; ask before rerunning setup.
- The Toolbox is shared by everyone in the project. Its default may already include `web_search`.
- Run commands from the repository root. Check preview Toolbox and hosting usage against official docs or command help.

## Settings
| Name | Secret? | Source |
|---|---|---|
| `SHOPPING_TOOLBOX_NAME` | No | Setup azd environment, copied to root and terminal in step 1 |
| `FOUNDRY_PROJECT_ENDPOINT` | No | Existing root azd environment, exported in step 1 |
| `LAB_ID`, `AZURE_AI_MODEL_DEPLOYMENT_NAME` | No | Existing root azd environment |
| `INVENTORY_API_KEY` | Yes | Left in root azd environment by Lab 03.3; unused here, never print |
| Other keys, tokens, connection strings | Yes | Never print or request |

Check CLI exit codes before using captured settings. Don't dump resolved configuration or project connections.

## Steps
1. Follow README step 1. Report only the Toolbox name and set or missing.
2. Ask for predictions, then run `azd ai toolbox show` and `versions list`. Point out the default version and the absence of target URLs or keys.
3. Install `shopping-assistant/requirements.txt` in the existing root environment. Run step 3's `explore.py` list, the two lookups, and the `NOT-A-SKU` error.
4. Explain the Toolbox client, Entra sign-in, approval labels, `ALWAYS_ASK`, and the local order tools.
5. Change only the existing service's project path and replace the tool env bindings with `SHOPPING_TOOLBOX_NAME`. Keep model, identity, and hosting.
6. Run `azd ai agent doctor --local-only`. Ask before deploying only the existing agent service.
7. Ask for predictions and run step 6's questions in fresh sessions and conversations. Stop for trace inspection.
8. Ask before running `add_web_search.py`. Test the printed version with `explore.py --version`, then ask before `azd ai toolbox publish`.
9. Have the learner run `approve.py` twice in their terminal, approving once and declining once. Stop for trace inspection.
10. Ask the learner to predict whether the stock question needs approval, then have them run it with `approve.py` and check for a prompt. Ask the teach-back questions.

## Human steps
- README steps 6 and 8: learner opens Foundry Traces and inspects the Toolbox tool calls. Don't skip this for a successful deployment.
- README step 8: learner answers each approval prompt in their own terminal. Never answer it for them.

## Verify
- `versions list` shows a default version that includes web search, and `explore.py` lists `web_search`.
- Traces show `execute_tool inventory_api___findProducts` or `inventory_api___getProduct`, `inventory___` and `refund_policies___` tools (giving the January 31, 2027 deadline for the scarf question); no credentials appear.
- Approved run contains `execute_tool web_search` and cites web sources; declined run has no web search and says so.
- The stock question runs without an approval prompt.
- Order lookups still run locally. No reservation, return submission, or refund is claimed.

## Teach-back
1. Where do the inventory API key and target URLs live now, and who manages them?
2. What changes for agents when a Toolbox version is created, and when it's published?
3. The Toolbox labels a tool's approval. What actually makes the agent pause?
4. What leaves the store when the customer approves a web search?

## Cost
- Direct Toolbox calls don't use a model. Deployment, hosting, model calls, Search, and web searches can incur usage.

## Cleanup
- Keep the Toolbox, its versions, and the agent for later lessons. Ask before deleting Toolbox versions; other learners may use them.

## Known issues
| Symptom | Fix |
|---|---|
| `Toolbox settings are missing` | Repeat step 1 in the current terminal. |
| A local Toolbox helper can't get a token or gets `403` | Confirm [local credential selection](../../01-hosted-agent/01-create-langgraph-agent/README.md#use-your-azure-cli-sign-in-for-a-local-run) before checking sign-in or permissions for the selected identity. |
| `tools/list failed ... does not support the requested protocol version` | Intermittent Toolbox error. Retry, or start a new session. |
| `web_search` missing after publish | Start a new session; the agent lists tools when a session starts. |
| Web search disappeared from the default | Someone reran setup, which publishes the platform definition. Repeat README step 7. |
| A web search question gets no answer through `azd ai agent invoke` | Use `approve.py`, which answers the approval request. |
| Agent uses older code | Check the project path; start a new session and conversation after deployment. |

## Don't
- Don't create another agent, service, or Toolbox, or change earlier lesson code.
- Don't put tool URLs, keys, or connection names in agent code or prompts.
- Don't approve searches on the learner's behalf, or let search queries include order numbers or personal details.
