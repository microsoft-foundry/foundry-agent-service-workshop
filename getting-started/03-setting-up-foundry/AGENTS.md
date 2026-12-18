# Lab 00 (Setting up Foundry): instructions for coding agents

Read root `AGENTS.md`. Keep the terminal at the repository root and target the
infrastructure project with `azd -C setup-foundry`.

## Goal

The learner can explain the dedicated azd setup, its costs, readiness checks,
role handoff, and what remains for later labs.

## Prerequisites and state

- Requires the tools and versions in [Prerequisites](../01-prerequisites/#check-your-setup) and the same Entra identity for `az login` and `azd auth login`.
- Requires Contributor on the subscription and permission to assign roles, or an administrator to apply missing roles. MCP client-list changes also require Container App authentication write access.
- Create a unique azd environment and dedicated resource group for
  `setup-foundry`. Retry with the same environment; never target a shared group.
- The default deploys the REST API and MCP server with ACR remote builds; local Docker is not required.
- Before sign-in or `azd up`, run `python scripts/check_prereqs.py` from the
  repository root (or `python3`). Pass `--shell pwsh` or `--shell bash` to match
  the learner's shell. Stop if a required check fails. The `azd up` hooks still
  check cloud prerequisites.

## Settings

No `.env` file or learner-supplied secrets are needed. The API key is generated
as a Container App secret. Treat these azd settings as non-secret configuration;
report only set or missing, and never print values, run `azd env get-values`, or
query internal owner/deployment tokens or connection strings.

| Settings | Secret? |
|---|---|
| `WORKSHOP_NAME_ID`, `WORKSHOP_NAME_LABEL`, `WORKSHOP_RESOURCE_GROUP`, `WORKSHOP_ACCOUNT`, `WORKSHOP_PROJECT`, `WORKSHOP_MODEL_NAME`, `WORKSHOP_MODEL`, `WORKSHOP_MODEL_VERSION`, `WORKSHOP_MODEL_SKU`, `WORKSHOP_MODEL_CAPACITY`, `WORKSHOP_SEARCH_LOCATION`, `WORKSHOP_EMBEDDING_MODEL`, `WORKSHOP_EMBEDDING_MODEL_VERSION`, `WORKSHOP_EMBEDDING_SKU`, `WORKSHOP_EMBEDDING_CAPACITY`, `WORKSHOP_GRANT_ROLES` | No |
| `WORKSHOP_DEPLOY_INVENTORY_APPS`, `WORKSHOP_DEPLOY_WEBCHAT_AUTH`, `WORKSHOP_WEBCHAT_ORIGIN`, `WORKSHOP_SERVICE_MANAGEMENT_REFERENCE`, `WORKSHOP_INVENTORY_SUFFIX`, `WORKSHOP_INVENTORY_REGISTRY_ID`, `WORKSHOP_INVENTORY_IDENTITY_PRINCIPAL_ID`, `SERVICE_INVENTORYAPI_RESOURCE_NAME`, `SERVICE_INVENTORYMCP_RESOURCE_NAME`, `AZURE_CONTAINER_REGISTRY_ENDPOINT`, `INVENTORY_API_URL`, `INVENTORY_MCP_URL`, `INVENTORY_MCP_AUDIENCE`, `INVENTORY_MCP_SP_ID`, `INVENTORY_MCP_READ_ROLE_ID`, `WEBCHAT_CLIENT_ID`, `WEBCHAT_TENANT_ID`, `WEBCHAT_ORIGIN` | No |
| `AZURE_LOCATION`, `AZURE_SUBSCRIPTION_ID`, `AZURE_RESOURCE_GROUP`, `FOUNDRY_PROJECT_ENDPOINT`, `FOUNDRY_MODEL`, `AZURE_AI_PROJECT_ID`, `AZURE_AI_PROJECT_IDENTITY_PRINCIPAL_ID`, `AZURE_AI_SEARCH_SERVICE_ID`, `AZURE_AI_SEARCH_ENDPOINT`, `AZURE_AI_SEARCH_PRINCIPAL_ID`, `AZURE_AI_EMBEDDING_DEPLOYMENT`, `AZURE_APPLICATION_INSIGHTS_RESOURCE_ID`, `AZURE_APPLICATION_INSIGHTS_APP_ID`, `AZURE_LOG_ANALYTICS_WORKSPACE_RESOURCE_ID`, `AZURE_AI_MODEL_DEPLOYMENT_NAME`, `LAB03_SEARCH_SERVICE_ID`, `LAB03_EMBEDDING_DEPLOYMENT`, `MEMORY_STORE_EMBEDDING_MODEL_DEPLOYMENT_NAME`, `MEMORY_STORE_NAME` | No |
| `WORKSHOP_APPROVE_PROVISION` | No; process-only approval flag, never persist it |
| `WORKSHOP_LAST_SYNCED_MODEL` | No; setup-managed synchronization state, do not edit |

These stay in the `setup-foundry` azd environment, except that a chat-model change
also updates lab `.env` files and root `AZURE_AI_MODEL_DEPLOYMENT_NAME` still naming
the old model. Use `workshop-env` for later labs.

## Steps

1. Explain the plan and costs in five bullets or fewer; ask the learner to predict the checks.
2. Sign in. The default deploys both inventory services; if the learner opts out, create the environment and set `WORKSHOP_DEPLOY_INVENTORY_APPS=false` as in the README. Explain the API's in-memory reset and possible independent maintenance replicas, and that MCP checks the client ID and a Microsoft Entra token with `Inventory.Read`. Interactively, `azd -C setup-foundry up` prompts for a new environment, region, and model choices. An optional `azd -C setup-foundry provision --preview` skips the hooks and may not reflect generated names; get approval before a non-interactive preview.
   Non-interactive env: `azd -C setup-foundry env new <name> --subscription <id> --location <region> --no-prompt`, using values the learner gives you. With `--no-prompt`, the pre-provision hook can't ask for a region; if an existing environment has none, run `azd -C setup-foundry env set AZURE_LOCATION <region>` with the learner's choice first.
   Without a terminal, or with `WORKSHOP_APPROVE_PROVISION` set, there's no model list: setup uses the saved `WORKSHOP_MODEL*` settings or the default. To use another model, ask the learner, then run the README's "Change the chat model" commands.
3. Stop before actual provisioning. Preview approval is not deployment approval; get separate consent for the exact subscription, resource, role, and cost plan.
4. Run `azd -C setup-foundry up`; in non-interactive mode use the one-command approval only after that separate consent.
   Bash: `WORKSHOP_APPROVE_PROVISION=yes azd -C setup-foundry up --no-prompt`.
   PowerShell: set `$env:WORKSHOP_APPROVE_PROVISION = 'yes'`, run `azd -C setup-foundry up --no-prompt` in `try`, and remove the variable in `finally`.
5. Verify the readiness output and ask the teach-back questions.

## Human steps

- **Provision approval:** Show the plan, roles, and costs. Do not approve on the learner's behalf.
- **Role handoff:** Ask before assigning roles. If grants are disabled or denied, stop for an authorized administrator.
- For AcrPull, direct the administrator to the setup registry's **Access control (IAM)** and the `id-inventory-` managed identity, as in the README.
- **Cleanup:** Ask separately before any deletion. Do not run cleanup for a shared environment or group.

## Verify

- Confirm `Provisioned settings: ready` and monitoring, knowledge, evaluation, and memory readiness each say `ready`.
- `Evaluation creation and runs: unverified` is expected; this setup does not create or run evaluations.
- If automatic grants are disabled, provisioning may exit 0 while readiness is incomplete; do not call that ready.
- `Policy knowledge base: ready` means the `refund-policies` knowledge base exists for Lab 03.
- `Memory store: ready` means the `shopping-assistant-memory` store exists for Lab 04.
- When enabled, require both inventory URLs `set`, both health readiness checks `ready`, both `Inventory MCP access: ready` role messages, `Inventory MCP client authorization: ready`, and `Inventory MCP authenticated call: ready` (or `deferred` with `Shopping Toolbox inventory call: ready`; ask the learner to rerun the `verify-inventory-mcp` command the message names after the stated time). When disabled, the inventory checks say `skipped`.
- The normal setup creates the web chat app registration with delegated Foundry, Log Analytics, and Azure Monitor permissions by default; `WEBCHAT_CLIENT_ID` and `WEBCHAT_TENANT_ID` are `set` afterward. If opted out, the client ID is missing. Consent is handled at sign-in or by an authorized administrator.
- If the learner's `Inventory.Read` assignment is not ready, check whether they own the app. If they do, explain that the assignment may still be replicating and have them wait, then rerun setup. If they do not, ask a current app owner or Cloud Application Administrator to run the printed command. For the project identity's service-principal assignment, send the command to a Cloud Application Administrator or Application Administrator. Don't run role-assignment commands yourself.
- If client authorization cannot be updated, ask a Container App operator for help; don't overwrite the existing client list. Serialize setup reruns and client-list updates.
- Sign-in errors are specific: subscription not chosen, not signed in, `az`/`azd` signed in as different accounts, a selected subscription in another directory than `az`'s current one, a service principal sign-in, or a blocked directory lookup. For the last one, the learner sets `AZURE_PRINCIPAL_ID` (non-secret) to their user object ID from an administrator; don't look it up yourself.
- If a service deployment fails, setup names it and reports both readiness checks as `not checked`; neither is verified.
- The API check covers OpenAPI, not an authenticated operation. MCP discovery and `list_locations` use the learner's sign-in; a separate Toolbox inventory call checks the project identity. No hosted agent, or web chat is verified here.

## Teach-back

Ask these questions. Correct misconceptions before continuing.

1. What resources does this setup create, and which workshop parts does it leave for later?
2. Why can provisioning complete while a readiness check still says `not ready`?
3. What does `Evaluation creation and runs: unverified` mean?
4. Why must cleanup target only the dedicated environment and require a separate confirmation?

## Cost

Search Basic bills hourly while it exists, including when idle. Model deployments,
memory operations, requests, and monitoring can also incur ongoing costs; readiness may retry
embedding and chat-completion requests while roles propagate. The API runs one
replica; Registry Basic, MCP usage, and remote builds add charges. Existing
unused snapshot storage from an older setup may still incur charges.

## Cleanup

After separate confirmation, use `azd -C setup-foundry down --purge` only for
this dedicated environment; it also removes later lesson assets stored in its
Foundry project or Search service. `azd down` doesn't delete the inventory MCP
or web chat app registrations in Microsoft Entra ID. Before `azd down`, and
after the same confirmation, delete each existing registration using the
environment's `INVENTORY_MCP_AUDIENCE` or `WEBCHAT_CLIENT_ID` as in the README.
Never add `--force` or imply shared-resource safety or run-scoped rollback. If
azd is non-interactive, have the learner run cleanup in an interactive terminal.

## Known issues

| Symptom | Fix |
|---|---|
| `AZURE_ENV_NAME is missing` | From the repository root, run `azd -C setup-foundry up` and create or select the setup environment. |
| Availability or quota check fails | Ask the learner to pick another chat model or lower capacity (rerun interactively, or set `WORKSHOP_MODEL*` as in the README); do not choose a model or switch regions for them. If the output suggests another embedding model, show the learner the setting command with `azd -C setup-foundry env set` and run it only after they agree. |
| Search region check fails or conflicts with an existing Search service | If Basic tier or semantic ranker is unavailable in the Foundry region, show the learner `azd -C setup-foundry env set WORKSHOP_SEARCH_LOCATION <region>` (for example `eastus2`) and let them choose the region; never pick one for them. If a setup-owned Search service already exists in another region, ask whether to keep that region or run `azd -C setup-foundry down --purge` first (after separate confirmation). |
| A global resource name is unavailable | Choose a different environment name before provisioning. |
| Role access is not ready | Use the printed administrator commands, then retry in the same environment. |
| Container Registry Tasks refuses the build | Ask an administrator or Azure support to check Tasks availability; don't fall back to a local build. |
| Inventory deployment is not ready | Either app may be stopped after draining; inspect the registry and apps, then retry in the same environment. Do not run concurrent deployments or client-list updates. |
| Existing MCP authentication could not be verified | Ask the setup operator to check the selected tenant and Azure cloud, directory access, and inventory app registration. If the existing configuration could not be read, ask the Container App operator to check access. Do not change authentication settings based on either message. |
| Existing MCP authentication differs from setup | Ask the Container App operator to restore the Entra settings described in `setup-foundry/infra/inventory.bicep`; setup preserves existing auth configuration rather than overwriting it. |
| Policy knowledge source or base is not ready | Read the reported error, resolve it, and retry provisioning in the same environment after approval. |
| Learner switched chat models | `azd -C setup-foundry up` updated lab `.env` files and the root setting (see the output). With approval, run `azd deploy` from the root to move hosted agents. The old deployment is kept. |
| Bicep deployment fails after starting | Partial resources may remain billable; resolve the error and retry in the same environment. |
| `ServiceTreeValueMissing` or `ServiceTreeNullValueProvided` when creating an app registration | The tenant requires metadata on new app registrations. Resources created before the failure may still cost money. Ask the learner for the value their tenant administrator gives them, never guess it, set `WORKSHOP_SERVICE_MANAGEMENT_REFERENCE`, then retry `azd -C setup-foundry up` in the same environment; don't create a new environment. |
| `RedirectUriSchemeNotAllowed` (`Spa.ReplyUrl`) when creating the web chat app registration | The tenant blocks `http://` SPA redirect URIs. Ask the learner whether to enable HTTPS (`azd -C setup-foundry env set WORKSHOP_WEBCHAT_ORIGIN https://localhost:5173`) or skip web chat auth for now (`azd -C setup-foundry env set WORKSHOP_DEPLOY_WEBCHAT_AUTH false`), then retry in the same environment. |

## Don't

- Don't run `azd up` from the repository root; it is reserved for the hosted-agent project created in a later lab.
- Don't provision or change roles without learner approval.
- Don't print `.env`, azd values, keys, tokens, or connection strings.
- Don't delete anything without separate confirmation.
