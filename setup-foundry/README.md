# Foundry setup

This azd project prepares a dedicated resource group, Foundry account and project,
chat and embedding deployments, Azure AI Search Basic, and workspace-based
Application Insights and Log Analytics. It also creates the `refund-policies` Foundry IQ knowledge
base from the five customer policy PDFs for Lab 03. It does not deploy the
shopping assistant or create memory stores or evaluations. By default it also
remotely builds and deploys the existing inventory REST API and MCP server as
independent services, and publishes the `shopping-assistant-toolbox` Toolbox
that Lab 03.4 uses.

The MCP server source, dependencies, tests, launcher, and container build live in
[`inventory-mcp/`](inventory-mcp/). Its build uses the repository-root context
to include the shared inventory data; Lab 03.2 keeps only the lesson material.
The REST API source, catalog, tests, and container build live in
[`inventory-api/`](inventory-api/); its infrastructure is in
[`infra/inventory.bicep`](infra/inventory.bicep). Lab 03.3 keeps only the
lesson material.

Follow the learner-facing
[Setting up Foundry lesson](../getting-started/03-setting-up-foundry/README.md)
for prerequisites, Bash and PowerShell commands, approval checkpoints,
administrator handoff, readiness checks, and cleanup. This README records the
azd path used by that lesson.

## Run the azd project

Run commands from this directory. Do not run `azd up` from the repository root;
the root project may deploy the hosted agent.

1. Sign in with `az login` and `azd auth login` using the same identity.
2. Run `azd up`. It asks for a new environment name, then the
   pre-provision hook asks for a region. To change settings first, run
   `azd env new <environment-name>` and `azd env set` before provisioning.
3. Review the pre-provision plan, including the subscription, then approve it.
   The workflow provisions first, then builds both images remotely in ACR and
   deploys them without local Docker.

The `azure.yaml` hooks check model availability and quota, Search availability,
Container Apps and registry availability, and name collisions. The
pre-provision hook displays proposed resources, role
names, and cost references and requires explicit approval before provisioning.
New Foundry resources use names in the form `<type>-<environment>-<id>`, with a
deterministic five-character ID derived from the subscription, environment,
and signed-in identity. The ID is stored for stable retries. Previously
provisioned environments retain their existing names. The setup refuses an
existing resource group unless its ownership marker matches this environment.

`azd provision --preview` previews Bicep changes without applying the
deployment. It doesn't run the hooks, so it skips the setup checks, may use
different generated names, and isn't required before `azd up`. If the environment has no region, the
pre-provision hook asks for a supported one and saves it. Current azd versions automatically use
non-interactive mode in CI/CD and AI-agent environments. The setup stops unless
required values and the process-only `WORKSHOP_APPROVE_PROVISION=yes` approval
are supplied. Do not save that approval in the azd environment.

## Supported settings

Defaults are defined in `infra/main.parameters.json` and
`setup_foundry/shared.py`. The learner lesson lists the supported settings and
their defaults. Users can change model family and deployment, version, SKU,
capacity, Search region, embedding model and capacity, generated resource names,
and role-grant behavior with `azd env set`. A resource-group override must
remain a new, dedicated group.

In an interactive terminal, the pre-provision hook lists the text chat models
that the subscription has quota for in the chosen region, with `gpt-6-luna`
preselected. Learners can pick one, type another model name, version, and SKU,
and lower the capacity when quota is short. It then lists the supported
embedding models (`text-embedding-3-small` and `text-embedding-3-large`) that
have quota in the region, with the same SKU order and capacity prompt. The setup
checks availability and quota for both choices before showing the plan. Without
a terminal, or when `WORKSHOP_APPROVE_PROVISION` is set, it uses the
`WORKSHOP_MODEL*` and `WORKSHOP_EMBEDDING_*` settings or the defaults. Rerunning
`azd up` with another model adds a deployment and keeps the old one;
search indexes and memory stores built with the old embedding model keep using
it until they're rebuilt.

`WORKSHOP_NAME_ID` and `WORKSHOP_NAME_LABEL` are generated non-secret naming
settings. Do not change them after provisioning. If pre-provision reports a
global name collision, choose a different environment name before provisioning.

