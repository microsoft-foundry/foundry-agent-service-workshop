# Memory: instructions for coding agents

Read root `AGENTS.md` and this folder's README.

## Goal
- Show that the Responses protocol and checkpoints already keep one conversation together, then add Foundry Memory so a new conversation can continue an open return, and deploy it as a new version of the same agent.

## Prerequisites and state
- The shopping assistant from Toolbox (Lab 03.4) is deployed; reuse its root azd environment and run everything from the repository root. This lab keeps its Toolbox tools and `web_search` approval.
- setup-foundry created the store with user profile and chat summary memory on and 30-day default retention. Existing stores are not changed automatically; ask the project owner to review a mismatch.
- Memory recall and save happen in middleware in `shopping-assistant/memory.py`, not in a tool. Don't turn memory into a tool.
- Foundry Memory is in preview. Check SDK and CLI usage with Microsoft Learn or `--help`.

## Settings
| Name | Secret? | Source |
|---|---|---|
| `LAB_ID` | No | `azd env get-value LAB_ID` |
| `AZURE_AI_MODEL_DEPLOYMENT_NAME` | No | Root azd env |
| `MEMORY_STORE_NAME` | No | Copied from `setup-foundry` env (README step 1) |
| `AZURE_AI_PROJECT_ID` | No | Copied from `setup-foundry` env (README step 1); project ARM resource ID |
| `FOUNDRY_PROJECT_ENDPOINT` | No | Root azd env; verification |
| Keys, tokens, connection strings | Yes | Never print or request them |

`azd env get-value` prints its error to stdout when a value is missing. Check the exit code, not the output.

## Steps
1. Run README step 1 to copy `MEMORY_STORE_NAME` and `AZURE_AI_PROJECT_ID`. Report settings as set or missing.
2. Ask for a prediction, then run step 2 against the current version: the follow-up in the same conversation continues; the new conversation asks which order.
3. Walk through the step 3 code changes in `shopping-assistant/`. Don't change earlier lessons' code.
4. Run the step 4 command to update root `azure.yaml`. Don't hand-edit it. Confirm the `project:` path and the `MEMORY_STORE_NAME` env line.
5. Ask before running the README's "Let the agent use the memory store" grant (Foundry User on the project, not the account). Then run `azd ai agent doctor --local-only` and ask before `azd deploy "$agent_name"`. Deploy only that service; don't run `azd up`, `agent init`, or root `azd provision`.
6. Run step 6, then wait about a minute so Foundry Memory can write the summary.
7. Ask for a prediction, run step 7 in a new conversation, and have the learner find the `execute_tool lookup_order` span for `ORD-1001`.

## Human steps
- Step 7: reading the trace in the Foundry portal.

## Verify
- `python3 hosted-agent-labs/04-memory/verify.py` prints `RESULT: PASS`.
- In step 7, the new conversation continues with `ORD-1001` without the learner naming the order.

## Teach-back
1. What does the agent remember within one conversation without Foundry Memory, and where is it stored?
2. What's the difference between a user profile memory and a chat summary memory?
3. Why does the agent recall memory once per turn in middleware instead of through a tool?
4. Why is memory scoped to the caller's user ID?

## Cost
- Every turn runs one memory search; every reply starts a memory update that calls the chat and embedding models. Deployment and hosting incur usage.

## Cleanup
- Keep the shared store, the learner's memories, and the agent for later labs. Memories expire after 30 days; deleting your own memories sooner is in Lab 08.

## Known issues
| Symptom | Fix |
|---|---|
| `MEMORY_STORE_NAME` missing | Rerun `azd provision` in `setup-foundry` (ask first), then repeat step 1. |
| Step 7 still asks which order | Wait another minute and retry; then check the deployed version runs from this folder and `azure.yaml` has the env line. |
| Error about a missing user ID | Call the agent through its Responses endpoint, which sends the caller's user ID. |
| `Unauthorized` / `Forbidden` from memory calls | Confirm the agent identity has Foundry User on the project; ask before assigning roles. Don't add Cognitive Services OpenAI User without deployed evidence. |
| Retention check fails | Existing store settings are unchanged; have the project owner review migration. Don't delete the shared store. |

## Don't
- Never print secrets, issue refunds, or store real personal data in memory.
- Don't create a new agent, delete the memory store or scopes, or deploy without asking.
