# Lab 05 - Web chat experience: instructions for coding agents

Read the root `AGENTS.md` and this folder's `README.md`.

## Goal
- Open the learner's prompt agent in the portal's preview web app, then chat with it through the shared local web chat in `hosted-agent-labs/06-user-interface`.

## Prerequisites and state
- Confirm the Lab 01 prompt agent exists and ask the learner for its exact name. Don't guess it from `LAB_ID`.
- Confirm normal setup ran and `WEBCHAT_CLIENT_ID` is `set` in `setup-foundry`. Report `set` or `missing` only.
- Python 3.14, `uv`, Node.js 22+, npm. Reuse the repository `.venv`.

## Settings
| Name | Secret? | Source |
|---|---|---|
| `FOUNDRY_PROJECT_ENDPOINT`, `AZURE_AI_PROJECT_ID` | No | `azd env get-value <NAME> --cwd setup-foundry` |
| `WEBCHAT_CLIENT_ID`, `WEBCHAT_TENANT_ID`, `WEBCHAT_ORIGIN` | No | `azd env get-value <NAME> --cwd setup-foundry` |
| `FOUNDRY_AGENT_NAME`, `VITE_FOUNDRY_AGENT_NAME` | No | The learner's prompt agent name |

The commands in README step 2 write `hosted-agent-labs/06-user-interface/.env` without displaying values. This file is shared with hosted Lab 06; tell the learner it now points at the prompt agent.

## Steps
1. Part 1 is portal-only. Give the README instructions and wait.
2. Run README step 1, then step 2 with the learner's agent name.
3. Run the installs from step 3. Start the backend and frontend as attached async processes, and check `http://localhost:8000/api/health`.
4. Steps 4-6 happen in the browser. Ask for predictions first, then wait for the learner to report results.

## Human steps
- Opening the preview web app, signing in, consent, approving or declining tools, and saving an annotation. Never approve a tool on the learner's behalf.

## Verify
- Run README step 7. All frontend and backend tests pass, and health returns OK.
- The learner reports a **Previous response ID** in the conversation details and an `invoke_agent <name>:<version>` span matching the selected version.

## Teach-back
1. What does a person need, besides the preview link, to chat with the agent?
2. How does the web chat continue a prompt agent conversation without a session?
3. Why does the conversation stay on the selected version, and where is that visible in the trace?

## Cost
- About 30 minutes. Messages call the existing agent and its tools. No new resources.

## Cleanup
- Stop both local processes. Keep the app registration; it's shared setup. Remove the agent in [Lab 06 - Clean up](../06-clean-up/).

## Known issues
- Preview web app `403`: public network access may be disabled, or the account lacks Foundry User. Ask the organizer; don't change network settings.
- Annotations can take a few minutes to appear in the portal. Retry the save if the trace isn't found yet.

## Don't
- Don't create a client secret, add keys to `.env`, print `.env`, or change the app registration. Don't publish to Teams or Microsoft 365.
