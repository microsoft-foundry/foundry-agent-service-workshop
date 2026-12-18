# Lab 06: instructions for coding agents

Read the root `AGENTS.md` and this lab's `README.md` before running the lab.

## Goal

Run the local React/FastAPI chat against the existing hosted shopping assistant
using the signed-in learner's delegated Foundry token.

## Prerequisites and state

- Complete the shared prerequisites and setup; reuse Python 3.14, `uv`, Node.js
  22+, npm, the setup-foundry project, and the deployed hosted agent.
- This lab stands alone: any deployed version of the agent works, and Labs 02-05
  aren't required. The app lists versions and uses the latest by default.
- Keep the Lab 01 `LAB_ID`; the agent name is `shopping-assistant-<LAB_ID>`.
- The normal setup creates the SPA registration with delegated Foundry,
  Log Analytics `Data.Read`, and Azure Monitor `AMA.Ingest` permissions;
  consent is handled at sign-in. A registration created before the annotation
  permissions existed needs `azd -C setup-foundry up` again (ask first).
- Annotations need the learner's Log Analytics Reader and Monitoring Metrics
  Publisher roles on Application Insights, which setup grants.
- The UI is local-only. Do not deploy it or change the shared agent.

## Settings

All settings below are **non-secret**. The access token is ephemeral and is not
a setting: never print, save, or log it.

| Setting | Source |
| --- | --- |
| `FOUNDRY_PROJECT_ENDPOINT` | setup-foundry azd environment |
| `FOUNDRY_AGENT_NAME` | `shopping-assistant-<LAB_ID>` |
| `LAB_ID` | repository-root azd environment |
| `WEBCHAT_CLIENT_ID` | setup-foundry output |
| `WEBCHAT_TENANT_ID` | setup-foundry output |
| `WEBCHAT_ORIGIN` | setup-foundry output (`http://localhost:5173` default, or `https://localhost:5173` for HTTPS) |
| `WEBCHAT_TLS_CERT` / `WEBCHAT_TLS_KEY` | Optional local PEM paths for HTTPS mode (default `.certs/localhost.pem` and `.certs/localhost-key.pem`; never print or commit key files) |
| `VITE_ENTRA_CLIENT_ID` | `WEBCHAT_CLIENT_ID` from setup-foundry |
| `VITE_ENTRA_TENANT_ID` | `WEBCHAT_TENANT_ID` from setup-foundry |
| `VITE_FOUNDRY_SCOPE` | `https://ai.azure.com/.default` |
| `VITE_API_BASE_URL` | `http://localhost:8000` in HTTP mode, or empty in HTTPS mode (Vite proxies `/api`) |
| `VITE_FOUNDRY_PORTAL_URL` | `https://ai.azure.com` |
| `VITE_FOUNDRY_PROJECT_ID` | `AZURE_AI_PROJECT_ID` from setup-foundry |
| `VITE_FOUNDRY_AGENT_NAME` | Same as `FOUNDRY_AGENT_NAME` |

Use the README commands to write `.env`; never print or commit it.

## Steps

1. Explain the delegated user-token flow and the separation between Entra
   permission consent and Foundry RBAC.
2. Confirm `WEBCHAT_CLIENT_ID` is `set` in the `setup-foundry` azd environment
   (setup creates it by default). If missing, ask before setting
   `WORKSHOP_DEPLOY_WEBCHAT_AUTH=true` and rerunning `azd -C setup-foundry up`;
   the learner must review the full setup plan. The advanced setup path does
   not create this registration.
3. Configure `.env` without displaying values, install dependencies, and start
   the API and frontend as described in the README.
4. Let the learner sign in and handle any consent prompt. If administrator
   consent is required, stop until an authorized administrator grants it.
5. Before the live chat experiment, ask the learner to predict the selected
   version and expected tool activity. Do not enter real personal data.
6. Have the learner annotate a response in the UI (rating, a portal-style tag,
   and a comment) after asking them to predict which identity the annotation
   records. If the trace isn't found yet, wait a minute and retry.

## Human steps

- The learner signs in and approves any consent prompt. If tenant policy
  requires admin consent, an authorized administrator reviews and grants it
  in the Entra portal.
- Stop and wait if tenant consent or user-role assignment needs an administrator.
- Ask before provisioning, changing role assignments, or deleting any resource.

## Verify

- Run backend and frontend unit tests and the frontend production build.
- Confirm `/api/health` responds and a signed-in browser lists agent versions.
- The learner must verify a live response, session ID, tool activity, trace
  ID, and their annotation in the trace's annotation history in the portal. Automated checks do not prove tenant authorization or trace
  propagation.
- Report exactly which live checks were not run if no authorized account is
  available.

## Teach-back

Ask the four questions in the README and discuss the learner's answers.

## Cost

The app registration and local web app have no Azure hosting cost. The existing
Foundry agent and tool calls may incur their normal model and service costs.

## Cleanup

Stop local processes. Keep shared Foundry resources and the app registration.
Ask before removing the uniquely identified SPA registration; never use
`azd down` for this lab.

## Known issues

- A sign-in failure may mean delegated permission consent is missing or the
  browser origin does not match `WEBCHAT_ORIGIN` and the SPA redirect URI
  (`AADSTS50011`). For HTTPS mode, set `WORKSHOP_WEBCHAT_ORIGIN=https://localhost:5173`
  in `setup-foundry`, rerun setup after approval, generate and trust
  `.certs/localhost.pem`, regenerate `.env`, and restart both servers.
- A Foundry authorization error may mean the signed-in user lacks the required
  Foundry role.
- After changing `.env`, restart Vite because its variables are read at startup.
- Trace links open the agent's traces for the response's local calendar day;
  search using the displayed trace ID. Ingestion can take a few minutes.
- An annotation 404 means the `invoke_agent` span isn't ingested yet; retry
  after a minute. A 403 means a missing consent or Application Insights role.
- Tool outputs arrive separately from function calls. If the stream omits an
  output, inspect the trace; do not treat it as an empty result.

## Don't

- Don't print `.env`, access tokens, or authorization headers.
- Don't create a client secret, use `az login` as the app's runtime identity, or
  replace the delegated flow with a shared service identity.
- Don't auto-approve a tool request, enter real personal data, or execute a
  refund.
- Don't deploy the web app, change the existing hosted agent, assign roles, or
  delete shared resources without the learner's explicit approval.
