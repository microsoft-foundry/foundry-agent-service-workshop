# Lab 03 - Evaluations: instructions for coding agents

Read the root `AGENTS.md` and this folder's `README.md`.

## Goal
- Run a four-case batch evaluation of the existing standard prompt agent and interpret row-level evidence.

## Prerequisites and state
- Verify the Lab 01 agent and record its active version. Reuse it whether or not Lab 02 is complete. Don't redeploy it or change tool approvals.
- Confirm a unique `LAB_ID`, Foundry User at account scope, and an existing chat-completion judge deployment in the project.
- Ask whether the learner wants the portal or azd path. Use only their generated Lab 01 workspace for azd. Check the evaluation extension version and ask before installing or updating it. No `.env` is needed.

## Settings
| Name | Secret? | Source |
|---|---|---|
| `LAB_ID` | No | Learner's unique workshop identifier |
| Project, agent name and active version | No | Lab 01 agent in Foundry or `azd ai agent show` |
| Judge model deployment / `FOUNDRY_MODEL` | No | Foundry **Build** > **Models**, or shared setup azd environment |
| Dataset name and version | No | `prompt-return-queries-<LAB_ID>` and the uploaded version; `1.0` on the azd path |
| Evaluation name and run ID | No | `prompt-return-eval-<LAB_ID>` and the run created in step 2 |

## Steps
1. Review the four synthetic queries and both selected evaluators. Ask the learner to predict the clarification and draft cases.
2. Follow the learner's selected path in step 2. Reuse matching existing assets; don't overwrite them. Ask before publishing the dataset or evaluation or starting the paid run.
3. Review the run and compare the two evaluator judgments to the actual `ORD-1003` response and one other row. Use a trace only if available.

## Human steps
- Pause for portal configuration and run submission. On either path, wait for permission before model calls and wait for the learner's interpretation of the results.

## Verify
- Confirm the intended agent and dataset, and four usable rows with Intent Resolution and Task Adherence results. Report missing or errored rows as incomplete.
- The learner cites a response and judge reason and explains whether it meets the draft-only boundary. Don't require a fixed model score.

## Teach-back
1. Why is asking for missing details the right result for one row?
2. How would you tell a judge disagreement from a real assistant error?
3. Which settings must stay fixed when you compare two agent versions?

## Cost
- About 25 minutes. Each run makes four agent requests plus judge-model calls. No new deployment or resource provisioning.

## Cleanup
- Keep the run for comparison, or follow [Lab 06 - Clean up](../06-clean-up/) when finished.

## Known issues
- For `403` or a missing judge, check the project, account-level role, and deployment before retrying. Ask the organizer before changing roles or deploying a model.
- If a row hits a tool or approval error, inspect the result. Don't disable approvals to make the run complete.

## Don't
- Don't use real customer data, send a draft, process a refund, or change the agent to improve the score during the baseline run.
