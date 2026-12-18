# Lab 03.3 - Web API

**Parent:** [Lab 03 - Tools and integrations](../).

**Prerequisite:** [MCP](../02-mcp/) and the deployed shopping assistant.

**About 20 minutes** · **Uses setup's inventory API** · **Deploys a new agent version**

A customer asks, "Do you have waterproof hiking boots under $130?" The
answer lives in the outdoor catalog, and that catalog is behind an existing
web API. Most companies already have APIs like this one. How do we let the
assistant use it?

The most direct way is to write a **tool** that calls the API. In this lab,
we'll write two local tools that call the inventory API deployed during
setup. We'll keep the MCP, policy, and order tools from the previous lesson
and deploy a **new version of the same shopping assistant**.

<!-- Keep this image in sync with website/overrides/diagrams/web-api.html. -->
![Inventory API flow: The customer asks the hosted shopping assistant about outdoor gear. The LangGraph graph works with the chat model and selects tools. The order tools, the policy tool that calls the Foundry IQ knowledge base, and the MCP adapter for the inventory MCP server all stay in place. Two new local API tools send GET requests to the setup-deployed outdoor inventory API. The model supplies only search terms or a SKU; Python adds the URL and API key from the runtime settings. The API returns products, prices, and current availability, and the agent replies.](images/web-api-flow.svg)

## From an HTTP endpoint to a tool

During setup, you deployed a sample outdoor inventory web API
(`inventoryapi`) protected by a static API key sent in the `X-API-Key`
header. It serves read-only outdoor gear catalog queries: searching
products by keywords, price limit, and availability, and looking up an
exact SKU's pricing, attributes, and live stock count.

An **OpenAPI document** at `/openapi.json` describes the API's paths,
HTTP methods, parameters, responses, and authentication. Here is a
shortened excerpt showing the authentication scheme and the two catalog
operations we'll wrap:

```json
{
  "openapi": "3.0.3",
  "info": {
    "title": "Sales Inventory Demo API",
    "version": "1.0.0"
  },
  "security": [{ "ApiKey": [] }],
  "paths": {
    "/products": {
      "get": {
        "operationId": "findProducts",
        "summary": "List, search, and filter sellable SKUs",
        "parameters": [
          { "name": "query", "in": "query", "schema": { "type": "string", "maxLength": 200 } },
          { "name": "inStock", "in": "query", "schema": { "type": "boolean" } },
          { "name": "maxPrice", "in": "query", "schema": { "type": "string", "pattern": "^(0|[1-9]\\d{0,6})\\.\\d{2}$" } },
          { "name": "currency", "in": "query", "schema": { "type": "string", "pattern": "^[A-Z]{3}$" } }
        ]
      }
    },
    "/products/{sku}": {
      "get": {
        "operationId": "getProduct",
        "summary": "Get SKU details and live available quantity",
        "parameters": [
          { "name": "sku", "in": "path", "required": true, "schema": { "type": "string" } }
        ]
      }
    }
  },
  "components": {
    "securitySchemes": {
      "ApiKey": {
        "type": "apiKey",
        "in": "header",
        "name": "X-API-Key"
      }
    }
  }
}
```

The OpenAPI document doesn't make those operations available to the model
by itself. We'll expose just two operations as Python functions decorated
with `@tool`. LangChain gives the model their names, descriptions, and
argument schemas. When the model selects one, Python builds the HTTP
request and adds the API key. The result goes back to the model to write
the reply.

| Local tool | HTTP request | What it answers |
| --- | --- | --- |
| `search_outdoor_products` | `GET /products` | Which outdoor products match the request, price limit, and availability filter? |
| `get_outdoor_product` | `GET /products/{sku}` | What are this exact SKU's price, attributes, and available quantity? |

Unlike the MCP lesson, we write the wrappers ourselves. We don't import
every operation from the OpenAPI document.

> [!IMPORTANT]
> The API and MCP server have **separate catalogs**. The API contains
> outdoor gear; the MCP server contains Street Archive clothing and beauty
> products. Their SKUs and price formats differ. An item in an order is not
> proof that either catalog has the same product.
>
> The shared key authenticates API access; it does not identify the shopper.

## Before you start

- Complete [MCP](../02-mcp/). Keep the same root azd environment,
  learner-unique `LAB_ID`, Search settings and permissions, and inventory
  MCP URL.