`WORKSHOP_DEPLOY_INVENTORY_APPS` defaults to `true`. Set it to `false` before
the first `azd up` to skip both services and their dedicated environment,
registry, and identity. Switching it off later doesn't delete existing
resources or end their charges. The API loads its bundled catalog into memory
at startup and exposes only product reads; no stock reservation, purchase, or
inventory-changing endpoints are available. The MCP endpoint
serves a read-only catalog and can scale to zero. Setup creates a Microsoft
Entra app registration for it (you become its owner), turns on Container Apps
authentication so `/mcp` needs a token for that app, and assigns you and the
project identity the `Inventory.Read` app role that the server checks. `/health` and `/images/*`
stay public. Creating the app registration requires permission to register
applications, and `azd down` doesn't delete it. If your tenant requires a service
management reference on new app registrations, set
`WORKSHOP_SERVICE_MANAGEMENT_REFERENCE` before setup.
Interactive setup warns when the value is empty. The app registrations are
created before the billable Foundry, Search, monitoring, and Container Apps
resources on a first run. A registration failure on a retry does not remove
resources from an earlier attempt. The plan shows a supplied value, and setup
adds it to the app registration.
Retries stop old revisions and cause downtime. Do not run concurrent deployments.

`WORKSHOP_GRANT_ROLES` defaults to `true`. If set to `false`, infrastructure
provisioning can complete while readiness remains incomplete; the
post-provision checks report missing roles and print administrator commands.
Both services also need AcrPull on the setup registry for their managed identity;
the learner lesson describes the administrator handoff. After an administrator
applies the roles, rerun `azd up` in the same
environment.

Retries remove the old API snapshot mount after stopping its existing instances.
Any storage resources from the earlier setup remain untouched and may still
incur charges; their deletion requires separate confirmation.

## Readiness and handoff

The default setup path verifies required non-secret settings, monitoring
access, Search and embedding access, evaluation-model access, and the Lab 04
memory store. It writes the
`AZURE_AI_MODEL_DEPLOYMENT_NAME`, `LAB03_SEARCH_SERVICE_ID`,
`LAB03_EMBEDDING_DEPLOYMENT`, and
`MEMORY_STORE_EMBEDDING_MODEL_DEPLOYMENT_NAME` aliases in this environment.
When the memory store is ready, it also writes `MEMORY_STORE_NAME`.
It does not create or run evaluations or verify later workshop services.
Hosted-agent traces need a separate **Monitoring Metrics Publisher** grant for
the agent identity after deployment.

Before building, the hook assigns `Inventory.Read` to the learner and project
identity, so the assignment can propagate during the build. After both
deployments, it reports `INVENTORY_API_URL` and `INVENTORY_MCP_URL` as set or
missing and checks the API's `/openapi.json` and MCP server's `/health`
separately. It then adds the Azure CLI and project client IDs to the Container
App's allowed list, and discovers and calls `list_locations` using the learner's
sign-in. These are separate readiness checks: a healthy server or an assigned
role alone doesn't prove an authenticated call works.

Azure CLI caches each access token until it expires, often 60 to 90 minutes. If
your cached inventory token was issued before `Inventory.Read` was assigned, it
doesn't carry the role and the server would return `403` until it expires. The
hook detects this without printing the token, reports the learner check as
deferred with the expiry time, and still completes when the Toolbox call works,
because that call proves the server and its authentication. After the expiry
time, rerun just the learner's probe from the repository root, without
rebuilding or changing resources (replace `your-workshop-env` with your setup
environment):

```text
python setup-foundry/hooks.py verify-inventory-mcp your-workshop-env
```

If your token carries the role and the call still returns `403`, check the
Container App's client authorization.

The learner's app ownership permits the user assignment, but the project
identity's service-principal assignment grants an application permission and
requires a Cloud Application Administrator or Application Administrator unless
the learner already holds one of those roles. Setup reports sanitized
assignment failures and gives a principal-specific handoff.

