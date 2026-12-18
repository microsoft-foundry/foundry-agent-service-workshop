# Setting up Foundry

In this lesson, you set up the Azure and Microsoft Foundry resources that the
rest of the workshop builds on. You won't build or deploy the shopping assistant
yet. Every later lab expects these resources to exist, so you create them first.

At the center is a **Microsoft Foundry project**. This is where your agents,
model deployments, and evaluations are stored. Around it, you add the
services the assistant needs later:

- Chat and embedding models that power the assistant and knowledge search.
- Foundry IQ, for looking up knowledge.
- Monitoring, so you can see what your agent is doing.
- An optional inventory REST API and MCP server, deployed by default for later use.
- A Microsoft Entra app registration for the local web chat in Lab 06.

You don't have to click through the Azure portal to create these. You run one
command, `azd -C setup-foundry up`, and it sets everything up for you.
Azure resources go into a new **resource group**, which works like a folder in
Azure. The Microsoft Entra app registrations live in the tenant, outside that
group. Keeping the workshop resources separate makes them easier to find and
delete later.

**About 10 minutes to read** · **Provisioning and remote build take several minutes** · **Creates billable Azure resources**

<div class="next-actions" markdown="1">

## Before you begin

1. **Check your tools.** Complete [Prerequisites](../01-prerequisites/), then run
   the [local prerequisite checker](../01-prerequisites/#check-your-setup) before
   signing in or running `azd up`.
2. **Check your permissions.** You need Contributor on the subscription. Review
   [role grants and administrator help](#role-grants-and-administrator-help)
   if you can't assign roles.
3. **Choose a region.** Pick one where hosted agents, the default models,
   Azure AI Search Basic, Container Apps, and Container Registry are available.
   The setup [checks this for you](#set-up-your-environment) before it creates
   anything.

</div>

> [!WARNING]
> This lesson creates resources that cost money. Azure AI Search Basic bills
> hourly while it exists, even when idle. Model capacity and requests,
> monitoring, and data retention can also incur charges. By default, the
> inventory API keeps one Container Apps replica running; the MCP server can
> scale to zero. Their registry, remote builds, and running MCP replicas add
> charges. You don't need local Docker.
> Global model
> deployments may process requests outside the selected region. Review
> [model pricing](https://azure.microsoft.com/pricing/details/cognitive-services/openai-service/),
> [Azure AI Search pricing](https://azure.microsoft.com/pricing/details/search/),
> [Azure Monitor pricing](https://azure.microsoft.com/pricing/details/monitor/),
> [Container Apps pricing](https://azure.microsoft.com/pricing/details/container-apps/),
> and [Container Registry pricing](https://azure.microsoft.com/pricing/details/container-registry/)
> before you create anything.

The API keeps inventory, holds, and retry history in memory: a restart or
redeployment resets them. Azure may briefly run extra API replicas during
maintenance; each has its own inventory. The MCP endpoint serves a read-only
catalog, requires a Microsoft Entra token with its `Inventory.Read` app role,
and can scale to zero. The two services
use separate sample catalogs; neither is connected to the assistant.

## Set up your environment

Open a terminal at the **repository root**: the `foundry-agent-service-workshop`
folder. If you still need the code, clone it and then open a terminal in that
folder. The `-C setup-foundry` option tells azd to use the setup project's
configuration without changing your terminal's current directory.

> [!IMPORTANT]
> This workshop has two azd projects that use the same Foundry project but
> have separate configurations and environments. Use `azd -C setup-foundry`
> for the Bicep infrastructure setup. Later, Lab 01.2 creates a root-level
> `azure.yaml` for the hosted agent; run agent commands such as `azd deploy`
> from the repository root. Don't run `azd up` at the repository root. Use
> only a new, dedicated workshop resource group.

<details>
<summary>Optional: Skip both inventory services and their infrastructure</summary>

After signing in with the two commands below, but **before** running `azd up`,
create a unique environment and opt out. These commands work in Bash and
PowerShell; replace the example name with your own:

```text
azd -C setup-foundry env new "choose-a-unique-environment-name"
azd -C setup-foundry env set WORKSHOP_DEPLOY_INVENTORY_APPS false -e "choose-a-unique-environment-name"
```

Then run the setup command below with that environment selected. Opting out
before the first run skips both services, their Container Apps environment,
registry, and identity. It doesn't remove resources from an earlier
run or stop their charges; cleanup remains a separate decision.

</details>

<details>
<summary>Optional: Turn off azd usage data</summary>

The setup `azure.yaml` names this workshop as its template. If azd telemetry
is on, which is the default, azd includes that template name and your
subscription ID in the usage data it sends to Microsoft. The Foundry team
uses it to see how workshop subscriptions go on to use.

To turn it off, set `AZURE_DEV_COLLECT_TELEMETRY` to `no` in the terminal
before you run `azd up`:

=== "Bash"

    ```bash
    export AZURE_DEV_COLLECT_TELEMETRY=no
    ```

=== "PowerShell"

    ```powershell
    $env:AZURE_DEV_COLLECT_TELEMETRY = "no"
    ```

See [azd data collection](https://github.com/Azure/azure-dev#data-collection).

</details>

=== "Bash"

    ```bash
    # If already cloned, start at the repository root and skip these two commands
    git clone https://github.com/microsoft-foundry/foundry-agent-service-workshop.git

    # Go to the repository root
    cd foundry-agent-service-workshop

    # Sign in to Azure with the same account for both tools
    az login
    azd auth login

    # Create the resources and deploy both inventory services
    azd -C setup-foundry up
    ```

=== "PowerShell"

    ```powershell
    # If already cloned, start at the repository root and skip these two commands
    git clone https://github.com/microsoft-foundry/foundry-agent-service-workshop.git

    # Go to the repository root
    Set-Location foundry-agent-service-workshop

    # Sign in to Azure with the same account for both tools
    az login
    azd auth login

    # Create the resources and deploy both inventory services
    azd -C setup-foundry up
    ```

`azd -C setup-foundry up` asks you four questions:

1. **An environment name.** Use a name you'll recognize, such as
   `yourname-workshop`, with lowercase letters, numbers, and hyphens. The
   environment stores your settings on your computer.
2. **A region.** It lists the supported regions; type one, such as
   `swedencentral`.
3. **A chat model.** It lists the text chat models your subscription has quota
   for in that region, with the default `gpt-6-luna` first. Press Enter to keep
   the default, type a number to pick another model, or type `o` to enter any
   other model name, version, and SKU. If the model you pick has less quota
   than the planned capacity, it asks for a lower capacity.

4. **An embedding model.** It lists the supported embedding models,
   `text-embedding-3-small` and `text-embedding-3-large`, that have quota in
   that region, with the default `text-embedding-3-small` first. Press Enter to
   keep the default or type a number to pick another. As with the chat model,
   it asks for a lower capacity when quota is short.

Before it creates anything, it checks your region and shows you a plan: the
subscription, the resources, the roles it will assign, and links to pricing.
Check that the subscription is the one you want, then type `yes` to continue.
Any other answer stops the setup without changing anything in Azure.
Provisioning and the remote builds can take several minutes. Retrying in the
same environment pauses each service while its previous instances stop. Run
setup and MCP client-list updates one at a time for the same server.

> [!TIP]
> The setup uses your current Azure CLI subscription. To use a different one,
> run `az account set --subscription <name-or-id>` before
> `azd -C setup-foundry up`.
> Want to change another default, such as the Search region? Run
> `azd -C setup-foundry env new <environment-name>` first, set the values in
> [Customize supported settings](#customize-supported-settings), then run
> `azd -C setup-foundry up`.

<details>
<summary>What happens during setup?</summary>

`azd -C setup-foundry up` works in three phases.

**Phase 1: Check before creating anything.** The setup confirms that your
region supports hosted agents, that the chat and embedding models are available
with enough quota, and that Azure AI Search offers the Basic tier with agentic
retrieval and semantic ranker. When inventory is enabled, it checks Container
Apps and Container Registry region availability. It also checks that the
resource names are free.
If any check fails, it stops without changing anything. It won't switch to a
different region or model for you. When the checks pass, it shows you the plan,
including the chat and embedding models you chose, and waits for your approval.

**Phase 2: Create the resources.** After you approve, the setup creates:

| Resource | What it's for |
| --- | --- |
| Resource group | A folder that holds everything this workshop creates |
| Foundry account and project | Your workspace for agents, models, and evaluations |
| Chat model: the one you chose (default `gpt-6-luna`, version `2026-09-22`) | Writes the assistant's replies |
| Embedding model: the one you chose (default `text-embedding-3-small`, version `1`) | Turns text into numbers so knowledge can be searched |
| Azure AI Search (Basic) | Stores and searches knowledge; Foundry IQ builds on it |
| Application Insights and Log Analytics | Collect traces so you can see what your agent does, plus audit logs from Foundry and Search |
| Container Apps environment, inventory API, and MCP server | Host the two independent inventory samples |
| Container Registry Basic and managed identity | Build remotely and pull both images without local Docker |
| Web chat app registration | Lets you sign in to the local web chat in Lab 06; single-tenant, `http://localhost:5173/` redirect URI by default (or `https://localhost:5173/` when `WORKSHOP_WEBCHAT_ORIGIN` is set to HTTPS), delegated Foundry, Log Analytics, and Azure Monitor permissions, no client secret |

By default, both models use `GlobalStandard` deployments, with a capacity of `50` (thousand
tokens per minute) for both chat and embedding. The setup also assigns roles so that you and the
project can use these resources. See
[Role grants and administrator help](#role-grants-and-administrator-help).

Resource names follow the pattern `<type>-<environment>-<id>`, for example
`proj-yourname-workshop-abc12`. The five-character ID comes from your
subscription, environment name, and sign-in. It's saved so that retries reuse
the same names. The setup won't reuse an existing resource group unless this
same environment created it.

**Phase 3: Deploy and check.** The setup sends a small test request to each
model and checks your access to monitoring, Search, evaluations, and agent
deployment. It builds both images remotely, deploys them, and checks the API's
`/openapi.json` and the MCP server's `/health` separately. It saves their base
URLs as non-secret
`INVENTORY_API_URL` and `INVENTORY_MCP_URL` settings in the setup azd
environment and reports each as set or missing. The MCP protocol endpoint is
the MCP base URL with `/mcp` appended. It also saves the MCP server's token
audience as `INVENTORY_MCP_AUDIENCE` and assigns `Inventory.Read` to you and
the project identity. It permits the Azure CLI and project client IDs in the
Container App, retaining existing client IDs on reruns, and checks an
authenticated inventory tool call.

This is a foundation, not a finished assistant. It also loads the return
policy documents into a Foundry IQ knowledge base and publishes a Toolbox for
Lab 03. It doesn't deploy the hosted agent or create memory stores or evaluations;
later labs do that. When you create the hosted agent
later, it needs its own Monitoring Metrics Publisher role. Foundry and Search
use public endpoints with Microsoft Entra sign-in. Setup sends their resource
logs to the Log Analytics workspace so an administrator can audit requests.
Search's logs include the text of each query. The API uses public HTTPS
and a generated key stored as a Container App secret. The MCP endpoint uses
Container Apps authentication with a Microsoft Entra app registration that
setup creates, and the server checks for the `Inventory.Read` app role. Neither sample is connected to the other or to the assistant.
This lesson doesn't set up private networking.

</details>

### Check that it worked

**Check:** When setup finishes, each Foundry readiness check says **ready** and
`Inventory API readiness: ready` and `Inventory MCP readiness: ready` appear
separately. Also check `Inventory MCP access: ready` for you and the project
identity, `Inventory MCP client authorization: ready`, and
`Inventory MCP authenticated call: ready`. If that check says **deferred**,
Azure CLI cached your sign-in token before the role was assigned; setup still
finishes when the Toolbox call is ready, and the message tells you when to rerun
the check. If you opted out, the inventory checks say **skipped**. (**Evaluation creation and runs: unverified** is expected.) The
API check verifies its OpenAPI endpoint, not an authenticated inventory
operation. The MCP health and authenticated tool checks are separate. A
`Shopping Toolbox inventory call: ready` message also confirms a call through
Toolbox; a Toolbox issue is reported without failing setup. If a service
deployment fails, setup names it and reports the readiness checks as **not
checked**. Then open your resource group in the
[Azure portal](https://portal.azure.com). Its
name starts with `rg-` followed by your environment name. You should see items
like these:

![Azure portal resource group listing a Foundry resource, Foundry project, Application Insights, a Failure Anomalies smart detector alert rule, a Log Analytics workspace, and Foundry IQ (Azure AI Search).](./images/resource-group.png)

Your models are inside the Foundry resource (`aif-…`), so they aren't listed
separately. Application Insights adds the **Failure Anomalies** alert rule
automatically. If a check says **not ready**, see
[Troubleshooting](#troubleshooting).

## Tour the Foundry portal

Your project now exists, so take a few minutes to look at it in the Foundry
portal. The portal is where you see what your project contains and what your
agent is doing. Later labs send you there with short paths such as
**Build > Models**.

### Three ways to work with Foundry

You'll use three tools in this workshop. Each has a different job.

| Tool | Use it to | In this workshop |
| --- | --- | --- |
| Foundry portal | Look and experiment: browse models, inspect agents, try a playground, read traces and evaluation results | Check deployments, chat with your deployed agent, view traces, build a knowledge base |
| `azd` and its AI agent extension | Create resources and deploy agent versions the same way every time | Create these resources, then `azd deploy` each new version of the agent |
| Foundry SDKs | Write the code your agent runs: call models, tools, and memory | The shopping assistant's `main.py` and the lab scripts |

A good rule of thumb: build and ship with code and the CLI; look and experiment
in the portal. You deploy every agent version from the CLI, so a change you
make only in the portal isn't part of your code.

### Find your project

1. Open [Foundry](https://ai.azure.com) and sign in with the account you used
   for `az login`.
2. Turn on the **New Foundry** toggle in the top banner. The workshop uses the
   new portal; the classic portal has different menus.
3. Check the project name in the upper-left corner. Yours starts with `proj-`
   followed by your environment name. If a different project is shown, select
   its name, then choose yours from the list or from **View all projects**.
4. Look at the navigation in the upper-right: **Home**, **Discover**,
   **Build**, and **Manage**. Select **Build**. Its left pane lists the pages
   for building agents, such as **Agents**, **Models**, and **Knowledge**.

**Check:** **Build > Models** lists the chat model deployment shown in your
approved plan and the embedding model deployment, such as
`text-embedding-3-small`.

### Read a portal path

Read a path from left to right: the upper-right navigation, then the left pane,
then a tab or item on the page.

| Path in a lab | What to select |
| --- | --- |
| **Build > Models** | **Build** in the upper-right navigation, then **Models** in the left pane |
| **Build > Agents > Traces** | **Build**, then **Agents** in the left pane, then the **Traces** tab |

These are the places later labs send you:

- **Build > Models:** your model deployments.
- **Build > Agents:** your deployed shopping assistant. Select it to open its
  **Playground** and **Evaluation** pages.
- **Build > Agents > Traces:** a step-by-step record of each request.
- **Build > Knowledge:** Foundry IQ knowledge bases.

## Customize supported settings

The defaults work for most learners. Change a setting only if your
administrator or model availability requires it.

<details>
<summary>Settings you can change</summary>

Set these in your `setup-foundry` environment before you run
`azd -C setup-foundry up`.

| Setting | Default or purpose |
| --- | --- |
| `WORKSHOP_RESOURCE_GROUP` | Generated dedicated group. Override only with a new, dedicated group. |
| `WORKSHOP_ACCOUNT` | Generated Foundry account name. |
| `WORKSHOP_PROJECT` | Generated project name. |
| `WORKSHOP_MODEL_NAME` | Chat model; default `gpt-6-luna`. Usually chosen in the `azd -C setup-foundry up` model list instead. |
| `WORKSHOP_MODEL` | Chat deployment name; default `gpt-6-luna`. |
| `WORKSHOP_MODEL_VERSION` | Chat model version; default `2026-09-22`. |
| `WORKSHOP_MODEL_SKU` / `WORKSHOP_MODEL_CAPACITY` | Default `GlobalStandard` / `50`. |
| `WORKSHOP_SEARCH_LOCATION` | Defaults to the Foundry region; must support the required Search features and Basic tier. |
| `WORKSHOP_EMBEDDING_MODEL` / `WORKSHOP_EMBEDDING_MODEL_VERSION` | Defaults to `text-embedding-3-small` / `1`; `text-embedding-3-large` is also supported. Usually chosen in the `azd -C setup-foundry up` model list instead. |
| `WORKSHOP_EMBEDDING_SKU` / `WORKSHOP_EMBEDDING_CAPACITY` | Default `GlobalStandard` / `50`. |
| `WORKSHOP_GRANT_ROLES` | Defaults to `true`; set to `false` only when an administrator will apply missing roles. |
| `WORKSHOP_DEPLOY_INVENTORY_APPS` | Defaults to `true`; set to `false` before setup to skip both services and their dedicated infrastructure. |
| `WORKSHOP_DEPLOY_WEBCHAT_AUTH` | Defaults to `true`; set to `false` before setup to skip the web chat app registration. Lab 06 needs this registration. |
| `WORKSHOP_WEBCHAT_ORIGIN` | Defaults to `http://localhost:5173`; set to `https://localhost:5173` before setup if your tenant requires HTTPS redirect URIs for the Lab 06 web chat app registration. |
| `WORKSHOP_SERVICE_MANAGEMENT_REFERENCE` | Empty by default. Set it only if your tenant requires a service management reference, such as a Service Tree ID, on new app registrations. See [Role grants and administrator help](#role-grants-and-administrator-help). |

For example, to put Search in a different region, run this in Bash or
PowerShell with your own environment name:

```text
azd -C setup-foundry env set WORKSHOP_SEARCH_LOCATION eastus2 -e "choose-a-unique-environment-name"
```

The setup still checks availability, quota, ownership, and names for any
setting you change. Never set `WORKSHOP_RESOURCE_GROUP` to an existing or
shared group.

</details>

## Change the chat model

<details>
<summary>How to change the chat model</summary>

The labs are written and tested with `gpt-6-luna`, but you can use another text
chat model, such as `gpt-4o`, if it supports tool calling. Replies may differ from the
examples in the labs.

To switch models, run `azd -C setup-foundry up` again from the
repository root in the same environment. Pick the new model from the list,
then approve the plan. The setup adds a deployment for the new model and keeps
the old one.

If `azd -C setup-foundry up` can't show the list, for example when a coding agent runs it
without a terminal, set the model first. These commands use `gpt-4o`; replace
the values with the model, version, and SKU you want:

=== "Bash"

    ```bash
    azd -C setup-foundry env set WORKSHOP_MODEL_NAME gpt-4o
    azd -C setup-foundry env set WORKSHOP_MODEL gpt-4o
    azd -C setup-foundry env set WORKSHOP_MODEL_VERSION 2024-11-20
    azd -C setup-foundry env set WORKSHOP_MODEL_SKU GlobalStandard
    azd -C setup-foundry env set WORKSHOP_MODEL_CAPACITY 50
    azd -C setup-foundry up
    ```

=== "PowerShell"

    ```powershell
    azd -C setup-foundry env set WORKSHOP_MODEL_NAME gpt-4o
    azd -C setup-foundry env set WORKSHOP_MODEL gpt-4o
    azd -C setup-foundry env set WORKSHOP_MODEL_VERSION 2024-11-20
    azd -C setup-foundry env set WORKSHOP_MODEL_SKU GlobalStandard
    azd -C setup-foundry env set WORKSHOP_MODEL_CAPACITY 50
    azd -C setup-foundry up
    ```

The setup still checks that the model is offered in your region and that you
have enough quota. If a check fails, nothing changes.

After provisioning, the setup moves the labs you've already done to the new
deployment. Settings that still name the previous setup model change; settings
you pointed at a different deployment stay as they are:

- **Lab `.env` files:** `MODEL_DEPLOYMENT_NAME` and `FOUNDRY_MODEL` in each
  lab's `.env` file. The output lists each file it updates.
- **Deployed hosted agents:** `AZURE_AI_MODEL_DEPLOYMENT_NAME` in the
  repository root azd environment, if you've created it in Lab 01. The agents
  keep the old model until you redeploy them. Run this from the
  **repository root**:

    ```text
    azd deploy
    ```

**The old deployment:** It doesn't cost anything while it's idle, because
`GlobalStandard` bills per token, but it still holds quota. When nothing uses
it, open **Build > Models** in the Foundry portal, select the old deployment,
and delete it.

**Check:** **Build > Models** lists the new chat model deployment.

</details>

## Role grants and administrator help

The setup gives you and the project access to the new resources by assigning
roles. You review these roles in the plan before you approve it.

<details>
<summary>Roles the setup assigns, and what to do if you can't assign them</summary>

You also need Contributor on the subscription to create the resource group.
The setup doesn't assign that role.

| Principal | Role | Scope |
| --- | --- | --- |
| You and the project identity | Foundry User | Foundry account |
| You | Search Service Contributor, Search Index Data Contributor, Search Index Data Reader | Search service |
| Project identity | Search Index Data Reader | Search service |
| Search identity | Cognitive Services OpenAI User | Foundry account |
| You | Cognitive Services OpenAI User | Foundry project |
| You | Foundry Project Manager | Foundry project |
| Project identity | Monitoring Metrics Publisher | Application Insights |
| You | Log Analytics Reader | Application Insights, plus its workspace only if the workspace requires workspace permissions |
| You | Monitoring Metrics Publisher | Application Insights |
| Inventory managed identity | AcrPull | Container Registry, when inventory is enabled |
| You | Inventory.Read app role, and owner of the app registration | Street Archive Inventory MCP app, when inventory is enabled |
| Project identity | Inventory.Read app role, for the shopping Toolbox | Street Archive Inventory MCP app, when inventory is enabled |

Who can assign `Inventory.Read` depends on the assignee:

| Assignee | Who can assign the app role | Microsoft Learn |
| --- | --- | --- |
| User or group, including you | An owner of the service principal, or a Cloud Application Administrator, Application Administrator, or User Administrator | [Manage users and groups assignment to an application](https://learn.microsoft.com/entra/identity/enterprise-apps/assign-user-or-group-access-portal#prerequisites) |
| Service principal, such as the project or agent identity | Assigning the role grants an application permission. For a custom API role such as `Inventory.Read`, use a Cloud Application Administrator or Application Administrator. Privileged Role Administrator is needed for Microsoft Graph app roles. | [Grant an appRoleAssignment for a service principal](https://learn.microsoft.com/graph/api/serviceprincipal-post-approleassignedto), [Grant tenant-wide admin consent](https://learn.microsoft.com/entra/identity/enterprise-apps/grant-admin-consent) |

The inventory MCP and web chat app registrations are Microsoft Entra objects,
not Azure resources. To create them, your account must be allowed to register
applications. Setup stops before making any changes if it isn't. Because setup
makes you the inventory app's owner, you can assign `Inventory.Read` to
yourself without an Entra administrator role. Assigning the role to the project
or agent identity is different: those service-principal assignments need an
Cloud Application Administrator or Application Administrator role, unless you
already hold one of those roles.
Lab 03.2 explains the agent identity handoff.
The web chat registration requests Foundry's delegated `user_impersonation`
permission. When you sign in to the chat, you or an administrator must consent
according to your tenant's policy; setup doesn't grant tenant-wide consent.
The inventory MCP Container App also has a client-ID list: setup adds the Azure
CLI and project identity clients, and Lab 03.2 adds the agent's client. Changing
that list requires write access to the Container App's authentication settings.
If you don't have it, ask the person who ran setup or another Container App
operator to help. The list doesn't replace the `Inventory.Read` role.

Some tenants require a service management reference on every new app
registration. Setup
shows a notice before approval when this setting is empty and setup will create
an app registration. Ask your tenant administrator whether metadata is required
and which value to use; setup won't guess or block. Registration runs before
billable Azure resources are created. Without a required value, provisioning
can fail with `ServiceTreeValueMissing` or
`ServiceTreeNullValueProvided`. Set the value with this command in Bash or
PowerShell, using the value from your administrator and your own environment
name, then run `azd -C setup-foundry up` again in the same environment:

```text
azd -C setup-foundry env set WORKSHOP_SERVICE_MANAGEMENT_REFERENCE "your-service-id" -e "choose-a-unique-environment-name"
```

Keep the setting for that environment. The ID isn't a secret, but don't commit
it to the repository.

Setup can't give roles to the hosted agent's own identity, because that identity
doesn't exist until you deploy. Later labs have you add those roles.
[Security in this workshop](../../hosted-agent-labs/05-security-and-governance/01-security-in-this-workshop/#the-roles-youll-need)
lists every role and who sets it up.

If you don't have permission to assign roles, turn off automatic grants before
you provision. Run this in Bash or PowerShell with your own environment name:

```text
azd -C setup-foundry env set WORKSHOP_GRANT_ROLES false -e "choose-a-unique-environment-name"
```

Provisioning still completes, but the access checks say **not ready** and print
the commands needed for the missing assignments. If setup tried your user
assignment and confirms you own the app, the role may still be replicating, so
wait and rerun setup. If you aren't an owner, ask a current app owner or a
Cloud Application Administrator to run the command. If automatic grants are
disabled, you can run the command yourself when you own the app. For a
service-principal assignment, send the command to a Cloud Application
Administrator or Application Administrator. Then run `azd -C setup-foundry up`
again in the same environment to confirm access. Don't paste IDs or commands
into a chat, and don't assign roles without approval.

For the API's AcrPull handoff, an authorized administrator can open the setup
resource group in the Azure portal, select the Container Registry, then choose
**Access control (IAM) > Add > Add role assignment**. Select **AcrPull**; under
**Members**, choose **Managed identity** and select the user-assigned identity
whose name starts with `id-inventory-`. Review and assign the role, then retry
setup. The services remain **not ready** until their access and readiness checks pass.

For the MCP handoff, setup prints an `az rest` command for each missing
**Read inventory** assignment. For your user assignment, follow the ownership
check above. For the project identity's service-principal assignment, send its
command to a Cloud Application Administrator or Application Administrator to
run in [Azure Cloud Shell](https://shell.azure.com) (Bash). The command contains
only object and role IDs, no secrets; setup doesn't print raw Graph errors.

</details>

## Troubleshooting

If a check fails or you decline the plan, nothing changes in Azure. Expand this
section if something goes wrong.

<details>
<summary>Common problems and fixes</summary>

| What you see | What to do |
| --- | --- |
| `No supported region was chosen` | Run `azd -C setup-foundry env set AZURE_LOCATION <region>` with a region from the list, then run `azd -C setup-foundry up` again. |
| `Could not determine which Azure subscription to use` | Run `az account set --subscription <subscription-id>`, or `azd -C setup-foundry env set AZURE_SUBSCRIPTION_ID <subscription-id>`, then try again. `az account list --output table` shows the IDs you can use. |
| `Azure CLI isn't signed in, or its sign-in has expired` | Run `az login` and `azd auth login` with the same account, then try again. |
| `Azure CLI and Azure Developer CLI are signed in as different accounts` | Sign in to both again with the same account: `az login`, then `azd auth login`. |
| `Azure CLI is signed in as a service principal or managed identity` | Setup assigns roles to your user account. Run `az login` and `azd auth login` as yourself, then try again. |
| `Azure sign-in worked, but setup couldn't find your user object ID` | Your sign-in is fine; your directory blocks the lookup setup uses to find your object ID. Ask your administrator for your user object ID, run `azd -C setup-foundry env set AZURE_PRINCIPAL_ID <object-id>`, then try again. |
| `Azure CLI can't use the subscription selected for setup` | Azure CLI isn't signed in to the directory that holds the subscription you chose. Run `az login --tenant <tenant-id>`, confirm `az account list --output table` shows the subscription, then try again. |
| `The subscription selected for setup is in a different directory` | Run `az account set --subscription <subscription-id>` with the subscription you chose in setup, then try again. |
| `AZURE_PRINCIPAL_ID isn't a valid object ID` | Set it to your user object ID (a GUID, not your email address), or clear it with `azd -C setup-foundry env set AZURE_PRINCIPAL_ID ""`. |
| `AZURE_ENV_NAME is missing` | From the repository root, run `azd -C setup-foundry up` again and enter an environment name, or run `azd -C setup-foundry env select <name>` to reuse one. |
| The plan shows the wrong subscription | Answer no, run `azd -C setup-foundry env set AZURE_SUBSCRIPTION_ID <subscription-id>`, then run `azd -C setup-foundry up` again. |
| A region, model, quota, or Search check fails | Choose a region that supports all of them, or [change the defaults](#customize-supported-settings). If only Azure AI Search Basic tier or semantic ranker is unavailable in your Foundry region, place Search in another region (such as `eastus2`) with `azd -C setup-foundry env set WORKSHOP_SEARCH_LOCATION <region>` and rerun `azd -C setup-foundry up`. The setup won't switch regions for you. |
| Container Apps or Container Registry isn't available in the selected region | Pick a region that supports all required services, or opt out of inventory before setup. |
| `Not enough embedding quota` or `Not enough chat model quota` | Your subscription has used up its quota for that model in this region. If another embedding model is suggested, set `WORKSHOP_EMBEDDING_MODEL` to that name with `azd -C setup-foundry env set`, then run `azd -C setup-foundry up` again. Otherwise, lower the capacity, choose another region, or ask an administrator to request more quota. |
| A resource name is already taken | Create a new environment with a different name, then run `azd -C setup-foundry up` again. |
| The resource group already exists in a different region | You reused an environment name with a new region. Switch back to the region shown, or run `azd -C setup-foundry down --purge` first, or use a new environment name. |
| The Search service already exists in a different region | You changed `WORKSHOP_SEARCH_LOCATION` after Search was created. Switch back with `azd -C setup-foundry env set WORKSHOP_SEARCH_LOCATION <region>` using the existing region shown, or run `azd -C setup-foundry down --purge` and start again. |
| The resource group isn't owned by this setup | Stop. Create a new environment so the setup makes its own group. Never point it at a shared group. |
| Existing inventory MCP authentication could not be verified | Ask the setup operator to check the selected tenant and Azure cloud, directory access, and inventory app registration. If setup could not read the existing configuration, ask the Container App operator to check access. Neither message means the configuration is wrong. |
| Existing inventory MCP authentication does not match the setup's Entra security settings | Ask the Container App operator to restore the expected security settings before retrying. Setup preserves the existing configuration rather than overwriting it. |
| Provisioning fails partway through | A failure doesn't roll back. Resources created before it remain and may cost money. Fix the error, then run `azd -C setup-foundry up` again in the **same** environment so it reuses the same names. If you're unsure what's left, ask an administrator before deleting anything. |
| Provisioning fails with `ServiceTreeValueMissing` or `ServiceTreeNullValueProvided` | Your tenant requires metadata on new app registrations. Resources created before the failure may still cost money. Set `WORKSHOP_SERVICE_MANAGEMENT_REFERENCE` as described in [Role grants and administrator help](#role-grants-and-administrator-help), then retry `azd -C setup-foundry up` in the same environment; don't create a new environment. |
| Provisioning fails with `RedirectUriSchemeNotAllowed` (`Spa.ReplyUrl`) | Your tenant blocks `http://` SPA redirect URIs on app registrations. To use Lab 06 over HTTPS, run `azd -C setup-foundry env set WORKSHOP_WEBCHAT_ORIGIN https://localhost:5173` and rerun `azd -C setup-foundry up` in the same environment (then follow the HTTPS steps in Lab 06). If you want to skip the web chat app registration for now and continue setup, run `azd -C setup-foundry env set WORKSHOP_DEPLOY_WEBCHAT_AUTH false` and rerun `azd -C setup-foundry up` in the same environment. |
| The `postprovision` hook fails or a check says **not ready** | Resources may already exist and cost money. Find the failed check and its error details in the output. For missing access, have an administrator apply the roles printed (see [Role grants and administrator help](#role-grants-and-administrator-help)). Resolve the error, then run `azd -C setup-foundry up` again in the same environment. |
| Container Registry Tasks refuses the remote build | Ask an administrator or Azure support to check Tasks availability, then retry. Setup won't fall back to a local container build. |
| Inventory build, deployment, or readiness fails | Either service may be unavailable after its old revision was stopped. Check the named service, registry, and Container Apps in the Azure portal, resolve the issue, then rerun setup in the same environment. To see a container's output live, open the container app's **Log stream**. Saved logs can take up to 90 minutes to start reaching the workspace after setup. Don't run concurrent deployments or print secrets. |
| A coding agent's `azd` command stops for missing input | Agents run `azd` without prompts. Give the agent your environment name, subscription, and region. Never let the agent approve the plan for you. |

</details>

## Cost and cleanup

Azure AI Search Basic and Container Registry Basic bill while they exist. The
API has one running replica; MCP usage, remote builds, models, and monitoring
can also add charges. An older setup's unused snapshot storage is retained and
may still incur charges. Delete these resources when you finish the workshop.

<details>
<summary>How to clean up</summary>

Later labs build on these resources, so clean up only when you're done.
Cleanup also deletes anything later labs stored here, such as Search indexes
and knowledge bases.

From the repository root, run these in Bash or PowerShell. Use your own
`setup-foundry` environment name in both.

`azd down` deletes Azure resources, but not the inventory MCP and web chat app
registrations in Microsoft Entra ID. Delete each registration you created
first, while the environment still has its ID. Skip a command if that app was
not created:

```text
az ad app delete --id "$(azd -C setup-foundry env get-value INVENTORY_MCP_AUDIENCE -e "choose-a-unique-environment-name")"
az ad app delete --id "$(azd -C setup-foundry env get-value WEBCHAT_CLIENT_ID -e "choose-a-unique-environment-name")"
```

Then delete the Azure resources:

```text
azd -C setup-foundry down --purge -e "choose-a-unique-environment-name"
```

This deletes the Azure resources this environment created. `--purge` also
permanently removes resources that Azure would otherwise keep in a soft-deleted
state. Confirm when prompted, and don't add `--force`.

- Run it only for your own environment, never a shared one.
- If a coding agent is helping you, run this command yourself in a terminal
  so that you see the confirmation prompt.
- If Azure policy or another dependency blocks deletion, check the resource
  group in the portal and ask an administrator.

</details>

## Next steps

Continue with [Your first agent](../../hosted-agent-labs/01-hosted-agent/) in the hosted track
or start the [prompt agent track](../../prompt-agent-labs/).
If you want coding-agent help, complete the optional
[Coding agent setup](../02-coding-agent/) before working through the lab.

<details>
<summary>Optional: Do this lab with a coding agent</summary>

Coding agents run `azd` without prompts, so the setup can't pause for your
approval on its own. The prompt below makes the agent wait for your yes.

Paste this prompt into your coding agent:

```text
Use the run-lab skill to guide me through Setting up Foundry. Show me the
planned resources and costs, and wait for my explicit yes before
provisioning. Stop for any administrator action. Don't print .env or azd
values, and don't clean up resources without asking.
```

</details>