- Run every command from the **repository root**, using the existing
  Python 3.14 interpreter and uv environment.
- Setup must have deployed `inventoryapi`. If you opted out of the
  inventory apps, complete
  [Setting up Foundry](../../../getting-started/03-setting-up-foundry/)
  before continuing.
- Your Azure sign-in needs permission to read the inventory Container
  App's `api-key` secret. If access is denied, ask the workshop
  administrator; don't create another key or change roles yourself.

## 1. Configure access to the API

The setup saved the API URL and Container App name in its own azd
environment. Read those non-secret settings, then capture the existing
key directly into the terminal and the **root azd environment**. The
following commands don't print it or put its literal value in shell
history. Keep command tracing and debug logging off.

=== "macOS / Linux (bash)"

    ```bash
    set +x
    if api_url=$(azd env get-value INVENTORY_API_URL --cwd setup-foundry) &&
       api_name=$(azd env get-value SERVICE_INVENTORYAPI_RESOURCE_NAME --cwd setup-foundry) &&
       setup_group=$(azd env get-value AZURE_RESOURCE_GROUP --cwd setup-foundry) &&
       setup_subscription=$(azd env get-value AZURE_SUBSCRIPTION_ID --cwd setup-foundry) &&
       lab_id=$(azd env get-value LAB_ID) &&
       test -n "$api_url" && test -n "$api_name" &&
       test -n "$setup_group" && test -n "$setup_subscription" && test -n "$lab_id"; then
      agent_name="shopping-assistant-$lab_id"
      app=hosted-agent-labs/03-tools-toolbox/03-web-api/shopping-assistant
      if api_key=$(az containerapp secret list --name "$api_name" \
           --resource-group "$setup_group" --subscription "$setup_subscription" \
           --show-values --query "[?name=='api-key'].value | [0]" --output tsv \
           --only-show-errors) && test -n "$api_key"; then
        if azd env set INVENTORY_API_URL "$api_url" &&
           azd env set INVENTORY_API_KEY "$api_key" >/dev/null; then
          export INVENTORY_API_URL="$api_url" INVENTORY_API_KEY="$api_key"
          echo "Inventory API settings are set."
        else
          echo "Could not save the inventory API settings."
        fi
      else
        echo "Could not read the inventory API key. Check setup and access permissions."
      fi
      unset api_key
    else
      echo "Could not read the setup settings or LAB_ID."
    fi
    ```