The client list is retained on setup reruns. Adding the project or an agent
client requires write access to the MCP Container App's authentication
configuration; an operator can help if needed. Run setup reruns and client-list
updates one at a time for the same server. If setup reports that the existing
Entra authentication settings don't match, ask the Container App operator to
restore the intended issuer, audience, provider and `Return401` settings before
retrying; setup won't overwrite an existing authentication configuration.

Both base URLs are non-secret settings in this azd environment; append `/mcp`
to the MCP base URL for its protocol endpoint. The generated API key is a
Container App secret and must not be printed or stored in azd settings. A
failed deployment can leave either service stopped. The hook reports the failed
service, `azd` exit code, and recognized Azure error codes without dumping CLI
output. If no Azure code is reported, check the Container Registry task runs and
the Container App activity log before rerunning `azd up` in the same environment.

## Foundry IQ project connection

[`infra/knowledge-search-connection.bicep`](infra/knowledge-search-connection.bicep)
connects the project to the Search service as `workshop-search`
(`CognitiveSearch`, keyless `AAD` auth through the project's managed identity).
The agent editor's **Knowledge** > **Connect to Foundry IQ** picker lists this
connection. Setup doesn't overwrite a connection that already has this name.

## Shopping assistant Toolbox

After both services are ready, the hook publishes `shopping-assistant-toolbox`
in the project, playing the platform team's role for Lab 03.4. It puts three
targets behind one MCP endpoint, each with its own project connection:

| Target | Connection | Authentication |
|---|---|---|
| `refund-policies` knowledge base | `refund-policies-kb` | Project managed identity, Search audience |
| Inventory MCP server | `inventory-mcp` | Project managed identity with `Inventory.Read` |
| Inventory web API (OpenAPI) | `inventory-api` | API key stored in the connection |

[`infra/toolbox-connections.bicep`](infra/toolbox-connections.bicep) creates
the two keyless connections. The hook creates `inventory-api` because the key
lives in the API's Container App secret; it copies the key straight into the
connection without printing it. All tools are read-only and run without
approval. Callers need **Foundry User** on the project to use the Toolbox.

The hook publishes a new Toolbox version only when the definition changes, makes
it the default, reports the tool names from `tools/list`, and calls
`inventory___list_locations` through the Toolbox to check the project identity's
downstream access. It saves the non-secret `SHOPPING_TOOLBOX_NAME` and
`SHOPPING_TOOLBOX_ENDPOINT` settings. A failed Toolbox inventory probe reports
the Toolbox version, failing MCP step, and a safe status, error code, or failure
category without dumping response data. This warning doesn't fail `azd up`.

The setup environment is separate from the repository-root azd environment and
lab `.env` files. Later lessons must explicitly consume the non-secret settings
they need. When a later `azd up` changes the chat model, postprovision
updates lab `.env` model settings and the root `AZURE_AI_MODEL_DEPLOYMENT_NAME`
that still name the previous setup model; run `azd deploy` from the root to move
hosted agents. This setup does not print Application Insights connection strings
or require learner-supplied keys; never print `.env` contents or use
`azd env get-values`.

The advanced setup path has its own readiness checks; it does not create the
Lab 03 knowledge base or Lab 04 memory store.

Azure role checks compare IDs without looking up principal or role names. An
assignment inherited from a parent scope counts. During advanced setup rollback,
an assignment is retained if the listing is unavailable or if the listed
assignment doesn't match the recorded assignment ID, principal, role, and scope.

The setup manages the non-secret `WORKSHOP_LAST_SYNCED_MODEL` setting to preserve
the previous model across provisioning and interrupted synchronization. Do not edit it.

## Cost and cleanup

Search Basic bills hourly while it exists, including when idle. Model
deployments and requests, Application Insights, and Log Analytics can also
incur charges; the workspace retains monitoring data for 30 days. The API has
one running replica, and Registry Basic, MCP usage, and remote builds add
charges. Previously created unused snapshot storage can still incur charges.
Use only the synthetic workshop data.

After separate confirmation, `azd down --purge -e <environment-name>` removes
resources managed by that dedicated environment. `--purge` permanently deletes
resources that are soft-deleted by default. Keep the normal deletion
confirmation, never add `--force`, and never run cleanup for a shared
environment or group. Azure policies or dependencies can block deletion; this
command is not a run-scoped rollback.
