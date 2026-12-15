# Foundry IQ: instructions for coding agents

Read root `AGENTS.md` and this folder's README.

## Goal
- Ground the existing shopping assistant in the `refund-policies` Foundry IQ knowledge base and deploy it as a new version of the same agent.

## Prerequisites and state
- The shopping assistant from Evaluations is deployed; reuse its root azd environment and run everything from the repository root.
- setup-foundry provisioning created the knowledge source and knowledge base. If `AZURE_AI_SEARCH_KNOWLEDGE_BASE` is missing from the setup-foundry env, ask before rerunning `azd provision` in `setup-foundry`.
- The learner can assign roles on the Search service.
- Knowledge base retrieval is in preview. Check SDK and CLI usage with Microsoft Learn or `--help`.

## Settings
| Name | Secret? | Source |
|---|---|---|
| `LAB_ID` | No | `azd env get-value LAB_ID` |
| `AZURE_AI_MODEL_DEPLOYMENT_NAME` | No | Root azd env |
| `AZURE_AI_SEARCH_ENDPOINT` | No | Copied from `setup-foundry` env (README step 1) |
| `AZURE_AI_SEARCH_KNOWLEDGE_BASE` | No | Copied from `setup-foundry` env; expected `refund-policies` |
| `LAB03_SEARCH_SERVICE_ID` | No | Copied from `setup-foundry` env |
| Keys, tokens, connection strings | Yes | Never print or request them |

`azd env get-value` prints its error to stdout when a value is missing. Check the exit code, not the output.

## Steps
1. Run README step 1 to copy the three settings. Report each as set or missing.
2. Stop at step 2 while the learner explores the knowledge base playground. Ask for predictions first.
3. Walk through the step 3 code changes in `shopping-assistant/` (optionally run `uv pip install -r` on `hosted-agent-labs/03-tools-toolbox/01-foundry-iq/shopping-assistant/requirements.txt` if the learner wants local VS Code IntelliSense). Don't change earlier lessons' code.
4. Ask before running step 4, which assigns Search Index Data Reader to the agent identity and waits two minutes.
5. Run the step 5 command to update root `azure.yaml`. Don't hand-edit it. Confirm the `project:` path and both `AZURE_AI_SEARCH_*` env lines.
6. Run `azd ai agent doctor --local-only`, then ask before `azd deploy "$agent_name"`. Deploy only that service; don't run `azd up`, `agent init`, or root `azd provision`.
7. Ask for a prediction, invoke the holiday scarf question, and have the learner find the `execute_tool knowledge_base_retrieve` span.

## Human steps
- Step 2: the knowledge base playground in the Azure portal.
- Step 6: reading the trace in the Foundry portal.

## Verify
- The copied settings are present in the root environment and `azure.yaml` points to this lab with both Search settings.
- The role assignment succeeds, and the deployed holiday-question reply gives the January 31, 2027 deadline (for the prompt's December 1, 2026 reference date) and names a policy document.
- The learner finds the `execute_tool knowledge_base_retrieve` span in the trace.

## Teach-back
1. What's the difference between a knowledge source and a knowledge base?
2. Why does the agent need its own role on the Search service?
3. What should the assistant do when the documents don't cover a question?
4. Which facts still come from `lookup_order`, and why?

## Cost
- Agentic retrieval with answer synthesis calls the chat model on every query. Deployment and hosting incur usage. Search capacity is billed while provisioned.

## Cleanup
- Keep the knowledge base, role assignment, and agent; later lessons use them. Workshop-wide cleanup is in Setting up Foundry.

## Known issues
| Symptom | Fix |
|---|---|
| Tool returns `Forbidden` | Role from step 4 is still applying; wait a few minutes and retry. |
| `AZURE_AI_SEARCH_KNOWLEDGE_BASE` missing | Rerun `azd provision` in `setup-foundry` (ask first), then repeat step 1. |
| Agent answers policy questions without the tool | Check the deployed version runs from this folder and `azure.yaml` has both env lines. |

## Don't
- Never print secrets, issue refunds, or upload documents from `data/synthetic/knowledge/refunds/internal`.
- Don't create a new agent, delete the knowledge base, or deploy without asking.