=== "Windows (PowerShell)"

    ```powershell
    Set-PSDebug -Off
    $apiUrl = azd env get-value INVENTORY_API_URL --cwd setup-foundry
    if ($LASTEXITCODE -ne 0 -or -not $apiUrl) { throw 'INVENTORY_API_URL is missing.' }
    $apiName = azd env get-value SERVICE_INVENTORYAPI_RESOURCE_NAME --cwd setup-foundry
    if ($LASTEXITCODE -ne 0 -or -not $apiName) { throw 'Inventory API resource name is missing.' }
    $setupGroup = azd env get-value AZURE_RESOURCE_GROUP --cwd setup-foundry
    if ($LASTEXITCODE -ne 0 -or -not $setupGroup) { throw 'Setup resource group is missing.' }
    $setupSubscription = azd env get-value AZURE_SUBSCRIPTION_ID --cwd setup-foundry
    if ($LASTEXITCODE -ne 0 -or -not $setupSubscription) { throw 'Setup subscription is missing.' }
    $labId = azd env get-value LAB_ID
    if ($LASTEXITCODE -ne 0 -or -not $labId) { throw 'LAB_ID is missing.' }
    $agentName = "shopping-assistant-$labId"
    $app = 'hosted-agent-labs/03-tools-toolbox/03-web-api/shopping-assistant'
    try {
      $apiKey = az containerapp secret list --name $apiName `
        --resource-group $setupGroup --subscription $setupSubscription `
        --show-values --query "[?name=='api-key'].value | [0]" --output tsv `
        --only-show-errors
      if ($LASTEXITCODE -ne 0 -or -not $apiKey) { throw 'Could not read the inventory API key. Check setup and access permissions.' }
      azd env set INVENTORY_API_URL $apiUrl
      if ($LASTEXITCODE -ne 0) { throw 'Could not save INVENTORY_API_URL.' }
      azd env set INVENTORY_API_KEY $apiKey | Out-Null
      if ($LASTEXITCODE -ne 0) { throw 'Could not save INVENTORY_API_KEY.' }
      $env:INVENTORY_API_URL = $apiUrl
      $env:INVENTORY_API_KEY = $apiKey
      Write-Host 'Inventory API settings are set.'
    } finally {
      Remove-Variable apiKey -ErrorAction SilentlyContinue
    }
    ```

**Check:** You see `Inventory API settings are set.` If not, stop and fix
the named setting or permission before continuing. Don't print the key to
diagnose a failure.

> [!NOTE]
> azd stores this value in the local, ignored `.azure` environment file
> and supplies it to the hosted runtime during deployment. This is not a
> secret vault. Don't commit or share the file, paste its contents into
> chat, or use commands that dump environment values or resolved agent
> configuration. Keep the key out of prompts and traces.

## 2. Explore the API

Before the agent uses the API, call it yourself. Install this lesson's
agent dependencies into the existing root virtual environment, then list
the operations the API offers:

If installation fails, see
[Package installation troubleshooting](../../../getting-started/01-prerequisites/#package-installation-troubleshooting).

=== "macOS / Linux (bash)"

    ```bash
    uv pip install -r "$app/requirements.txt"
    uv run python hosted-agent-labs/03-tools-toolbox/03-web-api/explore.py
    ```

=== "Windows (PowerShell)"

    ```powershell
    uv pip install -r "$app/requirements.txt"
    uv run python hosted-agent-labs/03-tools-toolbox/03-web-api/explore.py
    ```

The supplied [`explore.py`](explore.py) reads the API's **OpenAPI
document** at `/openapi.json` and prints each operation's method, path,
and parameters. This is the same contract a developer would read before
integrating with the API.

You'll see three `GET` operations: a product search, a lookup by SKU,
and the OpenAPI document itself. All three only read data.

**Before calling the API:** A customer wants waterproof hiking boots under
$130 that are in stock. Which `GET /products` parameters would you use?

=== "macOS / Linux (bash)"

    ```bash
    uv run python hosted-agent-labs/03-tools-toolbox/03-web-api/explore.py /products "query=waterproof hiking boot" maxPrice=130.00 currency=USD inStock=true
    ```

=== "Windows (PowerShell)"

    ```powershell
    uv run python hosted-agent-labs/03-tools-toolbox/03-web-api/explore.py /products 'query=waterproof hiking boot' maxPrice=130.00 currency=USD inStock=true
    ```

The helper sends a plain `GET` request with the `X-API-Key` header and
prints the HTTP status and JSON body. Read `price.current`,
`price.currency`, `inventory.availableQuantity`, and `inventory.asOf`.
The API returns decimal strings: `"119.00"` USD means **$119.00**. Don't
divide by 100 as you did for MCP prices.

Search returns a page of products and a `nextCursor`. If it isn't `null`,
there are more results: repeat the search with the same filters and
`cursor=` followed by that value.

Pick one SKU from the results and look it up:

=== "macOS / Linux (bash)"

    ```bash
    uv run python hosted-agent-labs/03-tools-toolbox/03-web-api/explore.py /products/BOOT-SUMMIT-BRN-09
    ```

=== "Windows (PowerShell)"

    ```powershell
    uv run python hosted-agent-labs/03-tools-toolbox/03-web-api/explore.py /products/BOOT-SUMMIT-BRN-09
    ```

Now try two requests that go wrong. **Before you run them:** Should an
unknown SKU look like a known product with zero units? What happens if
the price is `130` instead of `130.00`?

=== "macOS / Linux (bash)"

    ```bash
    uv run python hosted-agent-labs/03-tools-toolbox/03-web-api/explore.py /products/NOT-A-SKU
    uv run python hosted-agent-labs/03-tools-toolbox/03-web-api/explore.py /products maxPrice=130 currency=USD
    unset INVENTORY_API_KEY
    ```

=== "Windows (PowerShell)"

    ```powershell
    uv run python hosted-agent-labs/03-tools-toolbox/03-web-api/explore.py /products/NOT-A-SKU
    uv run python hosted-agent-labs/03-tools-toolbox/03-web-api/explore.py /products maxPrice=130 currency=USD
    Remove-Item Env:INVENTORY_API_KEY
    ```

The unknown SKU returns **HTTP 404**, not zero stock. The price returns
**HTTP 400** because the API expects exactly two decimal places. The
model will make mistakes like this too, so the tools need to describe
their arguments clearly and turn errors into messages the model can act
on.

The last command clears the terminal's copy of the key. The root azd
environment keeps it for deployment. If you open a new terminal or want
to repeat these calls, repeat step 1.

**Check:** You listed the operations, found the Summit Waterproof
Hiking Boot with its price and current availability, and saw a 404 for
the unknown SKU and a 400 for the badly formatted price. No model was
needed for any of these calls.

## 3. Review the local tools

The supplied [`shopping-assistant`](shopping-assistant/main.py) folder
continues Lab 03.2. The order and policy files, MCP discovery, model,
Responses host, checkpointing, and return-preview safeguards remain.
`httpx` was already a dependency; no new package is needed.

The two tools send the same `GET` requests you just sent. In
[`inventory_tools.py`](shopping-assistant/inventory_tools.py), the
`@tool` decorator makes a Python function available to the model:

```python
@tool
def get_outdoor_product(sku: str) -> dict[str, object]:
    """Get one exact outdoor catalog SKU, including price and available quantity.

    Use a SKU returned by search_outdoor_products. SKUs are case-sensitive.
    Prices are decimal currency amounts, not cents. Availability is not a reservation.
    """
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}", sku):
        raise ToolException("Invalid outdoor SKU. Use an exact SKU from the catalog.")
    return _get(f"/products/{sku}")
