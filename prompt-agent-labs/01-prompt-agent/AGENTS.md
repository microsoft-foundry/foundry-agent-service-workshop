# Create your first prompt agent: instructions for coding agents

Read the root `AGENTS.md` and this folder's `README.md`.

## Goal
- Create a standard prompt agent that drafts a return-request email without tools or the Copilot harness.

## Prerequisites and state
- Confirm the learner can open their project and select their model deployment. No local preflight script or `.env` is needed.
- Ask whether the learner wants the portal or azd path. For azd, check the CLI prerequisites in the README and reuse the workshop project and model, not the hosted agent's manifest.
- For tracing, use the existing Application Insights connection and confirm the learner has Log Analytics Reader access.
- Have the learner confirm their `LAB_ID` is unique before creating an agent in a shared project.

## Settings
| Name | Secret? | Source |
|---|---|---|
| Project and model deployment | No | The learner's Foundry portal after shared setup |
| `LAB_ID` | No | Learner's unique workshop identifier, used in the agent name in a shared project |
| `AZURE_AI_PROJECT_ID`, `FOUNDRY_MODEL` | No | Shared setup azd environment for the terminal path |

## Steps
1. Explain the difference between model instructions and access to a tool. Guide the learner through their chosen path in README step 1.
2. Ask the learner to predict each response before they send the corresponding message in README step 2.
3. Ask the learner to predict what the trace will show, then guide them through inspecting the refund-eligibility turn in README step 3.

## Human steps
- At step 1, pause for the learner to configure the agent in the portal or confirm terminal deployment. Confirm the model and saved instructions, with no tools or Copilot harness.
- In step 2, stop before each message and wait for the learner's prediction. Have them send the message in the playground, or run the corresponding command on the terminal path.
- In step 3, have the learner open **Traces**, find their run, and report the model call's duration and whether they saw an order lookup or web search.

## Verify
- Confirm that the saved agent is a standard prompt agent with no tools or harness, in the playground or with `azd ai agent show`. Compare both replies with the checks in step 2, including the draft to `return@test-store.com` for `ORD-1001`.
- The learner identifies the model call and its duration, with no order lookup or web search. If the trace isn't available, report this check as unverified.

## Teach-back
1. What could the assistant do based on the instructions alone?
2. What would it need to verify whether `ORD-1001` is eligible?
3. What did the trace tell you that the chat reply alone couldn't?

## Cost
- About 20 minutes. Playground turns incur model usage charges, and Application Insights telemetry is billed separately. Don't enable playground evaluations for this lab.

## Cleanup
- Keep the agent for the next labs. If the learner is finished, use [Lab 06 - Clean up](../06-clean-up/).

## Known issues
- If the deployment isn't listed, verify that the learner opened the project they set up. Don't create a new deployment for them.
- If the trace doesn't appear, wait a few minutes and refresh, then check the existing Application Insights connection and read access. Ask before changing any connection or role.

## Don't
- Don't perform portal actions for the learner, deploy without confirmation, add tools, or use real order details.
- Don't ask for credentials, send the draft email, or process a refund.
