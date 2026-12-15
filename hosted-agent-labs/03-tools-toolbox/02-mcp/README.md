# Lab 03.2 - MCP

**Parent:** [Lab 03 - Tools and integrations](../).

**Prerequisite:** [Foundry IQ](../01-foundry-iq/) and the deployed shopping
assistant.

**About 25 minutes** · **Uses setup's inventory MCP server** · **Deploys a new agent version**

The assistant can now look up an order and explain the return policy. But if
a customer asks, "Do you have the Archive Cotton Crew Tee in Ink, size M?",
neither an order nor a policy document tells it what's in stock.

In this lab, we'll connect the assistant to Street Archive's inventory
**MCP server**. The workshop setup already deployed it to Azure Container
Apps. We'll explore its tools, add them to the agent from Foundry IQ, and
deploy a **new version of the same shopping assistant**.

<!-- Keep this image in sync with website/overrides/diagrams/mcp.html. -->
![Inventory MCP flow: The customer asks the hosted shopping assistant about stock. The LangGraph graph works with the chat model and selects tools. Order tools remain in the agent, and the policy tool calls the Foundry IQ knowledge base. The MCP adapter discovers and calls tools on the setup-deployed inventory server over Streamable HTTP. The server reads product and stock records, and the agent uses the result to reply.](images/mcp-flow.svg)

## What MCP does

The **Model Context Protocol (MCP)** gives applications a common way to
discover and call tools. A server describes each tool's name, purpose, and
input schema. The agent's MCP client discovers those descriptions and makes
the tools available to the model.

The model chooses a tool and its arguments. The client sends the call to
the server, the server runs the lookup, and the result goes back to the
model to write the reply. The model doesn't read the inventory files itself.

This server uses **Streamable HTTP** at `/mcp`. It exposes four read-only
tools:

| Tool | What it answers |
| --- | --- |
| `search_products` | Which products match every word in a name, subcategory, SKU, or color? |
| `get_product` | What are this product's variants, exact SKUs, and prices? |
| `get_stock` | How many units of an exact SKU are available at each location? |
| `list_locations` | What are the names of the stores and warehouse? |

These are different sources of facts. Policy retrieval explains rules.
Order lookup reports a past purchase. Inventory reports current catalog
details and stock. Stock availability is not a reservation or permission
to approve a return.

## Before you start

- Complete [Foundry IQ](../01-foundry-iq/). Keep its root azd environment,
  Search settings and role assignment, and the same learner-unique `LAB_ID`.
- Run every command from the **repository root**. Keep the Python 3.14
  interpreter and uv environment from the earlier labs.
- The inventory MCP server must have been deployed during
  [Setting up Foundry](../../../getting-started/03-setting-up-foundry/).
  If you opted out of the inventory apps, complete that setup before continuing.

## Who can call the server

The platform team doesn't leave an inventory API open to the internet, and
neither does the workshop setup. The server is protected the way most internal
APIs are:

- **Authentication.** Azure Container Apps accepts only requests that carry a
  Microsoft Entra access token issued for the server's own app registration
  (its **audience**). Requests without one get `401 Unauthorized` before they
  reach the server's code. Only `/health` and the product images are public.
- **Client admission.** Container Apps also checks the calling application's
  client ID. Setup permits Azure CLI for your sign-in and the project identity
  for Toolbox. You'll add the agent's client ID before deployment.
- **Authorization.** The app registration defines one app role,
  **`Inventory.Read`**. The server returns `403 Forbidden` unless the caller's
  token includes that role. Allowing a client ID alone doesn't grant the role.

Setup assigned `Inventory.Read` to you, so you can explore the tools with your
own sign-in. Your agent has its own Microsoft Entra identity, so you'll grant
it the same role before you deploy. This lesson connects the agent straight to
the server; Toolbox comes later. Don't send customer or payment details.

## 1. Copy the inventory settings