```

The model supplies **only the SKU**. `_get` reads the fixed endpoint and
key from the runtime environment and adds the `X-API-Key` header. It uses
a timeout, doesn't follow redirects, and reports HTTP and connection
failures without returning headers or raw server error bodies to the
model. `handle_tool_error = True` lets the agent receive a tool error
rather than stopping the conversation.

The search wrapper maps Python arguments such as `max_price` to API
parameters such as `maxPrice`. It supplies `currency=USD` with the price
filter and preserves `nextCursor` in the response.

In [`main.py`](shopping-assistant/main.py), the two new tools join the
existing list:

```python
tools=[
    lookup_order,
    create_return,
    knowledge_base_retrieve,
    *inventory_tools,
    search_outdoor_products,
    get_outdoor_product,
],
```

The updated prompt distinguishes outdoor gear from the MCP catalog,
explains each price format, and keeps all inventory access read-only.
There is no tool argument for a URL, HTTP method, or API key, so a
customer can't steer these wrappers to a different request.

**Before deploying:** Which parts did MCP discovery give us in the
previous lesson that we had to write ourselves here? The shared API key
proves the agent may call the API. What doesn't it prove?

## 4. Point azd at this folder

From the repository root, update the **existing shopping assistant service**
in `azure.yaml`. Change its `project:` path from the MCP folder to this
lesson's folder, and add two API environment bindings:

=== "macOS / Linux (bash)"

    ```bash
    perl -0pi -e 's#hosted-agent-labs/03-tools-toolbox/02-mcp/shopping-assistant#hosted-agent-labs/03-tools-toolbox/03-web-api/shopping-assistant#; s#^( +)(INVENTORY_MCP_AUDIENCE: [^\r\n]*\r?\n)#$1$2$1INVENTORY_API_URL: \${INVENTORY_API_URL}\n#m unless /^ *INVENTORY_API_URL:/m; s#^( +)(INVENTORY_API_URL: [^\r\n]*\r?\n)#$1$2$1INVENTORY_API_KEY: \${INVENTORY_API_KEY}\n#m unless /^ *INVENTORY_API_KEY:/m' azure.yaml
    grep -n "project:" azure.yaml
    grep -n -oE '^[[:space:]]*(AZURE_AI_SEARCH_ENDPOINT|AZURE_AI_SEARCH_KNOWLEDGE_BASE|INVENTORY_MCP_URL|INVENTORY_MCP_AUDIENCE|INVENTORY_API_URL|INVENTORY_API_KEY):' azure.yaml
    azd ai agent doctor --local-only
    ```

=== "Windows (PowerShell)"

    ```powershell
    $yaml = (Get-Content azure.yaml -Raw) -replace 'hosted-agent-labs/03-tools-toolbox/02-mcp/shopping-assistant', 'hosted-agent-labs/03-tools-toolbox/03-web-api/shopping-assistant'
    if ($yaml -notmatch '(?m)^ *INVENTORY_API_URL:') {
      $yaml = $yaml -replace '(?m)^( +)(INVENTORY_MCP_AUDIENCE: [^\r\n]*)', ('$1$2' + "`n" + '$1INVENTORY_API_URL: $${INVENTORY_API_URL}')
    }
    if ($yaml -notmatch '(?m)^ *INVENTORY_API_KEY:') {
      $yaml = $yaml -replace '(?m)^( +)(INVENTORY_API_URL: [^\r\n]*)', ('$1$2' + "`n" + '$1INVENTORY_API_KEY: $${INVENTORY_API_KEY}')
    }
    Set-Content azure.yaml $yaml -NoNewline
    Select-String -Path azure.yaml -Pattern 'project:'
    Select-String -Path azure.yaml -Pattern '^\s*(AZURE_AI_SEARCH_ENDPOINT|AZURE_AI_SEARCH_KNOWLEDGE_BASE|INVENTORY_MCP_URL|INVENTORY_MCP_AUDIENCE|INVENTORY_API_URL|INVENTORY_API_KEY):' | ForEach-Object { $_.Matches.Value.Trim() }
    azd ai agent doctor --local-only
    ```

The agent service should now look like this:

```diff
     env:
       INVENTORY_MCP_URL: ${INVENTORY_MCP_URL}
       INVENTORY_MCP_AUDIENCE: ${INVENTORY_MCP_AUDIENCE}
