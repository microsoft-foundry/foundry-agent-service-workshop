# Part 2, Foundry IQ: instructions for coding agents

Read the root `AGENTS.md`, `../README.md`, and this folder's `README.md`.

## Goal
- Attach the setup's `refund-policies` knowledge base under the Part 1 agent's **Knowledge** section, then show that the same question now gets a cited answer.

## Prerequisites and state
- Part 1 is complete: the agent has updated instructions and Web Search. This part uses the portal regardless of the learner's Lab 01 path.
- The `refund-policies` knowledge base exists in the workshop's Azure AI Search service. Setup creates the keyless Azure AI Search connection `workshop-search` (category `CognitiveSearch`, auth `AAD`, the project's managed identity) that the **Knowledge** picker uses. The `refund-policies-kb` connection belongs to the Toolbox path and doesn't satisfy this prerequisite.

## Settings
| Name | Secret? | Source |
|---|---|---|
| Azure AI Search resource | No | Workshop resource group in the Azure portal |
| Azure AI Search connection `workshop-search` | No (name only) | Workshop setup; keyless, project managed identity |
| Knowledge base `refund-policies` | No | Workshop setup |
| Agent name | No | Lab 01 |

## Steps
1. Explain what a knowledge base adds beyond instructions. Wait for the learner to report the Azure portal results in step 1.
2. Verify the knowledge base appears under **Build** > **Knowledge**. If `workshop-search` is missing, stop and have the organizer rerun `azd -C setup-foundry up`, as described in step 2.
3. Pause for the learner to attach the knowledge base in step 3 and save a new agent version. Keep Web Search and the instructions unchanged.
4. Ask the learner to predict, then compare the two playground replies in step 4 with each **Check:**.
5. Walk through the trace in step 5 with the learner.

## Human steps
- Step 1: exploring the knowledge base in the Azure portal.
- Step 2, if `workshop-search` is missing: the organizer reruns setup. Wait for them to confirm `refund-policies` is visible.
- Step 3: attaching the knowledge base and saving the new version. Wait for the learner to confirm `refund-policies` appears under **Knowledge**.
- Step 5: reading the trace in the Foundry portal.

## Verify
- The saved version has `refund-policies` under **Knowledge** and Web Search under **Tools**.
- The scarf answer gives January 31, 2027 and names a policy document; the Florida answer says the documents don't cover it.
- The scarf trace shows Foundry IQ retrieval (which can appear as `knowledge_base_retrieve`) and no Web Search call. If that evidence isn't visible, report it as unverified.

## Teach-back
1. The instructions didn't change. Why did the scarf answer change?
2. What does the Azure AI Search connection do, and whose identity calls the knowledge base?
3. Why shouldn't the agent search the public web when the policy documents don't cover a question?

## Cost
- About 20 minutes. Azure AI Search is billed while it exists; each knowledge base answer also uses the chat model.

## Cleanup
- Nothing to delete in this part. Keep the agent for Part 3. Never delete the shared Search connection, Toolbox connection, or knowledge base.

## Known issues
- **No connections available**: `workshop-search` is missing; follow step 2. If it's listed but `refund-policies` isn't, check that it points to the Search service from step 1.
- `Forbidden`: the project identity's Search role may still be propagating after setup. Wait a few minutes and ask again. If it persists, have the organizer check access; don't assign roles yourself.

## Don't
- Don't create, update, or delete project connections on the learner's behalf. Don't use a custom MCP tool or paste keys or tokens.
- Don't use Web Search to answer policy questions the knowledge base doesn't cover.