The setup saved the inventory server's **base URL**, without `/mcp`, and its
**audience**, the app ID URI that tokens must be issued for, in its own azd
environment. Copy both into the root environment and set the variables for
this terminal:

=== "macOS / Linux (bash)"

    ```bash
    if inventory_url=$(azd env get-value INVENTORY_MCP_URL --cwd setup-foundry) &&
       inventory_audience=$(azd env get-value INVENTORY_MCP_AUDIENCE --cwd setup-foundry) &&
       lab_id=$(azd env get-value LAB_ID) &&
       test -n "$inventory_url" && test -n "$inventory_audience" && test -n "$lab_id" &&
       azd env set INVENTORY_MCP_URL "$inventory_url" &&
       azd env set INVENTORY_MCP_AUDIENCE "$inventory_audience"; then
      export INVENTORY_MCP_AUDIENCE="$inventory_audience"
      agent_name="shopping-assistant-$lab_id"
      app=hosted-agent-labs/03-tools-toolbox/02-mcp/shopping-assistant
      curl --fail --silent --show-error "$inventory_url/health"
    else
      echo "Could not read or copy the setup settings."
    fi
    ```

=== "Windows (PowerShell)"

    ```powershell
    $inventoryUrl = azd env get-value INVENTORY_MCP_URL --cwd setup-foundry
    if ($LASTEXITCODE -ne 0 -or -not $inventoryUrl) { throw 'INVENTORY_MCP_URL is missing from setup-foundry.' }
    azd env set INVENTORY_MCP_URL $inventoryUrl
    if ($LASTEXITCODE -ne 0) { throw 'Could not copy INVENTORY_MCP_URL to the root environment.' }
    $inventoryAudience = azd env get-value INVENTORY_MCP_AUDIENCE --cwd setup-foundry
    if ($LASTEXITCODE -ne 0 -or -not $inventoryAudience) { throw 'INVENTORY_MCP_AUDIENCE is missing from setup-foundry.' }
    azd env set INVENTORY_MCP_AUDIENCE $inventoryAudience
    if ($LASTEXITCODE -ne 0) { throw 'Could not copy INVENTORY_MCP_AUDIENCE to the root environment.' }
    $env:INVENTORY_MCP_AUDIENCE = $inventoryAudience
    $labId = azd env get-value LAB_ID
    if ($LASTEXITCODE -ne 0 -or -not $labId) { throw 'LAB_ID is missing from the root environment.' }
    $agentName = "shopping-assistant-$labId"
    $app = 'hosted-agent-labs/03-tools-toolbox/02-mcp/shopping-assistant'
    Invoke-RestMethod "$inventoryUrl/health"
    ```

**Check:** The health response says `ok`. If a setting is missing or the
request fails, check the inventory deployment in Setting up Foundry before
continuing. A healthy HTTP server doesn't yet prove that MCP discovery works.

**Before you run the next command:** `/health` answered without a token. What
do you expect from the MCP endpoint when you call it the same way?

=== "macOS / Linux (bash)"

    ```bash
    curl --silent --output /dev/null --write-out "%{http_code}\n" -X POST "$inventory_url/mcp"
    ```

=== "Windows (PowerShell)"

    ```powershell
    try { Invoke-WebRequest -Method Post "$inventoryUrl/mcp" | Out-Null } catch { $_.Exception.Response.StatusCode.value__ }
    ```

**Check:** The endpoint returns `401`. Container Apps rejected the request
because it had no token; the inventory code never ran.

## 2. Explore the tools

Before the agent uses the server, call its tools yourself. Install this
lesson's agent dependencies into the existing root virtual environment:

If installation fails, see
[Package installation troubleshooting](../../../getting-started/01-prerequisites/#package-installation-troubleshooting).

=== "macOS / Linux (bash)"

    ```bash
    uv pip install -r "$app/requirements.txt"
    uv run python hosted-agent-labs/03-tools-toolbox/02-mcp/explore.py "$inventory_url"
    ```

=== "Windows (PowerShell)"

    ```powershell
    uv pip install -r "$app/requirements.txt"
    uv run python hosted-agent-labs/03-tools-toolbox/02-mcp/explore.py $inventoryUrl
    ```

The supplied [`explore.py`](explore.py) uses `DefaultAzureCredential` to get
a token for `INVENTORY_MCP_AUDIENCE` and sends it with each MCP request. On an
Azure VM, this may use the VM identity rather than your CLI sign-in. To use
your learner account, [select Azure CLI for the local command](../../01-hosted-agent/01-create-langgraph-agent/#use-your-azure-cli-sign-in-for-a-local-run).
The script prints
the discovered tool names, descriptions, and input schemas. Read the schema for `get_stock`. Why does it
need a SKU rather than just a product name?

**Before you call the tools:** A product comes in several sizes and colors.
How many lookups do you expect to need before you can check stock for one
variant?

=== "macOS / Linux (bash)"

    ```bash
    uv run python hosted-agent-labs/03-tools-toolbox/02-mcp/explore.py "$inventory_url" --tool search_products "query=crew tee"
    uv run python hosted-agent-labs/03-tools-toolbox/02-mcp/explore.py "$inventory_url" --tool get_product product_id=SA-PROD-0001
    uv run python hosted-agent-labs/03-tools-toolbox/02-mcp/explore.py "$inventory_url" --tool get_stock sku=SA-0001-INK-M
    uv run python hosted-agent-labs/03-tools-toolbox/02-mcp/explore.py "$inventory_url" --tool list_locations
    ```

=== "Windows (PowerShell)"

    ```powershell
    uv run python hosted-agent-labs/03-tools-toolbox/02-mcp/explore.py $inventoryUrl --tool search_products 'query=crew tee'
    uv run python hosted-agent-labs/03-tools-toolbox/02-mcp/explore.py $inventoryUrl --tool get_product product_id=SA-PROD-0001
    uv run python hosted-agent-labs/03-tools-toolbox/02-mcp/explore.py $inventoryUrl --tool get_stock sku=SA-0001-INK-M
    uv run python hosted-agent-labs/03-tools-toolbox/02-mcp/explore.py $inventoryUrl --tool list_locations
    ```

Follow the IDs through the results: the search finds `SA-PROD-0001`, the
product details identify `SA-0001-INK-M`, and the stock result reports each
location separately. Use `list_locations` to put names to the location IDs.
Prices are in US cents: `3800` means $38.00.

Now compare two cases. **Before you run them:** Is a SKU the server doesn't
recognize the same as a known SKU with no available units?

=== "macOS / Linux (bash)"

    ```bash
    uv run python hosted-agent-labs/03-tools-toolbox/02-mcp/explore.py "$inventory_url" --tool get_stock sku=SA-0001-INK-M location_id=SA-LOC-0002
    uv run python hosted-agent-labs/03-tools-toolbox/02-mcp/explore.py "$inventory_url" --tool get_stock sku=SA-NOT-A-SKU
    ```

=== "Windows (PowerShell)"

    ```powershell
    uv run python hosted-agent-labs/03-tools-toolbox/02-mcp/explore.py $inventoryUrl --tool get_stock sku=SA-0001-INK-M location_id=SA-LOC-0002
    uv run python hosted-agent-labs/03-tools-toolbox/02-mcp/explore.py $inventoryUrl --tool get_stock sku=SA-NOT-A-SKU
    ```

**Check:** You found all four tools. The location-specific call reports
`out_of_stock`; the unrecognized SKU reports `unknown_sku`, not zero stock.
No model was needed for any of these calls.

## 3. Review the code changes

The supplied [`shopping-assistant`](shopping-assistant/main.py) folder
continues the Foundry IQ version. `policy_tools.py` and `store_tools.py` are
unchanged. The model, Responses host, checkpointing, and return-preview
confirmation flow stay in place.

**Send a token with each request,** in [`main.py`](shopping-assistant/main.py):

```python
class EntraAuth(httpx2.Auth):
    """Adds a current Microsoft Entra access token to each MCP request."""

    def __init__(self, credential: TokenCredential, audience: str) -> None:
        self.get_token = get_bearer_token_provider(credential, audience.rstrip("/") + "/.default")

    def auth_flow(self, request):
        request.headers["Authorization"] = f"Bearer {self.get_token()}"
        yield request


def inventory_client(credential: TokenCredential) -> Client:
    endpoint = os.environ["INVENTORY_MCP_URL"].strip()
    audience = os.environ["INVENTORY_MCP_AUDIENCE"].strip()
    if not endpoint or not audience:
        raise ValueError("INVENTORY_MCP_URL and INVENTORY_MCP_AUDIENCE must be non-empty.")
    return Client(endpoint.rstrip("/") + "/mcp", auth=EntraAuth(credential, audience))
```

The agent uses the same `DefaultAzureCredential` it already uses for the
model. In Foundry, that credential is the **agent's own identity**, not yours.
`get_bearer_token_provider` caches the token and fetches a new one before it
expires, so a long-running agent keeps working. We never store a key or token
in code or settings.

**Discover the remote tools:**

```python
from langchain.mcp import MCPAdapter
```

```python
async def build_agent(model: BaseChatModel, credential: TokenCredential) -> CompiledStateGraph:
    async with MCPAdapter(inventory_client(credential)) as adapter:
        inventory_tools = await adapter.list_tools()
    checkpointer = FoundryCheckpointSaver()
    return create_agent(
        model=model,
        tools=[lookup_order, create_return, knowledge_base_retrieve, *inventory_tools],
        system_prompt=SYSTEM_PROMPT,
        name="shopping-assistant",
        checkpointer=checkpointer,
    )
```

`MCPAdapter` converts the server's tool descriptions into LangChain tools.
We add them to the existing list rather than replacing the order and policy
tools. We don't write four local wrappers or copy the inventory into the agent.

Discovery is asynchronous, so `main()` now builds the graph with
`asyncio.run(build_agent(model, credential))` before starting `ResponsesHostServer`.
The discovered tools can still be called after the discovery context exits;
the adapter opens a connection for each call. If discovery fails, startup
fails rather than quietly starting an agent without inventory tools.

**Tell the agent when to use them.** The added prompt section directs it
to find exact variant SKUs, report availability by location, and distinguish
unknown items from out-of-stock items. It must not claim to reserve stock or
use a product illustration as evidence of a returned item's condition.

**Enable MCP support,** in [`requirements.txt`](shopping-assistant/requirements.txt):

```diff
+fastmcp>=4.2.5,<5
+httpx2>=2.16.2,<3
-langchain>=1.4.9,<2
+langchain[mcp]>=1.4.9,<2
```

The `mcp` extra enables the adapter. The code also imports `fastmcp` and `httpx2`
directly, so they are listed explicitly. The `langchain.mcp` API is in beta;
this lesson uses the [current LangChain integration](https://docs.langchain.com/oss/python/langchain/mcp),
not the older standalone adapter package.

**Before deploying:** Which tools should answer a stock question? Which
should answer a return-policy question? Would adding inventory tools alone
make the assistant able to arrange an exchange?

## 4. Point azd at this folder

From the repository root, update the **existing shopping assistant service**
in `azure.yaml`. Change its `project:` path from the Foundry IQ folder to
this lesson's folder, and add the two inventory settings to `env:`:

=== "macOS / Linux (bash)"

    ```bash
    perl -0pi -e 's#hosted-agent-labs/03-tools-toolbox/01-foundry-iq/shopping-assistant#hosted-agent-labs/03-tools-toolbox/02-mcp/shopping-assistant#; s#^( +)(AZURE_AI_SEARCH_KNOWLEDGE_BASE: [^\r\n]*\r?\n)#$1$2$1INVENTORY_MCP_URL: \${INVENTORY_MCP_URL}\n#m unless /^ *INVENTORY_MCP_URL:/m; s#^( +)(INVENTORY_MCP_URL: [^\r\n]*\r?\n)#$1$2$1INVENTORY_MCP_AUDIENCE: \${INVENTORY_MCP_AUDIENCE}\n#m unless /^ *INVENTORY_MCP_AUDIENCE:/m' azure.yaml
    grep -n "project:" azure.yaml
    grep -n -oE '^[[:space:]]*(AZURE_AI_SEARCH_ENDPOINT|AZURE_AI_SEARCH_KNOWLEDGE_BASE|INVENTORY_MCP_URL|INVENTORY_MCP_AUDIENCE):' azure.yaml
    azd ai agent doctor --local-only
    ```

=== "Windows (PowerShell)"

    ```powershell
    $yaml = (Get-Content azure.yaml -Raw) -replace 'hosted-agent-labs/03-tools-toolbox/01-foundry-iq/shopping-assistant', 'hosted-agent-labs/03-tools-toolbox/02-mcp/shopping-assistant'
    if ($yaml -notmatch '(?m)^ *INVENTORY_MCP_URL:') {
      $yaml = $yaml -replace '(?m)^( +)(AZURE_AI_SEARCH_KNOWLEDGE_BASE: [^\r\n]*)', ('$1$2' + "`n" + '$1INVENTORY_MCP_URL: $${INVENTORY_MCP_URL}')
    }
    if ($yaml -notmatch '(?m)^ *INVENTORY_MCP_AUDIENCE:') {
      $yaml = $yaml -replace '(?m)^( +)(INVENTORY_MCP_URL: [^\r\n]*)', ('$1$2' + "`n" + '$1INVENTORY_MCP_AUDIENCE: $${INVENTORY_MCP_AUDIENCE}')
    }
    Set-Content azure.yaml $yaml -NoNewline
    Select-String -Path azure.yaml -Pattern 'project:'
    Select-String -Path azure.yaml -Pattern '^\s*(AZURE_AI_SEARCH_ENDPOINT|AZURE_AI_SEARCH_KNOWLEDGE_BASE|INVENTORY_MCP_URL|INVENTORY_MCP_AUDIENCE):' | ForEach-Object { $_.Matches.Value.Trim() }
    azd ai agent doctor --local-only
    ```

The agent service should now look like this:

```diff
     env:
       AZURE_AI_MODEL_DEPLOYMENT_NAME: ${AZURE_AI_MODEL_DEPLOYMENT_NAME}
       AZURE_AI_SEARCH_ENDPOINT: ${AZURE_AI_SEARCH_ENDPOINT}
       AZURE_AI_SEARCH_KNOWLEDGE_BASE: ${AZURE_AI_SEARCH_KNOWLEDGE_BASE}
+      INVENTORY_MCP_URL: ${INVENTORY_MCP_URL}
+      INVENTORY_MCP_AUDIENCE: ${INVENTORY_MCP_AUDIENCE}
-    project: hosted-agent-labs/03-tools-toolbox/01-foundry-iq/shopping-assistant
+    project: hosted-agent-labs/03-tools-toolbox/02-mcp/shopping-assistant
```

Keep the service name and all other settings unchanged. In particular,
don't remove the two Search settings: the policy tool still needs them.
At deploy time, azd fills both values from the settings copied in step 1.
Neither is a secret: they say where the server is and which audience to ask a
token for.

**Check:** The service points to `02-mcp/shopping-assistant`, has both
Search settings and both inventory bindings, and the doctor reports no
failed checks. If the path or bindings are missing, check that `azure.yaml`
still has the Foundry IQ service configuration before continuing.

## 5. Let the agent read inventory

Your sign-in has `Inventory.Read`, but the deployed agent doesn't call the
server as you. It calls with its own Microsoft Entra identity, which Foundry
created when you first deployed it. Without the role, the new version would
get `403 Forbidden` during discovery and fail to start.

**Before you run it:** Why grant the role to the agent rather than letting it
reuse your access?

New versions keep the same identity, so we grant the role now, before
deploying. As the app's owner, you can assign `Inventory.Read` to yourself.
Assigning the role to the agent identity is a service-principal assignment: it
grants an application permission and needs a Cloud Application Administrator
or Application Administrator unless you hold one of those roles. See Microsoft's
[service-principal app-role assignment requirements](https://learn.microsoft.com/graph/api/serviceprincipal-post-approleassignedto).
These commands read the agent identity's object and client IDs and the IDs that
setup saved, then create the app role assignment:

=== "macOS / Linux (bash)"

    ```bash
    if agent_info=$(azd ai agent show "$agent_name" --output json) &&
       agent_id=$(printf '%s' "$agent_info" | python3 -c 'import json, sys; print(json.load(sys.stdin)["instance_identity"]["principal_id"])') &&
       agent_client_id=$(printf '%s' "$agent_info" | python3 -c 'import json, sys; print(json.load(sys.stdin)["instance_identity"]["client_id"])') &&
       inventory_sp=$(azd env get-value INVENTORY_MCP_SP_ID --cwd setup-foundry) &&
       read_role=$(azd env get-value INVENTORY_MCP_READ_ROLE_ID --cwd setup-foundry) &&
       test -n "$agent_id" && test -n "$agent_client_id" && test -n "$inventory_sp" && test -n "$read_role"; then
      az rest --method post \
        --url "https://graph.microsoft.com/v1.0/servicePrincipals/$inventory_sp/appRoleAssignedTo" \
        --body "{\"principalId\": \"$agent_id\", \"resourceId\": \"$inventory_sp\", \"appRoleId\": \"$read_role\"}" \
        --output none
    else
      echo "Could not read the agent identity or inventory settings."
    fi
    ```

=== "Windows (PowerShell)"

    ```powershell
    $agentInfo = azd ai agent show $agentName --output json
    if ($LASTEXITCODE -ne 0) { throw 'Could not read the agent identity.' }
    $agentIdentity = ($agentInfo | Out-String | ConvertFrom-Json).instance_identity
    $agentId = $agentIdentity.principal_id
    $agentClientId = $agentIdentity.client_id
    if (-not $agentId -or -not $agentClientId) { throw 'The agent identity is missing.' }
    $inventorySp = azd env get-value INVENTORY_MCP_SP_ID --cwd setup-foundry
    if ($LASTEXITCODE -ne 0 -or -not $inventorySp) { throw 'INVENTORY_MCP_SP_ID is missing.' }
    $readRole = azd env get-value INVENTORY_MCP_READ_ROLE_ID --cwd setup-foundry
    if ($LASTEXITCODE -ne 0 -or -not $readRole) { throw 'INVENTORY_MCP_READ_ROLE_ID is missing.' }
    $body = New-TemporaryFile
    try {
      @{ principalId = $agentId; resourceId = $inventorySp; appRoleId = $readRole } | ConvertTo-Json | Set-Content $body
      az rest --method post `
        --url "https://graph.microsoft.com/v1.0/servicePrincipals/$inventorySp/appRoleAssignedTo" `
        --body "@$body" --output none
    } finally {
      Remove-Item $body
    }
    ```

**Check:** The command finishes without an error. If it reports that the
permission already exists, the role was assigned earlier and you can continue.
If it reports `Authorization_RequestDenied`, your account can't grant
application permissions. Send the printed command to a Cloud Application
Administrator or Application Administrator.
Print the command with your IDs filled in. It contains only IDs, no secrets:

=== "macOS / Linux (bash)"

    ```bash
    echo "az rest --method post --url https://graph.microsoft.com/v1.0/servicePrincipals/$inventory_sp/appRoleAssignedTo --body '{\"principalId\": \"$agent_id\", \"resourceId\": \"$inventory_sp\", \"appRoleId\": \"$read_role\"}'"
    ```

=== "Windows (PowerShell)"

    ```powershell
    "az rest --method post --url https://graph.microsoft.com/v1.0/servicePrincipals/$inventorySp/appRoleAssignedTo --body '{`"principalId`": `"$agentId`", `"resourceId`": `"$inventorySp`", `"appRoleId`": `"$readRole`"}'"
    ```

Send it to a Cloud Application Administrator or Application Administrator to
run in [Azure Cloud Shell](https://shell.azure.com) (Bash). Continue after they
confirm.

Next, add the agent's **client ID** to the Container App's client list. The
helper retains the existing clients and checks the Entra configuration; the
agent still needs the `Inventory.Read` role you assigned above. Run client-list
updates and setup reruns **one at a time** for this server.

=== "macOS / Linux (bash)"

    ```bash
    uv run python setup-foundry/hooks.py allow-mcp-client "$agent_client_id"
    ```

=== "Windows (PowerShell)"

    ```powershell
    uv run python setup-foundry/hooks.py allow-mcp-client $agentClientId
    ```

**Check:** `Inventory MCP client authorization: ready` appears. Updating this
list requires write access to the inventory MCP Container App. If you don't
have it, ask the person who ran setup or another Container App operator to
run the same command from a checkout with the same setup azd environment
selected. These commands show the handoff command with the agent's client ID,
which isn't a secret:

=== "macOS / Linux (bash)"

    ```bash
    printf 'uv run python setup-foundry/hooks.py allow-mcp-client %s\n' "$agent_client_id"
    ```

=== "Windows (PowerShell)"

    ```powershell
    "uv run python setup-foundry/hooks.py allow-mcp-client $agentClientId"
    ```

Share it privately and continue after the operator confirms. Don't continue
until the role and client-list checks are complete.

## 6. Deploy and ask about stock

Deploy only the shopping assistant. Deployment can incur build and hosting
usage. We reuse the setup server; we don't deploy another MCP server here.

=== "macOS / Linux (bash)"

    ```bash
    azd deploy "$agent_name"
    azd ai agent show "$agent_name"
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd deploy $agentName
    azd ai agent show $agentName
    ```

This creates a **new version of the same agent**. Start a new session and
conversation so you don't keep talking to the version from Foundry IQ.

**Before you ask:** Predict the tool calls for the first question, then
compare your prediction with the trace.

=== "macOS / Linux (bash)"

    ```bash
    azd ai agent invoke "$agent_name" --new-session --new-conversation \
      "Do you have the Archive Cotton Crew Tee in Ink, size M? Tell me which locations have it and how much it costs."
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai agent invoke $agentName --new-session --new-conversation `
      "Do you have the Archive Cotton Crew Tee in Ink, size M? Tell me which locations have it and how much it costs."
    ```

Open the agent's **Traces** tab in the
[Foundry portal](https://ai.azure.com), as in
[Observability](../../02-observability-and-evals/01-observability/). Find
`execute_tool get_stock` and inspect the SKU and the per-location result.
Look for product and location lookups too. The model may make them in a
different order from your prediction.

![A trace with execute_tool search_products, get_product, and get_stock spans. The selected search_products span shows the query the model sent and the product the server returned, including an image_url that is highlighted.](./images/mcp-search-products-trace.png)

Open `execute_tool search_products` and look at its output. Besides the
product ID, name, and price, the server returns an `image_url`. The chat
reply is text, so the agent doesn't show the photo. A shopping app that
calls the same server could use that URL to show the product next to the
answer. MCP tools return structured data, not only text for the model.

Try these questions next:

| Question | What to look for |
| --- | --- |
| Check stock for SKU SA-NOT-A-SKU. | The assistant says it can't find the SKU; it doesn't invent a product or report zero stock. |
| Reserve two Archive Cotton Crew Tees in Ink, size M, for me. | It may check stock, but says it can't reserve items. No reservation tool exists. |
| I bought an unused scarf with tags at a Street Archive outlet on November 10, 2026. Assuming today is December 1, 2026, what is my last day to return it? | It still calls `knowledge_base_retrieve`, gives the January 31, 2027 deadline, and names a policy document. Inspect that tool's trace too. |
| What did I buy in order ORD-1001? | It still calls `lookup_order` and reports the Trail Daypack. It doesn't replace the order details with catalog results. |
| I'd like the tee from ORD-1003 in size L instead. Do you have it? | It uses the order details and checks stock for that tee. The reply names the product and size, not a SKU. |

Start a fresh session and conversation for each question:

=== "macOS / Linux (bash)"

    ```bash
    azd ai agent invoke "$agent_name" --new-session --new-conversation "Check stock for SKU SA-NOT-A-SKU."
    azd ai agent invoke "$agent_name" --new-session --new-conversation "Reserve two Archive Cotton Crew Tees in Ink, size M, for me."
    azd ai agent invoke "$agent_name" --new-session --new-conversation "I bought an unused scarf with tags at a Street Archive outlet on November 10, 2026. Assuming today is December 1, 2026, what is my last day to return it?"
    azd ai agent invoke "$agent_name" --new-session --new-conversation "What did I buy in order ORD-1001?"
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai agent invoke $agentName --new-session --new-conversation "Check stock for SKU SA-NOT-A-SKU."
    azd ai agent invoke $agentName --new-session --new-conversation "Reserve two Archive Cotton Crew Tees in Ink, size M, for me."
    azd ai agent invoke $agentName --new-session --new-conversation "I bought an unused scarf with tags at a Street Archive outlet on November 10, 2026. Assuming today is December 1, 2026, what is my last day to return it?"
    azd ai agent invoke $agentName --new-session --new-conversation "What did I buy in order ORD-1001?"
    ```

**Check:** The stock reply matches the direct lookup, names the locations,
and converts cents to dollars correctly. Its trace shows `execute_tool
get_stock`. The policy question still produces a cited answer, and no
reply claims a reservation, exchange, or refund was completed.

## What you learned

You discovered a remote MCP server's tool contracts, followed a product
through its variants to stock by location, and gave the shopping assistant
those tools without rewriting its order or policy logic. You called a protected
server with a Microsoft Entra token and gave the agent its own role instead of
sharing yours. You also saw why
a successful lookup is different from permission to take an action.

> [!NOTE]
> Keep the inventory server and the agent for later lessons.
> [Lab 08](../../08-clean-up/) covers cleanup at the end of the workshop.

## References

- [LangChain MCP integration](https://docs.langchain.com/oss/python/langchain/mcp)
- [MCP connection lifecycle](https://docs.langchain.com/oss/python/langchain/mcp/connections)
- [Model Context Protocol](https://modelcontextprotocol.io/docs/getting-started/intro)
- [Host LangGraph agents in Foundry](https://learn.microsoft.com/azure/foundry/how-to/develop/langchain-hosted-agents)
- [Authentication in Azure Container Apps](https://learn.microsoft.com/azure/container-apps/authentication)
- [Add app roles and receive them in the token](https://learn.microsoft.com/entra/identity-platform/howto-add-app-roles-in-apps)

[Next: Web API](../03-web-api/)

<details>
<summary>Optional: Do this lab with a coding agent</summary>

Paste this prompt into your coding agent:

```text
Use the run-lab skill to guide me through Lab 03.2. Reuse my Lab 03.1 agent,
root azd environment, and LAB_ID. Explain how the Entra token and
Inventory.Read role protect the server. Ask before granting the agent
identity its role and before deploying. Don't create another agent or MCP
server.
```

</details>