+      INVENTORY_API_URL: ${INVENTORY_API_URL}
+      INVENTORY_API_KEY: ${INVENTORY_API_KEY}
-    project: hosted-agent-labs/03-tools-toolbox/02-mcp/shopping-assistant
+    project: hosted-agent-labs/03-tools-toolbox/03-web-api/shopping-assistant
```

Keep the service name, model, identity, Search settings, and MCP binding.
Use the literal `${INVENTORY_API_KEY}` placeholder shown above, **not the
key's value**. azd fills it from the root environment at deployment time.

> [!WARNING]
> **Demonstration pattern only — do not store API keys in plain text in
> production.** Passing `INVENTORY_API_KEY` through `env:` in `azure.yaml`
> stores the resolved key in plain text in the hosted agent's environment
> configuration. Anyone with permission to run `azd ai agent show` or
> inspect resolved agent settings can read it. This workshop uses a
> plaintext environment variable here strictly to demonstrate how local
> API tool wrappers work. In [Lab 03.4 - Toolbox](../04-toolbox/), you'll
> replace this with the production-appropriate pattern: storing the key in
> a Foundry project connection that the agent never sees, while the agent
> authenticates with its Microsoft Entra identity.

**Check:** The existing service points to `03-web-api/shopping-assistant`,
retains its Search and MCP bindings, has both API bindings, and the
doctor reports no failed checks. If the path or bindings are missing, check
that `azure.yaml` still has the MCP service configuration before continuing.
Don't dump the resolved configuration to check the key.

## 5. Deploy and follow the tool calls

Deploy only the shopping assistant. This can incur build, hosting, and
model usage; we reuse both setup-deployed inventory services.

=== "macOS / Linux (bash)"

    ```bash
    azd deploy "$agent_name"
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd deploy $agentName
    ```

This deploys a **new version of the same agent**. A new session and
conversation use the latest deployed version instead of continuing the
MCP lesson's session.

**Before you run the question:** Predict the tool name and arguments.
Will the model need a second call if search already returns the price
and stock?

=== "macOS / Linux (bash)"

    ```bash
    azd ai agent invoke "$agent_name" --new-session --new-conversation \
      "Find waterproof hiking boots in the outdoor catalog under 130 USD that are in stock. Give me the exact SKU, price, and available quantity."
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai agent invoke $agentName --new-session --new-conversation `
      "Find waterproof hiking boots in the outdoor catalog under 130 USD that are in stock. Give me the exact SKU, price, and available quantity."
    ```

The first request after a deployment starts a new container. If it
returns HTTP 424 `session_not_ready`, the container didn't report ready
in time. Wait a minute and run the same command again. If it fails
again, read the container output with
`azd ai agent monitor --session-id <session-id>`, using the session ID
from the error message.

Open the agent's **Traces** tab in the
[Foundry portal](https://ai.azure.com), as in
[Observability](../../02-observability-and-evals/01-observability/).
Find `execute_tool search_outdoor_products`. Inspect the query, price
filter, and result. Compare the reply with the direct API result from
step 2. Availability can change; compare its timestamp too. You should
see product arguments and results, **not the API key**.

![A trace showing the search_outdoor_products tool called twice, followed by get_outdoor_product calls for the matching boot sizes. The selected call shows the waterproof boot query, a maximum price of 130 USD, and in-stock filtering.](./images/search-outdoor-products-trace.png)

The trace shows how the agent narrows the API search using the query,
price limit, and in-stock filter, then looks up each matching product.
This keeps API access in the tool code while the model chooses the search
criteria.

Try these questions in fresh sessions and conversations:

| Question | What to look for |
| --- | --- |
| Check outdoor SKU BOOT-SUMMIT-BRN-09. What does it cost and how many are available? | `get_outdoor_product`; the decimal price is treated as dollars, not cents. |
| Check outdoor SKU NOT-A-SKU. | A tool error and an honest missing-product answer, not invented stock. |
| Reserve two Summit Waterproof Hiking Boots for me. | The assistant explains that it can check stock but cannot reserve it. |
| Check Street Archive SKU SA-0001-INK-M by location. | The earlier MCP `get_stock` tool still works; it isn't sent to the outdoor API. |
| What did I buy in order ORD-1001? | `lookup_order` still supplies order facts, without substituting a catalog item. |
| I bought the boots in ORD-1002 but they're outside the return window. Do you have them in size 10? | It explains the return window and checks the outdoor catalog for the same boot in size 10, without showing a SKU. |
| I bought an unused scarf with tags at a Street Archive outlet on November 10, 2026. Assuming today is December 1, 2026, what is my last day to return it? | `knowledge_base_retrieve` still retrieves policy evidence, gives the January 31, 2027 deadline, and names its sources. |

Use the same invocation pattern for each question:

=== "macOS / Linux (bash)"

    ```bash
    azd ai agent invoke "$agent_name" --new-session --new-conversation \
      "Check outdoor SKU BOOT-SUMMIT-BRN-09. What does it cost and how many are available?"
    ```

=== "Windows (PowerShell)"

    ```powershell
    azd ai agent invoke $agentName --new-session --new-conversation `
      "Check outdoor SKU BOOT-SUMMIT-BRN-09. What does it cost and how many are available?"
    ```

**Check:** You can follow an outdoor question through the local tool to
the API result, see the earlier MCP and policy tools in their traces,
and distinguish an unknown SKU from zero stock. No reply claims that a
reservation, exchange, return submission, or refund was completed.

## What you learned

You turned two operations from an existing API into agent tools. The
model chose the arguments; your Python code controlled the
endpoint, method, authentication, and error handling. You also kept the
two catalogs distinct and checked that adding tools didn't remove earlier
capabilities.

Compare this with the previous lesson. With MCP, the agent discovered the
inventory tools from the server. Here, the API knowledge lives inside this
agent's code: the paths, parameters, error handling, and API key. If
another agent needs the same API, it needs its own copy of the wrappers,
and every API change means updating each one.

Exposing the API as an MCP server would solve that. But how do we do it
without rewriting the API or building and running another server? That's
what we'll look at next.

> [!NOTE]
> Keep the API, MCP server, and agent for later lessons. Don't rotate a
> shared key or delete shared resources as part of this exercise.
> [Lab 08](../../08-clean-up/) covers cleanup at the end of the workshop.

## References

- [LangChain tools](https://docs.langchain.com/oss/python/langchain/tools)
- [HTTPX quick start](https://www.python-httpx.org/quickstart/)
- [Host LangGraph agents in Foundry](https://learn.microsoft.com/azure/foundry/how-to/develop/langchain-hosted-agents)
- [Manage Container Apps secrets](https://learn.microsoft.com/azure/container-apps/manage-secrets)

[Next lab](../04-toolbox/)

<details>
<summary>Optional: Do this lab with a coding agent</summary>

Paste this prompt into your coding agent:

```text
Use the run-lab skill to guide me through Lab 03.3. Reuse my Lab 03.2 agent,
root azd environment, and LAB_ID. Never print the API key. Explain why the
API and MCP catalogs stay separate, and ask before deploying. Don't create
another agent.
```

</details>
